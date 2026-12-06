from __future__ import annotations

import unittest
from pathlib import Path

from scripts import canonicalize_image_metadata as module


ROOT = Path(__file__).resolve().parents[1]


class CanonicalizeImageMetadataTests(unittest.TestCase):
    def test_absolute_path_is_rewritten_relative_to_root(self) -> None:
        image = ROOT / "character_refs" / "example.jpg"
        document = {"images": [{"path": str(image)}]}

        changed = module.canonicalize_document(document, ROOT)

        self.assertEqual(changed, 1)
        self.assertEqual(
            document["images"][0]["path"],
            "character_refs/example.jpg",
        )
        self.assertEqual(document["image_count"], 1)

    def test_path_outside_root_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "outside repository"):
            module.canonicalize_document(
                {"images": [{"path": str(ROOT.parent / "outside.jpg")}]},
                ROOT,
            )


if __name__ == "__main__":
    unittest.main()
