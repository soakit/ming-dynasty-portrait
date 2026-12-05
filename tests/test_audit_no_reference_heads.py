from __future__ import annotations

import csv
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from scripts import audit_no_reference_heads as module


class NoReferenceHeadAuditTests(unittest.TestCase):
    def test_same_person_stage_pairs_do_not_fail_cross_identity_gate(self) -> None:
        report = {
            "status": "rejected",
            "max_pair": {
                "roles": ["xu_wei_late", "xu_wei_prime"],
                "similarity": 0.81,
            },
            "violations": [
                {
                    "roles": ["xu_wei_late", "xu_wei_prime"],
                    "similarity": 0.81,
                }
            ],
            "issues": [],
            "heads": {
                "xu_wei_late": {},
                "xu_wei_prime": {},
                "role_b": {},
            },
            "matrix": {},
        }

        filtered = module.filter_same_person_pairs(
            report,
            {
                "xu_wei_late": "xu_wei",
                "xu_wei_prime": "xu_wei",
                "role_b": "role_b",
            },
        )

        self.assertEqual(filtered["status"], "accepted")
        self.assertEqual(filtered["violations"], [])

    def test_load_description_heads_uses_manifest_names(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "manifest.csv"
            candidates = root / "candidates"
            candidates.mkdir()
            (candidates / "role_a_prime.png").write_bytes(b"a")
            (candidates / "role_b_prime.png").write_bytes(b"b")
            with manifest.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=["name", "reference_mode"],
                )
                writer.writeheader()
                writer.writerow(
                    {"name": "role_a_prime", "reference_mode": "description"}
                )
                writer.writerow(
                    {"name": "role_b_prime", "reference_mode": "historical_reference"}
                )

            heads = module.load_description_heads(manifest, candidates)

        self.assertEqual(tuple(heads), ("role_a_prime",))
        self.assertEqual(heads["role_a_prime"].name, "role_a_prime.png")

    def test_main_returns_two_and_writes_rejected_report(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "manifest.csv"
            candidates = root / "candidates"
            candidates.mkdir()
            output = root / "report.json"
            for name in ("role_a_prime", "role_b_prime"):
                (candidates / f"{name}.png").write_bytes(name.encode())
            with manifest.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=["name", "reference_mode"],
                )
                writer.writeheader()
                writer.writerow(
                    {"name": "role_a_prime", "reference_mode": "description"}
                )
                writer.writerow(
                    {"name": "role_b_prime", "reference_mode": "description"}
                )
            rejected = {
                "status": "rejected",
                "max_pair": {
                    "roles": ["role_a_prime", "role_b_prime"],
                    "similarity": 0.61,
                },
                "violations": [
                    {
                        "roles": ["role_a_prime", "role_b_prime"],
                        "similarity": 0.61,
                    }
                ],
                "issues": [],
            }
            with mock.patch.object(
                module.identity_qa,
                "audit_identity_distinctness",
                return_value=rejected,
            ):
                with redirect_stdout(StringIO()):
                    exit_code = module.main(
                        [
                            "--manifest",
                            str(manifest),
                            "--candidates-dir",
                            str(candidates),
                            "--model-dir",
                            str(root / "models"),
                            "--max-similarity",
                            "0.55",
                            "--output",
                            str(output),
                        ]
                    )

            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(exit_code, 2)
            self.assertEqual(report["status"], "rejected")
            self.assertEqual(report["expected"], 2)


if __name__ == "__main__":
    unittest.main()
