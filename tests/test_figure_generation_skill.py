from __future__ import annotations

import csv
import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / ".codex" / "skills" / "generate-ming-character-figures"
SCRIPT = SKILL_DIR / "scripts" / "figure_skill.py"


def load_skill_module():
    spec = importlib.util.spec_from_file_location("figure_skill", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load figure skill script: {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FigureSkillMetadataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.subject = load_skill_module()

    def test_skill_contract_resources_exist(self) -> None:
        skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("name: generate-ming-character-figures", skill)
        self.assertIn("upper-body", skill)
        self.assertIn("0.60", skill)
        self.assertIn("0.50", skill)
        self.assertTrue((SKILL_DIR / "agents" / "openai.yaml").is_file())
        self.assertTrue((SKILL_DIR / "references" / "production-contract.md").is_file())
        self.assertTrue((SKILL_DIR / "references" / "gate-policy.md").is_file())

    def test_doctor_accepts_environment_and_finds_finalized_heads(self) -> None:
        report = self.subject.doctor(ROOT)

        self.assertEqual(report["status"], "accepted")
        self.assertGreaterEqual(report["finalized_head_count"], 1)
        self.assertEqual(len(report["model_files"]), 2)


class FigureSkillSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.subject = load_skill_module()
        cls.heads = cls.subject.finalized_heads(ROOT)

    def test_release_approved_head_is_preferred(self) -> None:
        selected = self.subject.select_heads(
            self.heads,
            bases=("jiajing_prime",),
        )

        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]["finalization_source"], "release_manifest")
        self.assertEqual(
            Path(selected[0]["head_path"]),
            (ROOT / "assets" / "character_heads" / "jiajing_prime.png").resolve(),
        )

    def test_workspace_finalization_is_supported(self) -> None:
        selected = self.subject.select_heads(
            self.heads,
            bases=("zhang_juzheng_prime",),
        )

        self.assertEqual(len(selected), 1)
        self.assertEqual(
            selected[0]["finalization_source"],
            "workspace_finalization",
        )
        self.assertEqual(
            Path(selected[0]["head_path"]),
            (
                ROOT
                / "review"
                / "head_review"
                / "finalized_heads"
                / "zhang_juzheng_prime.png"
            ).resolve(),
        )

    def test_unfinalized_base_is_rejected(self) -> None:
        with self.assertRaises(self.subject.FigureSkillError):
            self.subject.select_heads(
                self.heads,
                bases=("definitely_missing_prime",),
            )

    def test_all_finalized_deduplicates_shared_base_by_609_priority(self) -> None:
        selected = self.subject.select_heads(
            self.heads,
            all_finalized=True,
        )
        names = [item["base_name"] for item in selected]

        self.assertEqual(len(names), len(set(names)))
        yang_bo = next(item for item in selected if item["base_name"] == "yang_bo_prime")
        self.assertEqual(yang_bo["library_id"], "609_882")


class FigureSkillPlanningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.subject = load_skill_module()

    def test_plan_writes_three_bust_candidates_and_dry_run(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as temporary:
            output = Path(temporary) / "production"
            result = self.subject.plan_heads(
                ROOT,
                bases=("jiajing_prime",),
                episode=None,
                all_finalized=False,
                library_id=None,
                output_dir=output,
            )

            self.assertEqual(result["status"], "planned")
            self.assertEqual(result["bust_candidate_count"], 3)
            self.assertEqual(result["dry_run"], "accepted")
            with (output / "manifests" / "bust_candidates.csv").open(
                encoding="utf-8-sig",
                newline="",
            ) as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 3)
            self.assertTrue(all(row["size"] == "1312*736" for row in rows))
            self.assertTrue(
                all(
                    json.loads(row["ref_images_json"])
                    == [str(ROOT / "assets" / "character_heads" / "jiajing_prime.png").replace("\\", "/")]
                    for row in rows
                )
            )

    def test_figure_plan_requires_and_uses_verified_anchor(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as temporary:
            output = Path(temporary) / "production"
            self.subject.plan_heads(
                ROOT,
                bases=("jiajing_prime",),
                episode=None,
                all_finalized=False,
                library_id=None,
                output_dir=output,
            )
            anchors = output / "selected_anchors"
            anchors.mkdir()
            shutil.copy2(
                ROOT / "assets" / "character_heads" / "jiajing_prime.png",
                anchors / "jiajing_prime.png",
            )

            result = self.subject.plan_figures(
                ROOT,
                plan_path=output / "plan.json",
                anchors_dir=anchors,
                output_dir=output,
            )

            self.assertEqual(result["status"], "planned")
            self.assertEqual(result["figure_candidate_count"], 3)
            with (output / "manifests" / "figure_candidates.csv").open(
                encoding="utf-8-sig",
                newline="",
            ) as handle:
                row = next(csv.DictReader(handle))
            references = json.loads(row["ref_images_json"])
            self.assertEqual(len(references), 2)
            self.assertEqual(
                Path(references[0]),
                ROOT / "assets" / "character_heads" / "jiajing_prime.png",
            )
            self.assertEqual(
                Path(references[1]),
                anchors / "jiajing_prime.png",
            )
            self.assertEqual(row["size"], "736*1312")


class FigureSkillVerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.subject = load_skill_module()

    def _manifest(self, root: Path) -> Path:
        manifest = root / "production" / "manifests" / "figure_candidates.csv"
        manifest.parent.mkdir(parents=True)
        rows = [
            {
                "name": f"001_role_prime__c0{index}",
                "base_name": "role_prime",
                "variant": f"c0{index}",
            }
            for index in range(1, 4)
        ]
        with manifest.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=tuple(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        return manifest

    def test_verify_accepts_three_distinct_figures(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as temporary:
            root = Path(temporary)
            manifest = self._manifest(root)
            candidates = root / "production" / "figure_candidates"
            candidates.mkdir()
            for index in range(1, 4):
                Image.new(
                    "RGB",
                    (736, 1312),
                    (40 + index * 10, 30, 20),
                ).save(candidates / f"001_role_prime__c0{index}.png")

            result = self.subject.verify_figures(
                ROOT,
                manifest=manifest,
                candidates_dir=candidates,
                output=root / "production" / "reports" / "verify.json",
            )

            self.assertEqual(result["status"], "accepted")
            self.assertEqual(result["valid_candidates"], 3)
            self.assertEqual(result["candidates_per_base"], 3)

    def test_verify_rejects_duplicate_and_wrong_geometry(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as temporary:
            root = Path(temporary)
            manifest = self._manifest(root)
            candidates = root / "production" / "figure_candidates"
            candidates.mkdir()
            for index in range(1, 3):
                Image.new("RGB", (736, 1312), (50, 20, 10)).save(
                    candidates / f"001_role_prime__c0{index}.png"
                )
            Image.new("RGB", (700, 1200), (80, 20, 10)).save(
                candidates / "001_role_prime__c03.png"
            )

            result = self.subject.verify_figures(
                ROOT,
                manifest=manifest,
                candidates_dir=candidates,
                output=root / "production" / "reports" / "verify.json",
            )

            self.assertEqual(result["status"], "rejected")
            self.assertEqual(len(result["duplicate_hashes"]), 1)
            self.assertTrue(
                any(item["code"] == "invalid_geometry" for item in result["issues"])
            )


if __name__ == "__main__":
    unittest.main()
