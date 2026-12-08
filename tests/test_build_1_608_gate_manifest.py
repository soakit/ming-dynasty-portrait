from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts import build_1_608_gate_manifest as module


class GateManifestMergeTests(unittest.TestCase):
    def test_merges_prefixed_plan_candidates_into_base_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidates = root / "candidates"
            candidates.mkdir()
            source = root / "source.png"
            candidate = candidates / "role_a_prime__geometry.png"
            for path in (source, candidate):
                path.write_bytes(b"image")
            base = {
                "positive_samples": [
                    {
                        "name": "role_a_prime",
                        "base_name": "role_a_prime",
                        "role_id": "role_a",
                        "path": str(source),
                        "face_count": 1,
                        "identity_similarity": 0.5,
                        "embedding": [1.0, 0.0],
                        "style_metrics": {
                            "flat_ratio": 0.7,
                            "edge_density": 0.05,
                            "palette_80": 8,
                        },
                    }
                ],
                "candidates": [
                    {
                        "name": "existing",
                        "base_name": "role_a_prime",
                        "role_id": "role_a",
                        "path": "existing.png",
                        "face_count": 1,
                        "identity_similarity": 0.6,
                        "embedding": [1.0, 0.0],
                        "style_metrics": {
                            "flat_ratio": 0.7,
                            "edge_density": 0.05,
                            "palette_80": 8,
                        },
                    }
                ],
            }
            plan = {
                "rows": [
                    {
                        "name": "role_a_prime__geometry",
                        "base_name": "role_a_prime",
                        "role_id": "role_a",
                        "source_reference": str(source),
                    }
                ]
            }

            manifest, report = module.merge_gate_manifest(
                base,
                plan,
                [candidates],
                name_prefix="r3__",
                identity_extractor=lambda path: {
                    "face_count": 1,
                    "embedding": (
                        [1.0, 0.0]
                        if path.name == "source.png"
                        else [0.0, 1.0]
                    ),
                },
                style_reader=lambda path: {
                    "flat_ratio": 0.8,
                    "edge_density": 0.04,
                    "palette_80": 4,
                },
            )

        self.assertEqual(len(manifest["positive_samples"]), 1)
        self.assertEqual(len(manifest["candidates"]), 2)
        added = manifest["candidates"][1]
        self.assertEqual(added["name"], "r3__role_a_prime__geometry")
        self.assertAlmostEqual(added["identity_similarity"], 0.0)
        self.assertEqual(len(added["sha256"]), 64)
        self.assertEqual(report["added"], 1)

    def test_missing_plan_candidate_is_reported_not_silently_accepted(self) -> None:
        plan = {
            "rows": [
                {
                    "name": "missing",
                    "base_name": "base",
                    "role_id": "role",
                    "source_reference": "source.png",
                }
            ]
        }

        _, report = module.merge_gate_manifest(
            {
                "positive_samples": [{"name": "base"}],
                "candidates": [],
            },
            plan,
            [Path("no-such-directory")],
        )

        self.assertEqual(report["added"], 0)
        self.assertEqual(report["missing"], ["missing"])


if __name__ == "__main__":
    unittest.main()
