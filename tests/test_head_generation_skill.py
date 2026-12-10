from __future__ import annotations

import csv
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / ".codex" / "skills" / "generate-ming-character-heads"
SCRIPT = SKILL_DIR / "scripts" / "head_skill.py"


def load_skill_module():
    spec = importlib.util.spec_from_file_location("head_skill", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load head skill script: {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class HeadSkillMetadataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.subject = load_skill_module()

    def test_skill_contract_and_interface_are_present(self) -> None:
        skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("name: generate-ming-character-heads", skill)
        self.assertIn("609", skill)
        self.assertIn("candidate", skill)
        self.assertTrue((SKILL_DIR / "agents" / "openai.yaml").is_file())
        self.assertTrue((SKILL_DIR / "references" / "production-contract.md").is_file())
        self.assertTrue((SKILL_DIR / "references" / "gate-policy.md").is_file())

    def test_doctor_accepts_project_environment(self) -> None:
        report = self.subject.doctor(ROOT)

        self.assertEqual(report["status"], "accepted")
        self.assertEqual(report["missing"], [])
        self.assertIn("PIL", report["dependencies"])
        self.assertIn("onnxruntime", report["dependencies"])
        self.assertEqual(len(report["model_files"]), 2)


class HeadSkillPlanningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.subject = load_skill_module()

    def test_approved_head_precedes_final_style_board(self) -> None:
        plan = self.subject.build_plan(ROOT, bases=("jiajing_prime",))
        target = plan["targets"]["jiajing_prime"]

        self.assertEqual(plan["base_count"], 1)
        self.assertEqual(plan["candidate_count"], 3)
        self.assertEqual(target["reference_mode"], "approved_identity")
        self.assertEqual(
            target["references"],
            [
                str((ROOT / "assets" / "character_heads" / "jiajing_prime.png").resolve()),
                str(
                    (
                        ROOT
                        / "assets"
                        / "style"
                        / "609_final_style_board_no_face.png"
                    ).resolve()
                ),
            ],
        )
        self.assertEqual(
            {row["model"] for row in plan["rows"]},
            {
                "gpt-image-2.6-sunburst",
                "gpt-image-2.6-flare",
                "gpt-image-2.6",
            },
        )
        self.assertTrue(all(row["size"] == "1792*1024" for row in plan["rows"]))

    def test_description_mode_uses_only_face_free_board(self) -> None:
        plan = self.subject.build_plan(ROOT, bases=("atai_prime",))
        target = plan["targets"]["atai_prime"]

        self.assertEqual(target["reference_mode"], "description")
        self.assertEqual(
            target["references"],
            [
                str(
                    (
                        ROOT
                        / "assets"
                        / "style"
                        / "609_final_style_board_no_face.png"
                    ).resolve()
                )
            ],
        )
        self.assertEqual(plan["identity_optional_bases"], ["atai_prime"])
        self.assertIn("qi_jiguang", target["conflict_text"])

    def test_episode_scope_contains_all_stages_for_first_appearance(self) -> None:
        plan = self.subject.build_plan(ROOT, episode=609)
        expected = {
            "yan_song_elder",
            "yan_shifan_prime",
            "lu_bing_prime",
            "xia_yan_elder",
            "zeng_xian_prime",
            "jiajing_prime",
        }

        self.assertTrue(expected.issubset(plan["targets"]))
        self.assertEqual(plan["candidate_count"], plan["base_count"] * 3)
        self.assertTrue(
            all(target["first_episode"] == 609 for target in plan["targets"].values())
        )

    def test_write_plan_runs_provider_budget_dry_run(self) -> None:
        plan = self.subject.build_plan(ROOT, bases=("jiajing_prime",))
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as temporary:
            output = Path(temporary) / "production"
            report = self.subject.write_plan(
                ROOT,
                plan,
                output,
                dry_run=True,
            )

            self.assertEqual(report["status"], "planned")
            self.assertEqual(report["dry_run"], "accepted")
            self.assertEqual(report["candidate_count"], 3)
            self.assertTrue((output / "plan.json").is_file())
            self.assertTrue((output / "manifests" / "round1.csv").is_file())


class HeadSkillVerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.subject = load_skill_module()

    def _manifest(self, root: Path) -> Path:
        manifest = root / "production" / "manifests" / "round1.csv"
        manifest.parent.mkdir(parents=True)
        rows = [
            {
                "name": f"role_prime__{variant}",
                "base_name": "role_prime",
                "role_id": "role",
                "identity_reference": "identity.png",
                "reference_mode": "approved_identity",
            }
            for variant in ("geometry", "balanced", "stylized")
        ]
        with manifest.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=tuple(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        return manifest

    def test_verify_builds_candidate_pool_for_three_distinct_pngs(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as temporary:
            root = Path(temporary)
            manifest = self._manifest(root)
            candidates = root / "production" / "candidates"
            candidates.mkdir()
            for index, variant in enumerate(("geometry", "balanced", "stylized")):
                Image.new(
                    "RGB",
                    (1792, 1024),
                    (30 + index * 20, 20, 10),
                ).save(candidates / f"role_prime__{variant}.png")

            report = self.subject.verify_candidates(
                ROOT,
                manifest=manifest,
                candidates_dir=candidates,
                output=root / "production" / "reports" / "verification.json",
            )

            self.assertEqual(report["status"], "accepted")
            self.assertEqual(report["valid_candidates"], 3)
            self.assertTrue(Path(report["candidate_pool"]).is_file())

    def test_verify_rejects_duplicate_hashes(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as temporary:
            root = Path(temporary)
            manifest = self._manifest(root)
            candidates = root / "production" / "candidates"
            candidates.mkdir()
            for variant in ("geometry", "balanced", "stylized"):
                Image.new("RGB", (1792, 1024), (30, 20, 10)).save(
                    candidates / f"role_prime__{variant}.png"
                )

            report = self.subject.verify_candidates(
                ROOT,
                manifest=manifest,
                candidates_dir=candidates,
                output=root / "production" / "reports" / "verification.json",
            )

            self.assertEqual(report["status"], "rejected")
            self.assertEqual(len(report["duplicate_hashes"]), 1)
            self.assertIsNone(report["candidate_pool"])
            self.assertFalse(
                (root / "production" / "reports" / "candidate_pool.csv").exists()
            )


if __name__ == "__main__":
    unittest.main()
