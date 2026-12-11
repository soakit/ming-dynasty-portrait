from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scripts import build_wang_zhi_style_rebuild as subject


def write_png(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (320, 180), "#465a72").save(path)


class WangZhiStyleRebuildTests(unittest.TestCase):
    def test_builds_three_candidates_from_each_of_two_sources(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            historical = root / "historical.jpg"
            style_wrong = root / "style_wrong.png"
            style_board = root / "style.png"
            write_png(historical)
            write_png(style_wrong)
            write_png(style_board)

            rows = subject.build_rows(
                historical_reference=historical,
                style_wrong_reference=style_wrong,
                style_board=style_board,
            )

            self.assertEqual(len(rows), 6)
            self.assertEqual(
                sum(row["source_kind"] == "refstyle" for row in rows),
                3,
            )
            self.assertEqual(
                sum(row["source_kind"] == "anchorstyle" for row in rows),
                3,
            )
            self.assertEqual(len({row["name"] for row in rows}), 6)
            self.assertEqual(
                {row["provider"] for row in rows},
                {"ainc-image"},
            )
            self.assertEqual(
                {row["size"] for row in rows},
                {"1792*1024"},
            )
            for row in rows:
                references = json.loads(row["ref_images_json"])
                self.assertEqual(len(references), 1)
                self.assertTrue(Path(references[0]).is_file())
                self.assertTrue(row["path"].endswith(row["name"] + ".png"))
                self.assertIn("Canonical 609 production style", row["prompt"])
            anchor_rows = [
                row for row in rows if row["source_kind"] == "anchorstyle"
            ]
            self.assertTrue(
                all("style-incompatible" in row["prompt"] for row in anchor_rows)
            )


if __name__ == "__main__":
    unittest.main()
