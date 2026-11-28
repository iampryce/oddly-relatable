"""categories.py may only name providers that capabilities.py lists (implemented or planned)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from oddstudio import capabilities, categories  # noqa: E402


class CategoriesTest(unittest.TestCase):
    def test_every_named_provider_is_in_the_registry(self):
        motion = capabilities.CAPABILITIES["motion"]["providers"]
        voice = capabilities.CAPABILITIES["voice"]["providers"]
        for cat, spec in categories.CATEGORIES.items():
            for p in spec["motion"]:
                self.assertIn(p, motion, f"{cat}: motion provider {p} is not in capabilities.py")
            for p in spec["voice"]:
                self.assertIn(p, voice, f"{cat}: voice provider {p} is not in capabilities.py")

    def test_get_and_easy_path(self):
        self.assertEqual(categories.get("stickman_short")["label"], "Narrated stick-man shorts")
        with self.assertRaises(KeyError):
            categories.get("nope")
        self.assertIn("stickman_short", categories.easy_path())


if __name__ == "__main__":
    unittest.main()
