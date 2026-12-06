from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from PIL import Image

from scripts import audit_609_882_head_candidate_pass as module
from scripts import build_609_882_head_candidate_pass as planner


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def fixture_plan(root: Path) -> dict[str, Any]:
    (root / "candidates").mkdir(parents=True, exist_ok=True)
    rows = {
        "role_a_prime": {
            "role_id": "role_a",
            "display_name": "角色甲",
            "stage_id": "prime",
            "first_episode": "609",
            "reference_tier": "E",
        },
        "role_a_elder": {
            "role_id": "role_a",
            "display_name": "角色甲",
            "stage_id": "elder",
            "first_episode": "610",
            "reference_tier": "E",
        },
        "role_b_prime": {
            "role_id": "role_b",
            "display_name": "角色乙",
            "stage_id": "prime",
            "first_episode": "611",
            "reference_tier": "C",
        },
    }
    for base in rows:
        Image.new("RGB", (96, 64), (40, 50, 60)).save(
            root / "candidates" / f"{base}.png"
        )
    return {
        "schema_version": 1,
        "library_id": "609_882",
        "rows": rows,
        "generation_bases": list(rows),
        "waves": {
            "609_620": ["role_a_prime", "role_a_elder"],
            "621_630": [],
            "631_700": [],
            "701_750": [],
            "751_810": [],
            "811_882": ["role_b_prime"],
        },
        "presentation_reuse": {"role_a_fall": "role_a_prime"},
        "inventory": {
            base: {"candidate_path": f"candidates/{base}.png"}
            for base in rows
        },
    }


class CandidateAuditTests(unittest.TestCase):
    def test_cross_role_similarity_above_threshold_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan = fixture_plan(root)
            embeddings = {
                "role_a_prime": [1.0, 0.0],
                "role_a_elder": [0.9, 0.1],
                "role_b_prime": [1.0, 0.02],
            }

            report = module.audit_candidate_pass(
                plan,
                root,
                extractor=lambda path: {
                    "embedding": embeddings[path.stem],
                    "face_count": 1,
                    "detection": {"bbox": [10, 10, 70, 70]},
                },
            )

        self.assertEqual(report["status"], "rejected")
        self.assertGreater(report["max_cross_role"]["similarity"], 0.55)
        self.assertTrue(report["violations"])

    def test_contact_sheets_cover_every_candidate_exactly_once(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan = fixture_plan(root)
            qa = {
                "candidates": {
                    base: {"status": "accepted_for_review"}
                    for base in plan["generation_bases"]
                }
            }

            sheets = module.render_contact_sheets(
                plan,
                root,
                qa,
                output_dir=root / "contacts",
                image_loader=lambda path: Image.open(path).convert("RGB"),
            )

            seen = [name for sheet in sheets for name in sheet["names"]]
            self.assertEqual(sorted(seen), sorted(plan["generation_bases"]))
            self.assertEqual(len(seen), len(set(seen)))
            self.assertTrue(all(Path(sheet["path"]).is_file() for sheet in sheets))

    def test_figure_plan_contains_deferred_and_reuse_records(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan = fixture_plan(root)
            bible = root / "bible.json"
            write_json(
                bible,
                {
                    "roles": {
                        "role_a": {
                            "identity_dna": "long face",
                            "costume": "blue robe",
                            "stages": {
                                "prime": {"label": "壮年", "prompt": "stern"},
                                "elder": {"label": "老年", "prompt": "aged"},
                            },
                        },
                        "role_b": {
                            "identity_dna": "round face",
                            "costume": "red robe",
                            "stages": {
                                "prime": {"label": "壮年", "prompt": "calm"},
                            },
                        },
                    }
                },
            )

            result = module.write_figure_plan(
                plan,
                root,
                output_path=root / "reports" / "figure_plan.json",
                bible_path=bible,
            )

        self.assertEqual(result["generation_requests"], 0)
        self.assertEqual(len(result["records"]), 4)
        reuse = next(
            record for record in result["records"]
            if record["status"] == "reuse_canonical_identity"
        )
        self.assertEqual(reuse["reuse_target"], "role_a_prime")

    def test_repository_figure_plan_has_138_deferred_and_3_reuse(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan = planner.build_candidate_plan()
            result = module.write_figure_plan(
                plan,
                root,
                output_path=root / "figure_plan.json",
            )

        statuses = [record["status"] for record in result["records"]]
        self.assertEqual(statuses.count("awaiting_head_review"), 138)
        self.assertEqual(statuses.count("reuse_canonical_identity"), 3)
        self.assertEqual(result["generation_requests"], 0)

    def test_candidate_hash_verification_rejects_changed_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan = fixture_plan(root)
            qa = {
                "candidates": {
                    base: {
                        "sha256": module._sha256(
                            root / "candidates" / f"{base}.png"
                        )
                    }
                    for base in plan["generation_bases"]
                }
            }
            Image.new("RGB", (96, 64), (200, 10, 10)).save(
                root / "candidates" / "role_b_prime.png"
            )

            issues = module.verify_candidate_hashes(plan, root, qa)

        self.assertEqual(len(issues), 1)
        self.assertIn("role_b_prime", issues[0])

    def test_summary_markdown_contains_candidate_and_figure_counts(self) -> None:
        text = module.render_summary_markdown(
            {
                "qa_status": "review_required",
                "checked": 138,
                "contact_sheets": 6,
                "figure_records": 141,
                "figure_requests": 0,
            }
        )

        self.assertIn("138", text)
        self.assertIn("141", text)
        self.assertIn("review_required", text)
        self.assertIn("generation requests: 0", text)

    def test_generation_summary_prefers_success_over_skip_log(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "manifests" / "wave_609_620.csv"
            manifest.parent.mkdir(parents=True)
            manifest.write_text(
                "name\nrole_a_prime\nrole_b_prime\n",
                encoding="utf-8-sig",
            )
            candidate = root / "candidates" / "role_a_prime.png"
            replaced = root / "candidates" / "role_b_prime.png"
            candidate.parent.mkdir(parents=True)
            Image.new("RGB", (96, 64), (40, 50, 60)).save(candidate)
            Image.new("RGB", (96, 64), (50, 60, 70)).save(replaced)
            state = root / "generation" / "wave_609_620.jsonl"
            state.parent.mkdir(parents=True)
            state.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "name": "role_a_prime",
                                "status": "success",
                                "output": str(candidate),
                            }
                        ),
                        json.dumps(
                            {
                                "name": "role_a_prime",
                                "status": "skipped",
                                "output": str(candidate),
                            }
                        ),
                        json.dumps(
                            {
                                "name": "role_b_prime",
                                "status": "replaced",
                                "output": str(replaced),
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            report = module.summarize_generation(root)

        self.assertEqual(report["status"], "accepted")
        self.assertEqual(report["generated_count"], 2)
        self.assertEqual(report["failures"], [])

    def test_generation_summary_resolves_repository_relative_output(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory)
            root = repository / "production"
            manifest = root / "manifests" / "wave_609_620.csv"
            manifest.parent.mkdir(parents=True)
            manifest.write_text("name\nrole_a_prime\n", encoding="utf-8-sig")
            candidate = (
                repository
                / "production"
                / "candidates"
                / "role_a_prime.png"
            )
            candidate.parent.mkdir(parents=True)
            Image.new("RGB", (96, 64), (40, 50, 60)).save(candidate)
            state = root / "generation" / "wave_609_620.jsonl"
            state.parent.mkdir(parents=True)
            state.write_text(
                json.dumps(
                    {
                        "name": "role_a_prime",
                        "status": "success",
                        "output": "production/candidates/role_a_prime.png",
                    }
                )
                + "\n",
                encoding="utf-8",
            )

            with mock.patch.object(module, "ROOT", repository):
                report = module.summarize_generation(root)

        self.assertEqual(report["status"], "accepted")

    def test_face_edge_threshold_matches_documented_area(self) -> None:
        self.assertEqual(
            module.MIN_FACE_EDGE_PIXELS**2,
            module.MIN_FACE_PIXELS,
        )

    def test_atomic_text_writes_utf8_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "summary.md"

            module._atomic_text(path, "# 摘要\n")

            self.assertEqual(path.read_text(encoding="utf-8"), "# 摘要\n")

    def test_refresh_inventory_records_actual_candidate_state(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan = fixture_plan(root)
            qa = {
                "candidates": {
                    "role_a_prime": {
                        "status": "accepted_for_review",
                        "sha256": "a" * 64,
                        "width": 96,
                        "height": 64,
                    }
                }
            }
            path = root / "reports" / "candidate_inventory.json"

            module.refresh_candidate_inventory(plan, qa, path)

            value = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(
            value["material"]["role_a_prime"]["status"],
            "accepted_for_review",
        )
        self.assertEqual(value["material"]["role_a_prime"]["sha256"], "a" * 64)


if __name__ == "__main__":
    unittest.main()
