from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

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
            self.assertTrue(all(row["provider"] == "new-api-muse" for row in rows))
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
                provider="new-api-muse",
            )
            self.assertLessEqual(len(combined), 1600)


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


if __name__ == "__main__":
    unittest.main()
