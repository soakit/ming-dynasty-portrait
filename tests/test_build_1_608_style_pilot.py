from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts import build_1_608_style_pilot as module


ROOT = Path(__file__).resolve().parents[1]


class OneToSixOhEightStylePilotTests(unittest.TestCase):
    def test_repository_pilot_has_ten_roles_and_three_variants(self) -> None:
        plan = module.build_pilot_plan()

        self.assertEqual(len(plan["subjects"]), 10)
        self.assertEqual(len(plan["rows"]), 30)
        self.assertEqual(
            {row["variant"] for row in plan["rows"]},
            {"identity", "standard", "graphic"},
        )
        self.assertEqual(
            {row["model"] for row in plan["rows"]},
            {"gpt-image-2.6", "gpt-image-2.6-flare", "gpt-image-2.6-sunburst"},
        )

    def test_each_request_has_identity_then_style_reference(self) -> None:
        plan = module.build_pilot_plan()

        for row in plan["rows"]:
            references = json.loads(row["ref_images_json"])
            self.assertEqual(len(references), 2)
            self.assertTrue(references[0].endswith(f"{row['base_name']}.png"))
            self.assertTrue(references[1].endswith("609_final_style_board_no_face.png"))
            self.assertLessEqual(
                len(row["prompt"])
                + len(row["negative_prompt"])
                + len(module.NEGATIVE_PREFIX),
                1600,
            )

    def test_write_pilot_outputs_manifest_and_plan(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            plan = module.build_pilot_plan()

            report = module.write_pilot_outputs(plan, output)
            manifest = output / "manifests" / "pilot_30.csv"
            with manifest.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            saved = json.loads((output / "plan.json").read_text(encoding="utf-8"))

        self.assertEqual(len(rows), 30)
        self.assertEqual(saved["row_count"], 30)
        self.assertEqual(report["row_count"], 30)


if __name__ == "__main__":
    unittest.main()
