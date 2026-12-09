from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts import build_610_620_frontal_figures as frontal


class FrontalFigurePlanningTests(unittest.TestCase):
    def test_identity_gate_groups_same_role_stages_before_ranking(self) -> None:
        result = frontal.evaluate_identity_gate(
            similarities={
                "xu_jie_prime": 0.72,
                "xu_jie_elder": 0.73,
                "hu_zongxian_prime": 0.61,
            },
            target_asset="xu_jie_prime",
            role_by_asset={
                "xu_jie_prime": "xu_jie",
                "xu_jie_elder": "xu_jie",
                "hu_zongxian_prime": "hu_zongxian",
            },
        )

        self.assertTrue(result["accepted"])
        self.assertEqual(result["best_role"], "xu_jie")
        self.assertAlmostEqual(result["target_similarity"], 0.72)
        self.assertGreaterEqual(result["identity_margin"], 0.05)
        self.assertEqual(result["issues"], [])

    def test_builds_three_strictly_frontal_variants_for_each_target(self) -> None:
        plan = {
            "targets": [
                {
                    "asset_key": "609_882:xu_jie:prime:head",
                    "role_id": "xu_jie",
                    "display_name": "徐阶",
                    "stage_id": "prime",
                    "stage_label": "首辅",
                    "finalized_head": "review/head_review/finalized_heads/xu_jie_prime.png",
                }
            ],
            "rows": [
                {
                    "asset_key": "609_882:xu_jie:prime:head",
                    "role_id": "xu_jie",
                    "display_name": "徐阶",
                    "stage_id": "prime",
                    "stage_label": "首辅",
                    "prompt": (
                        "Ming historical full-body 2D figure of Xu Jie. "
                        + "Preserve fine face and costume detail. " * 5
                        + "Face: conflicting text description. "
                        + "Wear: conflicting robe description. "
                        + "Preserve [image1] exactly. one person, front 3/4, "
                        "head-to-boots, feet visible. Variant A: three-quarter view."
                    ),
                    "negative_prompt": "bust portrait",
                    "ref_images_json": (
                        '["review/head_review/finalized_heads/xu_jie_prime.png",'
                        '"assets/style/609_final_style_board_no_face.png"]'
                    ),
                    "provider": "new-api-muse",
                    "model": "muse-image",
                }
            ],
            "style_board": "assets/style/609_final_style_board_no_face.png",
            "size": "736*1312",
        }

        rows = frontal.build_frontal_manifest(plan, stamp="TEST")

        self.assertEqual(len(rows), 3)
        self.assertEqual(
            [row["variant_id"] for row in rows],
            ["f01", "f02", "f03"],
        )
        for row in rows:
            self.assertIn("strictly frontal full-face view", row["prompt"])
            self.assertIn("eyes and nose aimed straight at the viewer", row["prompt"])
            self.assertNotIn("three-quarter view", row["prompt"].casefold())
            self.assertNotIn("front 3/4", row["prompt"].casefold())
            self.assertNotIn("Face:", row["prompt"])
            self.assertNotIn("Wear:", row["prompt"])
            self.assertIn("three-quarter/profile view", row["negative_prompt"])
            self.assertIn("__figure__f", row["output"])
            self.assertLessEqual(len(row["prompt"]), 1_600)
            self.assertLessEqual(
                len(row["prompt"])
                + len("\nNegative constraints (never render these): ")
                + len(row["negative_prompt"]),
                1_600,
            )

    def test_frontality_metric_rejects_a_turned_face(self) -> None:
        frontal_points = (
            (40.0, 50.0),
            (60.0, 50.0),
            (50.0, 70.0),
            (42.0, 85.0),
            (58.0, 85.0),
        )
        turned_points = (
            (40.0, 50.0),
            (60.0, 50.0),
            (56.0, 70.0),
            (42.0, 85.0),
            (58.0, 85.0),
        )

        frontal_result = frontal.face_frontality(frontal_points)
        turned_result = frontal.face_frontality(turned_points)

        self.assertTrue(frontal_result["is_frontal"])
        self.assertFalse(turned_result["is_frontal"])
        self.assertGreater(turned_result["yaw_ratio"], frontal_result["yaw_ratio"])

    def test_install_quarantines_active_candidates_and_preserves_finalizations(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            active = root / "review/head_review/candidates"
            replacement = root / "productions/run/frontal"
            finalized = root / "review/head_review/finalized_figures/xu_jie_prime.png"
            active.mkdir(parents=True)
            replacement.mkdir(parents=True)
            finalized.parent.mkdir(parents=True)
            (active / "xu_jie_prime__figure__old.png").write_bytes(b"old")
            (active / "xu_jie_prime__figure__keep.png").write_bytes(b"keep")
            (replacement / "xu_jie_prime__figure__f01.png").write_bytes(b"new")
            finalized.write_bytes(b"final")

            result = frontal.install_frontal_candidates(
                root,
                active_dir=active,
                replacement_dir=replacement,
                protected_paths=["xu_jie_prime__figure__keep.png"],
            )

            active_names = sorted(path.name for path in active.glob("*.png"))
            quarantined = root / result["quarantine_dir"]
            quarantined_old = (
                quarantined / "xu_jie_prime__figure__old.png"
            ).is_file()
            finalized_preserved = finalized.is_file()

        self.assertEqual(
            active_names,
            [
                "xu_jie_prime__figure__f01.png",
                "xu_jie_prime__figure__keep.png",
            ],
        )
        self.assertTrue(quarantined_old)
        self.assertTrue(finalized_preserved)

    def test_install_copies_only_frontal_candidates_that_passed_qa(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            active = root / "review/head_review/candidates"
            replacement = root / "productions/run/frontal"
            active.mkdir(parents=True)
            replacement.mkdir(parents=True)
            (active / "xu_jie_prime__figure__old.png").write_bytes(b"old")
            (replacement / "xu_jie_prime__figure__f01.png").write_bytes(b"pass")
            (replacement / "xu_jie_prime__figure__f02.png").write_bytes(b"fail")

            frontal.install_frontal_candidates(
                root,
                active_dir=active,
                replacement_dir=replacement,
                accepted_paths=["xu_jie_prime__figure__f01.png"],
            )

            active_names = sorted(path.name for path in active.glob("*.png"))

        self.assertEqual(active_names, ["xu_jie_prime__figure__f01.png"])

    def test_builds_supplements_only_for_stages_missing_accepted_slots(self) -> None:
        seed_rows = [
            {
                "name": "xu_jie_prime__figure__f01__BASE",
                "prompt": "frontal prompt",
                "size": "736*1312",
                "negative_prompt": "cropped",
                "ref_images_json": "[]",
                "provider": "new-api-muse",
                "model": "muse-image",
                "asset_key": "609_882:xu_jie:prime:head",
                "role_id": "xu_jie",
                "display_name": "徐阶",
                "stage_id": "prime",
                "stage_label": "首辅",
                "variant_id": "f01",
                "output": "productions/run/frontal/xu_jie_prime__figure__f01__BASE.png",
                "accepted": True,
            },
            {
                "name": "xu_jie_prime__figure__f02__BASE",
                "prompt": "frontal prompt",
                "size": "736*1312",
                "negative_prompt": "cropped",
                "ref_images_json": "[]",
                "provider": "new-api-muse",
                "model": "muse-image",
                "asset_key": "609_882:xu_jie:prime:head",
                "role_id": "xu_jie",
                "display_name": "徐阶",
                "stage_id": "prime",
                "stage_label": "首辅",
                "variant_id": "f02",
                "output": "productions/run/frontal/xu_jie_prime__figure__f02__BASE.png",
                "accepted": False,
            },
            {
                "name": "xu_jie_prime__figure__f03__BASE",
                "prompt": "frontal prompt",
                "size": "736*1312",
                "negative_prompt": "cropped",
                "ref_images_json": "[]",
                "provider": "new-api-muse",
                "model": "muse-image",
                "asset_key": "609_882:xu_jie:prime:head",
                "role_id": "xu_jie",
                "display_name": "徐阶",
                "stage_id": "prime",
                "stage_label": "首辅",
                "variant_id": "f03",
                "output": "productions/run/frontal/xu_jie_prime__figure__f03__BASE.png",
                "accepted": False,
            },
        ]
        report = {
            "rows": seed_rows,
            "per_stage_accepted": {"609_882:xu_jie:prime:head": 1},
        }

        supplements = frontal.build_supplemental_manifest(
            seed_rows,
            report,
            stamp="RETRY",
            required_slots=3,
        )

        self.assertEqual(len(supplements), 2)
        self.assertEqual(
            [row["variant_id"] for row in supplements],
            ["s01", "s02"],
        )
        self.assertTrue(all("__figure__s" in row["name"] for row in supplements))
        self.assertTrue(
            all(row["asset_key"] == "609_882:xu_jie:prime:head" for row in supplements)
        )

    def test_merge_qa_counts_initial_and_supplemental_acceptances(self) -> None:
        base = {
            "rows": [
                {
                    "asset_key": "asset-a",
                    "output": "a.png",
                    "accepted": True,
                },
                {
                    "asset_key": "asset-a",
                    "output": "b.png",
                    "accepted": False,
                },
            ]
        }
        supplement = {
            "rows": [
                {
                    "asset_key": "asset-a",
                    "output": "c.png",
                    "accepted": True,
                },
                {
                    "asset_key": "asset-a",
                    "output": "d.png",
                    "accepted": True,
                },
            ]
        }

        merged = frontal.merge_qa_reports(
            base,
            supplement,
            required_slots=3,
        )

        self.assertEqual(merged["status"], "accepted")
        self.assertEqual(merged["per_stage_accepted"], {"asset-a": 3})
        self.assertEqual(merged["unmet_assets"], [])
        self.assertEqual(len(merged["rows"]), 4)


if __name__ == "__main__":
    unittest.main()
