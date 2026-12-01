"""Proposed trash — quality membership + Sort chrome contracts."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def is_proposed_trash(meta, *, det_thr, blur_thr, min_face_px):
    """Normative membership (Python mirror — keep in sync with app.quality)."""
    has = any(k in meta and meta[k] is not None
              for k in ("det_score", "blur_var", "face_w", "face_h"))
    if not has:
        return False
    if meta.get("det_score") is not None and float(meta["det_score"]) < float(det_thr):
        return True
    if meta.get("blur_var") is not None and float(meta["blur_var"]) < float(blur_thr):
        return True
    w = meta.get("face_w")
    h = meta.get("face_h")
    if w is not None or h is not None:
        px = min(float(w if w is not None else float("inf")),
                 float(h if h is not None else float("inf")))
        if px < float(min_face_px):
            return True
    return False


class ProposedTrashMembershipTests(unittest.TestCase):
    def test_membership_or_rules(self):
        thr = dict(det_thr=0.62, blur_thr=50, min_face_px=64)
        self.assertFalse(is_proposed_trash({}, **thr))
        self.assertTrue(is_proposed_trash({"det_score": 0.55}, **thr))
        self.assertTrue(is_proposed_trash({"blur_var": 20}, **thr))
        self.assertTrue(is_proposed_trash({"face_w": 40, "face_h": 80}, **thr))
        self.assertFalse(is_proposed_trash(
            {"det_score": 0.8, "blur_var": 200, "face_w": 90, "face_h": 100}, **thr))
        self.assertFalse(is_proposed_trash({"guess_score": 0.1}, **thr))

    def test_quality_module_matches_mirror(self):
        try:
            from app.quality import is_proposed_trash as real
        except ImportError:
            self.skipTest("numpy/opencv not available on host")
        thr = dict(det_thr=0.62, blur_thr=50, min_face_px=64)
        cases = [
            {},
            {"det_score": 0.55},
            {"blur_var": 20},
            {"face_w": 40, "face_h": 80},
            {"det_score": 0.8, "blur_var": 200, "face_w": 90, "face_h": 100},
            {"guess_score": 0.1},
        ]
        for meta in cases:
            self.assertEqual(is_proposed_trash(meta, **thr), real(meta, **thr), meta)


class ProposedTrashUiContractTests(unittest.TestCase):
    def test_static_and_addon_stay_in_sync(self):
        html = (ROOT / "static" / "index.html").read_text()
        addon = (ROOT / "faceid-addon" / "static" / "index.html").read_text()
        self.assertEqual(html, addon)

    def test_helpers_and_prefs_exist(self):
        html = (ROOT / "static" / "index.html").read_text()
        self.assertIn("function isProposedTrashFace(", html)
        self.assertIn("function proposedTrashFaces(", html)
        self.assertIn("function visibleSortIds(", html)
        self.assertIn("faceid.proposedTrashOnly", html)
        self.assertIn("PROPOSED TRASH", html)
        self.assertIn('id="proposedTrashOnly"', html)
        self.assertIn("trashDiscardAll", html)
        self.assertIn("trashSel100", html)
        self.assertIn("chip-group modes", html)
        self.assertIn("trash_det_threshold", html)
        self.assertIn("trash_min_face_px", html)
        self.assertIn("visibleSortIds()", html)

    def test_mutually_exclusive_with_likely_new(self):
        html = (ROOT / "static" / "index.html").read_text()
        self.assertIn("if(proposedTrashOnly){likelyNewOnly=false", html)
        self.assertIn("if(likelyNewOnly){proposedTrashOnly=false", html)

    def test_api_and_quality_module_ship(self):
        webui = (ROOT / "app" / "webui.py").read_text()
        self.assertIn("trash_det_threshold", webui)
        self.assertIn("quality-backfill", webui)
        self.assertTrue((ROOT / "app" / "quality.py").is_file())
        mqtt = (ROOT / "app" / "mqtt_listener.py").read_text()
        self.assertIn("quality_meta", mqtt)


if __name__ == "__main__":
    unittest.main()
