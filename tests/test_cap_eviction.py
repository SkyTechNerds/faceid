"""Going over the photo limit must set aside the most isolated photo, not the most typical one."""
import tempfile
import unittest
from pathlib import Path

import numpy as np

from app.gallery import Gallery


def _unit(v):
    v = np.asarray(v, dtype=np.float32)
    return v / np.linalg.norm(v)


def _cluster(axis, n, seed, spread=0.25):
    """n embeddings scattered around one coordinate axis (one 'look' of a person)."""
    rng = np.random.default_rng(seed)
    base = np.zeros(512, dtype=np.float32)
    base[axis] = 1.0
    return [_unit(base + spread * rng.normal(size=512).astype(np.float32) / np.sqrt(512))
            for _ in range(n)]


IMG = np.zeros((112, 112, 3), dtype=np.uint8)


def _gallery(tmp, cap):
    g = Gallery(Path(tmp), max_per_person=cap)
    g.self_outlier_ratio = 0            # isolate the cap rule from the outlier check
    return g


class CapEvictionTests(unittest.TestCase):
    def setUp(self):
        self.day = _cluster(0, 8, seed=1)        # the usual look
        self.night = _cluster(1, 6, seed=2)      # a second look, fewer photos
        junk = np.zeros(512, dtype=np.float32)
        junk[2] = 1.0
        self.junk = junk                         # resembles nothing else

    def _files_for(self, g, slug, embs):
        entry = g._cache[slug]
        return {entry["files"][i] for i, e in enumerate(entry["emb"])
                if any(np.allclose(e, x) for x in embs)}

    def test_add_face_sets_aside_the_isolated_photo(self):
        with tempfile.TemporaryDirectory() as tmp:
            g = _gallery(tmp, cap=14)
            slug = g.create_person("Mara")
            g.add_face(slug, IMG, self.junk)
            for e in self.day[:7] + self.night:
                g.add_face(slug, IMG, e)
            self.assertEqual(len(g._cache[slug]["files"]), 14)

            g.add_face(slug, IMG, self.day[7])   # one over the limit

            emb = g._cache[slug]["emb"]
            self.assertEqual(len(emb), 14)
            self.assertFalse(any(np.allclose(e, self.junk) for e in emb),
                             "the photo that resembles nothing else must go first")
            self.assertEqual(len(self._files_for(g, slug, self.day)), 8,
                             "typical photos must not be evicted")
            self.assertEqual(len(self._files_for(g, slug, self.night)), 6,
                             "a second look with enough photos must survive")
            self.assertEqual(len(g.trimmed(slug)), 1)

    def test_the_photo_just_added_is_never_the_one_set_aside(self):
        # Otherwise a full gallery could never take in a new look: its first photo is
        # by definition the most isolated one.
        with tempfile.TemporaryDirectory() as tmp:
            g = _gallery(tmp, cap=14)
            slug = g.create_person("Mara")
            for e in self.day + self.night:
                g.add_face(slug, IMG, e)

            g.add_face(slug, IMG, self.junk)     # a brand-new look, over the limit

            emb = g._cache[slug]["emb"]
            self.assertEqual(len(emb), 14)
            self.assertTrue(np.allclose(emb[-1], self.junk), "the new photo must stay")
            self.assertEqual(len(g.trimmed(slug)), 1)

    def test_logged_value_is_the_mean_similarity_to_all_other_photos(self):
        # _trimmed/log.json has always stored that under "mean_sim"; keep it comparable.
        emb = np.stack(self.day[:6] + self.night[:2] + [self.junk])
        drop, mean_sim = Gallery._most_isolated(emb)
        others = np.delete(emb, drop, axis=0)
        self.assertAlmostEqual(mean_sim, float((others @ emb[drop]).mean()), places=5)

    def test_helper_refuses_a_single_photo(self):
        with self.assertRaises(ValueError):
            Gallery._most_isolated(np.stack(self.day[:1]))

    def test_keep_last_picks_the_next_most_isolated(self):
        emb = np.stack(self.day[:6] + self.night[:2] + [self.junk])
        self.assertEqual(Gallery._most_isolated(emb)[0], 8)
        # day photos have five close matches, the two night photos only each other
        self.assertIn(Gallery._most_isolated(emb, keep_last=True)[0], (6, 7))

    def test_enforce_cap_all_uses_the_same_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            g = _gallery(tmp, cap=0)
            slug = g.create_person("Mara")
            for e in self.day + [self.junk] + self.night:
                g.add_face(slug, IMG, e)
            g.max_per_person = 14
            self.assertEqual(g.enforce_cap_all(), 1)
            emb = g._cache[slug]["emb"]
            self.assertFalse(any(np.allclose(e, self.junk) for e in emb))
            self.assertEqual(len(emb), 14)

    def test_enforce_cap_all_forgets_the_source_of_a_trimmed_photo(self):
        with tempfile.TemporaryDirectory() as tmp:
            g = _gallery(tmp, cap=0)
            slug = g.create_person("Mara")
            for e in self.day + [self.junk] + self.night:
                g.add_face(slug, IMG, e, source={"camera": "front_door", "event_ts": 1.0})
            g.max_per_person = 14
            g.enforce_cap_all()
            entry = g._cache[slug]
            self.assertEqual(set(entry["sources"]), set(entry["files"]))

    def test_small_gallery_does_not_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            g = _gallery(tmp, cap=2)
            slug = g.create_person("Mara")
            for e in self.day[:3]:
                g.add_face(slug, IMG, e)
            self.assertEqual(len(g._cache[slug]["files"]), 2)


if __name__ == "__main__":
    unittest.main()
