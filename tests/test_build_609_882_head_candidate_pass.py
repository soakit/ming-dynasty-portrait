from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from scripts import build_609_882_head_candidate_pass as module
from scripts import generate_images


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = sorted({key for row in rows for key in row})
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


class CandidatePlanTests(unittest.TestCase):
    def test_repository_plan_reconciles_141_release_keys(self) -> None:
        plan = module.build_candidate_plan()

        self.assertEqual(plan["coverage"]["missing_count"], 141)
        self.assertEqual(plan["coverage"]["material_identity_count"], 138)
        self.assertEqual(plan["coverage"]["presentation_state_count"], 3)
        self.assertEqual(plan["coverage"]["missing"], [])
        self.assertEqual(plan["coverage"]["extra"], [])
        self.assertEqual(len(plan["generation_bases"]), 138)
        self.assertEqual(sum(len(items) for items in plan["waves"].values()), 138)

    def test_rejected_references_are_not_used_for_ma_lin_or_shao_daxia(self) -> None:
        plan = module.build_candidate_plan()

        for base in ("ma_lin_prime", "shao_daxia_prime"):
            row = plan["rows"][base]
            self.assertEqual(row["reference_mode"], "description")
            self.assertEqual(
                json.loads(row["ref_images_json"]),
                [str(module.STYLE_HEAD.resolve())],
            )

    def test_presentation_states_reuse_prime_identities(self) -> None:
        plan = module.build_candidate_plan()

        self.assertEqual(
            plan["presentation_reuse"],
            {
                "chou_luan_decline": "chou_luan_prime",
                "shen_lian_exile": "shen_lian_prime",
                "yan_shifan_fall": "yan_shifan_prime",
            },
        )
        for base in plan["presentation_reuse"]:
            self.assertNotIn(base, plan["generation_bases"])

    def test_every_generation_request_fits_provider_limits(self) -> None:
        plan = module.build_candidate_plan()

        for base in plan["generation_bases"]:
            row = plan["rows"][base]
            self.assertLessEqual(len(row["prompt"]), 1600, base)
            self.assertLessEqual(len(row["negative_prompt"]), 800, base)
            combined = (
                row["prompt"].rstrip()
                + "\nNegative constraints (never render these): "
                + row["negative_prompt"]
            )
            self.assertLessEqual(len(combined), 1600, base)
            generate_images.validate_image_request(
                row["prompt"],
                row["negative_prompt"],
                row["size"],
                provider=row["provider"],
                model=row["model"],
            )

    def test_write_plan_outputs_manifests_and_approved_selection(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "candidate-pass"
            plan = module.build_candidate_plan()

            result = module.write_candidate_plan(plan, output)

            self.assertTrue((output / "plan.json").is_file())
            self.assertTrue((output / "README.md").is_file())
            self.assertTrue((output / "manifests" / "heads.csv").is_file())
            self.assertTrue((output / "manifests" / "waves.csv").is_file())
            for wave in module.WAVE_ORDER:
                self.assertTrue(
                    (output / "manifests" / f"wave_{wave}.csv").is_file()
                )
            approved = json.loads(
                (output / "reports" / "approved_selection_example.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(approved["schema_version"], 1)
            self.assertEqual(len(approved["assets"]), 16)
            self.assertEqual(result["material_identities"], 138)

    def test_missing_style_reference_uses_face_free_board(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            identity = root / "identity.png"
            identity.write_bytes(b"identity")
            missing_style = root / "missing-style.png"
            manifest = root / "batch.csv"
            write_csv(
                manifest,
                [
                    {
                        "name": "role_a_prime",
                        "role_id": "role_a",
                        "stage_id": "prime",
                        "first_episode": "609",
                        "reference_mode": "historical_reference",
                        "ref_image": str(identity),
                        "ref_images_json": json.dumps(
                            [str(identity), str(missing_style)]
                        ),
                    }
                ],
            )
            plan_path = root / "plan.json"
            write_json(
                plan_path,
                {"batches": [{"manifest": str(manifest)}]},
            )

            rows = module.load_existing_plan_rows(plan_path)

        references = json.loads(rows["role_a_prime"]["ref_images_json"])
        self.assertEqual(references[0], str(identity.resolve()))
        self.assertEqual(references[1], str(module.STYLE_HEAD.resolve()))

    def test_missing_identity_reference_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "batch.csv"
            write_csv(
                manifest,
                [
                    {
                        "name": "role_a_prime",
                        "role_id": "role_a",
                        "stage_id": "prime",
                        "first_episode": "609",
                        "reference_mode": "historical_reference",
                        "ref_image": str(root / "missing-identity.png"),
                        "ref_images_json": json.dumps(
                            [str(root / "missing-identity.png")]
                        ),
                    }
                ],
            )
            plan_path = root / "plan.json"
            write_json(
                plan_path,
                {"batches": [{"manifest": str(manifest)}]},
            )

            with self.assertRaisesRegex(
                module.CandidatePassError,
                "identity reference is missing",
            ):
                module.load_existing_plan_rows(plan_path)

    def test_coverage_rejects_unknown_extra_stage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = root / "report.json"
            write_json(
                report,
                {
                    "missing": [
                        "609_882:role_a:prime:head",
                        "609_882:role_a:fall:head",
                    ]
                },
            )
            manifest = root / "batch.csv"
            write_csv(
                manifest,
                [
                    {
                        "name": "role_a_prime",
                        "role_id": "role_a",
                        "stage_id": "prime",
                        "first_episode": "609",
                        "reference_mode": "historical_reference",
                        "ref_images_json": json.dumps(
                            [str(module.STYLE_HEAD.resolve())]
                        ),
                    },
                    {
                        "name": "role_b_prime",
                        "role_id": "role_b",
                        "stage_id": "prime",
                        "first_episode": "610",
                        "reference_mode": "historical_reference",
                        "ref_images_json": json.dumps(
                            [str(module.STYLE_HEAD.resolve())]
                        ),
                    },
                ],
            )
            existing_plan = root / "plan.json"
            write_json(
                existing_plan,
                {
                    "batches": [
                        {
                            "manifest": str(manifest),
                            "tasks": 1,
                        }
                    ]
                },
            )
            release_manifest = root / "release.json"
            write_json(release_manifest, {"assets": []})

            with self.assertRaisesRegex(
                module.CandidatePassError,
                "extra",
            ):
                module.build_candidate_plan(
                    release_report_path=report,
                    existing_plan_path=existing_plan,
                    release_manifest_path=release_manifest,
                    presentation_reuse={"role_a_fall": "role_a_prime"},
                )


if __name__ == "__main__":
    unittest.main()
