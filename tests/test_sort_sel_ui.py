"""Sort board unified Add / Who is this? contracts."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SortUnifiedAddUiTests(unittest.TestCase):
    def test_static_and_addon_stay_in_sync(self):
        html = (ROOT / "static" / "index.html").read_text()
        addon = (ROOT / "faceid-addon" / "static" / "index.html").read_text()
        self.assertEqual(html, addon)

    def test_selection_bar_add_opens_picker(self):
        html = (ROOT / "static" / "index.html").read_text()
        self.assertIn('id="selAdd"', html)
        self.assertIn("case 'selAdd':return openPicker(sel);", html)
        self.assertNotIn('id="selNew"', html)
        self.assertNotIn('id="selMore"', html)
        self.assertNotIn('id="allPeople"', html)

    def test_picker_has_new_person_and_track_unnamed(self):
        html = (ROOT / "static" / "index.html").read_text()
        self.assertIn('id="pkNew"', html)
        self.assertIn('id="pkTrack"', html)
        self.assertIn("function mintName(label)", html)
        self.assertIn("case 'pkTrack':", html)
        self.assertIn("mintName(q)", html)
        self.assertIn("function openPicker(", html)
        self.assertIn("function renderPick(", html)

    def test_people_rail_and_scroll_fork_are_gone(self):
        html = (ROOT / "static" / "index.html").read_text()
        self.assertNotIn('aside class="rail"', html)
        self.assertNotIn("watchRail", html)
        self.assertNotIn("rail-in-view", html)
        self.assertNotIn("newOpen", html)
        self.assertNotIn('id="newPile"', html)
        self.assertNotIn('id="unnamedPile"', html)
        self.assertIn(".board{display:grid;grid-template-columns:1fr;", html)

    def test_shortcuts_a_p_n_open_add(self):
        html = (ROOT / "static" / "index.html").read_text()
        self.assertIn("k==='a'||k==='p'||k==='n'", html)
        self.assertIn("Add — Who is this?", html)


if __name__ == "__main__":
    unittest.main()
