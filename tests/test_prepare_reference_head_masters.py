from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scripts import prepare_reference_head_masters as subject


class ReferenceHeadMasterTests(unittest.TestCase):
    def test_fallback_master_is_exact_output_size(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "reference.png"
            destination = root / "master.png"
            Image.new("RGB", (300, 500), (220, 210, 200)).save(source)

            result = subject.normalize_reference_master(
                source,
                destination,
                face_box=None,
            )

            with Image.open(destination) as output:
                self.assertEqual(output.size, subject.OUTPUT_SIZE)
            self.assertEqual(result["width"], 1792)
            self.assertEqual(result["height"], 1024)

    def test_face_crop_is_padded_to_output_size(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "reference.png"
            destination = root / "master.png"
            Image.new("RGB", (200, 300), (180, 160, 140)).save(source)

            result = subject.normalize_reference_master(
                source,
                destination,
                face_box=(80, 40, 120, 100),
            )

            with Image.open(destination) as output:
                self.assertEqual(output.size, subject.OUTPUT_SIZE)
            self.assertIsNotNone(result["crop_box"])


if __name__ == "__main__":
    unittest.main()
