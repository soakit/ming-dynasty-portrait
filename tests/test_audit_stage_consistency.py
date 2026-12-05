from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from scripts import audit_stage_consistency as module


class StageConsistencyAuditTests(unittest.TestCase):
    def test_zero_complete_stages_is_incomplete_not_single_stage(self) -> None:
        self.assertEqual(
            module.classify_role_status(
                complete_stage_count=0,
                missing_assets=[{"stage_id": "prime", "missing": "head,figure"}],
                errors=[],
                metadata_issues=[],
                failed_comparisons=0,
            ),
            "incomplete",
        )

    def test_metadata_rejects_age_regression_and_missing_fields(self) -> None:
        stages = {
            "young": {
                "label": "青年",
                "age": "mid 40s",
                "prompt": "calm",
            },
            "elder": {
                "label": "晚年",
                "age": "early 30s",
                "prompt": "",
            },
        }

        issues = module.stage_metadata_issues("role_a", stages)

        self.assertEqual(
            {(issue["stage_id"], issue["code"]) for issue in issues},
            {
                ("elder", "age_regression"),
                ("elder", "missing_prompt"),
            },
        )

    def test_similarity_records_cover_cross_stage_and_same_stage_identity(self) -> None:
        stages = {
            "young": {"label": "青年", "age": "mid 20s", "prompt": "young"},
            "elder": {"label": "晚年", "age": "late 50s", "prompt": "elder"},
        }
        embeddings = {
            "head": {
                "young": {"embedding": np.asarray([1.0, 0.0])},
                "elder": {"embedding": np.asarray([0.0, 1.0])},
            },
            "figure": {
                "young": {"embedding": np.asarray([1.0, 0.0])},
                "elder": {"embedding": np.asarray([0.8, 0.6])},
            },
        }

        records = module.build_similarity_records(
            "role_a",
            stages,
            embeddings,
            stage_threshold=0.50,
            same_stage_threshold=0.50,
        )

        by_key = {
            (
                record["comparison"],
                record.get("first") or record.get("stage_id"),
                record.get("second") or record.get("stage_id"),
            ): record
            for record in records
        }
        self.assertFalse(
            by_key[("head_cross_stage", "elder", "young")]["passed"]
        )
        self.assertTrue(
            by_key[("figure_cross_stage", "elder", "young")]["passed"]
        )
        self.assertTrue(
            by_key[("same_stage_head_figure", "elder", "elder")]["passed"]
        )
        self.assertTrue(
            by_key[("same_stage_head_figure", "young", "young")]["passed"]
        )

    def test_report_readiness_requires_every_stage_to_be_complete(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bible = {
                "roles": {
                    "role_a": {
                        "stages": {
                            "prime": {
                                "label": "中年",
                                "age": "late 40s",
                                "prompt": "stern",
                            }
                        }
                    }
                }
            }
            bible_path = root / "bible.json"
            bible_path.write_text(
                json.dumps(bible, ensure_ascii=False),
                encoding="utf-8",
            )
            (root / "heads").mkdir()
            (root / "figures").mkdir()
            report_path = root / "report.json"

            report = module.run_audit(
                bible_path=bible_path,
                heads_dir=root / "heads",
                figures_dir=root / "figures",
                model_dir=Path("models"),
                report_path=report_path,
            )

        self.assertFalse(report["summary"]["ready_for_release"])
        self.assertEqual(report["summary"]["incomplete_roles"], 1)
        self.assertEqual(report["summary"]["missing_asset_entries"], 1)


if __name__ == "__main__":
    unittest.main()
