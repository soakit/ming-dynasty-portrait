from __future__ import annotations

import math
import unittest
from pathlib import Path

import numpy as np

from scripts import select_identity_candidates as module


def measurement(
    role_id: str,
    name: str,
    angle_degrees: float,
    *,
    score: float = 0.95,
    face_area: int = 10_000,
) -> module.CandidateMeasurement:
    angle = math.radians(angle_degrees)
    return module.CandidateMeasurement(
        role_id=role_id,
        name=name,
        path=Path(f"{name}.png"),
        embedding=np.asarray([math.cos(angle), math.sin(angle)]),
        face_count=1,
        detection_score=score,
        face_area=face_area,
        issues=(),
    )


class JointIdentityCandidateSelectionTests(unittest.TestCase):
    def test_selects_combination_with_lowest_pairwise_similarity(self) -> None:
        first = [
            measurement("first", "first_c01", 0),
            measurement("first", "first_c02", 30),
        ]
        second = [
            measurement("second", "second_c01", 90),
            measurement("second", "second_c02", 60),
        ]

        report = module.select_joint_combination(
            {"first": first, "second": second},
            {},
            max_pair_similarity=0.55,
        )

        self.assertEqual(report["status"], "accepted")
        self.assertEqual(
            {
                role_id: candidate["name"]
                for role_id, candidate in report["selected"].items()
            },
            {"first": "first_c01", "second": "second_c01"},
        )
        self.assertEqual(report["evaluated_combinations"], 4)
        self.assertAlmostEqual(
            report["best_combination"]["max_pair"]["similarity"],
            0.0,
            places=6,
        )

    def test_checks_fixed_head_pairs_and_rejects_when_full_cast_fails(self) -> None:
        first = [measurement("first", "first_c01", 0)]
        second = [measurement("second", "second_c01", 90)]
        fixed = {"fixed": measurement("fixed", "fixed", 0)}

        report = module.select_joint_combination(
            {"first": first, "second": second},
            fixed,
            max_pair_similarity=0.55,
        )

        self.assertEqual(report["status"], "rejected")
        self.assertEqual(report["selected"], {})
        self.assertEqual(
            set(report["best_combination"]["roles"]),
            {"first", "second", "fixed"},
        )
        self.assertEqual(
            report["best_combination"]["max_pair"]["roles"],
            ["first", "fixed"],
        )

    def test_rejects_non_single_face_candidate_from_combination(self) -> None:
        invalid = measurement("first", "first_c01", 0)
        invalid = module.CandidateMeasurement(
            **{**invalid.__dict__, "face_count": 2, "issues": ("face_count:2",)}
        )

        report = module.select_joint_combination(
            {
                "first": [invalid],
                "second": [measurement("second", "second_c01", 90)],
            },
            {},
            max_pair_similarity=0.55,
        )

        self.assertEqual(report["status"], "rejected")
        self.assertEqual(report["evaluated_combinations"], 0)


if __name__ == "__main__":
    unittest.main()
