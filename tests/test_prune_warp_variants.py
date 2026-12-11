from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts import prune_warp_variants as subject


class PruneWarpVariantTests(unittest.TestCase):
    def test_scans_active_roots_and_prunes_every_geometric_warp(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidates = root / "candidates"
            candidates.mkdir()
            (candidates / "role_prime__warp_broad_1234567890.png").write_bytes(
                b"warp"
            )
            (candidates / "role_prime__warp_identity_deep_tall_1234567890.png").write_bytes(
                b"warp"
            )
            (candidates / "role_prime__c01.png").write_bytes(b"keep")

            result = subject.prune_geometric_warp_candidates(
                candidate_roots=(candidates,),
                quarantine_root=root / "quarantine",
                root=root,
                apply=True,
            )

            self.assertEqual(result["pruned_count"], 2)
            self.assertTrue((candidates / "role_prime__c01.png").is_file())
            self.assertFalse(
                (candidates / "role_prime__warp_broad_1234567890.png").exists()
            )
            self.assertTrue(
                (
                    root
                    / "quarantine"
                    / "candidates"
                    / "role_prime__warp_broad_1234567890.png"
                ).is_file()
            )

    def test_prunes_every_warp_variant_even_if_previously_qualified(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("keep.png", "qualified.png", "discard.png"):
                (root / name).write_bytes(name.encode())
            warp_report = root / "warp.json"
            warp_report.write_text(
                json.dumps(
                    {
                        "records": [
                            {
                                "relative_path": "keep.png",
                                "variant": "warp_identity_deep_narrow",
                            },
                            {
                                "relative_path": "qualified.png",
                                "variant": "warp_narrow",
                            },
                            {
                                "relative_path": "discard.png",
                                "variant": "warp_narrow",
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            assessment = root / "assessment.json"
            assessment.write_text(
                json.dumps(
                    {
                        "coverage": {
                            "role_prime": {
                                "qualified": [
                                    {"relative_path": "qualified.png"}
                                ]
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )

            result = subject.prune_warp_variants(
                warp_report_path=warp_report,
                assessment_path=assessment,
                quarantine_root=root / "quarantine",
                root=root,
                apply=True,
            )

            self.assertEqual(result["kept_count"], 0)
            self.assertEqual(result["pruned_count"], 3)
            self.assertFalse((root / "keep.png").exists())
            self.assertFalse((root / "qualified.png").exists())
            self.assertFalse((root / "discard.png").exists())
            self.assertTrue((root / "quarantine" / "keep.png").is_file())
            self.assertTrue((root / "quarantine" / "qualified.png").is_file())
            self.assertTrue((root / "quarantine" / "discard.png").is_file())


if __name__ == "__main__":
    unittest.main()
