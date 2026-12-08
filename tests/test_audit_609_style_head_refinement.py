from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from scripts import audit_609_style_head_refinement as module


class StyleHeadRefinementAuditTests(unittest.TestCase):
    def test_flat_two_tone_image_passes_style_contract(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "flat.png"
            image = Image.new("RGB", (1792, 1024), (31, 34, 38))
            draw = ImageDraw.Draw(image)
            draw.ellipse((650, 250, 1140, 900), fill=(82, 63, 48))
            draw.rectangle((780, 500, 1010, 620), fill=(133, 94, 68))
            image.save(path)

            metrics = module.compute_style_metrics(path)
            assessment = module.classify_style_metrics(metrics)

        self.assertGreater(metrics["flat_ratio"], 0.70)
        self.assertLessEqual(metrics["palette_80"], 10)
        self.assertEqual(assessment["status"], "accepted_for_review")

    def test_noisy_detailed_image_is_flagged_as_over_rendered(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "crosshatch.png"
            image = Image.new("RGB", (1792, 1024), (130, 105, 80))
            draw = ImageDraw.Draw(image)
            for offset in range(0, 1792, 32):
                draw.line(
                    (offset, 0, offset - 1024, 1024),
                    fill=(5, 5, 5),
                    width=5,
                )
                draw.line(
                    (offset, 0, offset + 1024, 1024),
                    fill=(230, 190, 140),
                    width=5,
                )
            image.save(path)

            metrics = module.compute_style_metrics(path)
            assessment = module.classify_style_metrics(metrics)

        self.assertGreater(metrics["edge_density"], 0.055)
        self.assertEqual(assessment["status"], "review_required")
        self.assertIn("edge_density_above_609", assessment["reasons"])

    def test_style_thresholds_record_reference_ranges(self) -> None:
        thresholds = module.STYLE_THRESHOLDS

        self.assertEqual(thresholds["min_flat_ratio"], 0.70)
        self.assertEqual(thresholds["max_palette_80"], 10)
        self.assertEqual(thresholds["max_edge_density"], 0.055)

    def test_audit_refinement_combines_identity_and_style_gates(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidates = root / "candidates"
            candidates.mkdir()
            image = Image.new("RGB", (1792, 1024), (31, 34, 38))
            draw = ImageDraw.Draw(image)
            draw.ellipse((650, 250, 1140, 900), fill=(82, 63, 48))
            image.save(candidates / "flat.png")
            plan = {
                "rows": {
                    "flat_prime": {
                        "role_id": "flat",
                        "stage_id": "prime",
                    }
                },
                "inventory": {
                    "flat_prime": {"candidate_path": "candidates/flat.png"}
                },
                "generation_bases": ["flat_prime"],
                "waves": {},
            }

            report = module.audit_refinement(
                root,
                plan=plan,
                identity_extractor=lambda path: {
                    "face_count": 1,
                    "embedding": [1.0, 0.0],
                    "detection": {"bbox": [100.0, 100.0, 300.0, 300.0]},
                },
            )

        self.assertEqual(report["status"], "accepted_for_review")
        self.assertEqual(report["style_status"], "accepted_for_review")
        self.assertEqual(report["identity_status"], "accepted_for_review")
        self.assertEqual(report["checked"], 1)

    def test_normalize_heads_writes_exact_canonical_dimensions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source_dir = root / "candidates"
            source_dir.mkdir()
            Image.new("RGB", (1659, 948), (31, 34, 38)).save(
                source_dir / "flat.png"
            )
            plan = {
                "inventory": {
                    "flat_prime": {"candidate_path": "candidates/flat.png"}
                },
                "generation_bases": ["flat_prime"],
            }

            report = module.normalize_heads(
                root,
                plan,
                output_dir=root / "heads_1792x1024",
            )

            with Image.open(root / "heads_1792x1024" / "flat_prime.png") as image:
                self.assertEqual(image.size, (1792, 1024))
            self.assertEqual(report["count"], 1)


if __name__ == "__main__":
    unittest.main()
