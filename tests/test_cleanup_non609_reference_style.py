from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from scripts import cleanup_non609_reference_style as cleanup


class ScopeTests(unittest.TestCase):
    def test_scope_requires_reference_output_and_excludes_609(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bible_path = root / "bible.json"
            head_dir = root / "heads"
            figure_dir = root / "figures"
            reference_dir = root / "refs"
            head_dir.mkdir()
            figure_dir.mkdir()
            reference_dir.mkdir()
            reference = reference_dir / "ref.png"
            Image.new("RGB", (32, 32), "red").save(reference)
            Image.new("RGB", (32, 32), "red").save(head_dir / "keep_prime.png")
            Image.new("RGB", (32, 32), "red").save(figure_dir / "keep_prime.png")
            Image.new("RGB", (32, 32), "red").save(head_dir / "anchor_prime.png")
            bible_path.write_text(
                json.dumps(
                    {
                        "roles": {
                            "keep": {
                                "display_name": "保留",
                                "first_episode": 611,
                                "reference_file": str(reference),
                                "stages": {"prime": {}},
                            },
                            "anchor": {
                                "display_name": "基准",
                                "first_episode": 609,
                                "reference_file": str(reference),
                                "stages": {"prime": {}},
                            },
                            "missing_reference": {
                                "display_name": "缺参考",
                                "first_episode": 612,
                                "reference_file": "",
                                "stages": {"prime": {}},
                            },
                            "missing_output": {
                                "display_name": "缺产物",
                                "first_episode": 613,
                                "reference_file": str(reference),
                                "stages": {"prime": {}},
                            },
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            records = cleanup.collect_scope(
                [
                    cleanup.LibrarySpec(
                        library_id="test",
                        bible_path=bible_path,
                        head_dir=head_dir,
                        figure_dir=figure_dir,
                    )
                ],
                exclude_episode=609,
            )

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].role_id, "keep")
        self.assertEqual(records[0].head_path.name, "keep_prime.png")
        self.assertEqual(records[0].figure_path.name, "keep_prime.png")


class AssessmentTests(unittest.TestCase):
    def test_low_identity_is_quarantined(self) -> None:
        assessment = cleanup.classify_assessment(
            identity_similarity=0.29,
            style_similarity=0.90,
            reference_rank=1,
            face_count=1,
            face_area_ratio=0.10,
            min_identity_similarity=0.30,
            min_style_similarity=0.50,
            min_head_face_area_ratio=0.03,
        )

        self.assertEqual(assessment.status, "quarantine")
        self.assertIn("identity_similarity_below_threshold", assessment.reasons)

    def test_style_mismatch_is_quarantined_even_when_identity_is_high(self) -> None:
        assessment = cleanup.classify_assessment(
            identity_similarity=0.60,
            style_similarity=0.49,
            reference_rank=1,
            face_count=1,
            face_area_ratio=0.10,
            min_identity_similarity=0.30,
            min_style_similarity=0.50,
            min_head_face_area_ratio=0.03,
        )

        self.assertEqual(assessment.status, "quarantine")
        self.assertIn("style_similarity_below_threshold", assessment.reasons)

    def test_high_identity_and_matching_style_requires_review(self) -> None:
        assessment = cleanup.classify_assessment(
            identity_similarity=0.60,
            style_similarity=0.80,
            reference_rank=1,
            face_count=1,
            face_area_ratio=0.10,
            min_identity_similarity=0.30,
            min_style_similarity=0.50,
            min_head_face_area_ratio=0.03,
        )

        self.assertEqual(assessment.status, "review")
        self.assertEqual(assessment.reasons, ())

    def test_non_primary_reference_rank_is_quarantined(self) -> None:
        assessment = cleanup.classify_assessment(
            identity_similarity=0.60,
            style_similarity=0.80,
            reference_rank=2,
            face_count=1,
            face_area_ratio=0.10,
            min_identity_similarity=0.30,
            min_style_similarity=0.50,
            min_head_face_area_ratio=0.03,
        )

        self.assertEqual(assessment.status, "quarantine")
        self.assertIn("reference_not_top1", assessment.reasons)

    def test_unmeasurable_or_bad_composition_is_not_high_confidence(self) -> None:
        unmeasurable = cleanup.classify_assessment(
            identity_similarity=None,
            style_similarity=0.80,
            reference_rank=None,
            face_count=0,
            face_area_ratio=0.0,
            min_identity_similarity=0.30,
            min_style_similarity=0.50,
            min_head_face_area_ratio=0.03,
        )
        crowded = cleanup.classify_assessment(
            identity_similarity=0.60,
            style_similarity=0.80,
            reference_rank=1,
            face_count=2,
            face_area_ratio=0.10,
            min_identity_similarity=0.30,
            min_style_similarity=0.50,
            min_head_face_area_ratio=0.03,
        )
        tiny = cleanup.classify_assessment(
            identity_similarity=0.60,
            style_similarity=0.80,
            reference_rank=1,
            face_count=1,
            face_area_ratio=0.02,
            min_identity_similarity=0.30,
            min_style_similarity=0.50,
            min_head_face_area_ratio=0.03,
        )

        self.assertIn("identity_unmeasurable", unmeasurable.reasons)
        self.assertIn("expected_one_face_got_2", crowded.reasons)
        self.assertIn("head_face_area_below_threshold", tiny.reasons)


class StyleSignatureTests(unittest.TestCase):
    def test_style_similarity_prefers_matching_palette_and_edges(self) -> None:
        matching = Image.new("RGB", (160, 90), (155, 32, 24))
        far = Image.new("RGB", (160, 90), (235, 225, 190))
        baseline = cleanup.compute_style_signature(matching)

        matching_score = cleanup.style_similarity(
            cleanup.compute_style_signature(matching),
            [baseline],
        )
        far_score = cleanup.style_similarity(
            cleanup.compute_style_signature(far),
            [baseline],
        )

        self.assertGreater(matching_score, 0.99)
        self.assertLess(far_score, 0.50)


class ExtractionTests(unittest.TestCase):
    def test_single_character_image_uses_one_full_frame_detection_pass(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            image_path = Path(temporary) / "head.png"
            Image.new("RGB", (320, 180), "red").save(image_path)
            with mock.patch.object(
                cleanup.identity_qa,
                "_detect_faces_in_region",
                return_value=[],
            ) as detect_region:
                cleanup._extract_face(
                    image_path,
                    detector=mock.sentinel.detector,
                    recognizer=mock.sentinel.recognizer,
                    thresholds=cleanup.Thresholds(),
                )

        self.assertEqual(detect_region.call_count, 1)


class QuarantineTests(unittest.TestCase):
    def test_quarantine_move_preserves_bytes_and_removes_source(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_root = root / "assets"
            source = source_root / "heads" / "role_prime.png"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"test-image-bytes")
            quarantine_root = root / "quarantine"

            destination = cleanup.move_to_quarantine(
                source,
                source_root=source.parent,
                quarantine_root=quarantine_root,
                quarantine_prefix=Path("heads"),
            )

            self.assertFalse(source.exists())
            self.assertEqual(destination.read_bytes(), b"test-image-bytes")
            self.assertEqual(
                destination.relative_to(quarantine_root.resolve()).as_posix(),
                "heads/role_prime.png",
            )

    def test_execute_preserves_review_items_while_recording_moved_items(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_root = root / "assets"
            source_root.mkdir()
            review_path = source_root / "review.png"
            quarantine_path = source_root / "quarantine.png"
            review_path.write_bytes(b"review")
            quarantine_path.write_bytes(b"quarantine")
            review = cleanup.AssetAssessment(
                library_id="test",
                role_id="review",
                display_name="审核",
                first_episode=611,
                stage_id="prime",
                kind="head",
                path=review_path,
                identity_similarity=0.60,
                style_similarity=0.80,
                reference_rank=1,
                face_count=1,
                face_area_ratio=0.10,
                status="review",
                reasons=(),
                source_root=source_root,
            )
            rejected = cleanup.AssetAssessment(
                library_id="test",
                role_id="reject",
                display_name="隔离",
                first_episode=612,
                stage_id="prime",
                kind="head",
                path=quarantine_path,
                identity_similarity=0.10,
                style_similarity=0.80,
                reference_rank=20,
                face_count=1,
                face_area_ratio=0.10,
                status="quarantine",
                reasons=("identity_similarity_below_threshold",),
                source_root=source_root,
            )

            result = cleanup.apply_quarantine(
                [review, rejected],
                quarantine_root=root / "quarantine",
            )

            self.assertEqual([item.status for item in result], ["review", "quarantine"])
            self.assertTrue(result[0].path.is_file())
            self.assertFalse(result[1].path.exists())
            self.assertIsNotNone(result[1].quarantine_path)


class ReportTests(unittest.TestCase):
    def test_markdown_separates_review_and_quarantine_items(self) -> None:
        report = cleanup.CleanupReport(
            generated_at="2026-12-06T00:00:00+08:00",
            thresholds=cleanup.Thresholds(),
            records=(
                cleanup.AssetRecord(
                    library_id="test",
                    role_id="hai_rui",
                    display_name="海瑞",
                    first_episode=653,
                    stage_id="prime",
                    reference_path=Path("ref.png"),
                    head_path=Path("head.png"),
                    figure_path=Path("figure.png"),
                ),
            ),
            assessments=(
                cleanup.AssetAssessment(
                    library_id="test",
                    role_id="hai_rui",
                    display_name="海瑞",
                    first_episode=653,
                    stage_id="prime",
                    kind="head",
                    path=Path("head.png"),
                    identity_similarity=0.36,
                    style_similarity=0.81,
                    reference_rank=1,
                    face_count=1,
                    face_area_ratio=0.08,
                    status="review",
                    reasons=(),
                ),
                cleanup.AssetAssessment(
                    library_id="test",
                    role_id="wang_an",
                    display_name="王安",
                    first_episode=815,
                    stage_id="prime",
                    kind="head",
                    path=Path("wang_an.png"),
                    identity_similarity=0.05,
                    style_similarity=0.80,
                    reference_rank=18,
                    face_count=1,
                    face_area_ratio=0.08,
                    status="quarantine",
                    reasons=("identity_similarity_below_threshold",),
                ),
            ),
        )

        markdown = cleanup.render_markdown(report)

        self.assertIn("海瑞", markdown)
        self.assertIn("0.360", markdown)
        self.assertIn("王安", markdown)
        self.assertIn("identity_similarity_below_threshold", markdown)


if __name__ == "__main__":
    unittest.main()
