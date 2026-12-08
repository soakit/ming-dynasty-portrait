from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts import build_1_608_style_full as module


ROOT = Path(__file__).resolve().parents[1]


class OneToSixOhEightStyleFullTests(unittest.TestCase):
    def test_repository_plan_covers_all_143_stages_with_ainc(self) -> None:
        plan = module.build_full_plan()

        self.assertEqual(plan["row_count"], 143)
        self.assertEqual(plan["subject_count"], 143)
        self.assertEqual(
            {row["provider"] for row in plan["rows"]},
            {"ainc-image"},
        )
        self.assertEqual({row["model"] for row in plan["rows"]}, {"gpt-image-2.6"})
        self.assertEqual(
            len({row["base_name"] for row in plan["rows"]}),
            143,
        )
        self.assertTrue(
            all(1 <= int(row["first_episode"]) <= 608 for row in plan["rows"])
        )

    def test_each_request_uses_exactly_one_identity_reference(self) -> None:
        plan = module.build_full_plan()

        for row in plan["rows"]:
            references = json.loads(row["ref_images_json"])
            self.assertEqual(references, [row["ref_image"]])
            self.assertEqual(len(references), 1)
            self.assertTrue(references[0].endswith(f"{row['base_name']}.png"))
            self.assertNotIn("[image2]", row["prompt"])
            self.assertIn("[image1]", row["prompt"])
            self.assertTrue(row["prompt"].startswith(module.STYLE_CONTRACT))
            self.assertLessEqual(
                len(row["prompt"])
                + len(row["negative_prompt"])
                + len(module.NEGATIVE_PREFIX),
                1600,
            )

    def test_all_source_masters_exist_and_are_inside_repository(self) -> None:
        plan = module.build_full_plan()

        for row in plan["rows"]:
            reference = Path(row["ref_image"])
            self.assertTrue(reference.is_file())
            self.assertTrue(reference.is_relative_to(ROOT))

    def test_write_full_manifest_plan_and_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            plan = module.build_full_plan()

            report = module.write_full_outputs(plan, output)
            with (output / "manifests" / module.MANIFEST_NAME).open(
                encoding="utf-8-sig",
                newline="",
            ) as handle:
                rows = list(csv.DictReader(handle))
            saved = json.loads(
                (output / "manifests" / module.PLAN_NAME).read_text(
                    encoding="utf-8"
                )
            )
            coverage = json.loads(
                (output / "reports" / "full_ainc_coverage_plan.json").read_text(
                    encoding="utf-8"
                )
            )

        self.assertEqual(len(rows), 143)
        self.assertEqual(saved["row_count"], 143)
        self.assertEqual(coverage["expected_count"], 143)
        self.assertEqual(report["row_count"], 143)

    def test_prompt_fallback_drops_generic_costume_before_stage_detail(self) -> None:
        prompt = module._fit_prompt(
            {
                "base_name": "overflow_test",
                "display_name": "Test",
                "role_id": "test",
                "stage_label": "stage",
                "identity_dna": "long " * 300,
                "costume": "SPECIAL_COSTUME_TOKEN " * 300,
                "stage_prompt": "mid 40s, short beard, firm gaze",
            }
        )

        self.assertNotIn("SPECIAL_COSTUME_TOKEN", prompt)
        self.assertIn("mid 40s, short beard, firm gaze", prompt)
        self.assertLessEqual(
            len(prompt) + len(module.NEGATIVE_PROMPT) + len(module.NEGATIVE_PREFIX),
            1600,
        )


if __name__ == "__main__":
    unittest.main()
