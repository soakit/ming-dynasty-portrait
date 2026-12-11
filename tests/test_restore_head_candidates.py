from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scripts import restore_head_candidates as subject


class RestoreHeadCandidateTests(unittest.TestCase):
    def test_builds_profiled_face_restore_variants(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stylized = root / "stylized.png"
            restore = root / "restore.png"
            Image.new("RGB", (160, 100), (255, 0, 0)).save(stylized)
            Image.new("RGB", (160, 100), (0, 0, 0)).save(restore)
            source_map = root / "sources.json"
            source_map.write_text(
                json.dumps(
                    {
                        "sources": {
                            "role_prime": [
                                {
                                    "stylized": "stylized.png",
                                    "restore": "restore.png",
                                }
                            ]
                        }
                    }
                ),
                encoding="utf-8",
            )
            profiles = root / "profiles.json"
            profiles.write_text(
                json.dumps(
                    {
                        "profiles": [
                            {
                                "name": "restore20",
                                "source_weight": 0.2,
                                "face_mask_scale": 0.9,
                            },
                            {
                                "name": "restore50",
                                "source_weight": 0.5,
                                "face_mask_scale": 0.9,
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )

            result = subject.build_restored_candidates(
                source_map_path=source_map,
                profiles_path=profiles,
                output_dir=root / "candidates",
                report_path=root / "reports" / "restore.json",
                root=root,
                detector=lambda _: (50, 20, 110, 80),
            )

            self.assertEqual(result["status"], "generated")
            self.assertEqual(result["candidate_count"], 2)
            self.assertEqual(len(list((root / "candidates").glob("*.png"))), 2)


if __name__ == "__main__":
    unittest.main()
