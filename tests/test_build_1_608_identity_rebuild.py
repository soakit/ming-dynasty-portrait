from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scripts import build_1_608_identity_rebuild as module


def record(
    name: str,
    base_name: str,
    role_id: str,
    embedding: list[float],
    *,
    variant: str = "ainc",
) -> dict[str, object]:
    return {
        "name": name,
        "base_name": base_name,
        "role_id": role_id,
        "variant": variant,
        "path": f"{name}.png",
        "face_count": 1,
        "identity_similarity": 0.5,
        "embedding": embedding,
        "style_metrics": {
            "flat_ratio": 0.7,
            "edge_density": 0.05,
            "palette_80": 10,
        },
    }


class GlobalIdentityRebuildTests(unittest.TestCase):
    def _write_png(
        self,
        path: Path,
        size: tuple[int, int] = (1792, 1024),
        color: tuple[int, int, int] = (32, 34, 38),
    ) -> str:
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", size, color).save(path, format="PNG")
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def test_finalize_selection_writes_audited_assets_and_review_sheet(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first_path = root / "a_prime.png"
            second_path = root / "b_prime.png"
            first_hash = self._write_png(first_path)
            second_hash = self._write_png(second_path, color=(40, 36, 32))
            measurements = [
                {
                    **record("a_prime__candidate", "a_prime", "a", [1.0, 0.0]),
                    "path": str(first_path),
                    "sha256": first_hash,
                },
                {
                    **record("b_prime__candidate", "b_prime", "b", [0.0, 1.0]),
                    "path": str(second_path),
                    "sha256": second_hash,
                },
            ]
            selection = {
                "status": "accepted",
                "accepted": True,
                "cross_violations": 0,
                "stage_violations": 0,
                "selected": {
                    "a_prime": {
                        "name": "a_prime__candidate",
                        "path": str(first_path),
                    },
                    "b_prime": {
                        "name": "b_prime__candidate",
                        "path": str(second_path),
                    },
                },
            }

            report = module.finalize_selection(
                selection,
                measurements,
                output_root=root / "output",
                expected_bases=("a_prime", "b_prime"),
            )
            selected = root / "output" / "selected"

            self.assertEqual(report["status"], "accepted")
            self.assertEqual(report["selected_count"], 2)
            self.assertTrue((selected / "a_prime.png").is_file())
            self.assertTrue((selected / "b_prime.png").is_file())
            self.assertTrue((root / "output" / "reports" / "final_audit.json").is_file())
            self.assertTrue(
                (root / "output" / "reports" / "selection_pairs.json").is_file()
            )
            self.assertTrue(
                (root / "output" / "review" / "final_selected.jpg").is_file()
            )
            self.assertTrue((root / "output" / "README.md").is_file())

    def test_finalize_selection_rejects_blocked_status_without_writing_assets(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            with self.assertRaisesRegex(ValueError, "selection is not accepted"):
                module.finalize_selection(
                    {"status": "blocked", "selected": {}},
                    [],
                    output_root=root / "output",
                    expected_bases=("a_prime",),
                )

            self.assertFalse((root / "output" / "selected").exists())

    def test_finalize_selection_rejects_wrong_image_dimensions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "a_prime.png"
            image_hash = self._write_png(image, (64, 64))
            measurements = [
                {
                    **record("a_prime__candidate", "a_prime", "a", [1.0, 0.0]),
                    "path": str(image),
                    "sha256": image_hash,
                }
            ]
            selection = {
                "status": "accepted",
                "accepted": True,
                "cross_violations": 0,
                "stage_violations": 0,
                "selected": {
                    "a_prime": {"name": "a_prime__candidate", "path": str(image)}
                },
            }

            with self.assertRaisesRegex(ValueError, "expected 1792x1024"):
                module.finalize_selection(
                    selection,
                    measurements,
                    output_root=root / "output",
                    expected_bases=("a_prime",),
                )

    def test_finalize_selection_allows_declared_no_anchor_identity_base(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "a_prime.png"
            image_hash = self._write_png(image)
            measurements = [
                {
                    **record("a_prime__candidate", "a_prime", "a", [1.0, 0.0]),
                    "path": str(image),
                    "sha256": image_hash,
                    "identity_similarity": None,
                }
            ]
            selection = {
                "status": "accepted",
                "accepted": True,
                "cross_violations": 0,
                "stage_violations": 0,
                "identity_optional_bases": ["a_prime"],
                "selected": {
                    "a_prime": {"name": "a_prime__candidate", "path": str(image)}
                },
            }

            audit = module.finalize_selection(
                selection,
                measurements,
                output_root=root / "output",
                expected_bases=("a_prime",),
                identity_optional_bases=("a_prime",),
            )

            self.assertEqual(audit["status"], "accepted")
            self.assertEqual(audit["identity_optional_bases"], ["a_prime"])
            self.assertTrue((root / "output" / "selected" / "a_prime.png").is_file())

    def test_finalize_selection_rejects_duplicate_asset_hashes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = root / "a_prime.png"
            duplicate = root / "b_prime.png"
            image_hash = self._write_png(first)
            duplicate.write_bytes(first.read_bytes())
            measurements = [
                {
                    **record("a_prime__candidate", "a_prime", "a", [1.0, 0.0]),
                    "path": str(first),
                    "sha256": image_hash,
                },
                {
                    **record("b_prime__candidate", "b_prime", "b", [0.0, 1.0]),
                    "path": str(duplicate),
                    "sha256": image_hash,
                },
            ]
            selection = {
                "status": "accepted",
                "accepted": True,
                "cross_violations": 0,
                "stage_violations": 0,
                "selected": {
                    "a_prime": {"name": "a_prime__candidate", "path": str(first)},
                    "b_prime": {"name": "b_prime__candidate", "path": str(duplicate)},
                },
            }

            with self.assertRaisesRegex(ValueError, "duplicate selected hash"):
                module.finalize_selection(
                    selection,
                    measurements,
                    output_root=root / "output",
                    expected_bases=("a_prime", "b_prime"),
                )

    def test_cli_finalize_mode_reads_selection_and_measurements(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "a_prime.png"
            image_hash = self._write_png(image)
            measurements = [
                {
                    **record("a_prime__candidate", "a_prime", "a", [1.0, 0.0]),
                    "path": str(image),
                    "sha256": image_hash,
                }
            ]
            selection = {
                "status": "accepted",
                "accepted": True,
                "cross_violations": 0,
                "stage_violations": 0,
                "selected": {
                    "a_prime": {"name": "a_prime__candidate", "path": str(image)}
                },
            }
            selection_path = root / "selection.json"
            measurements_path = root / "measurements.json"
            selection_path.write_text(json.dumps(selection), encoding="utf-8")
            measurements_path.write_text(json.dumps(measurements), encoding="utf-8")
            output = root / "output"

            exit_code = module.main(
                [
                    "--finalize",
                    "--selection",
                    str(selection_path),
                    "--measurements",
                    str(measurements_path),
                    "--expected-base",
                    "a_prime",
                    "--output-root",
                    str(output),
                ]
            )

            self.assertEqual(exit_code, 0)
            self.assertTrue((output / "reports" / "final_audit.json").is_file())

    def test_baseline_pool_covers_every_planned_base_and_solved_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "plan.json").write_text(
                json.dumps(
                    {
                        "rows": [
                            {
                                "name": "role_a_prime__ainc",
                                "base_name": "role_a_prime",
                                "role_id": "role_a",
                                "source_reference": "role_a_source.png",
                            },
                            {
                                "name": "role_b_prime__ainc",
                                "base_name": "role_b_prime",
                                "role_id": "role_b",
                                "source_reference": "role_b_source.png",
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (root / "audit.json").write_text(
                json.dumps(
                    {
                        "candidates": [
                            record("role_a_prime__ainc", "role_a_prime", "role_a", [1, 0]),
                            record("role_b_prime__ainc", "role_b_prime", "role_b", [0, 1]),
                        ]
                    }
                ),
                encoding="utf-8",
            )
            (root / "retry.json").write_text(
                json.dumps(
                    {
                        "candidates": [
                            record(
                                "role_a_prime__balanced",
                                "role_a_prime",
                                "role_a",
                                [1, 0],
                                variant="balanced",
                            )
                        ]
                    }
                ),
                encoding="utf-8",
            )

            pool, report = module.build_baseline_pool(
                plan_path=root / "plan.json",
                audit_path=root / "audit.json",
                supplement_paths=(root / "retry.json",),
                name_prefixes=("retry__",),
            )

        self.assertEqual(report["base_count"], 2)
        self.assertEqual(report["candidate_count"], 3)
        self.assertEqual(
            {item["base_name"] for item in pool},
            {"role_a_prime", "role_b_prime"},
        )
        self.assertTrue(any(item["name"] == "retry__role_a_prime__balanced" for item in pool))

    def test_conflict_plan_excludes_family_edges_and_adds_stage_roles(self) -> None:
        pool = [
            record("a_prime", "a_prime", "a", [1, 0, 0]),
            record("b_prime", "b_prime", "b", [0.99, 0.01, 0]),
            record("yan_song_elder", "yan_song_elder", "yan_song", [0, 1, 0]),
            record(
                "yan_shifan_prime",
                "yan_shifan_prime",
                "yan_shifan",
                [0, 1, 0],
            ),
            record("stage_prime", "stage_prime", "stage", [0, 0, 1]),
            record("stage_elder", "stage_elder", "stage", [0, 0, -1]),
        ]

        plan = module.build_conflict_plan(pool)

        self.assertEqual(plan["cross_role_violation_count"], 1)
        self.assertEqual(plan["blood_related_similar_pair_count"], 1)
        self.assertEqual(plan["greedy_role_cover"], ["a"])
        self.assertEqual(plan["stage_roles"], ["stage"])
        self.assertEqual(plan["rebuild_roles"], ["a", "stage"])
        self.assertEqual(plan["rebuild_bases"], ["a_prime", "stage_elder", "stage_prime"])

    def test_write_pool_outputs_uses_explicit_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pool = [
                record("a_prime", "a_prime", "a", [1, 0]),
                record("b_prime", "b_prime", "b", [0, 1]),
            ]

            report = module.write_pool_outputs(pool, root)
            csv_text = Path(report["candidate_csv"]).read_text(
                encoding="utf-8-sig"
            )

        self.assertIn("name,base_name,role_id,path,variant", csv_text)
        self.assertIn("a_prime,a_prime,a,a_prime.png,ainc", csv_text)

    def test_conflict_plan_fails_when_no_embeddings_are_available(self) -> None:
        pool = [
            {
                **record("a_prime", "a_prime", "a", [1, 0]),
                "embedding": [],
            }
        ]

        with self.assertRaisesRegex(ValueError, "no measurable embeddings"):
            module.build_conflict_plan(pool)

    def test_rebuild_plan_generates_three_distinct_variants_with_conflict_locks(
        self,
    ) -> None:
        plan = {
            "subjects": [
                {
                    "base_name": "zhu_gaochi_prime",
                    "role_id": "zhu_gaochi",
                    "display_name": "朱高炽",
                    "stage_id": "prime",
                    "stage_label": "仁宗",
                    "identity_dna": "round heavy face with mild eyes",
                    "costume": "yellow imperial robe",
                    "stage_prompt": "mid 40s, short moustache",
                },
                {
                    "base_name": "liang_fang_prime",
                    "role_id": "liang_fang",
                    "display_name": "梁芳",
                    "stage_id": "prime",
                    "stage_label": "宦官",
                    "identity_dna": "narrow plotting face",
                    "costume": "dark eunuch robe",
                    "stage_prompt": "late 40s, narrow eyes",
                },
                {
                    "base_name": "guo_xun_prime",
                    "role_id": "guo_xun",
                    "display_name": "郭勋",
                    "stage_id": "prime",
                    "stage_label": "侯爵",
                    "identity_dna": "broad martial face",
                    "costume": "red noble robe",
                    "stage_prompt": "late 40s, heavy moustache",
                },
            ],
            "rows": [
                {
                    "name": "zhu_gaochi_prime__ainc",
                    "base_name": "zhu_gaochi_prime",
                    "role_id": "zhu_gaochi",
                    "source_reference": "zhu_source.png",
                },
                {
                    "name": "liang_fang_prime__ainc",
                    "base_name": "liang_fang_prime",
                    "role_id": "liang_fang",
                    "source_reference": "liang_source.png",
                },
                {
                    "name": "guo_xun_prime__ainc",
                    "base_name": "guo_xun_prime",
                    "role_id": "guo_xun",
                    "source_reference": "guo_source.png",
                },
            ],
        }
        conflict = {
            "rebuild_bases": ["zhu_gaochi_prime"],
            "cross_pairs": [
                {
                    "first": "liang_fang_prime",
                    "second": "zhu_gaochi_prime",
                    "first_role": "liang_fang",
                    "second_role": "zhu_gaochi",
                    "similarity": 0.76,
                }
            ],
        }

        rebuild = module.build_rebuild_plan(
            plan,
            conflict,
            candidate_dir=Path("candidates"),
            style_board=Path("style.png"),
            additional_bases=("guo_xun_prime",),
        )

        self.assertEqual(len(rebuild["rows"]), 6)
        self.assertEqual(
            {row["variant"] for row in rebuild["rows"]},
            {"geometry", "balanced", "stylized"},
        )
        self.assertTrue(
            all(row["provider"] == "new-api-image" for row in rebuild["rows"])
        )
        zhu_rows = [
            row for row in rebuild["rows"] if row["base_name"] == "zhu_gaochi_prime"
        ]
        self.assertTrue(all("梁芳 / liang_fang" in row["prompt"] for row in zhu_rows))
        self.assertTrue(all(len(json.loads(row["ref_images_json"])) <= 3 for row in rebuild["rows"]))

    def test_write_rebuild_outputs_creates_runnable_manifests(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            rebuild = {
                "rows": [
                    {
                        "name": "a_prime__geometry",
                        "base_name": "a_prime",
                        "role_id": "a",
                        "prompt": "prompt",
                        "size": "1792*1024",
                        "negative_prompt": "negative",
                        "ref_image": "source.png",
                        "ref_images_json": '["source.png"]',
                        "provider": "new-api-image",
                        "model": "gpt-image-2.6-sunburst",
                        "variant": "geometry",
                    }
                ]
            }

            report = module.write_rebuild_outputs(rebuild, output)
            with (output / "manifests" / "identity_rebuild_round1.csv").open(
                encoding="utf-8-sig"
            ) as handle:
                rows = list(__import__("csv").DictReader(handle))
            with (output / "manifests" / "identity_rebuild_geometry.csv").open(
                encoding="utf-8-sig"
            ) as handle:
                geometry_rows = list(__import__("csv").DictReader(handle))

        self.assertEqual(len(rows), 1)
        self.assertEqual(geometry_rows[0]["prompt"], "prompt")
        self.assertEqual(geometry_rows[0]["provider"], "new-api-image")
        self.assertEqual(report["row_count"], 1)

    def test_rebuild_prompt_stays_inside_new_api_budget(self) -> None:
        subjects = [
            {
                "base_name": "target_prime",
                "role_id": "target",
                "display_name": "Target",
                "stage_id": "prime",
                "stage_label": "Prime",
                "identity_dna": "very detailed identity " * 30,
                "costume": "layered historical costume " * 10,
                "stage_prompt": "mid 40s with a controlled gaze",
            }
        ]
        rows = [
            {
                "name": "target_prime__ainc",
                "base_name": "target_prime",
                "role_id": "target",
                "source_reference": "target.png",
            }
        ]
        conflicts = []
        for index in range(4):
            base = f"conflict_{index}_prime"
            subjects.append(
                {
                    "base_name": base,
                    "role_id": f"conflict_{index}",
                    "display_name": f"Conflict {index}",
                    "stage_id": "prime",
                    "stage_label": "Prime",
                    "identity_dna": "different detailed structure " * 20,
                    "costume": "costume",
                    "stage_prompt": "stage",
                }
            )
            rows.append(
                {
                    "name": f"{base}__ainc",
                    "base_name": base,
                    "role_id": f"conflict_{index}",
                    "source_reference": f"{base}.png",
                }
            )
            conflicts.append(
                {
                    "first": base,
                    "second": "target_prime",
                    "similarity": 0.7,
                }
            )

        rebuild = module.build_rebuild_plan(
            {"subjects": subjects, "rows": rows},
            {"rebuild_bases": ["target_prime"], "cross_pairs": conflicts},
            candidate_dir=Path("candidates"),
            style_board=Path("style.png"),
        )

        for row in rebuild["rows"]:
            self.assertLessEqual(
                len(row["prompt"])
                + len(row["negative_prompt"])
                + len(module.NEGATIVE_PREFIX),
                1600,
            )

    def test_ainc_rebuild_plan_uses_provider_visible_budget_and_one_reference(
        self,
    ) -> None:
        subjects = [
            {
                "base_name": "target_prime",
                "role_id": "target",
                "display_name": "Target",
                "stage_id": "prime",
                "stage_label": "Prime",
                "identity_dna": "distinct controlled identity " * 28,
                "costume": "layered historical costume " * 12,
                "stage_prompt": "mid 40s with a controlled gaze",
            }
        ]
        rows = [
            {
                "name": "target_prime__ainc",
                "base_name": "target_prime",
                "role_id": "target",
                "source_reference": "target.png",
            }
        ]

        rebuild = module.build_rebuild_plan(
            {"subjects": subjects, "rows": rows},
            {"rebuild_bases": ["target_prime"], "cross_pairs": []},
            candidate_dir=Path("candidates"),
            style_board=Path("style.png"),
            provider="ainc-image",
        )

        for row in rebuild["rows"]:
            self.assertEqual(row["provider"], "ainc-image")
            self.assertEqual(row["model"], "gpt-image-2.6")
            self.assertEqual(len(json.loads(row["ref_images_json"])), 1)
            self.assertLessEqual(
                len(
                    module.build_provider_prompt(
                        row["prompt"],
                        row["negative_prompt"],
                        provider="ainc-image",
                    )
                ),
                1600,
            )


if __name__ == "__main__":
    unittest.main()
