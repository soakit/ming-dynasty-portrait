from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts import plan_missing_stage_assets as module


class MissingStagePlanningTests(unittest.TestCase):
    def test_plan_uses_existing_stage_head_and_609_style_reference(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            heads = root / "heads"
            heads.mkdir()
            (heads / "role_a_prime.png").write_bytes(b"canonical")
            style = heads / "style_head.png"
            style.write_bytes(b"style")
            self.assertFalse((heads / "role_b_prime.png").exists())
            bible = {
                "roles": {
                    "role_a": {
                        "stages": {
                            "young": {"label": "青年"},
                            "prime": {"label": "中年"},
                        }
                    },
                    "role_b": {
                        "stages": {
                            "prime": {"label": "盛年"},
                        }
                    },
                }
            }
            source_rows = [
                {
                    "name": "role_a_young",
                    "prompt": (
                        "Ming historical bust portrait. Age: early 30s. "
                        "Style: aged paper. Composition: very dark cinnabar ground."
                    ),
                    "ref_image": str(root / "historical.jpg"),
                },
                {
                    "name": "role_b_prime",
                    "prompt": "Ming historical bust portrait. Age: late 40s.",
                    "ref_image": "",
                },
            ]

            rows, summary = module.build_head_rows(
                bible=bible,
                source_rows=source_rows,
                head_dir=heads,
                style_head=style,
                candidates=2,
            )

        self.assertEqual(summary["stage_count"], 2)
        self.assertEqual(summary["candidate_count"], 4)
        self.assertEqual(rows[0]["size"], "1312*736")
        self.assertEqual(
            summary["references"]["role_a_young"]["identity_reference_kind"],
            "canonical_stage_head",
        )
        self.assertEqual(
            summary["references"]["role_b_prime"]["identity_reference_kind"],
            "historical_or_concept_reference",
        )
        role_a_refs = json.loads(rows[0]["ref_images_json"])
        self.assertTrue(role_a_refs[0].endswith("role_a_prime.png"))
        self.assertTrue(role_a_refs[1].endswith("style_head.png"))
        self.assertIn("restrained 609 palette", rows[0]["prompt"])
        self.assertNotIn("aged paper", rows[0]["prompt"].lower())
        self.assertIn("do not copy its facial identity", rows[0]["prompt"])

    def test_figure_planning_refuses_to_run_before_missing_heads_exist(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            heads = root / "heads"
            figures = root / "figures"
            heads.mkdir()
            figures.mkdir()
            style = figures / "style.png"
            style.write_bytes(b"style")
            bible = {
                "roles": {
                    "role_a": {
                        "identity_dna": "long severe face",
                        "costume": "black robe",
                        "stages": {
                            "prime": {
                                "label": "中年",
                                "prompt": "late 40s, stern",
                            }
                        },
                    }
                }
            }

            with self.assertRaisesRegex(
                module.StagePlanningError,
                "requires completed stage heads",
            ):
                module.build_figure_rows(
                    bible=bible,
                    figure_dir=figures,
                    head_dir=heads,
                    style_figure=style,
                )

    def test_figure_planning_uses_same_stage_head_as_identity_anchor(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            heads = root / "heads"
            figures = root / "figures"
            heads.mkdir()
            figures.mkdir()
            (heads / "role_a_prime.png").write_bytes(b"head")
            style = figures / "style.png"
            style.write_bytes(b"style")
            bible = {
                "roles": {
                    "role_a": {
                        "identity_dna": "long severe face",
                        "costume": "black robe",
                        "stages": {
                            "prime": {
                                "label": "中年",
                                "prompt": "late 40s, stern",
                            }
                        },
                    }
                }
            }

            rows, summary = module.build_figure_rows(
                bible=bible,
                figure_dir=figures,
                head_dir=heads,
                style_figure=style,
            )

        self.assertEqual(summary["stage_count"], 1)
        self.assertEqual(rows[0]["name"], "role_a_prime")
        references = json.loads(rows[0]["ref_images_json"])
        self.assertTrue(references[0].endswith("role_a_prime.png"))
        self.assertTrue(references[1].endswith("style.png"))
        self.assertIn("preserve the exact same face", rows[0]["prompt"])
        self.assertEqual(rows[0]["size"], "736*1312")


if __name__ == "__main__":
    unittest.main()
