from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from scripts import produce_609_style_figures as module


class StyleFigureProductionPlanningTests(unittest.TestCase):
    def test_figure_metrics_keeps_dark_costume_above_subject_floor(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dark_robe.png"
            image = Image.new("RGBA", module.OUTPUT_SIZE, (36, 36, 38, 255))
            ImageDraw.Draw(image).rectangle(
                (218, 156, 518, 1156),
                fill=(58, 58, 52, 255),
            )
            image.save(path)
            image.close()

            metrics = module.figure_metrics(path)

        self.assertTrue(metrics["accepted"])
        self.assertNotIn("subject_too_small", metrics["issues"])

    def test_identity_calibration_summary_reports_same_person_rejections(
        self,
    ) -> None:
        summary = module.identity_calibration_summary(
            [0.40, 0.50, 0.60, 0.70],
            thresholds=(0.50, 0.60),
        )

        self.assertEqual(summary["count"], 4)
        self.assertEqual(summary["minimum"], 0.40)
        self.assertEqual(summary["median"], 0.55)
        self.assertEqual(summary["maximum"], 0.70)
        self.assertEqual(summary["rejections"]["0.50"]["count"], 1)
        self.assertEqual(summary["rejections"]["0.60"]["count"], 2)

    def test_full_body_identity_decision_uses_calibrated_floor(self) -> None:
        below_floor = module.identity_decision(
            {"role_a_prime": 0.49, "role_b_prime": 0.40},
            target="role_a_prime",
        )
        at_floor = module.identity_decision(
            {"role_a_prime": 0.50, "role_b_prime": 0.40},
            target="role_a_prime",
        )

        self.assertFalse(below_floor["accepted"])
        self.assertIn(
            "identity_similarity_below_threshold",
            below_floor["issues"],
        )
        self.assertTrue(at_floor["accepted"])

    def test_candidate_selection_rejects_wrong_identity_at_passing_similarity(
        self,
    ) -> None:
        candidates = [
            {
                "base_name": "role_a_prime",
                "candidate": "role_a_prime__c01",
                "metrics": {"accepted": True},
                "identity_similarity": 0.51,
                "identity": {
                    "accepted": False,
                    "best_role": "role_b_prime",
                    "margin": -0.08,
                },
                "accepted": False,
            }
        ]

        selected = module.select_candidates(candidates)

        self.assertEqual(selected, {})

    def test_candidate_rows_preserve_identity_and_style_references(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            heads = root / "heads"
            heads.mkdir()
            head = heads / "role_a_prime.png"
            head.write_bytes(b"head")
            style = root / "style.png"
            style.write_bytes(b"style")
            rows = [
                {
                    "name": "role_a_prime",
                    "prompt": "canonical 609 prompt",
                    "size": "736*1312",
                    "negative_prompt": "no extra people",
                    "ref_images_json": json.dumps([str(head), str(style)]),
                    "provider": "new-api-image",
                    "model": "gpt-image-2.6-flare",
                }
            ]

            planned = module.build_candidate_rows(
                rows,
                heads,
                candidate_count=2,
            )

        self.assertEqual(len(planned), 2)
        self.assertEqual(planned[0]["base_name"], "role_a_prime")
        self.assertEqual(planned[0]["ref_image"], str(head.resolve()))
        self.assertEqual(
            json.loads(planned[0]["ref_images_json"]),
            [str(head), str(style)],
        )
        self.assertEqual(planned[0]["provider"], "new-api-image")
        self.assertEqual(planned[0]["model"], "gpt-image-2.6-flare")

    def test_candidate_manifest_writes_ordered_reference_column(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "candidates.csv"
            row = {
                "name": "001_role_a_prime__c01",
                "base_name": "role_a_prime",
                "variant": "c01",
                "prompt": "prompt",
                "size": "736*1312",
                "negative_prompt": "negative",
                "ref_image": "head.png",
                "ref_images_json": '["head.png","style.png"]',
                "provider": "new-api-image",
                "model": "gpt-image-2.6-flare",
            }

            module.write_candidate_manifest(output, [row])

            with output.open(encoding="utf-8-sig", newline="") as handle:
                written = next(csv.DictReader(handle))

        self.assertEqual(
            written["ref_images_json"],
            '["head.png","style.png"]',
        )
        self.assertEqual(written["provider"], "new-api-image")
        self.assertEqual(written["model"], "gpt-image-2.6-flare")


if __name__ == "__main__":
    unittest.main()
