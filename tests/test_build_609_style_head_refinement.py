from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scripts import build_609_style_head_refinement as module


ROOT = Path(__file__).resolve().parents[1]
HEADS_MANIFEST = (
    ROOT
    / "productions"
    / "609_882_head_candidates_20261206"
    / "manifests"
    / "heads.csv"
)
OLD_STYLE_BOARD = ROOT / "assets" / "style" / "609_style_board_no_face.png"


def load_rows() -> list[dict[str, str]]:
    with HEADS_MANIFEST.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


class StyleHeadRefinementTests(unittest.TestCase):
    def test_final_609_style_references_are_the_nine_approved_heads(self) -> None:
        references = module.select_final_609_style_references(ROOT)

        self.assertEqual(len(references), 9)
        self.assertEqual(
            [path.name for path in references],
            [
                "chou_luan_prime.png",
                "jiajing_prime.png",
                "lu_bing_prime.png",
                "xia_yan_elder.png",
                "yan_shifan_fall.png",
                "yan_shifan_prime.png",
                "yan_song_elder.png",
                "zeng_xian_prime.png",
                "zhang_cong_elder.png",
            ],
        )
        self.assertTrue(all(path.is_file() for path in references))

    def test_style_board_masks_every_detected_face(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            references: list[Path] = []
            for index in range(9):
                path = root / f"head_{index}.png"
                Image.new("RGB", (320, 180), (40 + index, 35, 30)).save(path)
                references.append(path)
            output = root / "style_board.png"

            report = module.render_style_board(
                references,
                output,
                face_detector=lambda path: [(120, 40, 200, 150)],
            )

            with Image.open(output) as image:
                self.assertEqual(image.size, (1792, 1024))
            self.assertEqual(report["reference_count"], 9)
            self.assertEqual(report["masked_face_count"], 9)

    def test_refinement_prompt_keeps_identity_and_adds_flat_style_lock(self) -> None:
        row = next(row for row in load_rows() if row["name"] == "gao_gong_prime")

        prompt = module.compose_refinement_prompt(row)

        self.assertIn("609 STYLE LOCK", prompt)
        self.assertIn("flat opaque gouache", prompt)
        self.assertIn("gao_gong", prompt)
        self.assertIn("[image1]", prompt)
        self.assertIn("6-9 large color masses", prompt)
        self.assertIn("no individual hair strands", prompt)
        self.assertLessEqual(
            len(prompt) + len(row["negative_prompt"]) + len(module.NEGATIVE_PREFIX),
            module.MAX_COMBINED_PROMPT_CHARS,
        )

    def test_refinement_plan_preserves_identity_reference_and_swaps_style_board(
        self,
    ) -> None:
        rows = load_rows()
        historical = next(row for row in rows if row["reference_mode"] == "historical_reference")
        description = next(row for row in rows if row["reference_mode"] == "description")

        plan = module.build_refinement_plan(
            rows=rows,
            style_board=OLD_STYLE_BOARD,
            root=ROOT,
        )

        historical_refs = plan["rows"][historical["base_name"]]["refs"]
        description_refs = plan["rows"][description["base_name"]]["refs"]
        self.assertEqual(historical_refs[0], historical["ref_image"])
        self.assertEqual(historical_refs[-1], str(OLD_STYLE_BOARD.resolve()))
        self.assertEqual(description_refs, [str(OLD_STYLE_BOARD.resolve())])

    def test_refinement_plan_covers_all_138_material_heads_across_six_waves(
        self,
    ) -> None:
        plan = module.build_refinement_plan(
            rows=load_rows(),
            style_board=OLD_STYLE_BOARD,
            root=ROOT,
        )

        self.assertEqual(plan["row_count"], 138)
        self.assertEqual(plan["wave_count"], 6)
        self.assertEqual(sum(len(names) for names in plan["waves"].values()), 138)
        self.assertEqual(plan["pilot"]["historical_reference"], "gao_gong_prime")
        self.assertEqual(plan["pilot"]["description"], "hu_zongxian_prime")

    def test_refinement_plan_rejects_duplicate_identity(self) -> None:
        rows = load_rows()
        rows.append(dict(rows[0]))

        with self.assertRaisesRegex(
            module.StyleRefinementError,
            "duplicate refinement identity",
        ):
            module.build_refinement_plan(
                rows=rows,
                style_board=OLD_STYLE_BOARD,
                root=ROOT,
            )

    def test_written_wave_manifest_is_ready_for_generate_images(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            plan = module.build_refinement_plan(
                rows=load_rows(),
                style_board=OLD_STYLE_BOARD,
                root=ROOT,
            )

            module.write_refinement_outputs(plan, output)
            manifest = output / "manifests" / "wave_609_620.csv"
            with manifest.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            report = json.loads((output / "plan.json").read_text(encoding="utf-8"))

        self.assertTrue(rows)
        self.assertEqual(rows[0]["provider"], "new-api-image")
        self.assertEqual(rows[0]["model"], "gpt-image-2.6-flare")
        self.assertIn("ref_images_json", rows[0])
        self.assertEqual(report["row_count"], 138)

    def test_bootstrap_creates_style_board_plan_and_wave_manifests(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            style_board = output / "609_final_style_board_no_face.png"

            report = module.bootstrap_refinement(
                root=ROOT,
                output_root=output / "production",
                style_board=style_board,
                rows=load_rows(),
                references=module.select_final_609_style_references(ROOT),
                face_detector=lambda path: [],
            )

            self.assertTrue(style_board.is_file())
            self.assertTrue((output / "production" / "plan.json").is_file())
            self.assertTrue(
                (output / "production" / "manifests" / "pilot.csv").is_file()
            )
            self.assertEqual(report["row_count"], 138)


if __name__ == "__main__":
    unittest.main()
