"""The recording scan must be retried when Frigate has not finished the clip yet."""
import time
import unittest
from unittest import mock

from app import mqtt_listener
from app.mqtt_listener import EventProcessor


class FakeFrigate:
    enabled = False

    def __init__(self):
        self.clip_requests = 0

    def download_clip(self, event_id, dest, max_bytes=0):
        self.clip_requests += 1
        return False          # clip not available yet

    def config(self):
        return {"cameras": {}}


class FakeGallery:
    def save_unknown(self, *args, **kwargs):
        raise AssertionError("no face was found, nothing to save")


class _StopLoop(Exception):
    pass


def run_finalizer_once(processor):
    """One pass of the endless finalizer loop."""
    calls = []

    def fake_sleep(_seconds):
        calls.append(1)
        if len(calls) > 1:
            raise _StopLoop

    with mock.patch.object(mqtt_listener.time, "sleep", fake_sleep):
        try:
            processor._finalizer()
        except _StopLoop:
            pass


def ended_event():
    return {"camera": "front_door", "attempts": 6, "best_score": 0.0,
            "best_person": None, "best_unknown": None, "last_try": 0.0,
            "done": False, "ended": True, "created": time.time(), "zones": []}


class ClipRetryTests(unittest.TestCase):
    def setUp(self):
        cfg = {"mqtt": {"enabled": False},
               "faceid": {"clip_fallback": True, "clip_fallback_retries": 3,
                          "clip_fallback_retry_seconds": 10}}
        self.frigate = FakeFrigate()
        self.p = EventProcessor(cfg, object(), FakeGallery(), self.frigate)
        self.p.events["e1"] = ended_event()

    def scan(self):
        """What the clip worker does for one queued event."""
        eid = self.p.clip_queue.get_nowait()
        self.p._process_clip(eid)
        self.p.events[eid]["clip_pending"] = False

    def test_event_survives_until_the_retry_is_due(self):
        run_finalizer_once(self.p)                 # queues the first scan
        self.scan()                                # clip not ready -> retry in 10 s
        self.assertEqual(self.p.events["e1"]["clip_retries"], 1)

        run_finalizer_once(self.p)                 # 5 s later: retry not due yet
        self.assertIn("e1", self.p.events, "event dropped before the retry ran")
        self.assertTrue(self.p.clip_queue.empty())

        self.p.events["e1"]["clip_retry_after"] = time.time() - 1
        run_finalizer_once(self.p)                 # retry is due now
        self.assertEqual(self.p.clip_queue.get_nowait(), "e1")

    def test_retry_time_is_set_before_requeueing_is_allowed(self):
        # The finalizer reads the state from another thread: it must never see
        # "may be queued again" together with a missing or stale retry time.
        run_finalizer_once(self.p)
        seen = []

        class Spy(dict):
            def __setitem__(inner, key, value):
                if key in ("clip_tried", "clip_retries") and value is not True:
                    seen.append(inner.get("clip_retry_after", 0) > time.time())
                super().__setitem__(key, value)

        self.p.events["e1"] = Spy(self.p.events["e1"])
        self.scan()
        self.assertEqual(seen, [True, True])

    def test_event_is_closed_after_the_last_retry(self):
        for _ in range(4):                         # first scan + 3 retries
            run_finalizer_once(self.p)
            self.scan()
            self.p.events["e1"]["clip_retry_after"] = time.time() - 1
        self.assertEqual(self.frigate.clip_requests, 4)
        run_finalizer_once(self.p)
        self.assertNotIn("e1", self.p.events)

    def test_expired_event_does_not_wait_for_a_retry(self):
        run_finalizer_once(self.p)
        self.scan()
        self.p.events["e1"]["created"] = time.time() - 601
        run_finalizer_once(self.p)
        self.assertNotIn("e1", self.p.events)


if __name__ == "__main__":
    unittest.main()
