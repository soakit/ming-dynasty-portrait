from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from scripts import select_stage_asset_candidates as module


def measurement(
    role_id: str,
    base_name: str,
    name: str,
    angle_degrees: float,
    *,
    quality: float = 0.95,
) -> module.CandidateMeasurement:
    angle = math.radians(angle_degrees)
    return module.CandidateMeasurement(
        role_id=role_id,
        base_name=base_name,
        name=name,
        path=Path(f"{name}.png"),
        embedding=np.asarray([math.cos(angle), math.sin(angle)]),
        face_count=1,
        face_area=12_000,
        detection_score=quality,
        issues=(),
        sha256=name,
    )


class StageCandidateSelectionTests(unittest.TestCase):
    def test_selects_combination_below_cross_threshold(self) -> None:
        report = module.select_beam(
            {
                "first_prime": [
                    measurement("first", "first_prime", "first_c01", 0),
                    measurement("first", "first_prime", "first_c02", 30),
                ],
                "second_prime": [
                    measurement("second", "second_prime", "second_c01", 90),
                    measurement("second", "second_prime", "second_c02", 60),
                ],
            },
            [],
            cross_threshold=0.55,
            beam_width=8,
        )

        self.assertEqual(report["status"], "accepted")
        self.assertEqual(
            {base: item["name"] for base, item in report["selected"].items()},
            {"first_prime": "first_c01", "second_prime": "second_c01"},
        )

    def test_rejects_combination_above_cross_threshold(self) -> None:
        report = module.select_beam(
            {
                "first_prime": [
                    measurement("first", "first_prime", "first_c01", 0)
                ],
                "second_prime": [
                    measurement("second", "second_prime", "second_c01", 10)
                ],
            },
            [],
            cross_threshold=0.55,
            beam_width=8,
        )

        self.assertEqual(report["status"], "rejected")
        self.assertEqual(report["cross_violations"], 1)

    def test_blood_related_roles_may_share_similarity(self) -> None:
        report = module.select_beam(
            {
                "yan_song_elder": [
                    measurement("yan_song", "yan_song_elder", "yan_song_c01", 0)
                ],
                "yan_shifan_prime": [
                    measurement(
                        "yan_shifan",
                        "yan_shifan_prime",
                        "yan_shifan_c01",
                        5,
                    )
                ],
            },
            [],
            cross_threshold=0.55,
            beam_width=8,
        )

        self.assertEqual(report["status"], "accepted")
        self.assertEqual(
            report["selected_pairs"][0]["relation"],
            "blood_related",
        )

    def test_stage_consistency_prefers_same_identity_variant(self) -> None:
        fixed = [
            measurement("role_a", "role_a_prime", "role_a_prime", 0)
        ]
        report = module.select_beam(
            {
                "role_a_elder": [
                    measurement("role_a", "role_a_elder", "role_a_elder_c01", 80),
                    measurement("role_a", "role_a_elder", "role_a_elder_c02", 10),
                ]
            },
            fixed,
            cross_threshold=0.55,
            stage_threshold=0.50,
            beam_width=8,
        )

        self.assertEqual(report["status"], "accepted")
        self.assertEqual(
            report["selected"]["role_a_elder"]["name"],
            "role_a_elder_c02",
        )

    def test_candidate_manifest_parses_legacy_candidate_names(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "candidates.csv"
            manifest.write_text(
                "name\n001_role_a_prime__c01\nrole_b_prime_c02\n",
                encoding="utf-8",
            )

            rows = module.read_candidate_manifest(manifest)

        self.assertEqual(
            rows,
            [
                {"name": "001_role_a_prime__c01", "base_name": "role_a_prime"},
                {"name": "role_b_prime_c02", "base_name": "role_b_prime"},
            ],
        )

    def test_candidate_manifest_preserves_explicit_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "round" / "role_a_prime__c01.png"
            image.parent.mkdir(parents=True)
            image.write_bytes(b"image")
            manifest = root / "candidates.csv"
            manifest.write_text(
                "name,base_name,path\n"
                f"role_a_prime__c01,role_a_prime,{image}\n",
                encoding="utf-8",
            )

            rows = module.read_candidate_manifest(manifest)
            resolved = module.resolve_manifest_candidate_path(
                rows[0],
                root / "empty-candidates-dir",
            )

        self.assertEqual(rows[0]["path"], str(image))
        self.assertEqual(resolved, image.resolve())


if __name__ == "__main__":
    unittest.main()
