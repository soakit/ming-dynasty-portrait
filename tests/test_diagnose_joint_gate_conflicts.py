from __future__ import annotations

import unittest

from scripts import diagnose_joint_gate_conflicts as subject


def record(
    name: str,
    base_name: str,
    role_id: str,
    embedding: list[float],
) -> dict[str, object]:
    return {
        "name": name,
        "base_name": base_name,
        "role_id": role_id,
        "path": f"{name}.png",
        "face_count": 1,
        "face_area": 50000,
        "identity_similarity": 0.8,
        "embedding": embedding,
        "style_metrics": {
            "width": 1792,
            "height": 1024,
            "flat_ratio": 0.8,
            "edge_density": 0.04,
            "palette_80": 5,
        },
    }


class DiagnoseJointGateConflictsTests(unittest.TestCase):
    def test_reports_the_minimum_remaining_pair_conflict(self) -> None:
        measurements = [
            record("a_prime__c1", "a_prime", "a", [1.0, 0.0]),
            record("b_prime__c1", "b_prime", "b", [1.0, 0.0]),
            record("b_prime__c2", "b_prime", "b", [0.975, 0.05]),
        ]

        report = subject.diagnose_joint_gate_conflicts(
            measurements,
            expected_bases=("a_prime", "b_prime"),
            identity_floor=0.19,
            style_thresholds=(
                subject.select_identity_rebuild_candidates.DEFAULT_STYLE_THRESHOLDS
            ),
            min_face_area=1,
            time_limit=10,
        )

        self.assertEqual(report["status"], "diagnosed")
        self.assertEqual(report["minimum_violation_count"], 1)
        self.assertEqual(
            report["violations"][0]["reason"],
            "unrelated_role_similarity",
        )
        known_names = {
            str(candidate["name"])
            for candidate in measurements
        }
        for violation in report["violations"]:
            self.assertIn(violation["first"], known_names)
            self.assertIn(violation["second"], known_names)


if __name__ == "__main__":
    unittest.main()
