"""Unknown queue cache + flat /api/unknowns?cluster=0 (Sort initial-load)."""
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from app.gallery import Gallery
from app.webui import build_app


def _emb(seed: float = 1.0):
    """Distinct unit vectors — save_unknown dedupes near-identical embeddings."""
    v = np.zeros(512, dtype=np.float32)
    v[int(seed) % 512] = 1.0
    v[(int(seed * 10) + 17) % 512] = 0.25
    return v / np.linalg.norm(v)


def _gallery(tmp: Path) -> Gallery:
    (tmp / "persons").mkdir(parents=True, exist_ok=True)
    (tmp / "ignored").mkdir(exist_ok=True)
    return Gallery(tmp, top_k=3, max_per_person=40)


def _app(tmp: Path):
    data = tmp / "data"
    gallery = _gallery(data)
    cfg = {"faceid": {"match_threshold": 0.5, "unknown_threshold": 0.35,
                      "suggest_threshold": 0.4, "cluster_eps": 0.55,
                      "ignore_threshold": 0.5, "dedupe_threshold": 0.65},
           "folder": {"enabled": False}, "frigate": {"url": ""}, "mqtt": {}}
    proc = SimpleNamespace(_announced=set(), match_thr=0.5, unknown_thr=0.35,
                           ignore_thr=0.5, history=None, logbuffer=None,
                           frigate=SimpleNamespace(enabled=False),
                           folder_ingest=SimpleNamespace(status=lambda: {},
                                                         max_indexed_files=5000,
                                                         enabled=False),
                           queue=SimpleNamespace(qsize=lambda: 0),
                           events={})
    app = build_app(cfg, None, gallery, proc, data, Path("static"))
    return app, gallery


def _route(app, path: str):
    for r in app.routes:
        if getattr(r, "path", None) == path:
            return r.endpoint
    raise AssertionError(f"route {path} not found")


class UnknownCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.gal = _gallery(Path(self.tmp.name))
        self.crop = np.full((64, 64, 3), 120, dtype=np.uint8)

    def tearDown(self):
        self.tmp.cleanup()

    def test_second_unknowns_ui_does_not_re_glob(self):
        self.assertIsNotNone(self.gal.save_unknown(self.crop, _emb(1), {"camera": "a"}))
        time.sleep(0.002)
        self.assertIsNotNone(self.gal.save_unknown(self.crop, _emb(2), {"camera": "b"}))
        first = self.gal.unknowns_ui()
        self.assertEqual(len(first), 2)
        before = self.gal._unknown_gen
        with patch.object(Path, "glob", side_effect=AssertionError("disk re-read")):
            second = self.gal.unknowns_ui()
        self.assertEqual(self.gal._unknown_gen, before)
        self.assertEqual([u["id"] for u in first], [u["id"] for u in second])
        self.assertTrue(all("embedding" not in u for u in second))

    def test_discard_drops_cache_entry(self):
        uid = self.gal.save_unknown(self.crop, _emb(3), {"camera": "c"})
        self.assertEqual(len(self.gal.unknowns_ui()), 1)
        self.gal.discard_unknown(uid)
        self.assertEqual(self.gal.unknowns_ui(), [])

    def test_flat_api_skips_dbscan(self):
        app, gal = _app(Path(self.tmp.name) / "api")
        crop = np.full((64, 64, 3), 90, dtype=np.uint8)
        self.assertIsNotNone(gal.save_unknown(crop, _emb(4), {"camera": "gate"}))
        time.sleep(0.002)  # uid is ms-based; avoid overwrite
        self.assertIsNotNone(gal.save_unknown(crop, _emb(5), {"camera": "gate"}))
        unknowns = _route(app, "/api/unknowns")
        with patch("sklearn.cluster.DBSCAN", side_effect=AssertionError("DBSCAN")):
            flat = unknowns(cluster=0)
        import json
        data = json.loads(flat.body.decode())
        self.assertIsInstance(data, list)
        self.assertEqual(len(data), 2)
        self.assertTrue(all(isinstance(u, dict) for u in data))
        self.assertTrue(all("embedding" not in u for u in data))

    def test_clustered_api_still_returns_groups(self):
        app, gal = _app(Path(self.tmp.name) / "api2")
        crop = np.full((64, 64, 3), 40, dtype=np.uint8)
        gal.save_unknown(crop, _emb(6), {"camera": "x"})
        time.sleep(0.002)
        gal.save_unknown(crop, _emb(7), {"camera": "x"})
        unknowns = _route(app, "/api/unknowns")
        import json
        data = json.loads(unknowns(cluster=1).body.decode())
        self.assertIsInstance(data, list)
        self.assertTrue(data)
        self.assertIsInstance(data[0], list)


class SortUiFlatContractTests(unittest.TestCase):
    def test_sort_fetches_cluster_zero(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "static" / "index.html").read_text()
        addon = root / "faceid-addon" / "static" / "index.html"
        if addon.exists():
            self.assertEqual(html, addon.read_text())
        self.assertIn("api/unknowns?cluster=0", html)
        self.assertIn("function asClusters(", html)


if __name__ == "__main__":
    unittest.main()
