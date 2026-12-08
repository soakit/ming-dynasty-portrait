from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from scripts import build_1_608_style_postpass as module


def write_image(path: Path, color: tuple[int, int, int]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (32, 24), color).save(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CollectOneToSixOhEightHeadsTests(unittest.TestCase):
    def test_adaptive_postpass_uses_identity_detector_box(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source_dir = root / "source"
            source = source_dir / "target.png"
            write_image(source, (60, 50, 40))
            output_dir = root / "output"
            expected_box = (10, 20, 110, 220)
            captured_boxes: list[object] = []

            def fake_extract(
                path: Path,
                *_args: object,
                **_kwargs: object,
            ) -> dict[str, object]:
                embedding = [1.0, 0.0] if path == source else [0.9, 0.1]
                return {
                    "embedding": embedding,
                    "face_count": 1,
                    "detection": {"bbox": list(expected_box)},
                }

            def fake_flatten(
                _source: Path,
                destination: Path,
                *,
                face_box: object,
                **_kwargs: object,
            ) -> dict[str, object]:
                captured_boxes.append(face_box)
                destination.parent.mkdir(parents=True, exist_ok=True)
                Image.new("RGB", (1792, 1024), (40, 35, 30)).save(destination)
                return {}

            with mock.patch(
                "scripts.identity_qa.extract_identity_embedding",
                side_effect=fake_extract,
            ), mock.patch(
                "scripts.identity_qa._onnx_session",
                return_value=object(),
            ), mock.patch.object(
                module,
                "yunet_detector",
                return_value=lambda _path: None,
            ), mock.patch.object(
                module,
                "flatten_head",
                side_effect=fake_flatten,
            ), mock.patch(
                "scripts.audit_609_style_head_refinement.compute_style_metrics",
                return_value={
                    "flat_ratio": 0.8,
                    "edge_density": 0.04,
                    "palette_80": 6,
                },
            ), mock.patch(
                "scripts.audit_609_style_head_refinement.classify_style_metrics",
                return_value={"status": "accepted_for_review", "reasons": []},
            ):
                report = module.postprocess_adaptive_masters(
                    source_dir,
                    output_dir,
                    model_dir=root / "models",
                    min_identity=0.25,
                )

        self.assertEqual(report["count"], 1)
        self.assertTrue(captured_boxes)
        self.assertTrue(all(box == expected_box for box in captured_boxes))

    def test_collects_only_hash_matching_master(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            quarantine = root / "quarantine"
            wrong_dir = quarantine / "old"
            right_dir = quarantine / "new"
            wrong = wrong_dir / "zhu_yuanzhang_monk.png"
            right = right_dir / "zhu_yuanzhang_monk.png"
            write_image(wrong, (10, 20, 30))
            expected_hash = write_image(right, (80, 70, 60))
            metadata = {
                "images": [
                    {
                        "path": "assets/character_heads_1_608/zhu_yuanzhang_monk.png",
                        "sha256": expected_hash,
                    }
                ]
            }
            destination = root / "masters"

            report = module.collect_masters(
                metadata,
                search_roots=[quarantine],
                output_dir=destination,
            )

            copied = destination / "zhu_yuanzhang_monk.png"
            self.assertEqual(
                hashlib.sha256(copied.read_bytes()).hexdigest(),
                expected_hash,
            )
            self.assertEqual(report["count"], 1)
            self.assertEqual(report["missing"], [])

    def test_collect_fails_closed_when_hash_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            metadata = {
                "images": [
                    {
                        "path": "assets/character_heads_1_608/missing.png",
                        "sha256": "0" * 64,
                    }
                ]
            }

            with self.assertRaisesRegex(
                module.OneToSixOhEightPostpassError,
                "missing official head hashes",
            ):
                module.collect_masters(
                    metadata,
                    search_roots=[root],
                    output_dir=root / "out",
                )

    def test_postprocess_preserves_identity_manifest_and_writes_report(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            masters = root / "masters"
            source = masters / "zhu_yuanzhang_monk.png"
            write_image(source, (60, 50, 40))
            output = root / "output"

            report = module.postprocess_masters(
                masters,
                output,
                detector=lambda path: None,
                face_original_weight=0.5,
            )

            with Image.open(output / source.name) as image:
                self.assertEqual(image.size, (1792, 1024))
            self.assertEqual(report["count"], 1)
            self.assertEqual(report["records"][0]["base_name"], source.stem)

    def test_delivery_plan_groups_heads_by_episode_wave(self) -> None:
        bible = {
            "roles": {
                "zhu_yuanzhang": {
                    "display_name": "朱元璋",
                    "first_episode": 1,
                    "stages": {"monk": {}, "rebel": {}},
                },
                "zhang_jing": {
                    "display_name": "张经",
                    "first_episode": 580,
                    "stages": {"prime": {}},
                },
            }
        }
        style = {
            "metrics": {
                "zhu_yuanzhang_monk": {"flat_ratio": 0.8},
                "zhu_yuanzhang_rebel": {"flat_ratio": 0.8},
                "zhang_jing_prime": {"flat_ratio": 0.8},
            }
        }
        cross = {
            "cross_pairs": [
                {"first": "zhu_yuanzhang_rebel", "second": "zhang_jing_prime"}
            ],
            "stage_pairs": [],
            "errors": [],
        }

        plan = module.build_delivery_plan(
            bible,
            style_report=style,
            cross_report=cross,
        )

        self.assertEqual(plan["waves"]["1_74"], [
            "zhu_yuanzhang_monk",
            "zhu_yuanzhang_rebel",
        ])
        self.assertEqual(plan["waves"]["519_608"], ["zhang_jing_prime"])
        self.assertEqual(plan["rows"]["zhu_yuanzhang_rebel"]["identity_status"], "rejected")

    def test_contact_sheets_cover_every_head_once(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan = {
                "rows": {
                    "zhu_yuanzhang_monk": {
                        "base_name": "zhu_yuanzhang_monk",
                        "display_name": "朱元璋",
                        "role_id": "zhu_yuanzhang",
                        "stage_id": "monk",
                        "first_episode": 1,
                        "wave": "1_74",
                        "style_status": "accepted_for_review",
                        "identity_status": "accepted_for_review",
                    },
                    "zhang_jing_prime": {
                        "base_name": "zhang_jing_prime",
                        "display_name": "张经",
                        "role_id": "zhang_jing",
                        "stage_id": "prime",
                        "first_episode": 580,
                        "wave": "519_608",
                        "style_status": "review_required",
                        "identity_status": "rejected",
                    },
                },
                "waves": {
                    "1_74": ["zhu_yuanzhang_monk"],
                    "75_190": [],
                    "191_338": [],
                    "339_518": [],
                    "519_608": ["zhang_jing_prime"],
                },
            }

            sheets = module.render_contact_sheets(
                plan,
                output_dir=root,
                image_loader=lambda base: Image.new("RGB", (160, 90), (40, 35, 30)),
            )

            names = [name for sheet in sheets for name in sheet["names"]]
            self.assertEqual(sorted(names), ["zhang_jing_prime", "zhu_yuanzhang_monk"])
            self.assertEqual(len(sheets), 2)

    def test_choose_variant_prefers_stronger_style_when_identity_is_safe(self) -> None:
        candidates = [
            {
                "variant": "balanced",
                "strength": 1,
                "face_count": 1,
                "identity_similarity": 0.90,
                "style_status": "review_required",
            },
            {
                "variant": "flat_a",
                "strength": 2,
                "face_count": 1,
                "identity_similarity": 0.72,
                "style_status": "accepted_for_review",
            },
            {
                "variant": "flat_b",
                "strength": 3,
                "face_count": 1,
                "identity_similarity": 0.55,
                "style_status": "accepted_for_review",
            },
        ]

        selected = module.choose_variant(candidates, min_identity=0.65)

        self.assertEqual(selected["variant"], "flat_a")

    def test_choose_variant_falls_back_to_source_when_all_trials_break_identity(
        self,
    ) -> None:
        selected = module.choose_variant(
            [
                {
                    "variant": "flat_b",
                    "strength": 3,
                    "face_count": 1,
                    "identity_similarity": 0.40,
                    "style_status": "accepted_for_review",
                }
            ],
            min_identity=0.65,
        )

        self.assertIsNone(selected)


if __name__ == "__main__":
    unittest.main()
