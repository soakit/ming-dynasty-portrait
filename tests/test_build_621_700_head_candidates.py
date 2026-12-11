from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from scripts import build_621_700_head_candidates as subject


class RangePlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.plan = subject.build_range_plan()

    def test_scope_reconciles_to_46_bases_and_43_roles(self) -> None:
        self.assertEqual(self.plan["base_count"], 46)
        self.assertEqual(self.plan["role_count"], 43)
        self.assertEqual(len(self.plan["expected_bases"]), 46)
        self.assertEqual(len(set(self.plan["expected_bases"])), 46)
        self.assertEqual(self.plan["row_count"], 138)

    def test_every_base_has_three_1792_candidates(self) -> None:
        by_base: dict[str, list[dict[str, object]]] = {}
        for row in self.plan["rows"]:
            by_base.setdefault(str(row["base_name"]), []).append(row)
        self.assertEqual(set(by_base), set(self.plan["expected_bases"]))
        for rows in by_base.values():
            self.assertEqual(
                sorted(str(row["variant"]) for row in rows),
                ["balanced", "geometry", "stylized"],
            )
            self.assertTrue(all(row["size"] == subject.REQUEST_SIZE for row in rows))
            self.assertEqual(
                {str(row["variant"]): str(row["provider"]) for row in rows},
                {
                    "geometry": "new-api-image",
                    "balanced": "new-api-image",
                    "stylized": "new-api-image",
                },
            )
            self.assertTrue(all(row["prompt"] for row in rows))
            self.assertTrue(all(row["negative_prompt"] for row in rows))

    def test_description_mode_uses_only_face_free_style_board(self) -> None:
        style_board = str(subject.STYLE_BOARD.resolve())
        optional = set(self.plan["identity_optional_bases"])
        self.assertTrue(optional)
        for base in optional:
            target = self.plan["targets"][base]
            self.assertEqual(target["reference_mode"], "description")
            self.assertEqual(target["references"], [style_board])
        for base, target in self.plan["targets"].items():
            if base not in optional:
                self.assertEqual(target["reference_mode"], "historical_reference")
                self.assertEqual(target["references"][-1], style_board)
                self.assertTrue(Path(target["references"][0]).is_file())

    def test_rows_include_conflict_locks_and_provider_budget(self) -> None:
        for row in self.plan["rows"]:
            self.assertIn("Identity separation lock", row["prompt"])
            self.assertTrue(row["conflict_text"])
            combined = subject.build_provider_prompt(
                row["prompt"],
                row["negative_prompt"],
                provider=str(row["provider"]),
            )
            self.assertLessEqual(len(combined), 1600)

    def test_history_round_uses_one_exact_reference_per_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "production"
            result = subject.write_range_outputs(self.plan, output)
            history_manifest = output / "manifests" / "round2_single_ref_history.csv"
            with history_manifest.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))

        self.assertEqual(result["single_ref_history_rows"], len(rows))
        self.assertEqual(
            len(rows),
            (self.plan["base_count"] - len(self.plan["identity_optional_bases"]))
            * 2,
        )
        for row in rows:
            self.assertEqual(row["provider"], "new-api-image")
            self.assertEqual(row["size"], "1792*1024")
            references = json.loads(row["ref_images_json"])
            self.assertEqual(len(references), 1)
            self.assertTrue(Path(references[0]).is_file())

    def test_conflict_round_targets_only_requested_bases(self) -> None:
        core = [
            "wang_chonggu_prime",
            "wang_xijue_prime",
            "wang_zhi_prime",
            "xu_hai_prime",
            "xu_wei_late",
            "xu_wei_prime",
            "yin_shidan_prime",
            "yu_dayou_elder",
            "yu_dayou_prime",
            "zhao_quan_prime",
            "zhao_zhenji_prime",
            "zou_yinglong_prime",
        ]
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "production"
            result = subject.write_conflict_round(
                self.plan,
                output,
                bases=core,
            )
            with (output / "manifests" / "round3_conflict.csv").open(
                encoding="utf-8-sig",
                newline="",
            ) as handle:
                rows = list(csv.DictReader(handle))

        self.assertEqual(result["base_count"], 12)
        self.assertEqual(result["candidate_count"], 48)
        self.assertEqual(len(rows), 48)
        self.assertTrue({row["base_name"] for row in rows}.issubset(core))
        self.assertTrue(all(row["provider"] == "new-api-image" for row in rows))

    def test_face_warp_preserves_canvas_and_changes_pixels(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.png"
            destination = root / "warped.png"
            Image.new("RGB", (1792, 1024), (80, 30, 20)).save(
                source,
                format="PNG",
            )
            result = subject.apply_face_warp(
                source,
                destination,
                center=(900, 430),
                scale_x=0.82,
                scale_y=1.10,
            )

            with Image.open(destination) as image:
                self.assertEqual(image.size, (1792, 1024))
            self.assertNotEqual(
                Image.open(source).tobytes(),
                Image.open(destination).tobytes(),
            )
            self.assertEqual(len(result["sha256"]), 64)


class CandidatePoolTests(unittest.TestCase):
    def _write_png(self, path: Path, size: tuple[int, int], color: tuple[int, int, int]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", size, color).save(path, format="PNG")

    def test_pool_filters_size_and_duplicate_hash(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "production"
            output.mkdir()
            target_anchor = root / "anchor.png"
            style = root / "style.png"
            self._write_png(target_anchor, (1792, 1024), (30, 20, 10))
            self._write_png(style, (1792, 1024), (20, 20, 20))
            base = "role_prime"
            plan = {
                "expected_bases": [base],
                "identity_optional_bases": [],
                "targets": {
                    base: {
                        "base_name": base,
                        "role_id": "role",
                        "identity_reference": str(target_anchor.resolve()),
                    }
                },
            }
            first = root / "source" / f"{base}__first.png"
            duplicate = root / "source" / f"{base}__duplicate.png"
            wrong = root / "source" / f"{base}__wrong.png"
            outside = root / "source" / "other_prime__first.png"
            self._write_png(first, (1792, 1024), (70, 40, 30))
            self._write_png(duplicate, (1792, 1024), (70, 40, 30))
            self._write_png(wrong, (1024, 1024), (40, 30, 20))
            self._write_png(outside, (1792, 1024), (90, 80, 70))
            result = subject.collect_candidate_pool(
                plan,
                output,
                pool_roots=(root / "source",),
            )
            self.assertEqual(result["candidate_count"], 1)
            self.assertEqual(result["covered_base_count"], 1)
            reasons = {item["reason"] for item in result["rejected"]}
            self.assertIn("not_1792x1024_png", reasons)
            self.assertTrue(any(value.startswith("duplicate_sha256:") for value in reasons))
            self.assertTrue((output / "manifests" / "candidate_pool.csv").is_file())

    def test_blocked_selection_never_creates_selected_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "production"
            plan = {
                "targets": {"role_prime": {"display_name": "Role", "stage_id": "prime"}},
                "expected_bases": ["role_prime"],
                "identity_optional_bases": [],
            }
            with self.assertRaises(subject.RangeCandidateError):
                subject.finalize_range_selection(
                    {"status": "blocked_no_feasible_combination"},
                    [],
                    plan,
                    output_root=output,
                )
            self.assertFalse((output / "selected").exists())

    def test_range_selection_passes_identity_optional_scope(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "production"
            manifest = output / "manifests" / "candidate_pool.csv"
            manifest.parent.mkdir(parents=True)
            manifest.write_text("name,base_name,role_id,path,identity_reference,origin\n", encoding="utf-8")
            plan = {
                "targets": {},
                "expected_bases": ["a_prime", "b_prime"],
                "identity_optional_bases": ["b_prime"],
            }
            records = [{"name": "a_prime__c1", "base_name": "a_prime"}]
            selected = {
                "status": "accepted",
                "selected_count": 2,
                "unmet_bases": [],
                "cross_violations": 0,
                "cross_max": {"similarity": 0.2},
                "stage_min": {"similarity": 0.8},
            }
            with (
                mock.patch.object(subject, "measure_manifest", return_value=records),
                mock.patch.object(
                    subject,
                    "select_measured_candidates_milp",
                    return_value=selected,
                ) as selector,
            ):
                summary = subject.run_range_selection(plan, output_root=output)

            self.assertEqual(summary["status"], "accepted")
            self.assertEqual(
                selector.call_args.kwargs["identity_optional_bases"],
                ("b_prime",),
            )
            self.assertTrue((output / "reports" / "selection.json").is_file())

    def test_unmeasurable_identity_anchor_becomes_optional_evidence(self) -> None:
        plan = {
            "identity_optional_bases": ["description_prime"],
            "targets": {
                "description_prime": {"identity_reference": "style.png"},
                "bad_anchor_prime": {"identity_reference": "bad.png"},
                "good_anchor_prime": {"identity_reference": "good.png"},
            },
        }

        def extractor(path: Path) -> dict[str, object]:
            if path.name == "bad.png":
                raise ValueError("YuNet found no qualifying face")
            return {"face_count": 1, "embedding": [1.0, 0.0]}

        report = subject.resolve_identity_optional_bases(
            plan,
            identity_extractor=extractor,
        )

        self.assertEqual(
            report["identity_optional_bases"],
            ["bad_anchor_prime", "description_prime"],
        )
        self.assertIn("YuNet", report["evidence"]["bad_anchor_prime"])

    def test_generation_verification_rejects_duplicate_hashes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "production"
            candidates = output / "candidates"
            candidates.mkdir(parents=True)
            first = candidates / "a_prime__geometry.png"
            second = candidates / "a_prime__balanced.png"
            self._write_png(first, (1792, 1024), (50, 20, 10))
            self._write_png(second, (1792, 1024), (50, 20, 10))
            plan = {
                "rows": [
                    {"name": "a_prime__geometry", "base_name": "a_prime"},
                    {"name": "a_prime__balanced", "base_name": "a_prime"},
                ]
            }
            with mock.patch.object(subject, "EXPECTED_VARIANT_COUNT", 2):
                result = subject.verify_generation(plan, output_root=output)

            self.assertEqual(result["status"], "rejected")
            self.assertEqual(len(result["duplicate_hashes"]), 1)


if __name__ == "__main__":
    unittest.main()
