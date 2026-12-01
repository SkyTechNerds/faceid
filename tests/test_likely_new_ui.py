"""Likely new Sort-board slice — membership + chrome contracts."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def is_likely_new_face(face, *, match_threshold, lookback_hours, now_ts):
    """Normative membership (Python mirror of the JS helper)."""
    ts = face.get("event_ts") if face.get("event_ts") is not None else face.get("ts")
    if ts is None or ts == "":
        return False
    try:
        ts_n = float(ts)
    except (TypeError, ValueError):
        return False
    if (now_ts - ts_n) > lookback_hours * 3600:
        return False
    score = face.get("guess_score")
    if score is None or score == "":
        return True
    return float(score) < float(match_threshold)


class LikelyNewMembershipTests(unittest.TestCase):
    def test_below_threshold_recent_is_in(self):
        now = 1_700_000_000.0
        face = {"event_ts": now - 600, "guess_score": 0.48}
        self.assertTrue(
            is_likely_new_face(face, match_threshold=0.5, lookback_hours=24, now_ts=now)
        )

    def test_at_or_above_threshold_is_out(self):
        now = 1_700_000_000.0
        face = {"event_ts": now - 600, "guess_score": 0.5}
        self.assertFalse(
            is_likely_new_face(face, match_threshold=0.5, lookback_hours=24, now_ts=now)
        )

    def test_no_guess_recent_is_in(self):
        now = 1_700_000_000.0
        face = {"event_ts": now - 120}
        self.assertTrue(
            is_likely_new_face(face, match_threshold=0.5, lookback_hours=24, now_ts=now)
        )

    def test_missing_timestamp_is_out(self):
        now = 1_700_000_000.0
        face = {"guess_score": 0.2}
        self.assertFalse(
            is_likely_new_face(face, match_threshold=0.5, lookback_hours=24, now_ts=now)
        )

    def test_outside_lookback_is_out(self):
        now = 1_700_000_000.0
        face = {"event_ts": now - 25 * 3600, "guess_score": 0.2}
        self.assertFalse(
            is_likely_new_face(face, match_threshold=0.5, lookback_hours=24, now_ts=now)
        )

    def test_ts_fallback_field(self):
        now = 1_700_000_000.0
        face = {"ts": now - 60, "guess_score": 0.2}
        self.assertTrue(
            is_likely_new_face(face, match_threshold=0.5, lookback_hours=24, now_ts=now)
        )

    def test_corrupt_timestamp_is_out(self):
        now = 1_700_000_000.0
        face = {"event_ts": "nope", "guess_score": 0.2}
        self.assertFalse(
            is_likely_new_face(face, match_threshold=0.5, lookback_hours=24, now_ts=now)
        )

    def test_lookback_hours_map_in_html(self):
        html = (ROOT / "static" / "index.html").read_text()
        self.assertIn("key==='7d'?168:key==='3d'?72:24", html)


class LikelyNewUiContractTests(unittest.TestCase):
    def test_static_and_addon_stay_in_sync(self):
        html = (ROOT / "static" / "index.html").read_text()
        addon = (ROOT / "faceid-addon" / "static" / "index.html").read_text()
        self.assertEqual(html, addon)

    def test_helpers_and_prefs_exist(self):
        html = (ROOT / "static" / "index.html").read_text()
        self.assertIn("function isLikelyNewFace(", html)
        self.assertIn("function lookbackHours(", html)
        self.assertIn("faceid.likelyNewOnly", html)
        self.assertIn("faceid.likelyNewLookback", html)
        self.assertIn("LIKELY NEW", html)
        self.assertIn('id="likelyNewOnly"', html)
        self.assertIn('id="likelyNewLookback"', html)

    def test_render_sort_wires_section_and_filter(self):
        html = (ROOT / "static" / "index.html").read_text()
        body = html.split("function renderSort()")[1].split("function pileHtml(")[0]
        self.assertIn("likelyNewFaces(", body)
        self.assertIn("likelyNewOnly", body)
        self.assertIn("LIKELY NEW", body)
        self.assertIn("ln-faces", body)
        self.assertIn("ln.map(tile)", body)
        self.assertNotIn("ln.slice(0,24)", body)
        self.assertIn("function visibleSortIds(", html)
        self.assertIn("visibleSortIds()", html)


if __name__ == "__main__":
    unittest.main()
