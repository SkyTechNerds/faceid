# Changelog

All notable changes to FaceID. The Home Assistant app shows this file in the
update dialog; standalone users can watch GitHub releases.

## Unreleased

- **Fix: All-to / assign no longer waits on a full-queue rematch.** With ~10k unknowns,
  synchronous `refresh_guesses` after assign took ~1–2 minutes, so Sort “All to …” looked
  dead behind proxy timeouts. Assign, auto-assign, unassign, ignore, and restore now
  schedule `request_refresh_guesses` in the background; the Sort board already drops
  assigned ids from the unknown cache. The All-to toast also notes when faces were set
  aside because the person is at the photo limit.

- **Sort: faster initial load with large unknown queues.** The Sort board now loads
  `GET /api/unknowns?cluster=0` (flat list, no DBSCAN). Unknown metas stay in an
  in-memory cache between requests so hard refresh no longer re-reads every JSON and
  re-clusters on each paint. Classic review still uses clustered `cluster=1` (default).

## 0.30.3 — 2026-11-29

- **Fix: the recording fallback never retried when the clip was not ready yet.** Frigate
  finishes an event's clip a few seconds after the event ends. FaceID logged
  `recording not ready yet, retry 1/3 in 10s`, but the next cleanup pass (5 s later)
  closed the event, so the retry never ran and the event ended without a recording scan.
  On one instance this hit 359 of 484 recording scans in 14 days; where the scan did run,
  it found a usable face in about half of the events. The event is now kept until the
  retry is due. If your log shows `retry 1/3` but never `retry 2/3` or
  `the recording has a face the snapshot missed` afterwards, you were affected.

- **Fix: a full gallery lost its most typical photos.** Going over the per-person photo
  limit set aside the photo with the highest average similarity to all the others, meant
  as "the most redundant one". That photo is the person's most typical face, so every
  photo assigned to a full gallery removed the centre and kept the fringe — recognition
  got worse the more photos were assigned. FaceID now sets aside the photo that is least
  similar to its five closest matches, i.e. the one nothing else resembles — but never
  the photo you just assigned, so a full gallery can still take in a new look. Replayed
  on a real gallery at a limit of 60: 36 of 536 stored faces recognised with the old
  rule, 106 with the new one, 133 without any limit (at a limit of 100: 105 → 130). Photos
  already set aside are not brought back automatically: restore them from the person
  card, or from a backup if they are older than the last `trimmed_keep` entries. See
  [docs/trimming.md](docs/trimming.md).

## 0.30.2 — 2026-11-27

- **Fix: the add-on kept resetting `frigate_url` to the `192.168.1.10` default.** On a
  fresh install, saving any other option (for example correcting the MQTT password) made
  Home Assistant revert the entered Frigate URL to the hardcoded default, so FaceID then
  tried to reach a host that was not there. Same root cause as the 0.30.1 `go2rtc_url`
  fix: the option was typed `url` with a non-empty default, and Home Assistant re-applies
  that default against the `url` type on every save. `frigate_url` is now typed `str` with
  an empty default, like every other connection field. An empty value means "no Frigate":
  the add-on already refuses to start with a clear message (`No input configured: set
  frigate_url`) instead of silently pointing at `192.168.1.10`, and folder-only setups run
  on the folder input alone. Reported on the forum against a fresh 0.30.1 install.

## 0.30.1 — 2026-11-26

- **Fix: the app would not start after 0.29.0 (`expected a url`).** The new
  `go2rtc_url` option ships with an empty default, but its schema type was `url`,
  and Home Assistant validates the empty default against that type and refuses to
  start the add-on. The option is now typed `str` (the app already treats an empty
  value as "not set"), so a fresh install starts again without touching it.
  Reported on the forum against 0.29.0 and 0.30.0.

## 0.30.0 — 2026-11-26

- **Russian interface.** The whole UI can switch to Russian (ru-RU): a language toggle,
  translated static text, and runtime strings — counts, dates and dialogs — localized with
  proper Russian plural and date forms. Reported in #48.

## 0.29.0 — 2026-11-26

- **Bigger touch targets on the sort board.** The review-queue buttons were 24–31 px tall;
  the nav tabs, `ASSIGN`/`APPLY` and the ghost buttons are now at least 44 px, so they are
  harder to mis-tap on a phone. The nav tabs also light up on tap (touch has no hover).
- **Faster hi-res clip scanning.** `_clip_frames` walked the clip with a seek per sampled
  frame; it now makes a single forward pass and decodes only the frames it keeps — the same
  frames, about 3.5× faster on short clips.
- **The app can use Frigate's port 8971.** `verify_tls: false` did not hold in the Home
  Assistant app: its base image sets `CURL_CA_BUNDLE`, and requests takes that bundle over
  `session.verify`, so Frigate's self-signed certificate failed every time (`certificate
  verify failed: self-signed certificate`) and FaceID ran without Frigate. The setting now
  holds whatever the environment says; `verify_tls: true` still uses the bundle.
- **go2rtc with a login.** New options `go2rtc_url`, `go2rtc_user` and `go2rtc_password` for
  the live hi-res frame. A go2rtc with `api.username`/`password` answered `401`, and behind a
  reverse proxy the default address (Frigate's host, port 1984) pointed at the proxy. Empty
  options keep the old behaviour. The login is sent as UTF-8, so a password with `€` or
  similar works, and the startup log names the HTTP status go2rtc answered with (a `401`/`403` with a
  login hint) instead of saying go2rtc did not answer.

## 0.28.0 — 2026-11-14

- **Export of the gallery fingerprints:** `GET /api/export/embeddings` returns every person's ArcFace
  fingerprints (`count` × 512, float16, base64) with name, slug, favourite flag and the active match and
  unknown thresholds. Only numbers: no photos, file names, camera sources or ignore anchors. Used by the
  WAYFARE video app to name people in 360 clips on the phone. Behind the same Basic Auth as the rest.

## 0.27.1 — 2026-10-27

- **People grid:** the key number (1–9) sits on the photo again instead of as loose text under
  the card.
- **Links in text** (*How trimming works ↗*, *How it works ↗*) use the FaceID green instead of
  the browser's default blue, underlined, at 5.2:1 (light) and 10.1:1 (dark).
- **Phone header:** below 440 px the wordmark and the light/dark switch give way (the theme
  follows the system there), so the header keeps its icons on one row.
- **Docs:** README screenshots show the new interface (AI-generated faces, made-up names); the
  README and `docs/` point to *Checks* and *Log* instead of the old Tools and LOG tabs.

## 0.27.0 — 2026-10-27

- **A new review interface.** Sorting is now a table: every waiting face at once, grouped
  into cards by the person FaceID thinks it is (*Suggested* above the suggest threshold,
  *Maybe* below it, *No match yet*). Pick faces and drop them on a person — tap a pile, press
  1–9, drag with the mouse, or search everyone with `P`. Every face has a ⛶ button for the
  full snapshot, and the snapshot itself lets you assign straight away. Assigning, ignoring
  and applying suggestions can be undone; discarding crops and deleting photos commit only
  after the undo toast is gone.
- **People, history, log, tools and settings in the same design**, with nothing left out:
  upload photos, rename, favourites, set-aside photos with their reason, the ignore list,
  *was wrong* analysis, measurements, backup and restore. Settings are split into four
  sections and keep unsaved changes in one bar instead of saving field by field.
- **One Checks page for all measurements**, always in the header: the recognition test
  (formerly *Settings → Does it actually work?*) first, then speed, coverage and why events
  yield no face (formerly the opt-in *Tools* tab). Settings now hold only settings.
- **Key image per person.** `POST /api/persons/{slug}/cover` with `{"file": …}` (or
  `null`) picks the photo that represents a person everywhere in the interface; it is
  stored in `meta.json` and travels with backups. Matching is unaffected. If that photo is
  set aside or deleted, the newest photo takes its place.
- **Undo also works for people at the photo limit.** There a new face can be set aside at
  once, or push an older photo out. Undo now sends set-aside new faces straight back to
  sorting (`POST /api/persons/{slug}/trimmed/{file}/unassign`) and restores the photos they
  pushed out, instead of only removing the faces that stayed.
- **Photos sent back to sorting keep their camera and time.** Unassigning used to blank both;
  set-aside photos now remember where they came from, and restoring one puts that back too.
- **Light and dark**, following the system, switchable in the header. Colours follow the
  FaceID logo; fonts (Unbounded, Albert Sans — SIL OFL) ship in `static/assets`, so the
  interface loads nothing from outside.
- **The previous interface stays at `/classic`** for this release, as a way back if
  something you rely on is missing. *Settings* and the shortcuts sheet link to it, and it links
  back; both links are relative, so they work behind Home Assistant ingress.

## 0.26.0 — 2026-10-07

- **Looks-like cues show the gallery face.** Unknown review now stores `guess_top_slug` +
  `guess_top_photo` (the reference that best explains a guess) and shows a thumbnail next to
  *looks like* / ★ Looks like headers; hover enlarges, click opens the existing full viewer.
  Keys are omitted when there is no photo; deleting or setting aside a reference photo
  refreshes dangling cues. Contributed by @Alien10140.
- **Cue refreshes no longer run once per request.** Deleting, setting aside, restoring and
  deduplicating photos each used to re-match every unknown on the HTTP thread. They now
  schedule one debounced background pass instead, so a cleanup burst costs a single pass. The
  visible difference: cues update a moment later rather than instantly, and at most
  `max_delay` (2 s) after the first request in a burst, so a long stream of deletions cannot
  defer them indefinitely. Assign, unassign and ignore still refresh immediately, because
  those are the actions where the review list must be right the moment it reloads.
- **The unknown metadata is written safely.** Each file is written to a unique temporary name
  and moved into place, with `flush` + `fsync` before the move and the directory synced once
  per pass — a half-written file can no longer become the real one, and a power cut cannot
  leave a zero-length file where an embedding was. The pass runs under its own lock, the
  file's permissions are preserved, and an unknown that was assigned or discarded mid-pass is
  no longer recreated as an entry without an image.

## 0.25.1 — 2026-10-06

- **A failed assignment no longer leaves an empty person behind.** Assigning faces created
  the person first and assigned afterwards, so when nothing could be assigned — stale ids, an
  empty selection, or a second tab that got there first — the answer was HTTP 200 with
  `{"assigned": 0}` and the person stayed. Through "Track as new" that meant an empty
  `Unnamed-xxxxxx` in the gallery on every failed attempt, while the UI reported
  `0 face(s) → Unnamed-ab12cd` and looked like success. It now answers 409 and removes a
  person that was created for that very call; an existing person is never deleted, including
  when its display name or a different casing was typed.
- **The action buttons show what they are doing.** ASSIGN, ASSIGN ALL and "Track as new" had
  no hover, pressed or keyboard-focus style at all. Measured: 1.66:1 from rest to hover,
  1.50:1 from hover to pressed, with the label staying above 4.5:1 on both, and a focus ring
  at 13:1 against the panel. Pressing also shifts by 1px, which `prefers-reduced-motion`
  turns off.
- **Failures are visible.** A click whose request failed used to do nothing and say nothing:
  the request helper is awaited in 25 handlers, most without their own error handling. A
  single listener now reports every one of them, and still logs the original error to the
  console so a programming mistake keeps its stack trace.

## 0.25.0 — 2026-10-06

- **Folder mode is available in the Home Assistant app.** The directory watcher has existed
  in the standalone service since 0.23.0, but the app never offered it: no `folder` options,
  `frigate_url` was mandatory, and `/media` and `/share` were not mounted at all — so even a
  hand-written path could not be read. Requested in #31 by a user with five Reolink cameras
  and no Frigate, uploading snapshots to `/media` over FTP.
- `frigate_url` may now be left empty. An empty URL means no Frigate: the service falls back
  to a no-op client, and the gallery, unknown review and history stay usable.
- `/media` is mounted **read-only** and `/share` writable — the latter only so gallery
  backups can be written there, see below. FaceID never changes or deletes what it watches,
  and no other host path is visible to the app.
- New options: `folder_enabled`, `folder_path`, `folder_camera`, `folder_recursive`,
  `folder_process_existing`, `folder_extensions`, `folder_poll_interval`,
  `folder_settle_seconds`, `folder_max_frames`, `folder_max_people_per_file`,
  `folder_max_indexed_files`.
- The app now refuses to start with neither input configured, and warns on start when
  `folder_path` does not exist inside the container — naming the two mounted roots, since a
  path the app cannot see is the likeliest mistake.
- **In folder mode the camera sensor appears at startup**, not only after the first
  recognition. The folder has no camera list to query, so its name is taken from the
  configuration; without that a fresh install looked like it was doing nothing.
- **Home Assistant backups of the app shrink by roughly 600 MB.** The recognition model
  cache was stored in every backup although it re-downloads by itself on the next start;
  `backup_exclude` now leaves it out. Reported in #33 with measurements: 1.1 GB compressed
  for an app whose irreplaceable data is about 11 MB.
- **`backup_dir` is settable in the app**, and `/share` is mounted writable for it. Pointing
  the built-in gallery backup at `/share/faceid` puts it where Home Assistant's own backups
  already look — a few MB for the one thing that cannot be re-created. `/media` stays
  read-only: it is a source, never a target.
- **A backup target that cannot be written is refused right away** — at start-up, when you
  save it in Settings, and on a manual backup — instead of letting every nightly backup fail
  into the log, which is a failure you discover when you need the backup. The check writes a
  real probe file and removes it again, because `/media` is readable and only the write
  attempt reveals that the mount is read-only.
- The target must also resolve **inside a mount that survives an update** (`/data` or
  `/share` in the app). A typo like `/shre/faceid` is writable inside the container but lives
  in the overlay filesystem, so the archive would vanish with the next update — a backup that
  looks like one and is not. Paths are resolved first, so `..` segments and symlinks cannot
  step outside. Standalone installs have no such boundary and stay unrestricted.
- **A failed backup can no longer cost a good one.** The archive is written under a temporary
  name and moved into place only once complete: a write that breaks off (no space, I/O error)
  used to leave a truncated `faceid-backup-*.tar.gz` behind, which — being the newest — made
  the rotation discard a valid older backup.
- Settings and "Back up now" show the reason when a path is rejected. Saving an unusable path
  previously produced no message at all.
- **Fixed: a folder camera suppressed Frigate discovery.** With both inputs configured and no
  explicit camera list, only the folder sensor was announced.
- Still open from #33: the app image itself (~1.4 GB) is in every backup because the app is
  built locally. That needs prebuilt images and is tracked separately.
- **Fixed: three options were settable and inert.** `cross_risk_margin`, `self_outlier_ratio`
  and `history_keep` were offered by the app and read by the service, but `run.sh` never
  wrote them into the generated config — the same defect as #24, in three more fields. Found
  by a new test that checks every option reaches the generated file.

## 0.24.0 — 2026-09-15

- **The folder input no longer remembers every file forever.** `data/folder_ingest.json`
  keeps one fingerprint per processed file so a restart does not re-read the whole folder,
  but nothing ever pruned it — and the whole file is rewritten on every recording, so the
  per-file cost grew with everything before it. Measured: 453 bytes per entry, 160 ms per
  save at 50,000 entries, 660 ms at 200,000. At a thousand recordings a day that is over a
  second of pure bookkeeping per file after a year. Reported on the HA forum.
- New `folder.max_indexed_files`, **default 5000**, `0` disables the cap. Oldest entries go
  first; a file still being processed is never evicted. Dropping an entry costs nothing
  beyond reading that file once more if it is still there.
- Settable at runtime as **Remember at most** in the settings tab, which shows how many
  files are currently indexed against the limit.
- **Enrolled faces are not affected.** The gallery lives in `data/persons` and never
  expires — this cap only bounds the "already seen this file" notebook.
- Eviction happens once when a scan finishes, never in the middle of one: trimming between
  files would throw away entries the same scan had just written and re-process them.
  A folder that permanently holds more files than the cap now logs a warning, since every
  scan re-reads whatever fell out.
- Entries left in `processing` by a crash or a restart are reset for retry when the index
  is loaded. They are exempt from eviction, so without that they would accumulate until the
  cap could never be met again.
- The settings tab applies the limit through a locked, non-blocking path — it runs on the
  HTTP thread while the folder worker may be writing the same state.
- Documented that the folder input reads still images (`.jpg`, `.jpeg`, `.png`, `.webp`),
  not just video. It always could; the default `extensions` list is video-only and nothing
  said so, so a folder of images was skipped in silence.

## 0.23.0 — 2026-09-14 — completed-recording folder input

Contributed by [@thethereza](https://github.com/thethereza), who brought the idea and
built the input; the review follow-ups below were finished on his branch.

- Add a no-Frigate mode that watches a directory for completed video/image files.
- Require stable file size and mtime before processing, persist fingerprints across
  restarts, and bound retries for unreadable media.
- Sample video frames, collapse repeated views of the same person within each file, and
  reuse the existing gallery, unknown clustering, history, MQTT, and review UI.
- Add folder-aware health and manual-scan UI plus a low-priority hardened systemd unit.
- **Fixed: the unknown review broke when `url:` was left empty.** `url:` written with no
  value is YAML `null`, not a missing key, so the `.get("url", "")` default never applied
  and `None.rstrip("/")` took out `/api/unknowns` with a 500. Reproduced before and after.
- **Fixed: a history scan with no input configured failed with `KeyError: 'url'`.** The
  branch was chosen by `folder_mode` rather than by whether an input is usable, so turning
  Frigate off before setting up the folder landed in the Frigate path without Frigate. The
  scan is now rejected up front with an explanation instead of dying in the worker.
- The folder scan reports progress while it runs instead of only at the end, so the bar no
  longer sits at 0/0 for a long directory and reads as a hang.
- A manual scan started while the poller is already scanning returns immediately instead of
  waiting and then walking the same files a second time. The lock now covers the whole run,
  not just the check-and-set.
- `DisabledFrigateAPI` inherits from `FrigateAPI`, so `frigate_client(...) -> FrigateAPI`
  is honest and a method added later cannot silently be missing in folder mode.

## 0.22.3 — 2026-09-13

- **Frigate credentials work in the app at last.** `frigate_user` and `frigate_password`
  have been offered as options for a long time, but `run.sh` never wrote them into the
  generated config — so anyone running Frigate behind its authenticated port 8971 could not
  connect FaceID as a Home Assistant app at all. The options looked usable and did nothing.
  Reported in #24, where the visible symptom was a different one.
- **Supervisor stops warning about them.** Both keys were listed under `options` but missing
  from `schema`, which produced `Option 'frigate_user' does not exist in the schema for
  FaceID` on every start. That is what the report was about; the dead pass-through was the
  larger half underneath.
- Nothing changes for existing installs: an empty value and a missing key both end up as
  `user=None`, exactly as before, so the open API on port 5000 stays the default.
- **Free-text options no longer break the generated config.** Credentials, prefixes and the
  URL were interpolated raw into quoted YAML. A password containing a double quote produced
  an unparseable file — and a crafted value could write further keys into the config. They
  now go through `jq`, which emits a properly escaped JSON string, and JSON is valid YAML.
  This applied to the MQTT credentials as well, which predates this release.
  The same applied to the four camera lists, which were joined into a string and wrapped in
  brackets by the template — a camera name containing a comma or a quote broke the list.
  They are emitted as JSON arrays now.
- Fixed alongside it: an emptied `frigate_topic_prefix` or `mqtt_prefix` became YAML `null`,
  and `str(None).strip("/") or "frigate"` yields the string `"None"` — FaceID would have
  subscribed to `None/events` and never seen an event. They now degrade to the default.

## 0.22.2 — 2026-09-04

- **Security: a person's name could execute JavaScript in the web UI.** Captions were
  spliced into a single-quoted JS string inside an `onclick` attribute. The HTML escaper
  does not escape apostrophes — and even if it did, the browser decodes them before the JS
  parser runs — so a name like `O'Brien`, or a camera name from Frigate containing one,
  terminated the string and ran arbitrary script. It affected four places: the history
  card, the unknown queue (twice, fed by Frigate camera names) and the person cards. All of
  them now pass the value through a `data-` attribute, where escaping is correct for the
  context. Found while reviewing this release; it predates it.
- **The history shows one row per event and named person again** (unknown faces keep one row
  each — several strangers in a single frame all carry that label, and merging them would
  swap their pictures against each other). It is titled "What FaceID
  reported", but only the *first* match per person and event is ever reported — the
  `announced` set suppresses the rest. Every further row therefore claimed a notification
  that never happened, and pushed genuine older entries out: 27 such rows out of 200 slots
  on the reference instance, so the history reached 13% less far back than it should.
- **Later matches are not discarded, they improve the row.** Checking the stored crops
  first showed why that matters: all ten sampled duplicate pairs held *different* pictures,
  sometimes drastically so — 8 KB against 94 KB of the same person, a distant crop against
  a close one. Those later pictures are exactly what makes a wrong recognition checkable.
  So a later match now improves the existing row instead of adding one: it replaces the
  picture when its score is higher, and the card shows "best view 0.687" beside the
  reported score. Independently of that, the first match that is actually published takes
  over the row's score and timestamp even when it scores *lower* — it is the one somebody
  received, and the card is headed "What FaceID reported".
- Picture and embedding are always replaced together. Keeping them apart would let the
  "was wrong" analysis run on a different face than the row displays.

## 0.22.1 — 2026-09-04

- **`live_hires_fallback` now also covers the case its name promises: no snapshot at all.**
  It said "on a failed snapshot, ask go2rtc for a full frame", but only handled one of the
  two ways a snapshot can fail — one that exists and holds no face. When Frigate produced
  no snapshot, FaceID did nothing: the event never entered the queue (no `has_snapshot`),
  so even `live_hires_mode: always` never ran. Reported in #14.
- This matters for setups with `snapshots.required_zones`, where Frigate withholds the
  snapshot while the person stands plainly in the picture. It could not surface here —
  our Frigate has no `required_zones`, and `no snapshot from Frigate` appears zero times
  in 14 days of logs.
- A recognition from a frame fetched without a snapshot binds nothing to the event: no
  `sub_label`, no `best_score`. Without the snapshot nothing says who the event is about,
  which is the same reason `live_hires_mode: always` already behaved that way. It still
  counts toward presence and fires `faceid/event`.
- The poll path still requires a snapshot on purpose: it picks up stragglers up to five
  minutes old, and a frame from now no longer shows that person.

## 0.22.0 — 2026-09-02

- **A Tools tab with the measurements that used to need a terminal.** Off by default;
  switch it on under Settings → *Does it work?*. It runs three analyses that so far only
  existed as scripts: how fast a recognition is, how well each person is covered, and why
  events yield no usable face.
- This is not a convenience wrapper around the scripts — it could not be. `scripts/` is not
  in the app image at all (the Dockerfile ships `app/` and `static/`), and the delay
  measurement read `journalctl`, which does not exist in a container without systemd. For
  anyone running FaceID as a Home Assistant app, those analyses were unreachable, not just
  inconvenient.
- The delay measurement therefore uses a different source than the script: the history
  instead of the log. The event's start time is in the Frigate event id anyway, and the
  moment the name went out is in the history entry — so it needs neither the log nor camera
  access, and answers instantly.
- Recognitions from a history scan are excluded from the delay figures rather than silently
  averaged in; they lag their event by weeks and would wreck every median. The count of
  what was dropped is shown.
- **Corrected: there is no 3-second floor.** README and the notification blueprint said the
  name takes 3 seconds at the very best, "because that is how long Frigate takes to produce
  the first snapshot". The new tool made it checkable, and 18% of recognitions land below
  that, the fastest in 0.8s. The old figure was the *median* of first attempts in an older
  sample, written up as a physical limit. Both measurement paths — the log-based script and
  the history — now agree: median 8-9s, fastest around 1s, and the floor varies per event.
  Clocks were compared between Frigate and the container first; they match to the second.
- The history no longer prints a similarity of 1.0 as if it meant something. Every such
  entry was a face that had since been assigned, so it is one of that person's reference
  photos and matches itself. It now reads "now assigned: <name>", without a number.
- `retry_seconds: 1.2` (down from 2.5) is confirmed to have worked: attempt 2 went from a
  median of 6.5s to 4.0s.
- **Two long-standing bugs in the background jobs**, found while reviewing the new one and
  fixed for the history scan and the calibration analysis as well:
  - A failing import inside a worker killed the thread before the `finally` that clears the
    running flag. The job then stayed "running" forever and every later start answered `409
    already running` until a service restart — with that message as the only clue, pointing
    at everything except the real cause. Verified by breaking the import on purpose.
  - Starting a job checked the running flag and set it in two separate steps, so two
    simultaneous starts could both get past the guard. Now held under one lock.

## 0.21.0 — 2026-09-01

- **Camera filter on the review queue and the history, and a choice of how many history
  entries to load** — suggested and prototyped by @WiredLife in #14, rebuilt here against
  the current UI.
- The filter only appears once there is more than one camera to choose between. With a
  single camera it would be a control that cannot change anything, and an empty dropdown
  invites the question of what it is for.
- On the review queue it filters *clusters*: a cluster survives when at least one face in it
  came from the selected camera, so a group is never silently cut in half.

## 0.20.0 — 2026-09-01

- **The notification image now comes from Home Assistant by default**, as the relative path
  `/api/frigate/notifications/<event>/snapshot.jpg`. The phone resolves that against its own
  Home Assistant connection, so the picture arrives at home and away without any Frigate
  address being involved. Needs the Frigate integration with its notification proxy enabled.
- This replaces a footgun reported in #13: the user had entered `http://ccab4aaf-frigate:5000`
  — the add-on hostname, which only resolves *inside* Home Assistant. The phone fetches the
  image itself, so it got nothing, on the local network and off it. That is not an obvious
  failure, because the same address works perfectly in every other setting.
- The old behaviour is still available (*A Frigate address I enter below*), now with the
  requirement stated where it is needed: the address must be reachable **from the phone**.
- Verified against a real event: the proxy path returns HTTP 200, 45 KB, `image/jpeg`,
  without a token.

## 0.19.5 — 2026-08-31

- ⚠️ **Correcting something I published.** 0.19.0 stated that Frigate never sends an MQTT
  update when a `sub_label` is set, and that a blueprint watching `frigate/events` could
  therefore never see the name. **That is wrong.** The test behind it was run against an
  event that had already ended — where Frigate sends nothing more, regardless of sub_labels.
- On a **running** event, Frigate 0.17.2 forwards the name in the same second FaceID writes
  it, as `after.sub_label` = `["Eli", 0.514]` — an array of name and score. Verified over
  several real arrivals, log and MQTT capture side by side.
- Why a Frigate blueprint can still come up empty: at least one popular one reads
  `after.data.sub_labels`, which is `null` on 0.17.2. The name is in the payload, just not
  where it is being looked for. If yours shows no name, check that field before assuming
  nothing was written.
- The blueprint here is unaffected and still useful: it listens to `faceid/event`, so it
  does not depend on which Frigate version puts the name where, and it carries the score
  and the zones as well. Only its explanation was wrong, not its behaviour.

## 0.19.4 — 2026-08-27

- **Fix: the snapshot only reached Android, not iOS.** The two platforms expect the image in
  different places — Android reads `data.image`, iOS reads `data.attachment.url`. Only the
  Android field was set, so iPhone users got the name without a picture. Both are sent now;
  each platform ignores the other's field.
- When no Frigate URL is configured, neither field is emitted at all. An empty `attachment`
  makes the notification fail outright on iOS, so leaving the key out matters more than it
  looks.

## 0.19.3 — 2026-08-27

- **Fix: the derived notification service could carry a trailing space.** The action template
  was written across two lines with YAML folding, which turns the line break into a space —
  so a service picked by name came out as `notify.family_group ` and would not resolve. It
  is a single line now. My own test had used `.strip()` and therefore hidden it; the test
  now compares exactly.

## 0.19.2 — 2026-08-27

- **The notification target is a picker too now** — choose the phone or tablet from a list
  instead of typing a service name. A text field stays alongside it and takes precedence.
- Both are needed, and the reason is worth knowing: the service name is *derived* from the
  device name, so **two devices called the same thing cannot be told apart** (on the
  reference system there are two called "iPhone"; one of them is really
  `notify.mobile_app_iphone_2`). Renaming a device after registration breaks the derivation
  as well, and a notification **group** cannot be picked as a device at all. So the picker
  is the convenience, the field is the guarantee.
- A condition now refuses to run when neither is set, instead of failing inside the action
  with an unhelpful error.
- ⚠️ **Updating an already-imported blueprint needs a re-import.** Pasting the URL again
  does not replace the installed copy — Home Assistant keeps the old one. Use
  **Settings → Automations & scenes → Blueprints → ⋮ → Re-import blueprint**.

## 0.19.1 — 2026-08-27

- **The blueprint's camera filter is a picker now**, not a text field you have to type the
  Frigate camera name into. It lists your Frigate camera entities.
- The name FaceID publishes is the *Frigate* camera name, while the picker returns a Home
  Assistant entity. The blueprint reads the real name from the entity's `camera_name`
  attribute, so renaming a camera entity in Home Assistant does not silently break the
  filter — and falls back to the entity id when the camera is unavailable and has no
  attributes to read.

## 0.19.0 — 2026-08-27

- **New: a notification blueprint that puts the recognised name into your Frigate
  notification.** Import it from `blueprints/faceid-name-the-person.yaml`; the README has a
  one-click import badge.
- It exists because of a question in the forum thread that turned out to have a hard answer.
  Frigate notification blueprints fire when the event starts, and the name is not ready yet:
  over 132 real recognitions the median was **7 seconds**, with 3 seconds as the floor —
  that is Frigate's own time-to-first-snapshot, which FaceID cannot undercut.
- Waiting is not the fix either. FaceID writes the name back as `sub_label`, but **Frigate
  publishes no MQTT update when a sub_label is set** — verified by setting one and listening
  on `frigate/events` for 8 seconds: nothing. So a blueprint watching that topic cannot ever
  learn the name, however long it waits.
- The blueprint therefore triggers on `faceid/event` and **replaces** the notification that
  already went out, using the same notification `tag`. Filters for cameras, zones and
  whether strangers are announced. The zone filter deliberately requires the zone to be
  *present*, because an empty zone list is far more common than people expect.

## 0.18.4 — 2026-08-26

- **The settings sliders are no longer browser-blue.** They were the one element on the page
  whose colour did not come from the palette, sitting right next to their green values.
  `accent-color` now follows the theme, for checkboxes too.

## 0.18.3 — 2026-08-26

- **The UI uses the full window width.** `main` was capped at 1200px and not centred, so on
  a wide screen everything hugged the left edge with an empty strip on the right — it read
  as though something was missing. The cap is gone: the views are mostly tile grids, and
  more tiles per row is exactly what they want. Explanatory paragraphs stay capped at a
  readable line length, since prose running the full width of a wide monitor is not.

## 0.18.2 — 2026-08-26

- **Fix: the HISTORY cards were still clipped.** 0.18.1 gave them a fixed width, but they
  live in the shared grid whose columns are about 96px wide — a wider card overflows into
  its neighbour's cell and gets cut off by it. That is what chopped the ends off the
  button labels and the names. The history now has its own grid; the card takes the width
  of its cell instead of fighting it, and long names and *now:* lines end in an ellipsis
  rather than running out of the tile.

## 0.18.1 — 2026-08-26

- **Fix: the presence sensor could read "Christian unknown is here".** Every published name
  was added to the presence list, including `unknown`. Since the sensor state is a list of
  names joined by commas, a stranger report seconds after a real recognition turned into
  `Christian, unknown` — which reads like a second person called "unknown". Reported from a
  phone notification that said exactly that.
- The state now lists **known people only**. A stranger seen on their own leaves it at
  `nobody`, and stranger reports keep going out on `faceid/event` as before, where they can
  be told apart properly. The `last` attribute still shows the most recent report of either
  kind.
- ⚠️ **If an automation triggers on the sensor state being `unknown`, it needs changing** —
  use the `faceid/event` topic with `person: unknown` instead. That topic was always the
  right place for stranger alerts; the sensor answers "who is here".
- Why this matters beyond the wording: on this setup **13 of 39** stranger reports in a week
  arrived within three minutes of a *correct* recognition on the same camera — one arrival,
  several Frigate events, only some with a usable face. So the misleading state was not rare.
- **The history keeps up with the gallery.** An entry reported as `unknown` whose face you
  have since assigned to a person now also shows **who it would be matched to today**. The
  entry itself stays untouched — it records what was reported, and that does not change
  retroactively — but you get to see whether assigning the face actually helped. Only shown
  when the current match would clear `match_threshold`; a best-guess of 0.13 is not an
  answer and showing it would repeat the very confusion this tab exists to end.
- **Fix: deleting a person failed once they had set-aside photos.** `delete_person()`
  removed directory entries one by one, and `unlink()` on the `_trimmed` folder raises
  `IsADirectoryError`. Since the automatic reference checks create that folder, deletion was
  broken for practically every person that had been through one. `ignore_person()` had the
  same flaw. Found by a test written for something else entirely.
- **Fix: the HISTORY tab looked squashed.** Face crops have very different aspect ratios;
  without fixed heights the text and the button drifted line by line across a row. Cards now
  have a fixed image height and a fixed meta block.

## 0.18.0 — 2026-08-25

- **New: a history of what FaceID actually reported — with the face image it used.** New
  **HISTORY** tab. Every published recognition is kept with its crop, score, camera, zones
  and the embedding behind it.
- This exists because of a concrete failure. Asked to verify a suspected misidentification,
  I pulled the Frigate snapshots for the events in question — and one of them showed a
  *different person* than the one that had been reported. The recognition turned out to be
  right: Frigate replaces an event's snapshot while the event runs, and the picture it
  serves later is usually a different moment. Reconstructing the truth took the recording,
  frame by frame, for a single event. That is not a workable answer to "was this wrong?".
- **"was wrong" does the analysis for you.** One click computes which reference photo
  carried that match, what the score would have been without it, and who would have won
  instead. If a single photo is responsible — its similarity far above every other photo of
  that person — FaceID offers to set exactly that one aside. Reversible, with the reason
  recorded, like every other set-aside.
- If no single photo is responsible, it says so instead of suggesting a fix that would not
  help: the two people are then genuinely close, and the answer is more references, not
  fewer.
- Kept to the last `history_keep` entries (default 200, `0` disables). A crop is a few KB.
- Unknown reports are recorded too — they are published messages like any other, and
  "why was I reported as a stranger?" is the same question.

## 0.17.0 — 2026-08-24

Two community fixes, both for bugs that were invisible until someone hit them.

- **Fix: FaceID could go silent on MQTT without any sign of it** (#11, fixed by @zlowred in
  #12). `self.client` was assigned *after* `connect()` and `loop_start()`. A broker that
  answers fast enough — typically a local one without authentication — fired `_on_connect`
  on the network thread before that assignment landed, and `_publish_discovery` hit
  `None.publish`. The exception killed the paho thread.
- The failure mode is the nasty part: the service keeps running, the web UI responds, faces
  are still recognised — and **nothing is ever published to MQTT again**. If your sensors
  went quiet for no apparent reason, this was a candidate. The only visible trace was a
  traceback at startup.
- **Hardened against the whole class of bug.** Any exception in a paho callback takes down
  the network thread the same way, so both callbacks now catch and log instead of letting
  it propagate. A future bug in message handling will cost one event, not the connection.
- **Fix: two people with non-Latin names collided** (#10, fixed by @egmen in #9). `slugify()`
  stripped everything outside `[a-z0-9]`, so "Макс" became empty and fell back to the
  literal folder `person`. The second such name mapped to the same folder: the UI said
  "Person created" and nothing appeared.
- Slugs now stay ASCII but get a stable name-derived suffix when a script has no ASCII form,
  and remaining collisions are disambiguated instead of silently reusing an existing person.
  Display names keep their original Unicode. Verified against a 14-person gallery: **no
  existing slug changes**, so nothing moves on upgrade.
- That PR also brought the repo's **first unit tests**, now part of CI.
- `rename()` now compares names the same way `create_person()` does. It used plain
  `casefold()`, so two names that differ only in Unicode composition — visually identical —
  could end up as separate people depending on which path created them.

## 0.16.1 — 2026-08-18

- **Fix: the `last` attribute on the presence sensor no longer disappears.** It held the
  most recent recognition only until the presence window ran out — after that the finalizer
  rewrote the retained topic without it, every few seconds, and the attribute was empty for
  most of the day. Found while verifying yesterday's zone payload: all four sensors here had
  no `last` at all, hours after correct recognitions.
- An attribute called `last` should answer "who was seen here most recently", and that does
  not stop being true when the person leaves. It now persists until the next recognition
  replaces it. After a restart it stays absent until the first one, since the sensor state
  is rebuilt from scratch on purpose.
- Automations triggering on `faceid/event` were never affected — only templates reading the
  sensor attribute.

## 0.16.0 — 2026-08-17

- **`faceid/event` now carries the Frigate zones** the person entered during that event,
  and so does the `last` attribute on the presence sensor. Asked for in the forum by
  someone who wants notifications for strangers in the driveway but silence for the street.
- Deliberately *data*, not a filter. The obvious feature — "only scan events in zone X" —
  would have thrown away **12 of 28** correct recognitions on the one zoned camera here,
  because Frigate had registered no zone for them at all. Publishing the zones costs no
  recognition and lets an automation express rules no config option could: different
  handling for known and unknown people, per zone.
- Both publishing paths carry it, so a stranger alert can be zone-aware just like a
  known-person one. Events picked up by the poller carry the complete list, since those
  events are already finished.
- ⚠️ An empty list is *unknown*, not *elsewhere*: it looks identical whether the camera has
  no zones or Frigate simply never placed the person in one. Documented in the README next
  to the payload, together with the stricter alternative — Frigate's own
  `snapshots: required_zones:`, which keeps such events away from FaceID entirely.

## 0.15.0 — 2026-08-17

- **New: references that do not resemble their own person are set aside automatically.**
  Version 0.14 checked every reference against the *other* people in the gallery. That
  check has a blind spot, and it cost a misidentification here five days later.
- What happened: one photo in my own gallery — taken from above, showing mostly the back of
  a head — was published under my name when a *different* person walked in. It reached
  **0.576** against her live face, well past the threshold of 0.45.
- The cross-check had seen that photo and let it pass at **0.368**, just under its limit.
  It was not wrong; it measures gallery against gallery, and a *live* face comes far closer
  than any stored photo of the same person does. Gallery-vs-gallery is a lower bound, and
  this case shows by how much.
- The stronger signal was there all along: that photo's average similarity to my own other
  49 photos was **−0.011**, where **0.265** is normal for me. It was the single
  worst-fitting photo in my own gallery, and needed no second person to be recognised as
  worthless. A reference that barely resembles the person it belongs to holds almost no
  face information — and an embedding without face information matches strangers as
  readily as its owner.
- FaceID now applies both checks in one pass: on new photos, once at startup, and on demand
  (Settings → *Keeping the gallery clean* → **check gallery now**). Verified against the
  real event: with the photo set aside, that same face no longer matches me at all — I drop
  out of the top three — and it is correctly recognised as the right person at 0.460.
- Measured relative to each person, not by a fixed number: how alike someone's photos
  normally are varies a lot with how varied the shots are (0.23 to 0.47 across the people
  here). A photo falls when it stays below `self_outlier_ratio` (default 0.25) of that
  person's median, and only for people with at least 5 photos, where the median means
  something. Across 188 photos of 13 people it set aside 3 — the culprit above, one
  blown-out IR frame, one more head seen from above.
- `self_outlier_ratio: -1` switches it off. As always nothing is deleted: photos move to
  the person's set-aside pile marked ⚠ with the numbers behind the decision, and one click
  restores them.

## 0.14.0 — 2026-08-14

- **New: references that make two people confusable are set aside automatically.** A hard
  profile, a blown-out IR shot, a steeply tilted head — such photos carry little real
  facial information, and ArcFace turns them into *generic* embeddings. Generic embeddings
  resemble each other regardless of who is in them, so keeping one for each of two people
  makes exactly those two harder to tell apart.
- This is not theoretical. On the gallery here the closest pair sat at **0.411** against a
  threshold of 0.45, and one of the two was in fact published under the other's name.
  Setting aside three photos (two IR night shots, one hard profile) dropped it to **0.368**
  and widened the margin from 0.039 to 0.052.
- Checked when a photo is added *and* on demand for the existing gallery
  (Settings → *Keeping the gallery clean* → **check gallery now**). The scan is iterative:
  after each removal the rest is re-scored, so it sets aside as few as possible — here 3
  rather than the 4 an isolated look suggested.
- **Nothing is deleted.** Photos move to the person's set-aside pile carrying the name they
  clash with and the reason, are marked there, and can be restored in one click. The
  judgement is statistical, not visual: a photo scoring 0.41 against someone else may still
  be a good likeness you have reason to keep, so the trade-off stays visible and reversible.
- The limit follows the threshold (`match_threshold - cross_risk_margin`, default margin
  0.05); `cross_risk_margin: -1` switches it off.
- **The Settings tab is grouped into sub-tabs** — Matching, No face?, Gallery, Does it
  work?, Backup. It had grown to eight sections in one column. The grouping happens after
  rendering, keyed on the section headings, so adding a setting still means writing one row
  and nothing else. The chosen tab is remembered.

## 0.13.1 — 2026-08-13

Three fixes from a detailed field report in #8 — all of them in the log rather than in
recognition itself, but a log that misleads is worse than a terse one.

- **"largest face 54px < min_face_px 48" was a contradiction, and it was ours.** The
  message only ever reported the *width*, while `best_face()` also requires the height and
  a minimum detection score. A 54x40px face failed on height, a 54x54px face with score
  0.40 failed on the score — both were reported as "too small". The line now names the
  actual reason: `largest face 54x40px, needs 48px on both sides`, or `is big enough, but
  detection score 0.40 < 0.55`.
- **A match below the threshold read like a recognition.** `match Kirill (0.251)` is
  written *before* the threshold is checked, so a weak candidate looked like a false
  identification — worrying if you drive automations off it. Nothing was ever published
  below `match_threshold`, but the log did not say so. It now ends in either `published` or
  `below threshold 0.45, NOT published — review queue`.
- **The occasional go2rtc miss is retried once.** Single failures were seen in two
  independent setups while the requests before and after went through; go2rtc has to grab a
  frame from a running stream, and a request landing between keyframes comes back empty.
  Dropping an event over that is a waste when a second attempt costs a fraction of a second.

## 0.13.0 — 2026-08-12

- **A person can be renamed.** Click the name on their card in the Persons tab. Until now a
  misspelling could only be fixed by deleting the person and starting over, which threw
  away every reference photo and every assignment made so far — a steep price for a typo.
  Reported in the community thread.
- Only the display name changes; photos, embeddings and assignments stay untouched. The
  internal folder keeps its original slug on purpose: it is referenced by stored files and
  image URLs, and a typo is no reason to move data around. The name is what is actually
  visible — in the UI, in the presence sensor and in the Frigate `sub_label`.
- Renaming to a name another person already has is refused with that reason, as is an empty
  name.

## 0.12.1 — 2026-08-10

- **Fixed: uploading a photo with several people in it could enrol the wrong face.** The
  upload took the *largest* face in the image, so a family photo where somebody else stood
  closer to the camera put **their** face into the person's gallery — silently, with the UI
  reporting a successful add. The effect is the opposite of what uploading is for: it makes
  two people harder to tell apart rather than easier.
- When more than one face is present, FaceID now picks the one that best matches the
  person's existing reference photos instead of the biggest. If that person has no
  references yet, or none of the faces resembles them (below 0.35), the photo is skipped
  with a message saying to crop it first — better than guessing.
- Single-face photos are unaffected, which is the normal case.

## 0.12.0 — 2026-08-10

- **New: `live_hires_mode: always`** — Frigate becomes only the trigger ("someone is on
  this camera") and FaceID decides from the full frame how many faces are present, instead
  of waiting for a snapshot to fail. Suggested in #8 for a case the fallback structurally
  cannot reach: if one of three arrivals is partly hidden, Frigate never tracks them as
  their own object, both other snapshots succeed, and that person stays invisible.
- **Measured before shipping, and the numbers argue against making it the default.** Seven
  days on a front-door camera: 59 events in 31 groups, and in **0 of 15** analysable groups
  did the full frame hold more faces than Frigate had reported events. It ran the other way
  — five events for a single visible face — because Frigate re-tracks a person as a new
  object when a track breaks. So `fallback` stays the default; `always` is there for setups
  where a busy entrance makes the case.
- A per-camera cooldown (`live_hires_cooldown`, default 2s) collapses the burst of events
  one group produces into a single frame fetch.
- In `always`, nothing found in the frame is bound to the Frigate event: the scan runs
  before the snapshot has established who the event is about, so the largest face may be
  someone else entirely. Those people are published and counted towards presence, while
  `sub_label` and the event score stay with the snapshot.

## 0.11.1 — 2026-08-10

- **Fixed: a recording scan that found nothing because the clip did not exist yet was
  counted as "no face".** Frigate finalises the clip a moment after an event ends, while
  the finaliser reaches for it immediately. The download then failed, `find_face_in_clip`
  returned empty-handed, and the event was discarded — over a file that would have been
  there seconds later.
- Visible in the log as an impossible duration: `no face in the recording either (12
  frames, 0.0s)`. A real scan takes 5–7s. Roughly **one scan in four** ended this way here,
  including the one that would have been the last chance to recognise someone at the door.
- The scan now reports how many frames it actually read, so "clip not ready" and "clip has
  no face" are told apart. The first is retried (`clip_fallback_retries`, default 3, every
  `clip_fallback_retry_seconds`, default 10); the second is not — it is a real answer.

## 0.11.0 — 2026-08-10

- **The live hi-res frame now recognises everyone in it, not just the largest face.**
  A full frame frequently holds more than one person — measured, 5 of 12 door events. Until
  now `best_face()` kept the biggest and discarded the rest, so whoever stood closest won.
- Frigate creates one event per person, so a group normally still works out. But when one
  of those events has no usable snapshot, that person was dropped — even though their face
  is plainly visible in the very frame we just fetched for someone else. Exactly the case
  from #8: several people arriving together, one recognised late or not at all.
- Every recognised person is published and counted towards the camera's presence sensor,
  which has always held a *set* of people. Only the largest face binds to the event
  (`sub_label` takes a single name, and `best_score` belongs to the person the event is
  about). Uncertain secondary faces are not queued for review — the queue should show the
  subject of the event, not passers-by in the background.
- Fixed along the way: the per-event "already announced" marker held a single name, so two
  known people in one frame would overwrite each other and be re-announced in turn — the
  duplicate notifications that marker exists to prevent. It is a set now.

## 0.10.1 — 2026-08-10

- **The header counters now update immediately after an action.** Assigning a cluster left
  "14 persons · queue 0 · events 0" showing the previous numbers until the 10-second
  refresh caught up — long enough to look like the assignment had not worked. The counters
  are refreshed as part of every re-render, so they move the moment anything changes.

## 0.10.0 — 2026-08-10

- **New: `live_hires_fallback` — recognition while it still matters.** The recording
  fallback from 0.9.0 can only run once an event has ended, and Frigate does not hand out
  a recorded moment until roughly **45 seconds** after it happened (measured). For
  automations that greet someone at the door, that is too late — reported in #8, where one
  person in a group was recognised promptly and another only long after.
- When the snapshot yields no usable face, FaceID now optionally asks **go2rtc** (which
  ships with Frigate) for a current main-stream frame — about **1 second**, at full camera
  resolution. Frigate's `latest.jpg` is no substitute: it comes from the detect stream and
  is exactly as small as the snapshot.
- Measured against the detect snapshot on the same events: usable faces went from **5/8 to
  7/8**, face size from 50–105px to 104–212px.
- The frame is used whole. Cropping it to Frigate's person box first — the obvious idea,
  and the one the issue suggested — measured **worse** (3/8): `data.box` describes a single
  moment, and by the time a frame is fetched the person has moved out of it.
- Off by default, because go2rtc listens on port 1984 and not every setup exposes it.
  FaceID probes it once at startup and logs the result either way, so the option is not a
  guess. Runs once per event, snapshot path first, and can be limited per camera
  (`live_hires_fallback_cameras`).

## 0.9.1 — 2026-08-09

- **`clip_fallback` can now be limited to specific cameras** (`clip_fallback_cameras`,
  empty = all; Settings → *…only these cameras*). 0.9.0 already documented that the gain
  depends almost entirely on the viewing angle — 4 of 4 events rescued at a front door at
  head height, 0 of 6 on a high-mounted indoor camera and a zoomed garden view — but there
  was no way to act on that. Scanning a camera nobody ever looks towards costs several
  seconds of CPU per event and finds nothing, every time.
- Restricting it to the cameras that earn it keeps every rescued event while dropping the
  scans that were never going to succeed. `scripts/why-no-face.py --clip` reports per
  camera, so the decision can be measured rather than guessed.
- Editable both as an app option and live in Settings; the service logs the restriction at
  startup, so a missing recording scan does not look like a defect.
- **Fixed a latent crash in the app's start script.** Camera lists were read as
  `.cameras | join(", ")`, and the `// empty` fallback in the config helper binds to
  `join()` rather than the lookup — so an option that is absent from `options.json` (which
  is exactly what happens the moment a new list option ships) aborted jq, and with `set -e`
  the app never started. All three lists now default before the pipe.

## 0.9.0 — 2026-08-08

- **Recognition now falls back to the recording when the snapshot has no face.** This is
  the single biggest limit on recognition — bigger than the gallery, the threshold or
  `match_top_k`, all of which took far more effort to tune.

  Frigate picks its snapshot by highest *person* score, which is not the same as "a face
  is visible" — frequently it is the moment someone turns away. Over seven days of real
  events only **21%** of snapshots held a usable face: 68% had no detectable face at all
  and 11% one below `min_face_px`.

  Re-checking twelve of the failed events against the clip found a good face in **nine**
  (det 0.68–0.87).

  How much this gains depends on where a camera points, so measure yours: at the front
  door, at head height, the recording rescued 4 of 4 events; on a high-mounted indoor
  camera and a zoomed garden view it rescued none — there the clip holds no face either.

  Three plausible explanations were measured and ruled out: night (IR yielded 9 usable
  faces out of 41 events, colour 4 out of 22 — no disadvantage), distance (not one crop
  was narrower than 120px), and detection resolution
  (`det_size` 1280 gave results identical to 640 at twice the cost). What remains is the
  viewing angle.

- Runs only when the snapshot found nothing, once per event, on its own thread with a
  short queue — live recognition and presence updates are never delayed, and a burst of
  events skips scans rather than building a backlog. New option **Search the recording**
  (`clip_fallback`, default on); turn it off on tight hardware.
- The frame is selected by detection quality, deliberately **not** by gallery similarity:
  picking whichever of twelve frames looks most like someone known would flatter the
  numbers and invite misassignments. Identity is decided afterwards, as on the snapshot
  path.
- Faces found this way skip the `hires_enroll` pass — they already come from the
  recording, so re-scanning the same clip would only cost time.

## 0.8.2 — 2026-08-08

- **Fixed: the app refused to start with "No MQTT broker configured" even with Mosquitto
  running.** The start script used `#!/usr/bin/env bashio`, but under s6-overlay v3 — what
  current Home Assistant base images use — that shebang does not receive the container's
  environment, so `SUPERVISOR_TOKEN` was missing and MQTT auto-detection could never work.
  It now uses `#!/usr/bin/with-contenv bashio` and additionally asks Home Assistant through
  the official `bashio::services` interface. Setting `mqtt_host` manually was the
  workaround; it is no longer needed.

## 0.8.1 — 2026-08-08

- **The app has an icon and a logo.** Home Assistant showed the default placeholder until
  now. The mark is a viewfinder bracket with three markers inside — one of them dimmed,
  for the face that is *not* identified yet, which is what this project is actually about.
  Deliberately no face, no eye, no scanning beam. Requested in the community thread.

## 0.8.0 — 2026-08-08

- **Measure recognition from the UI** (Settings → "Does it actually work?"). Until now the
  calibration analysis lived in `scripts/`, which needs shell access — so Home Assistant
  app users could change the threshold, `match_top_k` and `min_face_px`, but had no way to
  see whether it helped. That is the opposite of the advice this project gives everyone
  else. Closes #7.
- Two measurements, both without manual labelling: **leave-one-out** over the gallery
  (each reference photo tested against the gallery it was removed from — real ground
  truth) and a **probe over recent events** showing how much headroom each recognition
  has above the threshold.
- The result states the one number that decides whether the threshold can be lowered:
  **how high a stranger got**. Ignore anchors and cross-person matches both count. If any
  misassignment shows up, it says so instead — then the threshold goes up, not down.
- Events whose face is already in the gallery are excluded from the probe; they score
  ~1.0 and would flatter a low `top_k`.
- The analysis now lives in `app/analysis.py`, so UI and CLI compute identical numbers.

## 0.7.2 — 2026-08-07

- **Fixed: `min_face_px` was hard-coded in the Home Assistant app.** The app wrote a
  fixed `48` into its config regardless of any option, so the one setting that matters
  when faces arrive slightly too small could not be changed at all there. It is now an
  app option *and* live-editable in Settings, together with `det_size` and
  `max_attempts` — the other two knobs for exactly that problem. Reported in the
  community thread by someone whose detections sat just under the limit.
- **Saved backups are now listed and individually downloadable** (Settings). The download
  button always produced a *fresh* backup; the ones written by "backup now" or the daily
  auto-backup were unreachable from the UI — which, running as an app without filesystem
  access, meant unreachable full stop. The list also shows at a glance whether the
  auto-backup is actually running.
- **Backups download instead of opening as gibberish on iOS.** Safari ignores
  `Content-Disposition` for `application/gzip` and renders the archive inline; the
  download now uses `application/octet-stream` plus a `download` attribute.

## 0.7.1 — 2026-08-02

- **Select and delete ignore anchors across all groups.** Each group already had its own
  delete button, but with many groups that meant clicking through them one by one.
  The Ignored tab now has *select all*, *clear* and *delete selected* spanning every
  group, with a confirmation that spells out the consequence.
- **New: `max_ignore_anchors`** (Settings, 0 = unlimited) — a cap on *auto-learned*
  anchors per group, mirroring the per-person photo cap. Requested as "delete ignored
  people after N days", but age is the wrong criterion here: an anchor from three months
  ago is exactly as valid as yesterday's, and deleting it lets that person resurface in
  the review queue — the opposite of what the ignore list is for. The cap drops the most
  **redundant** anchor instead, and never touches one you added by hand.

## 0.7.0 — 2026-07-27

- **Optional authentication against Frigate.** Set `user`/`password` under `frigate:` and
  FaceID logs in against Frigate's authenticated API (port 8971), keeping the session and
  renewing it on 401. Without credentials nothing changes — the open port 5000 keeps
  working exactly as before, and a failed login falls back to unauthenticated instead of
  breaking recognition.
- **Measured, not assumed:** a Frigate `viewer` account can read everything FaceID needs,
  but **cannot** write `sub_label` — Frigate answers `Role viewer not authorized.
  Required: admin`. So authenticating either costs you the name write-back into Frigate,
  or requires admin credentials in a config file. The README states both plainly rather
  than recommending one; a rejected write now logs exactly that instead of a bare 403.
- `verify_tls` (default false) because Frigate ships a self-signed certificate — enabling
  verification without your own CA would fail every request.
- All Frigate calls now go through one client. The history scan, the startup check, the
  camera list and the poller previously issued their own unauthenticated requests, which
  would have quietly bypassed any login.

## 0.6.13 — 2026-07-26

- **Log messages are English now.** README, UI, docs and changelog were English while the
  service logged in German — so anyone reporting a problem had to translate their own log
  first, and the diagnostic lines added in 0.6.10–0.6.12 were unreadable for most of the
  people they were written for. All user-facing log output is now English. (Code comments
  stay German; they are for whoever edits the source, not for whoever runs it.)

## 0.6.12 — 2026-07-26

- **"No face found" now says which kind.** The log distinguishes *a face was detected but
  it is too small* (reporting its pixel width, the `min_face_px` limit and the snapshot
  dimensions) from *no face at all* — two very different problems. Too small points at
  Frigate's `snapshots.height` or camera distance; none at all points at viewing angle or
  light. Previously both produced the same line, leaving nowhere to start.

## 0.6.11 — 2026-07-26

- **New LOG tab.** The service log is now visible in the web UI — the last 500 lines,
  refreshing every 5 seconds, with a warnings-only filter and a copy button for pasting
  into a bug report. Home Assistant app users had the app's log tab; standalone and
  container users had to reach for `journalctl` or `docker logs`, which is exactly the
  wrong moment to switch to a terminal when you are trying to find out why nothing is
  being recognised. Noise from the inference library is filtered out.

## 0.6.10 — 2026-07-26

- **Fixed: polled events could be processed twice.** The finalizer clears an event from
  memory once it is done, so the poller then saw a fully processed MQTT event as new and
  ran it again — while logging the untruth "never announced by MQTT". It now remembers
  the last 1000 event ids it handled.
- **The log no longer goes silent when nothing is recognised.** Events without a usable
  face are the normal case (back to camera, too far away), but they were dropped without
  a word — making a healthy install look identical to a broken one. Both "no snapshot"
  and "no face >= min_face_px" are now logged. Measured here: over 19 hours, 17 of 20
  events held no face at all, and the log said nothing about any of them.

## 0.6.9 — 2026-07-26

- **Fixed: no Home Assistant entities unless you listed your cameras.** An empty
  `cameras` list means "process every camera" — but MQTT discovery looped over exactly
  that empty list, so it announced nothing. Anyone running the default configuration got
  no sensors at all. FaceID now asks Frigate for the camera list when none is configured,
  and additionally announces a camera the first time it sees an event from it. Reported
  in the community thread; it never showed up here because our own config lists cameras
  explicitly.
- **New: `frigate_topic_prefix`** (default `frigate`). The subscription was hard-coded,
  so a Frigate instance with a custom `mqtt.topic_prefix` was silently never heard.
- **Startup now says whether Frigate is reachable**, lists its cameras, and warns about
  configured cameras that do not exist there. "It recognises nothing" and "nothing ever
  arrives" were indistinguishable in the log before.

## 0.6.8 — 2026-07-25

- **Hotfix: the web UI stayed blank after 0.6.6.** The new "photos averaged per match"
  field declared a `const tk` that already existed for the set-aside limit — a
  `SyntaxError` that stops the entire script from loading, so the whole page died, not
  just Settings. CI now runs `node --check` over the inline script, so a broken UI can
  no longer be released.
- **Fixed: the header showed `queue 0` while faces were waiting.** It reported the size
  of the internal processing queue, not the review queue. The review count is now what
  it says it is; the internal one moved to `processing`.

## 0.6.7 — 2026-07-25

- **New: `poll_interval`** — optionally also poll Frigate's event API instead of relying
  on MQTT alone. Events created through Frigate's API are not tracked objects and never
  appear on `frigate/events`, so FaceID never saw them. A common case is a camera's own
  person detection wired up as a reliability bridge: on one installation that was ~22
  events per day at the front door, of which 12 in 20 held a usable face — roughly
  doubling the events FaceID could learn from. Off by default; 30 seconds is sensible.
- Polled events run through the same pipeline. They carry no bounding box, so their
  snapshot is the full frame rather than a person crop — face detection copes, and the
  clip path (sharper reference photos) applies as usual.

## 0.6.6 — 2026-07-25

- **`match_top_k` is now adjustable in Settings** ("Photos averaged per match"). It was
  config-file only, yet it turns out to be the single biggest lever on recognition — and
  the sensible value depends on your gallery.
- Measured on a real 128-photo gallery (leave-one-out, so with ground truth), lowering it
  from 3 to 1 nearly doubled correct recognitions (36 → 65) with **zero** misassignments,
  and *widened* the margin to the runner-up. The reason: the score averages the k best
  matching photos, so a person whose references cover many different angles gets dragged
  down by her own less similar photos — punishing exactly the well-covered people.
- The practical probe now excludes **self-hits**: an event whose face is already in the
  gallery scores ~1.0 and measures nothing. It flattered small k badly — after excluding
  them on a k-independent basis (highest single similarity, not the k-mean), the honest
  comparison on one identical test set is 90% / 93% / 100% recognised for k = 3 / 2 / 1.
- The imbalance concern behind top-k was checked, not assumed: strangers (ignore anchors)
  peaked at 0.19 against a 0.50 threshold at every k, and no wrong person ever crossed
  the threshold. Measure your own with `scripts/measure-recognition.py` before changing.

## 0.6.5 — 2026-07-25

- **Reference photos now remember where they came from.** Assigning a face used to keep
  only the crop and the embedding, throwing away camera and event time — so it was
  impossible to tell whether somebody was enrolled from one camera only. `meta.json`
  now carries a `sources` entry per photo (existing photos stay as they are, marked
  unknown).
- **coverage.py reports camera spread** and flags "only ever seen at one camera", which
  matters more than photo count: a different camera means a different angle, height and
  light.
- **Fixed a misleading warning.** "No night shot" was reported for every person, but
  where motion-triggered lights switch on, the camera records in colour at night and no
  IR frame ever exists. Missing IR shots are now only flagged for cameras that actually
  produce greyscale, derived from the gallery instead of assumed.

## 0.6.4 — 2026-07-25

- **New: `scripts/coverage.py`** — per person, how well is she actually covered and what
  is missing? Reports photo count, diversity (mean pairwise similarity), viewing angles
  estimated from the landmarks (frontal / half / profile), day vs night/IR shots, and a
  leave-one-out self test — then names the concrete gap ("no frontal shot", "no night
  shot", "too few photos").
- **New: `scripts/measure-recognition.py`** — did enrolling actually help? Compares the
  current gallery against an older one (an unpacked backup) via leave-one-out, plus a
  practical probe against recent Frigate events.
- The self test is deliberately harsh and pessimistic on small galleries — with five
  varied photos, each has to hold up against four entirely different situations. It is
  only reported as a defect from eight photos up, and a low value means "these photos
  reinforce each other weakly", not "this person is not recognised in practice".

## 0.6.3 — 2026-07-25

- **Fixed: review cards showed the wrong date.** A face was stamped with the moment
  FaceID processed it, not the moment it happened — so a history scan over four weeks
  labelled every card with today's date. Cards now carry the Frigate event time and the
  UI prefers it. Existing cards can be repaired with
  `python scripts/backfill-event-ts.py` (pulls the real time via the stored event ID).

## 0.6.2 — 2026-07-25

- **History scan can recover missed events** (`python -m app.backfill --rescue`). When the
  detect snapshot holds no usable face, the event clip is scanned instead — measured over
  180 events, about one in five yields a face that the normal scan misses entirely.
- **Quality gate calibrated against real data, not intuition.** A first run put 308 faces
  into the review queue, most of them useless: back-of-head shots, motion blur, and
  outright false positives (a church spire scored 0.57). Sorting 74 finds by detection
  score showed a clean split — below ~0.8 it is mostly junk, above it mostly real faces.
  Rescue therefore requires **0.85** by default (`--rescue-min-det`), which cuts the yield
  to roughly a seventh and leaves the usable finds.
- Deliberately **no** filter on gallery match score: a stranger's face scores low by
  definition, and enrolling strangers is what the queue is for. Also no pose filter —
  measurement showed working galleries are full of profile shots (median frontality 0.55),
  so filtering those would discard good references.

## 0.6.1 — 2026-07-25

- **Sharper reference photos now actually land.** 0.6.0 sampled a handful of timestamps
  from the recording and hoped one of them held the face — on real events that worked
  only about one time in six, because Frigate picks its snapshot from a moment we cannot
  know. FaceID now pulls the event clip once and scans frames across it instead: same
  ~2x larger faces, but four times as often (measured 4/6 vs 1/6 on the same events).
- **Fixed: the wrong face could veto a good frame.** With several people in view, only
  the *largest* face in a frame was compared against the original — if that was somebody
  else, the whole frame was discarded even though the right person was in it. All faces
  in a frame are now checked and the best identity match wins.

## 0.6.0 — 2026-07-23

- **Sharper reference photos (new default)**: faces entering the review queue — live and
  via the history scan — are now re-fetched from Frigate's *recording* instead of the
  downscaled detect stream. Across a dozen real events faces came out about twice as
  large (84px → 178px), which means better recognition and far clearer separation between
  real duplicates and same-person-other-angle. Candidate frames are sampled across the
  event and each must match the original face, so with several people in frame the wrong
  one cannot be enrolled. Live recognition keeps using the fast snapshot path. Toggle:
  **Settings → Sharper reference photos** (`hires_enroll`).

## 0.5.6 — 2026-07-23

- **Honest hover highlight.** Hovering a set-aside photo used to outline its three closest
  matches in green and claim they were duplicates — misleading, since a photo removed for
  the photo limit is merely similar (same person, other angle), not a duplicate. Now the
  photo it actually duplicates is outlined bright green, merely-similar photos get a grey
  outline, and **every marked photo shows its similarity %** so you can tell the two
  apart. The tooltip text matches the real reason it was set aside.

## 0.5.5 — 2026-07-23

- Hotfix: a broken code path made /api/persons return 500 right after 0.5.4 (the
  set-aside partner was referenced before being read). Person list works again.

## 0.5.4 — 2026-07-23

- **Detects true duplicate images**, not just similar faces: a perceptual-hash pass now
  finds photos whose *image* is identical to another one (e.g. the same crop stored
  twice). These could never be caught by face-similarity — for the model they look like
  two different faces — which is why visibly identical tiles survived earlier passes.
- **Fixed the hover highlight on set-aside photos**: it now always highlights the photos
  it was considered a duplicate of (the exact partner is recorded when trimming, plus the
  closest matches), instead of silently showing nothing when similarity fell below a fixed
  threshold.

## 0.5.3 — 2026-07-23

- Hover-highlight on set-aside photos now uses the same sensitivity as duplicate removal,
  so hovering a trimmed photo highlights only its genuine near-duplicates — not every
  same-person photo. Previously the 0.45 highlight lit up most of a person's gallery on
  noisy camera crops, making everything look like a duplicate.

## 0.5.2 — 2026-07-23

- **Duplicate removal now works on camera data**: small low-res crops make even
  near-identical faces score only ~0.66 similar (a phone photo would be 0.95+), so the
  old 0.75 floor never triggered. The sensitivity range is now 0.50–0.95 (default 0.65)
  with a **live preview** of how many photos would be set aside as you adjust it.

## 0.5.1 — 2026-07-23

- **Remove duplicates** (Settings): scans all persons and sets aside photos that are
  near-identical to one you already have — they add nothing to recognition. Adjustable
  duplicate sensitivity; the more redundant of each pair is moved (restorable). Diversity
  is what makes recognition robust, not photo count. Fixed lingering 'add-on' wording in
  the UI (Home Assistant calls them apps).

## 0.5.0 — 2026-07-23

- **Set-aside photos no longer grow unbounded**: FaceID now keeps only the most recent
  `trimmed_keep` trimmed photos per person (default 10, adjustable in Settings) and
  deletes older ones, plus a **clear all** button per person. Recognizing a face live
  never adds to the gallery — only manual assign/upload does — so day-to-day use costs
  no extra storage. See docs/trimming.md.

## 0.4.9 — 2026-07-23

- Hovering a set-aside (trimmed) photo now highlights the active reference photos it is
  most similar to — so you can see at a glance which photos it was considered a duplicate
  of.

## 0.4.8 — 2026-07-23

- Added a dedicated **docs/trimming.md** explaining the photo-limit behaviour in depth
  (why, the exact most-redundant selection rule with numbers, restore/curate workflow),
  linked from a "Learn more" link in the set-aside section and from the README.

## 0.4.7 — 2026-07-23

- Trimmed (set-aside) photos are now clearly distinguished: shown desaturated and dimmed
  under a "SET ASIDE" label, and full-colour on hover, so they read as archived rather
  than active reference photos.

## 0.4.6 — 2026-07-23

- Clearer Settings: the save button is now "SAVE SETTINGS" (it saves the thresholds and
  the photo limit together) — the photo-limit field only applies when you press it.

## 0.4.5 — 2026-07-23

- **Adjustable photo cap in Settings** (`max_faces_per_person`): lowering it trims every
  person down to the new limit immediately (most-redundant photos set aside, restorable),
  so the trimming behaviour is easy to see and control. Documented in the README.

## 0.4.4 — 2026-07-23

- **Transparent photo trimming**: when a person exceeds the photo limit, the removed
  reference is no longer silently deleted — it is set aside and shown on the person card
  with a short reason (most similar to the rest, so diverse angles are kept), plus
  one-click **restore** or delete. The eviction already preferred redundant over unique
  photos; now you can see and undo it.

## 0.4.3 — 2026-07-23

- **Self-healing gallery**: on startup, persons whose reference filenames collided in
  pre-0.2.1 data (duplicate names, embedding/image count mismatch) are repaired
  automatically — filenames become unique and 1:1 with embeddings, so backups and the
  UI stay consistent. Recognition data is never touched.

## 0.4.2 — 2026-07-23

- Fix: the Download-Backup link and file-upload labels now match the button styling
  (the .act/.ghost styles only applied to <button> before).

## 0.4.1 — 2026-07-23

- **New Settings tab** — matching thresholds (recognition, unknown, suggestion, cluster,
  ignore) are now live-editable sliders, and backup/restore lives here instead of on the
  Persons tab. Edits are stored in `data/settings.json` and override config / app
  options, so they persist across restarts and updates.
- **Built-in daily auto-backup** (optional): enable it, choose the hour and how many to
  keep — runs inside FaceID, no external cron needed. App options and a documented
  host-cron / HA-automation alternative included.

## 0.4.0 — 2026-07-23

- **Backup & restore**: download your whole gallery (persons + ignore anchors) as a
  `.tar.gz` from the Persons tab, and restore it later — either **replace** everything
  or **merge** in only what's missing. Path-traversal-safe. Your face data is the one
  irreplaceable thing here, so now it's one click to safeguard.
- **Removed the Recognitions tab** — it was an in-memory, since-restart-only list that
  never persisted; Frigate's Explore (with the names FaceID writes back) covers "who
  was seen when" far better.

## 0.3.2 — 2026-07-23

- **Configurable suggestion threshold** (`suggest_threshold`, default 0.40): controls
  when an unknown face is grouped into a "Looks like <person>" suggestion. Available as
  an app option too.
- **Jump-to-person dropdown** on the Persons tab (shown once you have more than a few
  people) — pick a name to scroll straight to that person.

## 0.3.1 — 2026-07-23

- **Smarter review queue**: unknown faces that resemble an enrolled person are now
  grouped into one **"Looks like <name>"** card with a single **ASSIGN ALL** button —
  no more assigning the same person cluster by cluster. The person dropdown is
  pre-selected to the suggestion, and each face has a ✗ **"not this person"** button to
  pull it out if it doesn't belong. Remaining unrecognized clusters keep their own
  dropdown, pre-selected to the best guess.
- **Grouped person dropdowns**: every person picker is now split into ★ Favorites and
  Others, alphabetically sorted.

## 0.3.0 — 2026-07-23

- **Favorites & sorted person list**: mark people as favorites with the ★ button on
  their card. The Persons tab now groups into **Favorites** and **Others**, each sorted
  alphabetically — so the household members you care about stay at the top.

## 0.2.9 — 2026-07-23

- **Fix: tab content race** — switching tabs while a fetch was still in flight
  could let the finishing request overwrite the newly opened tab (e.g. freshly
  detected unknown faces appeared under the Ignored tab). Each view now only
  renders if its tab is still active.

## 0.2.8 — 2026-07-22

- **Fix: fresh installs and updates crashed on start** (`ImportError:
  find_face_padded`) — a helper in `engine.py` (padded retry for close-up portrait
  detection, used by photo upload and CLI enrollment) was missing from the published
  sources. Thanks @KoenvanH for the report (#1). The release process now runs an
  import-consistency check so this class of error can't ship again.

## 0.2.7 — 2026-07-22

- Release an ignored group directly into a **new** person: the Ignored tab got the
  same "…or new name" field the unknown queue has.

## 0.2.6 — 2026-07-22

- Tooltips on every button, icon and control — tab navigation, cluster actions,
  ignore-group curation, backfill and person management all explain themselves
  on hover now.

## 0.2.5 — 2026-07-22

- **Curatable ignore groups**: anchors now carry a persistent group (existing anchors
  are migrated automatically). You can merge groups, move selected anchors between
  groups, and assign wrongly ignored faces directly to a real person — auto-learned
  anchors join the group of their best-matching anchor, so groups converge on real
  identities over time. Select tiles for partial actions, or apply to a whole group.

## 0.2.4 — 2026-07-22

- **Ignored tab groups anchors by person** (same clustering as the unknown queue),
  with per-group actions: restore a whole group to review or delete it. Groups show
  auto-learned counts and the original person name for "ignore person" entries.

## 0.2.3 — 2026-07-22

- **Ignore anchors now learn**: when an ignored person reappears with a changed look,
  the new appearance is added as an additional anchor automatically — so they stop
  resurfacing in the unknown queue over time. Guardrails: only on unambiguous matches
  (similarity ≥ ignore_threshold + 0.1 AND a clear margin over every enrolled person),
  near-duplicate anchors are skipped, and auto-learned anchors are visibly marked
  "auto" in the Ignored tab (delete anytime). Disable with ignore_learning: false.

## 0.2.2 — 2026-07-22

- Ignored faces now live in their own **IGNORED tab** instead of a section at the
  bottom of the Unknown tab.

## 0.2.1 — 2026-07-22

- **"Ignore person" button** on person cards: stop tracking an enrolled person in one
  click — all their reference faces become ignore anchors (reversible via the Ignored
  section). No more manual unassign-then-ignore round trips.
- Fix: reference filenames could collide when many faces were added within the same
  millisecond (bulk uploads), silently overwriting each other.

## 0.2.0 — 2026-07-22

- **Ignore list**: the "ignore" action on unknown faces now keeps the face as a
  negative anchor — an ignored person is never notified, never matched to a known
  person and never resurfaces in the review queue. No more dummy persons for people
  you simply don't want to track. Manage them in the new "Ignored" section
  (restore to review or delete). "Discard" remains for garbage crops.
- **Fairer matching**: person score is now the mean of the top-k (default 3) most
  similar reference images instead of the single best one — a person with many
  photos no longer wins borderline matches on a lucky outlier. Note: absolute
  scores drop slightly; if known people start landing in review, lower
  `match_threshold` a notch.
- **Per-person photo cap** (default 40): adding more drops the most redundant
  reference, keeping galleries balanced.
- New config options: `match_top_k`, `max_faces_per_person`, `ignore_threshold`.

## 0.1.6 — 2026-07-22

Initial public release.

- Face recognition for Frigate person events (InsightFace `buffalo_l`:
  SCRFD detection + ArcFace embeddings, CPU-only)
- Review UI: auto-clustered unknown faces (DBSCAN), one-click assignment,
  bulk "apply suggestions", full-snapshot lightbox, move faces back to review
- One-click camera history scan (backfill) with live progress
- Photo upload and CLI folder enrollment; robust detection for close-up portraits
- Frigate write-back: `sub_label` on live recognitions, retroactively via the
  history scan, and when assigning a face in the review UI
- Home Assistant: MQTT discovery sensors per camera with presence window
  (`Alice, Bob` → `nobody`), `faceid/event` topic for automations
  (exactly one message per Frigate event and person)
- Configurable MQTT topic prefix/client id for multi-instance setups
- Optional HTTP Basic Auth for standalone installs (app uses HA ingress)
- Home Assistant app (amd64/aarch64, ingress, AVX pre-flight check)
