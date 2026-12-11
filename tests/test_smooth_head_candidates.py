from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scripts import smooth_head_candidates as subject


class SmoothHeadCandidateTests(unittest.TestCase):
    def test_smoothing_preserves_input_dimensions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            destination = root / "smoothed.png"
            Image.new("RGB", (180, 120), (80, 40, 20)).save(source)

            subject.smooth_head(
                source,
                destination,
                scale=0.5,
                colors=8,
                blur=0.3,
            )

            with Image.open(destination) as output:
                self.assertEqual(output.size, (180, 120))

    def test_smoothing_can_standardize_output_size(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            destination = root / "smoothed.png"
            Image.new("RGB", (90, 60), (80, 40, 20)).save(source)

            subject.smooth_head(
                source,
                destination,
                scale=0.5,
                colors=8,
                blur=0.3,
                target_size=(180, 120),
            )

            with Image.open(destination) as output:
                self.assertEqual(output.size, (180, 120))


if __name__ == "__main__":
    unittest.main()
