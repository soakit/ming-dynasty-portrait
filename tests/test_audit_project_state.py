from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts import audit_project_state as module


ROOT = Path(__file__).resolve().parents[1]
PROJECT_STATE = ROOT / "character_refs" / "_project_state.json"


class ProjectStateAuditTests(unittest.TestCase):
    def test_repository_state_is_internally_consistent(self) -> None:
        report = module.collect_project_state(ROOT)

        self.assertEqual(report["status"], "accepted")
        self.assertEqual(report["issues"], [])
        self.assertEqual(report["scope"]["role_records"], 264)
        self.assertEqual(report["scope"]["stage_records"], 292)
        self.assertEqual(report["scope"]["unique_roles"], 249)
        self.assertEqual(report["scope"]["deduplicated_people"], 248)
        self.assertEqual(report["references"]["verified_records"], 131)
        self.assertEqual(report["references"]["rejected_role_ids"], 117)
        self.assertEqual(report["references"]["web_image_metadata_entries"], 132)
        self.assertEqual(
            report["references"]["web_image_metadata_absolute_paths"],
            0,
        )
        self.assertEqual(report["references"]["web_image_metadata_missing_paths"], 0)
        self.assertEqual(
            report["references"]["web_image_metadata_hash_mismatches"],
            0,
        )
        self.assertEqual(report["identity_cards"]["cards"], 126)
        self.assertEqual(report["identity_cards"]["no_reference_roles"], 117)
        self.assertEqual(report["identity_cards"]["missing_no_reference_cards"], 0)
        self.assertEqual(
            report["identity_cards"]["no_reference_card_audit_status"],
            "accepted",
        )
        self.assertEqual(report["identity_cards"]["no_reference_cards_checked"], 117)
        self.assertLessEqual(
            report["identity_cards"]["max_visual_basis_similarity"],
            0.30,
        )
        self.assertEqual(report["assets"]["heads"], 13)
        self.assertEqual(report["assets"]["figures"], 12)
        self.assertEqual(report["assets"]["complete_stages"], 12)
        self.assertEqual(report["release"]["approved"], 16)
        self.assertEqual(report["release"]["missing"], 568)
        self.assertFalse(report["release"]["ready_for_release"])
        self.assertEqual(report["documentation"]["broken_local_links"], [])
        stored = json.loads(PROJECT_STATE.read_text(encoding="utf-8"))
        self.assertEqual(stored, report)

    def test_broken_local_markdown_link_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "docs").mkdir()
            (root / "docs" / "guide.md").write_text(
                "[missing](assets/not-there.png)\n",
                encoding="utf-8",
            )

            broken = module.broken_local_document_links(root)

        self.assertEqual(len(broken), 1)
        self.assertIn("guide.md", broken[0])
        self.assertIn("assets/not-there.png", broken[0])

    def test_readme_reports_current_project_counts(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")

        for expected in (
            "249 个角色记录、292 个年龄/状态阶段",
            "合并后为 248 个去重人物",
            "131 条已验证图像记录、117 个无参考图人物",
            "126 张身份卡",
            "13 张头像、12 张全身图",
            "584 项，已批准 16 项，缺失 568 项",
        ):
            self.assertIn(expected, readme)


if __name__ == "__main__":
    unittest.main()
