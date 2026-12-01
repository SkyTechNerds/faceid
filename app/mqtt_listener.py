"""Frigate-Events per MQTT verarbeiten und Ergebnisse für HA publizieren.

Pipeline: frigate/events (person) -> Snapshot-Crop -> ArcFace -> Galerie-Match
  - Match  >= match_threshold   -> Person publizieren + Frigate sub_label
  - Match  <  unknown_threshold -> als Unbekannter in die Review-Queue
  - dazwischen                  -> unsicher; nur Review-Queue, keine Meldung

Gibt der Snapshot ueberhaupt kein Gesicht her, wird am Ereignisende die Aufnahme
abgetastet (clip_fallback) — das ist der haeufigste Fall, nicht die Ausnahme.
"""
import json
import logging
import queue
import threading
import time
from collections import deque

import paho.mqtt.client as mqtt
import requests

from .engine import FaceEngine, crop_face, reject_reason
from .hires import find_face_in_clip, upgrade_face
from .quality import quality_meta

log = logging.getLogger("faceid.mqtt")


class EventProcessor:
    # Wird in main() gesetzt, sobald der Ordner-Eingang gebaut ist. Als Klassenvorgabe da,
    # damit kein Leser den Zeitraum zwischen start() und der Zuweisung abfangen muss.
    folder_ingest = None

    def __init__(self, cfg: dict, engine, gallery, frigate):
        self.cfg = cfg
        self.engine = engine
        self.gallery = gallery
        self.frigate = frigate
        self.queue: "queue.Queue[dict]" = queue.Queue(maxsize=200)
        self.events: dict[str, dict] = {}  # event_id -> Zustand
        self.recent = deque(maxlen=100)  # Ringpuffer für die UI
        self.client: mqtt.Client | None = None
        self.frigate_enabled = bool(getattr(frigate, "enabled", True))
        self.mqtt_enabled = bool((cfg.get("mqtt") or {}).get("enabled", True))
        f = cfg["faceid"]
        self.match_thr = float(f.get("match_threshold", 0.5))
        self.unknown_thr = float(f.get("unknown_threshold", 0.35))
        self.min_face_px = int(f.get("min_face_px", 48))
        self.max_attempts = int(f.get("max_attempts", 6))
        self.retry_secs = float(f.get("retry_seconds", 2.5))
        self.cameras = set(f.get("cameras") or [])
        self.set_sub_label = bool(f.get("set_sub_label", True))
        self.presence_window = float(f.get("presence_window", 120))
        self.ignore_thr = float(f.get("ignore_threshold", f.get("match_threshold", 0.5)))
        self.ignore_learning = bool(f.get("ignore_learning", True))
        self.hires_enroll = bool(f.get("hires_enroll", True))
        # Frigate waehlt seinen Snapshot nach dem hoechsten Personen-Score, nicht danach,
        # ob ein Gesicht zu sehen ist — das ist oft der Moment, in dem jemand weggeht.
        # Ueber sieben Tage echter Ereignisse hatten nur 21 % der Snapshots ein
        # verwertbares Gesicht; im Clip fanden sich 9 von 12 doch noch. Deshalb: erst
        # Snapshot (sofort da, kostet nichts), und nur wenn der leer bleibt, die Aufnahme.
        self.clip_fallback = bool(f.get("clip_fallback", True))
        # Der Nutzen haengt am Blickwinkel: eine Kamera auf Kopfhoehe rettet fast jedes
        # Ereignis, eine hoch montierte keins — dort enthaelt auch die Aufnahme kein
        # Gesicht und der Scan kostet nur Rechenzeit. Leer = alle Kameras (wie cameras).
        self.clip_fallback_cameras = set(f.get("clip_fallback_cameras") or [])
        # Der Clip-Rueckgriff greift erst am Ereignisende — fuer Automationen, die beim
        # Betreten reagieren sollen, zu spaet (Issue #8). go2rtc liefert denselben
        # Haupt-Stream sofort (~1 s gemessen), die Aufnahme gaebe einen Zeitpunkt erst
        # nach rund 45 s her. Standardmaessig aus, weil Port 1984 nicht ueberall
        # erreichbar ist; der Startcheck sagt, ob es sich lohnt.
        self.live_hires = bool(f.get("live_hires_fallback", False))
        self.live_hires_cameras = set(f.get("live_hires_fallback_cameras") or [])
        # "always": Frigate ist nur noch der Ausloeser ("da ist wer"), FaceID sieht im
        # Vollbild selbst nach, wie viele Gesichter da sind. Gedacht fuer Gruppen, bei
        # denen Frigate eine verdeckte Person gar nicht erst trackt (Issue #8) — auf
        # sieben Tagen hiesiger Daten kam das nie vor (0 von 15 Gruppen), auf anderen
        # Kameras kann es anders aussehen. Deshalb Option, nicht Standard.
        mode = str(f.get("live_hires_mode", "fallback")).strip().lower()
        self.live_hires_mode = mode if mode in ("fallback", "always") else "fallback"
        # Eine Gruppe erzeugt mehrere Ereignisse fast gleichzeitig — ohne Sperre liefe
        # der teure Scan mehrfach fuer dasselbe Bild.
        self.live_cooldown = float(f.get("live_hires_cooldown", 2))
        self._live_last: dict[str, float] = {}    # Kamera -> letzter Vollbild-Scan
        self.clip_frames = int(f.get("clip_fallback_frames", 12))
        # strenger als beim Snapshot (0.55): aus zwoelf Frames darf man waehlerisch sein
        self.clip_min_det = float(f.get("clip_fallback_min_det", 0.65))
        # Frigate braucht nach dem Ereignis einen Moment, bis der Clip abrufbar ist
        self.clip_retries_max = int(f.get("clip_fallback_retries", 3))
        self.clip_retry_secs = float(f.get("clip_fallback_retry_seconds", 10))
        # klein gehalten: bei einem Ereignisschwall lieber welche auslassen als eine
        # Warteschlange aufbauen, die Minuten hinter der Gegenwart herlaeuft
        self.clip_queue: "queue.Queue[str]" = queue.Queue(maxsize=20)
        # Ereignisse, die Frigate nicht per MQTT meldet (z. B. per API angelegte
        # Kamera-Meldungen als Zuverlaessigkeits-Bruecke), per Abfrage nachziehen.
        self.poll_interval = float(f.get("poll_interval", 0))
        # Frigate darf sein MQTT-Topic umbenennen (topic_prefix in dessen config.yml).
        self.frigate_topic = str(f.get("frigate_topic_prefix", "frigate")).strip("/") or "frigate"
        self._polled: deque = deque(maxlen=500)   # schon gesehene IDs
        self._announced: set = set()              # Kameras mit angemeldetem Sensor
        # Der Finalizer raeumt self.events nach der Verarbeitung ab — ohne dieses
        # Gedaechtnis haelt der Poller ein fertig verarbeitetes Ereignis fuer neu.
        self._handled: deque = deque(maxlen=1000)
        self.prefix = str(f.get("mqtt_prefix", "faceid")).strip("/") or "faceid"
        self.present: dict[str, dict[str, float]] = {}  # camera -> {person: zuletzt gesehen}
        self._last_presence: dict[str, list] = {}  # zuletzt publizierter Stand je Kamera
        # letzte Meldung je Kamera, damit sie im Attribut stehen bleibt: der Finalizer
        # schreibt den Anwesenheitsstand alle paar Sekunden neu, und ohne diesen Merker
        # verschwand die letzte Erkennung, sobald das Anwesenheitsfenster ablief.
        self._last_event: dict[str, dict] = {}
        # Verlauf der Meldungen; wird vom Dienst gesetzt (None = nicht mitschreiben)
        self.history = None

    # ---------- MQTT ----------

    def start(self):
        if self.mqtt_enabled:
            m = self.cfg["mqtt"]
            c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.prefix)
            self.client = c
            if m.get("user"):
                c.username_pw_set(m["user"], m.get("password", ""))
            c.will_set(f"{self.prefix}/status", "offline", retain=True)
            c.on_connect = self._on_connect
            c.on_message = self._on_message
            c.connect(m["host"], int(m.get("port", 1883)), keepalive=60)
            c.loop_start()
        else:
            log.info("MQTT publishing disabled")
        if self.frigate_enabled:
            self._check_frigate()
            threading.Thread(target=self._worker, daemon=True, name="faceid-worker").start()
        threading.Thread(target=self._finalizer, daemon=True, name="faceid-finalizer").start()
        # Eigener Thread: ein Clip-Scan dauert Sekunden, im Finalizer wuerde er die
        # Anwesenheits-Aktualisierung blockieren, im Worker die naechsten Snapshots.
        # Laeuft unabhaengig von clip_fallback, damit die Option in den Einstellungen
        # sofort greift statt erst nach einem Neustart — er wartet dann nur an der Queue.
        if self.frigate_enabled:
            threading.Thread(target=self._clip_worker, daemon=True, name="faceid-clip").start()
            # Einschraenkungen sichtbar machen: sonst sucht man spaeter im Log vergeblich
            # nach Aufnahme-Scans, die per Konfiguration gar nicht stattfinden sollen.
            if not self.clip_fallback:
                log.info("Recording fallback is off — events whose snapshot has no face are dropped")
            elif self.clip_fallback_cameras:
                log.info("Recording fallback limited to: %s",
                         ", ".join(sorted(self.clip_fallback_cameras)))
            self._check_go2rtc()
        else:
            log.info("Frigate input disabled; waiting for folder media")

    def _check_go2rtc(self):
        """Einmal beim Start pruefen, ob der Live-Rueckgriff moeglich waere.

        Ohne diese Zeile bliebe die Option ein Ratespiel: go2rtc laeuft auf einem
        eigenen Port, den nicht jedes Setup freigibt — und ob er erreichbar ist, merkt
        man sonst erst am naechsten Ereignis, das nichts findet.
        """
        cams = sorted(self.live_hires_cameras) or sorted(self._frigate_cameras())
        if not cams:
            return
        img = self.frigate.live_frame(cams[0], timeout=4.0)
        if img is not None:
            h, w = img.shape[:2]
            if self.live_hires:
                log.info("Live hi-res fallback active via go2rtc (%dx%d)", w, h)
            else:
                log.info("go2rtc reachable (%dx%d) — 'live_hires_fallback' would work here", w, h)
        elif self.live_hires:
            status = getattr(self.frigate, "go2rtc_status", None)
            if status == 200:
                # go2rtc ist erreichbar und authentifiziert, lieferte in diesem Moment nur
                # keinen dekodierbaren Frame (Anfrage zwischen zwei Keyframes). Das ist
                # voruebergehend und kein Einrichtungsfehler — nicht go2rtc anlasten.
                log.info("go2rtc at %s is reachable (HTTP 200) but had no frame just now — "
                         "transient, the live hi-res fallback should work on the next event",
                         self.frigate.go2rtc)
            elif status is not None:
                # Eigene Zeile: go2rtc ist da, sagt aber nein. Ein 401/403 heisst falsche oder
                # fehlende Anmeldung, ein 404 meist ein Kameraname, den go2rtc nicht kennt.
                hint = ("check go2rtc_user/go2rtc_password" if status in (401, 403)
                        else "recognition falls back to the recording at the end of an event")
                log.warning("Live hi-res fallback is on, but go2rtc at %s answered HTTP %s — %s",
                            self.frigate.go2rtc, status, hint)
            else:
                log.warning("Live hi-res fallback is on, but go2rtc at %s did not answer — "
                            "recognition falls back to the recording at the end of an event",
                            self.frigate.go2rtc)
        if self.poll_interval > 0:
            threading.Thread(target=self._poller, daemon=True, name="faceid-poller").start()

    def _check_frigate(self):
        """Beim Start einmal nachsehen, ob Frigate ueberhaupt antwortet.

        Ohne diese Zeile im Log ist "es erkennt nichts" kaum von "es kommt nichts an"
        zu unterscheiden."""
        url = self.cfg["frigate"]["url"].rstrip("/")
        conf = self.frigate.config()
        try:
            if conf is None:
                log.error("Frigate at %s did not answer — without snapshots nothing can "
                          "be recognised", url)
                return
            cams = list((conf.get("cameras") or {}).keys())
            log.info("Frigate reachable (%s), cameras: %s", url, ", ".join(cams) or "keine")
            if self.cameras:
                unknown = self.cameras - set(cams)
                if unknown:
                    log.warning("Configured camera(s) %s do not exist in Frigate — nothing from these will ever be processed", ", ".join(sorted(unknown)))
        except (requests.RequestException, ValueError) as e:
            log.error("Frigate at %s unreachable: %s — snapshots, and therefore recognition, will fail", url, e)

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        # Eine Exception in einem paho-Callback beendet dessen Netzwerk-Thread. Der Dienst
        # laeuft dann weiter, die Web-UI antwortet, Gesichter werden erkannt — nur MQTT ist
        # still, ohne weitere Meldung. Genau so trat Issue #11 auf. Deshalb faengt jeder
        # Callback hier ab und protokolliert, statt die Verbindung mitzureissen.
        try:
            if self.frigate_enabled:
                log.info("MQTT connected (%s), subscribing to %s/events", reason_code, self.frigate_topic)
                client.subscribe(f"{self.frigate_topic}/events")
            else:
                log.info("MQTT connected (%s), folder input mode", reason_code)
            client.publish(f"{self.prefix}/status", "online", retain=True)
            self._publish_discovery()
        except Exception:
            log.exception("error in the MQTT connect callback — connection kept alive")

    def _on_message(self, client, userdata, msg):
        try:
            self._handle_message(msg)
        except Exception:
            log.exception("error while handling an MQTT message — connection kept alive")

    def _handle_message(self, msg):
        try:
            payload = json.loads(msg.payload)
        except json.JSONDecodeError:
            return
        after = payload.get("after") or {}
        etype = payload.get("type")
        if after.get("label") != "person":
            return
        cam = after.get("camera", "")
        if self.cameras and cam not in self.cameras:
            return
        eid = after.get("id")
        if not eid:
            return
        if eid not in self._handled:
            self._handled.append(eid)
        self._ensure_discovery(cam)
        st = self.events.setdefault(
            eid,
            {"camera": cam, "attempts": 0, "best_score": 0.0, "best_person": None,
             "best_unknown": None, "last_try": 0.0, "done": False, "ended": False,
             "created": time.time(), "zones": [],
             "start_time": after.get("start_time") or time.time(), "end_time": None},
        )
        # Zonen aus jedem Update mitschreiben: beim Veroeffentlichen liegt der
        # Frigate-Payload laengst nicht mehr vor. `entered_zones` ist kumulativ und
        # beantwortet genau die Frage, die Automationen stellen — war die Person in
        # Zone X? Nur uebernehmen, wenn gefuellt, damit ein spaeteres Update die
        # Angabe nicht wieder ausloescht.
        if after.get("entered_zones"):
            st["zones"] = list(after["entered_zones"])
        if etype == "end":
            st["ended"] = True
            st["end_time"] = after.get("end_time") or time.time()
        if st["done"] or st["attempts"] >= self.max_attempts:
            return
        # Ohne Snapshot gibt es fuer den Normalweg nichts zu holen. Ist der Vollbild-Weg
        # fuer diese Kamera aber eingeschaltet, ist genau das der Fall, fuer den er gebaut
        # wurde: Frigate verweigert den Snapshot an einer Zonenbedingung, waehrend die
        # Person klar im Bild steht — und FaceID tat bisher gar nichts (Issue #14).
        if ((after.get("has_snapshot") or self._live_possible(st["camera"]))
                and time.time() - st["last_try"] >= self.retry_secs):
            st["last_try"] = time.time()
            try:
                self.queue.put_nowait({"eid": eid})
            except queue.Full:
                log.warning("queue full, skipping event %s", eid)

    # ---------- Verarbeitung ----------

    def _worker(self):
        while True:
            item = self.queue.get()
            try:
                self._process(item["eid"])
            except Exception:
                log.exception("error while handling event %s", item["eid"])

    def _process(self, eid: str):
        st = self.events.get(eid)
        if st is None or st["done"]:
            return
        st["attempts"] += 1
        if self.live_hires_mode == "always":
            # Zuerst das Vollbild — der Snapshot laeuft danach trotzdem, denn nur er
            # sagt, WER zu diesem Ereignis gehoert.
            self._try_live_hires(eid, st, always=True)
        img = self.frigate.snapshot(eid, crop=True)
        if img is None:
            log.info("event %s (%s): no snapshot from Frigate", eid, st["camera"])
            # always=True, weil ohne Snapshot niemand sagt, WER zu diesem Ereignis
            # gehoert: melden und zur Anwesenheit zaehlen ja, sub_label nein. Genau
            # dieselbe Begruendung wie im always-Modus.
            self._try_live_hires(eid, st, always=True)
            return
        found = self.engine.faces(img)
        face = FaceEngine.best_face(found, min_px=self.min_face_px)
        if face is None:
            # Haeufigster Normalfall (Ruecken zur Kamera, zu weit weg) — trotzdem
            # protokollieren, sonst sieht ein stiller Log wie ein Defekt aus. Die
            # Unterscheidung "zu klein" vs. "gar keins" entscheidet, wo man sucht:
            # zu klein deutet auf Frigates snapshots.height oder Kameraabstand,
            # gar keins eher auf Blickwinkel oder Licht.
            h, w = img.shape[:2]
            log.info("event %s (%s): attempt %d, %s (snapshot %dx%d)",
                     eid, st["camera"], st["attempts"],
                     reject_reason(found, self.min_face_px), w, h)
            self._try_live_hires(eid, st)
            return
        self._handle_face(eid, st, img, face)

    def _live_possible(self, camera: str) -> bool:
        """Koennte der Vollbild-Weg fuer diese Kamera ueberhaupt greifen?"""
        if not self.live_hires:
            return False
        return not self.live_hires_cameras or camera in self.live_hires_cameras

    def _try_live_hires(self, eid: str, st: dict, always: bool = False):
        """Der Snapshot gab nichts her — sofort einen Haupt-Stream-Frame nachschieben.

        Bewusst nur EINMAL je Ereignis: der Abruf kostet rund eine Sekunde, und bei
        ``max_attempts`` Versuchen waere das sonst das Vielfache, ohne mehr zu finden —
        die Kamera liefert in dieser Zeit kaum ein anderes Bild.
        """
        if not self.live_hires or st.get("live_tried") or st["done"]:
            return
        if self.live_hires_cameras and st["camera"] not in self.live_hires_cameras:
            return
        if always:
            last = self._live_last.get(st["camera"], 0.0)
            if time.time() - last < self.live_cooldown:
                return          # dieselbe Gruppe, das Bild waere praktisch dasselbe
            self._live_last[st["camera"]] = time.time()
        st["live_tried"] = True
        t0 = time.time()
        frame = self.frigate.live_frame(st["camera"])
        if frame is None:
            log.info("event %s (%s): no live frame from go2rtc — is it reachable?",
                     eid, st["camera"])
            return
        h, w = frame.shape[:2]
        # ALLE Gesichter, nicht nur das groesste: ein Vollbild zeigt oft mehrere Personen
        # (gemessen in 5 von 12 Tuer-Ereignissen). Frigate legt zwar je Person ein eigenes
        # Ereignis an, aber wessen Snapshot nichts hergibt, faellt sonst hinten runter —
        # obwohl das Gesicht hier klar zu sehen ist. Groesstes zuerst: das bindet ans
        # Ereignis, alle weiteren werden nur gemeldet.
        faces = sorted((f for f in self.engine.faces(frame)
                        if (f.bbox[2] - f.bbox[0]) >= self.min_face_px
                        and (f.bbox[3] - f.bbox[1]) >= self.min_face_px
                        and float(f.det_score) >= 0.55),
                       key=lambda f: -(f.bbox[2] - f.bbox[0]))
        if not faces:
            log.info("event %s (%s): live frame %dx%d has no usable face either (%.1fs)",
                     eid, st["camera"], w, h, time.time() - t0)
            return
        log.info("event %s (%s): live frame %dx%d has %d face(s) the snapshot missed "
                 "(largest %dpx, det %.2f, %.1fs)", eid, st["camera"], w, h, len(faces),
                 int(faces[0].bbox[2] - faces[0].bbox[0]), float(faces[0].det_score),
                 time.time() - t0)
        for i, face in enumerate(faces):
            # Im always-Modus bindet NICHTS ans Ereignis: der Scan laeuft, bevor der
            # Snapshot geklaert hat, wer gemeint ist — das groesste Gesicht im Vollbild
            # kann jemand ganz anderes sein. Melden und Anwesenheit ja, sub_label nein.
            self._handle_face(eid, st, frame, face, source="live frame",
                              primary=(i == 0 and not always))

    def _handle_face(self, eid: str, st: dict, img, face, source: str = "snapshot",
                     primary: bool = True):
        """Gefundenes Gesicht zuordnen, melden, ablegen.

        Gemeinsam fuer Snapshot und Aufnahme — beide Wege muessen dieselben Schwellen,
        dieselbe Ignore-Logik und dieselbe Meldung verwenden, sonst haengt das Ergebnis
        davon ab, welcher Weg zufaellig gegriffen hat.

        ``primary=False`` ist eine WEITERE Person im selben Bild: sie wird gemeldet und
        zaehlt zur Anwesenheit, bindet aber nichts ans Ereignis. Frigates ``sub_label``
        nimmt nur einen Namen, und ``best_score`` gehoert der Person, um die es in diesem
        Ereignis geht — Frigate legt je Person ein eigenes an.
        """
        via = "" if source == "snapshot" else f" (from the {source})"
        emb = face.normed_embedding
        slug, name, score, top_photo = self.gallery.match(emb)
        ig = self.gallery.match_ignored(emb)
        if ig >= self.ignore_thr and ig >= score:
            # Gesicht steht auf der Ignore-Liste: nicht melden, nicht taggen, nicht vorlegen
            st["best_unknown"] = None
            st["done"] = True
            st["ignored"] = True
            # Anker-Lernen nur bei eindeutigen Fällen: klarer Ignore-Match UND deutlicher
            # Abstand zum besten Personen-Match — so wird nie ein Familienmitglied still
            # zum Negativ-Anker. Nur neue Erscheinungsformen werden gespeichert.
            if self.ignore_learning and ig >= self.ignore_thr + 0.1 and ig - score >= 0.1:
                iid = self.gallery.add_ignore_anchor(crop_face(img, face.bbox), emb)
                if iid:
                    log.info("event %s: new auto ignore anchor %s (sim %.3f)", eid, iid, ig)
            log.info("event %s (%s): ignored face (sim %.3f)", eid, st["camera"], ig)
            return
        crop = crop_face(img, face.bbox)
        # Ausdruecklich dazuschreiben, ob der Treffer die Schwelle nimmt. Ohne das liest
        # sich "match X (0.251)" wie eine Zuordnung — und ein zu schwacher Kandidat sieht
        # aus wie eine falsche Erkennung, obwohl nichts publiziert wird (aus der Community).
        verdict = ("published" if (slug and score >= self.match_thr)
                   else f"below threshold {self.match_thr:.2f}, NOT published — review queue")
        log.info("event %s (%s): attempt %d, best match %s (%.3f)%s — %s", eid, st["camera"],
                 st["attempts"], name, score, via, verdict)

        if slug and score >= self.match_thr:
            if not primary:
                # Nur melden und zur Anwesenheit zaehlen; kein sub_label, kein best_score.
                self._publish_recognition(eid, st, name, score, crop=crop, emb=emb)
                return
            if score > st["best_score"]:
                st["best_score"], st["best_person"] = score, name
                self._publish_recognition(eid, st, name, score, crop=crop, emb=emb)
                if self.set_sub_label and not st.get("local_media"):
                    self.frigate.set_sub_label(eid, name, score)
            if score >= self.match_thr + 0.1:
                st["done"] = True  # sehr sicherer Treffer -> keine weiteren Versuche
        else:
            if not primary:
                # Unsichere Zweitgesichter nicht in die Review-Queue: die Queue soll die
                # Person des Ereignisses zeigen, nicht jeden Passanten im Hintergrund.
                return
            # bestes unsicheres/unbekanntes Gesicht des Events merken, Ablage erst beim Event-Ende
            prev = st.get("best_unknown")
            if prev is None or face.det_score > prev["det_score"]:
                bu = {"crop": crop, "emb": emb, "det_score": float(face.det_score),
                      "face_w": int(face.bbox[2] - face.bbox[0]),
                      "face_h": int(face.bbox[3] - face.bbox[1]),
                      "guess": name, "guess_score": float(score), "full": img,
                      # aus der Aufnahme ist bereits das schaerfste Bild —
                      # ein zweiter Durchgang durch hires waere derselbe Clip
                      "from_clip": source != "snapshot"}
                if slug and top_photo:
                    bu["guess_top_photo"] = top_photo
                    bu["guess_top_slug"] = slug
                st["best_unknown"] = bu

    def process_local_face(self, eid: str, camera: str, event_ts: float, img, face,
                           media_path: str) -> dict:
        """Run one face found in a completed local media file through the normal policy.

        Each distinct face in the file receives its own synthetic event, matching the
        one-person-per-event assumption of the Frigate path. This preserves notification,
        history, ignore and review-queue behavior without pretending the file is a
        Frigate event.
        """
        self._ensure_discovery(camera)
        st = {
            "camera": camera, "attempts": 1, "best_score": 0.0,
            "best_person": None, "best_unknown": None, "last_try": time.time(),
            "done": False, "ended": True, "created": time.time(), "zones": [],
            "start_time": event_ts, "end_time": event_ts, "local_media": True,
            "media_path": media_path,
        }
        self._handle_face(eid, st, img, face, source="folder recording")
        uid = None
        if st["best_person"] is None and st["best_unknown"] is not None:
            u = st["best_unknown"]
            q = quality_meta(u["crop"], det_score=u.get("det_score"),
                             face_w=u.get("face_w"), face_h=u.get("face_h"))
            uid = self.gallery.save_unknown(
                u["crop"], u["emb"],
                {k: v for k, v in {
                 "camera": camera, "event_id": eid, "event_ts": event_ts,
                 "media_path": media_path, "guess": u["guess"],
                 "guess_score": round(u["guess_score"], 3),
                 "guess_top_photo": u.get("guess_top_photo"),
                 "guess_top_slug": u.get("guess_top_slug"),
                 **q,
                }.items() if k not in ("guess_top_photo", "guess_top_slug") or v},
                full_bgr=u.get("full"),
            )
            self._publish_recognition(eid, st, "unknown", u["guess_score"],
                                      crop=u["crop"], emb=u["emb"])
            log.info("folder event %s: unknown face stored (%s)", eid, uid or "deduplicated")
        return {
            "event_id": eid,
            "person": st["best_person"] or ("ignored" if st.get("ignored") else "unknown"),
            "score": round(float(st.get("best_score") or
                                 (st.get("best_unknown") or {}).get("guess_score", 0.0)), 3),
            "unknown_id": uid,
        }

    def _poller(self):
        """Frigate-Ereignisse abfragen, die per MQTT nie ankommen.

        Manuell ueber die API angelegte Ereignisse sind fuer Frigate keine getrackten
        Objekte und loesen ``frigate/events`` nicht aus — eine Kamera-eigene
        Personenmeldung, die als Bruecke ein Ereignis anlegt, bliebe sonst ungenutzt.
        Sie haben keine Bounding-Box, der Snapshot ist also das Vollbild; die Erkennung
        laeuft ansonsten durch dieselbe Pipeline.
        """
        url = self.cfg["frigate"]["url"].rstrip("/")
        # Beim Start nicht die halbe Historie aufrollen.
        since = time.time() - min(self.poll_interval * 4, 300)
        while True:
            time.sleep(self.poll_interval)
            try:
                # Hier bleibt der Snapshot Pflicht, anders als im MQTT-Weg: der Poll
                # holt Nachzuegler von vor bis zu fuenf Minuten, und ein Vollbild von
                # JETZT zeigt die Person von damals nicht mehr. Ohne Snapshot gaebe es
                # dort also nichts zu gewinnen.
                batch = self.frigate.events(label="person", has_snapshot=1,
                                            limit=50, after=since - 30)
            except (requests.RequestException, ValueError) as e:
                log.debug("poll failed: %s", e)
                continue
            since = time.time()
            for ev in batch:
                eid = ev.get("id")
                if (not eid or eid in self._polled or eid in self.events
                        or eid in self._handled):
                    continue
                cam = ev.get("camera", "")
                if self.cameras and cam not in self.cameras:
                    continue
                self._polled.append(eid)
                self._ensure_discovery(cam)
                # Nur abgeschlossene Ereignisse — laufende meldet MQTT ohnehin.
                if not ev.get("end_time"):
                    continue
                self.events[eid] = {
                    "camera": cam, "attempts": 0, "best_score": 0.0, "best_person": None,
                    "best_unknown": None, "last_try": 0.0, "done": False, "ended": True,
                    "created": time.time(), "polled": True,
                    # hier sogar vollstaendig: das Ereignis ist abgeschlossen
                    "zones": list(ev.get("zones") or []),
                    "start_time": ev.get("start_time") or time.time(),
                    "end_time": ev.get("end_time"),
                }
                log.info("poll: picked up event %s (%s) — never announced over MQTT",
                         eid, cam)
                try:
                    self.queue.put_nowait({"eid": eid})
                except queue.Full:
                    log.warning("queue full — dropped polled event %s", eid)

    def _clip_wanted(self, camera: str) -> bool:
        """Lohnt der Aufnahme-Rueckgriff bei dieser Kamera?

        Leere Liste = alle, wie bei ``cameras``. Sonst nur die genannten: an hoch
        montierten Kameras schaut niemand ins Objektiv, dort enthaelt auch die Aufnahme
        kein Gesicht — der Scan kostet dann Sekunden je Ereignis fuer nichts.
        """
        return not self.clip_fallback_cameras or camera in self.clip_fallback_cameras

    def _clip_worker(self):
        """Ereignisse nachbearbeiten, deren Snapshot kein Gesicht hergab."""
        while True:
            eid = self.clip_queue.get()
            try:
                self._process_clip(eid)
            except Exception:
                log.exception("error while scanning the recording of event %s", eid)
            finally:
                st = self.events.get(eid)
                if st is not None:
                    st["clip_pending"] = False

    def _process_clip(self, eid: str):
        st = self.events.get(eid)
        if st is None or st["done"]:
            return
        t0 = time.time()
        stats: dict = {}
        hit = find_face_in_clip(self.engine, self.frigate, eid,
                                max_frames=self.clip_frames,
                                min_px=self.min_face_px,
                                min_det=self.clip_min_det, stats=stats)
        took = time.time() - t0
        if hit is None and not stats.get("frames"):
            # Kein einziger Frame gelesen: Frigate stellt den Clip erst nach dem
            # Ereignis fertig, der Finalizer greift aber direkt danach zu. Das als
            # "kein Gesicht" zu verbuchen verwirft ein Ereignis wegen einer Datei,
            # die es Sekunden spaeter gibt — gemessen rund jeder vierte Scan.
            tries = st.get("clip_retries", 0) + 1
            if tries <= self.clip_retries_max:
                # Reihenfolge zaehlt: der Finalizer liest st aus einem anderen Thread.
                # Erst den Zeitpunkt, dann den Zaehler, zuletzt das Einreihen wieder
                # erlauben — so sieht er nie einen Zaehler oder "darf einreihen" mit
                # fehlendem oder altem (abgelaufenem) Zeitpunkt.
                st["clip_retry_after"] = time.time() + self.clip_retry_secs
                st["clip_retries"] = tries
                st["clip_tried"] = False               # erneut einreihen erlauben
                log.info("event %s (%s): recording not ready yet, retry %d/%d in %ds",
                         eid, st["camera"], tries, self.clip_retries_max,
                         int(self.clip_retry_secs))
            else:
                st["clip_retries"] = tries
                log.info("event %s (%s): recording still not available after %d tries",
                         eid, st["camera"], tries)
            return
        if hit is None:
            log.info("event %s (%s): no face in the recording either (%d frames, %.1fs)",
                     eid, st["camera"], stats.get("frames", 0), took)
            return
        face, frame = hit
        log.info("event %s (%s): the recording has a face the snapshot missed "
                 "(%dpx, det %.2f, %.1fs)", eid, st["camera"],
                 int(face.bbox[2] - face.bbox[0]), float(face.det_score), took)
        self._handle_face(eid, st, frame, face, source="recording")

    def _finalizer(self):
        """Beendete Events abschließen: Unknown ablegen, 'unbekannt' melden, aufräumen."""
        while True:
            time.sleep(5)
            now = time.time()
            for cam in list(self.present.keys()):
                self._publish_presence(cam)  # abgelaufene Personen austragen -> ggf. 'niemand'
            for eid in list(self.events.keys()):
                st = self.events[eid]
                expired = now - st["created"] > 600
                if not (st["ended"] or expired):
                    continue
                if now - st["last_try"] < self.retry_secs + 1 and not expired:
                    continue  # letzter Versuch evtl. noch in der Queue
                # Snapshot hat nichts gefunden -> in der Aufnahme nachsehen, bevor das
                # Ereignis verworfen wird. Erst hier, weil der Clip erst am Ende steht.
                if (self.clip_fallback and st["best_person"] is None
                        and st["best_unknown"] is None and not st.get("clip_tried")
                        and now >= st.get("clip_retry_after", 0)
                        and self._clip_wanted(st["camera"])):
                    st["clip_tried"] = True
                    try:
                        self.clip_queue.put_nowait(eid)
                        st["clip_pending"] = True
                        st["clip_since"] = now
                        continue
                    except queue.Full:
                        log.info("event %s: clip queue full, skipping the recording scan", eid)
                # Ein Wiederholversuch steht aus (Clip war noch nicht abrufbar): das
                # Ereignis bis dahin behalten. Ohne diese Zeile verwarf der naechste
                # Durchlauf es nach 5 s, und der Versuch in 10 s lief nie.
                if (st.get("clip_retries") and not st.get("clip_tried")
                        and now < st.get("clip_retry_after", float("inf")) and not expired):
                    continue
                if st.get("clip_pending"):
                    if now - st.get("clip_since", now) < 300:
                        continue      # laeuft noch
                    log.warning("event %s: recording scan did not finish, closing anyway", eid)
                    st["clip_pending"] = False
                if st["best_person"] is None and st["best_unknown"] is not None:
                    u = st["best_unknown"]
                    crop, emb, full = u["crop"], u["emb"], u.get("full")
                    if self.hires_enroll and not u.get("from_clip"):
                        # schärferes Gesicht aus der Aufnahme holen (bessere Referenz)
                        try:
                            hi = upgrade_face(self.engine, self.frigate, st["camera"],
                                              st.get("start_time"), st.get("end_time"), emb,
                                              event_id=eid)
                        except Exception:
                            hi = None
                        if hi is not None:
                            face, img = hi
                            old_w = int(u["crop"].shape[1])
                            new_w = int(face.bbox[2] - face.bbox[0])
                            if new_w > old_w:
                                crop, emb, full = crop_face(img, face.bbox), face.normed_embedding, img
                                u["det_score"] = float(face.det_score)
                                u["face_w"] = new_w
                                u["face_h"] = int(face.bbox[3] - face.bbox[1])
                                log.info("event %s: sharper reference from the recording (%dpx instead of %dpx)",
                                         eid, new_w, old_w)
                    q = quality_meta(crop, det_score=u.get("det_score"),
                                     face_w=u.get("face_w"), face_h=u.get("face_h"))
                    uid = self.gallery.save_unknown(
                        crop, emb,
                        {"camera": st["camera"], "event_id": eid,
                         "event_ts": st.get("start_time"),
                         **{k: v for k, v in {
                         "guess": u["guess"], "guess_score": round(u["guess_score"], 3),
                         "guess_top_photo": u.get("guess_top_photo"),
                         "guess_top_slug": u.get("guess_top_slug"),
                         **q,
                         }.items() if k not in ("guess_top_photo", "guess_top_slug") or v}},
                        full_bgr=full,
                    )
                    # crop/emb statt u[...]: kommt der schaerfere Ausschnitt aus der
                    # Aufnahme, ist genau der auch der gemeldete.
                    self._publish_recognition(eid, st, "unknown", u["guess_score"],
                                              crop=crop, emb=emb)
                    log.info("event %s: unknown face stored (%s)", eid, uid)
                self.events.pop(eid, None)

    # ---------- Publish ----------

    def _publish_recognition(self, eid: str, st: dict, name: str, score: float,
                             crop=None, emb=None):
        payload = {
            "person": name, "score": round(float(score), 3), "camera": st["camera"],
            "event_id": eid, "ts": time.time(),
            # Frigate-Zonen, die die Person in diesem Ereignis betreten hat. Leer, wenn
            # die Kamera keine Zonen hat ODER Frigate die Person keiner zugeordnet hat —
            # beides sieht gleich aus, deshalb in Automationen nie auf "leer heisst
            # ausserhalb" bauen.
            "zones": list(st.get("zones") or []),
        }
        if st.get("media_path"):
            payload["media_file"] = str(st["media_path"]).rsplit("/", 1)[-1]
        self.recent.appendleft(payload)
        # faceid/event genau einmal pro (Event, Person) — Score-Verbesserungen lösen keine
        # erneute Meldung aus (sonst mehrere Notifications für dieselbe Sichtung).
        # Eine MENGE, kein einzelner Name: in einem Vollbild koennen mehrere Bekannte
        # stehen, die sich sonst gegenseitig ueberschreiben und abwechselnd neu gemeldet
        # wuerden — genau die Doppelmeldung, die diese Stelle verhindern soll.
        # Erst vermerken, wenn die Meldung den Client wirklich verlassen hat. Ein
        # vorhandener Client heisst nicht, dass die Verbindung steht: bei getrenntem
        # Broker liefert paho MQTT_ERR_NO_CONN. Wuerde der Name schon davor als gemeldet
        # gelten, bliebe er es fuer dieses Ereignis auch nach dem Wiederverbinden, und
        # kein spaeterer Treffer koennte die Meldung nachholen. Der Verlauf fuehrt seine
        # eigene Merkliste (hids, s. unten).
        announced = st.setdefault("announced", set())
        sent = False
        if self.client is not None and name not in announced:
            # is_connected() zusaetzlich zum rc: MQTT_ERR_SUCCESS heisst nur "in den
            # Ausgangspuffer aufgenommen". Auf einer halb offenen Verbindung meldet paho
            # bei QoS 0 Erfolg, waehrend die Nachricht verfaellt — und die Zeile behauptete
            # dann eine Meldung, die nie ankam. Eine echte Zustellbestaetigung gaebe es nur
            # mit QoS 1 und wait_for_publish(), das den Erkennungspfad blockieren wuerde.
            # Verbindung VOR dem Senden pruefen, nicht danach: reisst sie im selben
            # Moment ab, gaelte eine tatsaechlich abgeschickte Meldung als ungesendet —
            # und der naechste Treffer wuerde sie erneut verschicken. Eine doppelte
            # Benachrichtigung ist schlimmer als eine Zeile ohne Marke.
            if self.client.is_connected():
                try:
                    info = self.client.publish(f"{self.prefix}/event",
                                               json.dumps(payload, ensure_ascii=False))
                except Exception:
                    # paho wirft durchaus (etwa ValueError bei zu grosser Nachricht).
                    # Ungefangen risse das die ganze Erkennung mit — Sensor, Verlauf und
                    # sub_label eingeschlossen —, obwohl nur die Meldung misslang.
                    log.exception("could not publish the recognition for %s", name)
                    # Wirft der Aufruf, wurde garantiert nichts eingereiht — also wie ein
                    # fehlender Broker behandeln, damit ein spaeterer Treffer die Meldung
                    # nachholen darf. Ein neutrales None waere hier falsch: es zaehlte
                    # unten als "vielleicht verschickt" und sperrte die Wiederholung.
                    info, rc = None, mqtt.MQTT_ERR_NO_CONN
                else:
                    rc = getattr(info, "rc", None)
                # Zwei verschiedene Fragen, deshalb zwei Merker:
                #
                # ``announced`` verhindert die Doppelmeldung. Eingereiht ist verschickt —
                # bei MQTT_ERR_AGAIN (voller Socket-Puffer) liegt das Paket in der
                # Warteschlange und geht ueber den Netzwerk-Thread hinaus. Nur wo
                # feststeht, dass NICHTS eingereiht wurde, darf ein spaeterer Treffer es
                # erneut senden.
                #
                # ``sent`` (und die daraus gefuellte Liste ``reported_names``) markiert
                # die Verlaufszeile und verlangt echten Erfolg: dort soll im Zweifel zu
                # wenig behauptet werden, nicht zu viel.
                if rc not in (mqtt.MQTT_ERR_NO_CONN, mqtt.MQTT_ERR_QUEUE_SIZE):
                    announced.add(name)
                sent = rc == mqtt.MQTT_ERR_SUCCESS
                if sent:
                    # Eigene Merkliste, weil ``announced`` bewusst lockerer ist: dort
                    # steht der Name auch bei bloss eingereiht (MQTT_ERR_AGAIN) oder bei
                    # unerwartetem Rueckgabewert. Fuer die Verlaufsmarke reicht das nicht.
                    st.setdefault("reported_names", set()).add(name)
        # "unknown" gehoert NICHT in die Anwesenheitsliste. Der Sensor-State ist eine
        # Aufzaehlung von Namen ("Christian, Juli"), und ein hineingemischtes "unknown"
        # liest sich wie ein weiterer Name — auf dem Handy stand "Christian unknown ist
        # da". Fremde meldet ausschliesslich das Event-Topic; der Sensor sagt, WER da ist.
        if name != "unknown":
            self.present.setdefault(st["camera"], {})[name] = time.time()
        self._publish_presence(st["camera"], last=payload)
        # Den TATSAECHLICH benutzten Ausschnitt festhalten. Der Frigate-Snapshot wird
        # waehrend des Ereignisses fortlaufend ersetzt und zeigt spaeter oft einen anderen
        # Moment — eine Nachpruefung an ihm fuehrt in die Irre. Siehe app/history.py.
        # Verlauf: EINE Zeile je (Ereignis, benannter Person).
        #
        # Frueher legte jeder Treffer eine Zeile an. Gemeldet wird aber nur der erste je
        # Person (``announced`` sperrt die weiteren), also behaupteten die uebrigen eine
        # Benachrichtigung, die es nie gab — und verdraengten dabei aeltere echte
        # Eintraege: gemessen 27 solcher Zeilen bei 200 Plaetzen, 13 % weniger Reichweite.
        # Der spaetere Ausschnitt ist aber oft der bessere Beleg, deshalb ersetzt er das
        # Bild der bestehenden Zeile, statt verworfen zu werden.
        #
        # Aufgezeichnet wird JEDE Erkennung, auch eine, die nicht hinausging: sonst
        # gingen bei totem Broker genau die Ausschnitte verloren, auf denen die
        # Fehleranalyse beruht. Ob gemeldet wurde, steht als Marke in der Zeile, und die
        # erste tatsaechlich gemeldete Erkennung uebernimmt dort Wert und Zeitpunkt.
        if self.history is not None and crop is not None:
            # Die Marke: bei benannten Personen traegt eine Zeile das ganze Ereignis, also
            # zaehlt, ob dafuer irgendwann eine Meldung bestaetigt hinausging — sonst
            # truege eine Zeile faelschlich "nicht gemeldet", wenn ausgerechnet der
            # gemeldete Treffer keinen Ausschnitt hatte. Unbekannte behalten je Erkennung
            # eine eigene Zeile (s. unten), dort zaehlt nur diese eine Meldung.
            published = (sent if name == "unknown"
                         else name in st.get("reported_names", ()))
            # Bekannte Ungenauigkeit, bewusst so belassen: Eine Zeile, die nach einer
            # Verdraengung neu entsteht, traegt den Wert der ausloesenden statt der
            # gemeldeten Erkennung; und bei Unbekannten bleibt die Marke auf "nicht
            # gemeldet", wenn der gemeldete Treffer keinen Ausschnitt hatte. Beides
            # betrifft nur Marke und angezeigten Wert, nie Meldung, Erkennung oder
            # Ausschnitt — und waere nur mit mehr Zustand je Ereignis zu haben, als es
            # kostet.
            #
            # Gibt es noch keine Zeile — oder wurde sie vom Limit verdraengt, was improve
            # mit None meldet —, wird angelegt statt verbessert. Sonst fiele die Erkennung
            # stillschweigend aus dem Verlauf.
            hids = st.setdefault("hids", {})
            # "unknown" ist kein Name, sondern das Fehlen eines Namens: im Vollbild
            # koennen mehrere Fremde stehen, die alle so heissen. Sie zu einer Zeile
            # zusammenzufassen wuerde ihre Gesichter gegeneinander austauschen — jede
            # unbekannte Erkennung behaelt deshalb ihre eigene Zeile.
            hid = hids.get(name) if name != "unknown" else None
            if hid is not None:
                if self.history.improve(hid, crop, emb, score, ts=payload["ts"],
                                        attempt=st.get("attempts"),
                                        reported=published) is None:
                    hids.pop(name, None)
                    hid = None
            if hid is None:
                hid = self.history.add(
                    crop, emb, {k: v for k, v in payload.items() if k != "ts"}
                    | {"ts": payload["ts"], "attempt": st.get("attempts"),
                       "reported": published})
                if hid is not None and name != "unknown":
                    hids[name] = hid

    def _publish_presence(self, cam: str, last: dict | None = None):
        """Sensor-State = alle im Fenster gesehenen Personen ('Christian, Juli' / 'niemand')."""
        now = time.time()
        pres = self.present.setdefault(cam, {})
        for n, ts in list(pres.items()):
            if now - ts > self.presence_window:
                pres.pop(n)
        names = [n for n, _ in sorted(pres.items(), key=lambda kv: -kv[1])]
        if last:
            self._last_event[cam] = last
        if names == self._last_presence.get(cam) and last is None:
            return  # nichts geändert -> retained Topic nicht neu beschreiben
        self._last_presence[cam] = names
        if self.client:
            attrs = {"persons": names, "window_s": self.presence_window, "ts": now}
            # 'last' bleibt erhalten, auch wenn niemand mehr anwesend ist — es beantwortet
            # "wer wurde hier zuletzt erkannt?", und das wird nicht falsch, nur weil die
            # Person gegangen ist. Nach einem Neustart erst wieder ab der ersten Erkennung.
            seen = self._last_event.get(cam)
            if seen:
                attrs["last"] = seen
            self.client.publish(f"{self.prefix}/{cam}/person", ", ".join(names) or "nobody", retain=True)
            self.client.publish(f"{self.prefix}/{cam}/attributes", json.dumps(attrs, ensure_ascii=False), retain=True)

    def _frigate_cameras(self) -> set:
        """Kameranamen von Frigate holen — fuer den Fall, dass keine konfiguriert sind."""
        if not self.frigate_enabled:
            return set()
        try:
            conf = self.frigate.config()
            if conf is not None:
                return set((conf.get("cameras") or {}).keys())
        except (requests.RequestException, ValueError) as e:
            log.warning("could not fetch the camera list from Frigate (%s) — sensors will appear once the first person is seen", e)
        return set()

    def _ensure_discovery(self, cam: str):
        """Sensor fuer eine Kamera anlegen, falls noch nicht geschehen."""
        if not cam or cam in self._announced:
            return
        self._announced.add(cam)
        self._publish_discovery([cam])

    def _publish_discovery(self, only: list | None = None):
        """HA MQTT-Discovery: ein Sensor je Kamera (zuletzt erkannte Person).

        Eine leere ``cameras``-Liste bedeutet "alle Kameras verarbeiten" — frueher
        entstanden dann gar keine Sensoren, weil hier ueber eine leere Menge gelaufen
        wurde. Ohne Konfiguration fragen wir deshalb Frigate; klappt auch das nicht,
        legt ``_ensure_discovery`` den Sensor an, sobald die Kamera das erste Mal
        auftaucht."""
        if only is not None:
            cams = set(only)
        else:
            # Der Ordner-Eingang hat keine Kameraliste, die man abfragen koennte — sein
            # Kameraname steht nur in der Konfiguration. Ohne ihn entstuende im reinen
            # Ordnerbetrieb gar kein Sensor, bis das erste Gesicht erkannt wird, und bis
            # dahin saehe die Installation aus, als tue sie nichts.
            fc = self.cfg.get("folder") or {}
            folder_cams = set()
            if fc.get("enabled"):
                folder_cams = {str(fc.get("camera") or "").strip()} - {""}
            # Vorrang wie bisher: ausdrueckliche Liste, sonst Discovery-Liste, sonst
            # Frigate fragen. Die Ordner-Kamera kommt immer DAZU statt zu ersetzen —
            # bei Frigate UND Ordner muessen beide Sensoren entstehen. Frigate wird nur
            # gefragt, wenn es ueberhaupt an ist: der Aufruf geht ueber das Netz.
            cams = (set(self.cameras)
                    or set(self.cfg["faceid"].get("discovery_cameras") or [])
                    or (self._frigate_cameras() if self.frigate_enabled else set()))
            cams = cams | folder_cams
            self._announced |= cams
            log.info("MQTT discovery: announced %d sensor(s)%s", len(cams),
                     "" if cams else " — cameras unknown, they follow on first recognition")
        device = {"identifiers": [self.prefix], "name": self.prefix.replace("-", " ").title() if self.prefix != "faceid" else "FaceID",
                  "manufacturer": "Eigenbau", "model": "InsightFace/ArcFace"}
        for cam in cams:
            conf = {
                "name": cam,  # HA stellt den Gerätenamen "FaceID" voran
                "unique_id": f"{self.prefix}_{cam}",
                "object_id": f"{self.prefix}_{cam}",
                "state_topic": f"{self.prefix}/{cam}/person",
                "json_attributes_topic": f"{self.prefix}/{cam}/attributes",
                "availability_topic": f"{self.prefix}/status",
                "icon": "mdi:face-recognition",
                "device": device,
            }
            if self.client:
                self.client.publish(f"homeassistant/sensor/{self.prefix}_{cam}/config",
                                    json.dumps(conf, ensure_ascii=False), retain=True)
            # frischen Anwesenheits-Stand publizieren (räumt auch stale retained States nach Neustart auf)
            self._last_presence.pop(cam, None)
            self.present.setdefault(cam, {})
            self._publish_presence(cam)
