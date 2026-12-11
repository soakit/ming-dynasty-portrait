from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts import build_621_882_head_candidates as subject


class WideHeadCandidatePlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.plan = subject.build_plan()

    def test_scope_is_132_stages_across_128_roles(self) -> None:
        self.assertEqual(self.plan["base_count"], 132)
        self.assertEqual(self.plan["role_count"], 128)
        self.assertEqual(self.plan["candidate_count"], 396)
        self.assertEqual(len(self.plan["targets"]), 132)
        self.assertEqual(len(self.plan["rows"]), 396)

    def test_every_stage_has_exactly_three_ainc_candidates(self) -> None:
        counts: dict[str, int] = {}
        for row in self.plan["rows"]:
            counts[str(row["base_name"])] = counts.get(str(row["base_name"]), 0) + 1
            self.assertEqual(row["provider"], "ainc-image")
            self.assertEqual(row["model"], "gpt-image-2.6")
            self.assertEqual(row["size"], "1792*1024")
        self.assertEqual(set(counts.values()), {3})

    def test_each_request_has_exactly_one_valid_reference(self) -> None:
        style_board = str(subject.STYLE_BOARD.resolve())
        for row in self.plan["rows"]:
            references = json.loads(row["ref_images_json"])
            self.assertEqual(len(references), 1)
            self.assertTrue(Path(references[0]).is_file())
            if row["reference_mode"] == "description":
                self.assertEqual(references[0], style_board)
            else:
                self.assertNotEqual(references[0], style_board)

    def test_all_targets_appear_inside_621_882(self) -> None:
        self.assertTrue(
            all(
                any(621 <= episode <= 882 for episode in target["appearances"])
                for target in self.plan["targets"].values()
            )
        )
        self.assertEqual(len(set(self.plan["targets"])), 132)

    def test_quality_retry_manifest_uses_one_identity_anchor_per_stage(self) -> None:
        base_name = "xie_jin_prime"
        target = self.plan["targets"][base_name]
        reference = Path(target["identity_reference"])
        rows = subject.build_quality_retry_rows(
            self.plan,
            unmet_bases=[base_name],
            source_paths={base_name: reference},
            variants=subject.QUALITY_RETRY_VARIANTS[:2],
        )

        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(row["provider"], "ainc-image")
            self.assertEqual(row["size"], "1792*1024")
            self.assertEqual(row["base_name"], base_name)
            self.assertEqual(
                json.loads(row["ref_images_json"]),
                [str(reference.resolve())],
            )
            self.assertIn("broad opaque color masses", row["prompt"])

    def test_quality_retry_writer_uses_unmet_assessment(self) -> None:
        base_name = "xie_jin_prime"
        reference = Path(self.plan["targets"][base_name]["identity_reference"])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            assessment = root / "assessment.json"
            assessment.write_text(
                json.dumps({"unmet_bases": [base_name]}),
                encoding="utf-8",
            )
            source_map = root / "sources.json"
            source_map.write_text(
                json.dumps(
                    {"sources": {base_name: [str(reference)]}},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            output = root / "retry.csv"

            result = subject.write_quality_retry_manifest(
                self.plan,
                assessment_path=assessment,
                source_map_path=source_map,
                output_manifest=output,
            )

            self.assertTrue(output.is_file())
            self.assertEqual(result["base_count"], 1)
            self.assertEqual(result["candidate_count"], 6)


if __name__ == "__main__":
    unittest.main()
