from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts import plan_identity_head_rebuild as module


class IdentityHeadRebuildPlanTests(unittest.TestCase):
    def test_plan_emits_ordered_candidates_and_source_registry(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            plan = module.write_plan(root, count=2)

            with (root / "heads_manifest.csv").open(
                encoding="utf-8-sig",
                newline="",
            ) as handle:
                rows = list(csv.DictReader(handle))
            sources = json.loads(
                (root / "sources.json").read_text(encoding="utf-8")
            )

        self.assertEqual(plan["roles"], 6)
        self.assertEqual(plan["candidates"], 12)
        self.assertEqual(len(rows), 12)
        self.assertEqual(rows[0]["name"], "yan_song_c01")
        self.assertEqual(rows[-1]["name"], "lu_bing_c02")
        self.assertEqual(rows[0]["provider"], "new-api-muse")
        self.assertTrue(rows[0]["ref_image"])
        self.assertTrue(rows[2]["ref_image"])
        self.assertTrue(rows[4]["ref_image"])
        self.assertTrue(rows[0]["ref_image"].endswith("yan_song_headref.jpg"))
        self.assertTrue(
            rows[2]["ref_image"].endswith("zhang_cong_headref.jpg")
        )
        self.assertTrue(
            rows[4]["ref_image"].endswith("jiajing_headref.jpg")
        )
        self.assertEqual(
            sources["yan_song"]["mode"],
            "historical_reference",
        )
        self.assertEqual(
            sources["jiajing"]["mode"],
            "historical_reference",
        )
        self.assertEqual(
            sources["jiajing"]["historical_source"],
            "character_refs/jiajing_portrait.jpg",
        )
        self.assertEqual(
            sources["jiajing"]["reference_crop"],
            "character_refs/jiajing_headref.jpg",
        )

    def test_plan_keeps_new_api_muse_negative_prompts_within_limit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            module.write_plan(root, count=1)

            with (root / "heads_manifest.csv").open(
                encoding="utf-8-sig",
                newline="",
            ) as handle:
                rows = list(csv.DictReader(handle))

        self.assertEqual(len(rows), 6)
        self.assertTrue(
            all(len(row["negative_prompt"]) <= 200 for row in rows)
        )

    def test_plan_can_target_flare_with_style_reference_order(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            module.write_plan(
                root,
                count=1,
                roles=("jiajing", "zeng_xian"),
                provider="new-api-image",
                model="gpt-image-2.6-flare",
                size="1792*1024",
            )

            with (root / "heads_manifest.csv").open(
                encoding="utf-8-sig",
                newline="",
            ) as handle:
                rows = list(csv.DictReader(handle))

        self.assertEqual([row["name"] for row in rows], ["jiajing_c01", "zeng_xian_c01"])
        self.assertTrue(all(row["provider"] == "new-api-image" for row in rows))
        self.assertTrue(
            all(row["model"] == "gpt-image-2.6-flare" for row in rows)
        )
        self.assertTrue(all(row["size"] == "1792*1024" for row in rows))
        jiajing_refs = json.loads(rows[0]["ref_images_json"])
        zeng_refs = json.loads(rows[1]["ref_images_json"])
        self.assertTrue(jiajing_refs[0].endswith("jiajing_headref.jpg"))
        self.assertTrue(
            jiajing_refs[1].endswith(
                "assets\\character_heads\\jiajing_prime.png"
            )
        )
        self.assertEqual(len(zeng_refs), 1)
        self.assertTrue(
            zeng_refs[0].endswith(
                "assets\\character_heads\\zeng_xian_prime.png"
            )
        )
        self.assertIn("[image2]", rows[0]["prompt"])
        self.assertIn("[image1]", rows[1]["prompt"])

    def test_plan_can_include_the_two_remaining_full_cast_roles(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            roles = (
                "yan_song",
                "zhang_cong",
                "jiajing",
                "xia_yan",
                "zeng_xian",
                "lu_bing",
                "yan_shifan",
            )

            plan = module.write_plan(root, count=1, roles=roles)

            with (root / "heads_manifest.csv").open(
                encoding="utf-8-sig",
                newline="",
            ) as handle:
                rows = list(csv.DictReader(handle))

        self.assertEqual(plan["roles"], 7)
        self.assertEqual(len(rows), 7)
        self.assertEqual(rows[-2]["name"], "lu_bing_c01")
        self.assertEqual(rows[-1]["name"], "yan_shifan_c01")


if __name__ == "__main__":
    unittest.main()
