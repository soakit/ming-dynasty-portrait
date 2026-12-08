from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts import build_1_608_style_retry as module


class OneToSixOhEightStyleRetryTests(unittest.TestCase):
    def test_retry_plan_has_ten_subjects_and_three_targeted_variants(self) -> None:
        plan = module.build_retry_plan()

        self.assertEqual(len(plan["subjects"]), 10)
        self.assertEqual(len(plan["rows"]), 30)
        self.assertEqual(
            {row["variant"] for row in plan["rows"]},
            {"geometry", "balanced", "stylized"},
        )

    def test_reference_order_is_master_approved_then_style_board(self) -> None:
        plan = module.build_retry_plan()
        subjects = {item["base_name"]: item for item in plan["subjects"]}

        for row in plan["rows"]:
            references = json.loads(row["ref_images_json"])
            subject = subjects[row["base_name"]]
            self.assertEqual(
                references,
                [
                    subject["identity_reference"],
                    subject["approved_reference"],
                    subject["style_reference"],
                ],
            )

    def test_prompts_include_unique_structure_and_conflict_anchors(self) -> None:
        plan = module.build_retry_plan()
        subjects = {item["base_name"]: item for item in plan["subjects"]}

        zhu_di = subjects["zhu_di_emperor"]
        self.assertIn("zhu_yuanzhang_emperor", zhu_di["conflict_bases"])
        self.assertIn(zhu_di["unique_structure"], zhu_di["prompt"])
        self.assertIn("do not resemble", zhu_di["prompt"].lower())

        for row in plan["rows"]:
            subject = subjects[row["base_name"]]
            self.assertIn(subject["unique_structure"], row["prompt"])
            self.assertIn("do not resemble", row["prompt"].lower())
            self.assertLessEqual(
                len(row["prompt"])
                + len(row["negative_prompt"])
                + len(module.NEGATIVE_PREFIX),
                1600,
            )

    def test_every_source_and_approved_reference_exists(self) -> None:
        plan = module.build_retry_plan()

        for subject in plan["subjects"]:
            self.assertTrue(Path(subject["identity_reference"]).is_file())
            self.assertTrue(Path(subject["approved_reference"]).is_file())
            self.assertTrue(Path(subject["style_reference"]).is_file())

    def test_round3_limits_scope_to_remaining_conflict_roles(self) -> None:
        plan = module.build_round3_plan()

        self.assertEqual(len(plan["subjects"]), 2)
        self.assertEqual(len(plan["rows"]), 6)
        self.assertEqual(
            {item["base_name"] for item in plan["subjects"]},
            {"zhang_fu_prime", "yu_qian_prime"},
        )
        self.assertTrue(
            all("do not resemble" in row["prompt"].lower() for row in plan["rows"])
        )

    def test_round4_targets_weathered_zhang_jing_only(self) -> None:
        plan = module.build_round4_plan()

        self.assertEqual(len(plan["subjects"]), 1)
        self.assertEqual(len(plan["rows"]), 3)
        self.assertEqual(plan["subjects"][0]["base_name"], "zhang_jing_prime")
        self.assertIn("zhu_yuanzhang_emperor", plan["subjects"][0]["conflict_bases"])

    def test_round5_targets_compact_zhang_fu_only(self) -> None:
        plan = module.build_round5_plan()

        self.assertEqual(len(plan["subjects"]), 1)
        self.assertEqual(len(plan["rows"]), 3)
        self.assertEqual(plan["subjects"][0]["base_name"], "zhang_fu_prime")
        self.assertIn("zhu_di_emperor", plan["subjects"][0]["conflict_bases"])

    def test_round6_uses_moderate_zhang_fu_geometry_shift(self) -> None:
        plan = module.build_round6_plan()

        self.assertEqual(len(plan["subjects"]), 1)
        self.assertEqual(len(plan["rows"]), 3)
        self.assertIn("eye spacing", plan["subjects"][0]["unique_structure"])

    def test_writer_outputs_manifest_and_plan(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            plan = module.build_retry_plan()

            report = module.write_retry_outputs(plan, output)
            manifest = output / "manifests" / "retry_30.csv"
            with manifest.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            saved = json.loads(
                (output / "plan.json").read_text(encoding="utf-8")
            )
            batch_manifests = {
                variant: output / "manifests" / f"retry_{variant}.csv"
                for variant in ("geometry", "balanced", "stylized")
            }
            batch_counts = {
                variant: len(path.read_text(encoding="utf-8-sig").splitlines()) - 1
                for variant, path in batch_manifests.items()
            }

        self.assertEqual(len(rows), 30)
        self.assertEqual(saved["row_count"], 30)
        self.assertEqual(report["row_count"], 30)
        self.assertEqual(batch_counts, {"geometry": 10, "balanced": 10, "stylized": 10})


if __name__ == "__main__":
    unittest.main()
