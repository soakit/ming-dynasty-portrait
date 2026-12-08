from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from scripts import flatten_pre609_style as module


class FlattenPre609StyleTests(unittest.TestCase):
    def test_face_mask_is_opaque_at_center_and_feathers_to_zero(self) -> None:
        mask = module.build_face_mask(
            (400, 240),
            (120, 60, 280, 200),
            feather=0.3,
        )

        self.assertGreaterEqual(mask[120, 200], 0.9)
        self.assertLessEqual(mask[0, 0], 0.01)
        self.assertLess(mask[60, 120], 0.9)

    def test_smaller_face_mask_scale_reduces_preserved_area(self) -> None:
        full = module.build_face_mask(
            (400, 240),
            (120, 60, 280, 200),
            feather=0.25,
            mask_scale=1.0,
        )
        compact = module.build_face_mask(
            (400, 240),
            (120, 60, 280, 200),
            feather=0.25,
            mask_scale=0.65,
        )

        self.assertLess(float(compact.sum()), float(full.sum()))

    def test_flatten_preserves_face_more_when_weight_increases(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            image = Image.fromarray(
                np.random.default_rng(609).integers(
                    0,
                    256,
                    size=(240, 400, 3),
                    dtype=np.uint8,
                )
            )
            image.save(source)
            no_face = root / "no_face.png"
            keep_face = root / "keep_face.png"

            module.flatten_head(
                source,
                no_face,
                face_box=(120, 60, 280, 200),
                face_original_weight=0.0,
            )
            module.flatten_head(
                source,
                keep_face,
                face_box=(120, 60, 280, 200),
                face_original_weight=0.7,
            )

            original = np.asarray(image, dtype=np.int16)
            no_face_pixels = np.asarray(Image.open(no_face), dtype=np.int16)
            keep_face_pixels = np.asarray(Image.open(keep_face), dtype=np.int16)
            face = (slice(105, 135), slice(175, 225))
            no_face_error = np.abs(original[face] - no_face_pixels[face]).mean()
            keep_face_error = np.abs(original[face] - keep_face_pixels[face]).mean()

        self.assertLess(keep_face_error, no_face_error)

    def test_flatten_rejects_invalid_face_weight(self) -> None:
        with self.assertRaisesRegex(ValueError, "face_original_weight"):
            module.build_face_mask(
                (100, 100),
                (10, 10, 90, 90),
                feather=0.3,
                original_weight=1.5,
            )

    def test_run_postprocess_writes_each_source_once(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "heads"
            source.mkdir()
            Image.new("RGB", (1792, 1024), (80, 65, 52)).save(
                source / "first.png"
            )
            output = root / "out"

            report = module.run_postprocess(
                source,
                output,
                detector=lambda path: (600, 200, 1100, 800),
                face_original_weight=0.5,
            )

            self.assertTrue((output / "first.png").is_file())
            self.assertEqual(report["count"], 1)

    def test_flatten_head_honors_requested_palette_size(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            output = root / "output.png"
            Image.fromarray(
                np.random.default_rng(7).integers(
                    0,
                    256,
                    size=(240, 400, 3),
                    dtype=np.uint8,
                )
            ).save(source)

            module.flatten_head(
                source,
                output,
                face_box=None,
                face_original_weight=0.0,
                colors=4,
            )

            with Image.open(output) as result:
                self.assertLessEqual(len(result.getcolors(maxcolors=256) or []), 4)

    def test_median_smoothing_reduces_fine_edge_density(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            output = root / "output.png"
            image = Image.new("RGB", (400, 240), (120, 90, 70))
            draw = ImageDraw.Draw(image)
            for offset in range(0, 400, 12):
                draw.line(
                    (offset, 0, offset + 240, 240),
                    fill=(15, 15, 15),
                    width=2,
                )
            image.save(source)

            module.flatten_head(
                source,
                output,
                face_box=None,
                face_original_weight=0.0,
                colors=8,
                median_kernel=7,
            )

            from scripts.audit_609_style_head_refinement import compute_style_metrics

            source_metrics = compute_style_metrics(source)
            output_metrics = compute_style_metrics(output)

        self.assertLess(
            output_metrics["edge_density"],
            source_metrics["edge_density"],
        )

    def test_edge_softening_reduces_post_quantization_edges(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            hard = root / "hard.png"
            soft = root / "soft.png"
            image = Image.new("RGB", (400, 240), (120, 90, 70))
            draw = ImageDraw.Draw(image)
            for offset in range(0, 400, 20):
                draw.rectangle(
                    (offset, 0, min(400, offset + 8), 240),
                    fill=(20, 20, 20),
                )
            image.save(source)
            module.flatten_head(
                source,
                hard,
                face_box=None,
                face_original_weight=0.0,
                colors=8,
                median_kernel=1,
            )
            module.flatten_head(
                source,
                soft,
                face_box=None,
                face_original_weight=0.0,
                colors=8,
                median_kernel=1,
                edge_soften=1.0,
            )

            from scripts.audit_609_style_head_refinement import compute_style_metrics

            hard_metrics = compute_style_metrics(hard)
            soft_metrics = compute_style_metrics(soft)

        self.assertLess(
            soft_metrics["laplacian_energy"],
            hard_metrics["laplacian_energy"],
        )

    def test_stronger_mean_shift_uses_fewer_color_clusters(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            light = root / "light.png"
            strong = root / "strong.png"
            image = Image.fromarray(
                np.random.default_rng(609).integers(
                    0,
                    256,
                    size=(240, 400, 3),
                    dtype=np.uint8,
                )
            )
            image.save(source)
            module.flatten_head(
                source,
                light,
                face_box=None,
                face_original_weight=0.0,
                colors=12,
                median_kernel=1,
                mean_shift_spatial=3,
                mean_shift_color=8,
            )
            module.flatten_head(
                source,
                strong,
                face_box=None,
                face_original_weight=0.0,
                colors=12,
                median_kernel=1,
                mean_shift_spatial=10,
                mean_shift_color=32,
            )

            from scripts.audit_609_style_head_refinement import compute_style_metrics

            light_metrics = compute_style_metrics(light)
            strong_metrics = compute_style_metrics(strong)

        self.assertLess(
            strong_metrics["distinct_colors"],
            light_metrics["distinct_colors"],
        )


if __name__ == "__main__":
    unittest.main()
