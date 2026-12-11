from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scripts import warp_head_candidates as subject


class WarpHeadCandidateTests(unittest.TestCase):
    def test_builds_eleven_face_warps_per_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            Image.new("RGB", (1792, 1024), (40, 60, 80)).save(source)
            source_map = root / "sources.json"
            source_map.write_text(
                json.dumps(
                    {
                        "sources": {
                            "role_prime": [
                                {
                                    "path": "source.png",
                                    "blend_original_weight": 0.2,
                                }
                            ]
                        }
                    }
                ),
                encoding="utf-8",
            )

            result = subject.build_warp_candidates(
                source_map_path=source_map,
                output_dir=root / "candidates",
                report_path=root / "reports" / "warp.json",
                root=root,
                extractor=lambda _: {
                    "detection": {"bbox": [700.0, 180.0, 1100.0, 700.0]}
                },
            )

            self.assertEqual(result["status"], "generated")
            self.assertEqual(result["candidate_count"], 11)
            self.assertEqual(len(list((root / "candidates").glob("*.png"))), 11)
            self.assertEqual(
                result["records"][0]["blend_original_weight"],
                0.2,
            )


if __name__ == "__main__":
    unittest.main()
