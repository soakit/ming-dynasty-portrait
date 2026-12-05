from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts import produce_609_style_figures as module


class StyleFigureProductionPlanningTests(unittest.TestCase):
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
