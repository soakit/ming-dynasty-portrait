from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

from scripts import audit_review_candidate_quality as quality


GOOD_STYLE = {
    "width": 1792,
    "height": 1024,
    "flat_ratio": 0.78,
    "edge_density": 0.052,
    "palette_80": 6,
}


class CandidateQualityTests(unittest.TestCase):
    def test_geometric_warp_is_a_hard_rejection(self) -> None:
        result = quality._apply_geometric_warp_gate(
            {
                "score": 97.0,
                "grade": "excellent",
                "hard_failures": [],
                "disqualifying_failures": [],
            },
            "productions/candidates/role_prime__warp_tall_123.png",
        )

        self.assertEqual(result["score"], 0.0)
        self.assertEqual(result["grade"], "reject")
        self.assertIn(
            "geometric_warp_not_allowed",
            result["disqualifying_failures"],
        )

    def test_candidate_identity_accepts_the_review_floor_detector_score(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "candidate.png"
            Image.new("RGB", (160, 180), "#202020").save(path, format="PNG")
            detection = SimpleNamespace(
                score=0.844876,
                bbox=(10.0, 20.0, 110.0, 130.0),
                landmarks=(
                    (30.0, 40.0),
                    (50.0, 40.0),
                    (40.0, 60.0),
                    (32.0, 75.0),
                    (48.0, 75.0),
                ),
            )
            aligned = SimpleNamespace(close=lambda: None)
            with (
                mock.patch.object(
                    quality.identity_qa,
                    "detect_faces",
                    return_value=[detection],
                ) as detect,
                mock.patch.object(
                    quality.identity_qa,
                    "align_face",
                    return_value=aligned,
                ),
                mock.patch.object(
                    quality.identity_qa,
                    "_sface_embedding",
                    return_value=[0.25, 0.5],
                ),
            ):
                result = quality._extract_candidate_identity(
                    path,
                    detector=object(),
                    recognizer=object(),
                )

        self.assertEqual(result["face_count"], 1)
        self.assertEqual(result["embedding"], [0.25, 0.5])
        self.assertEqual(detect.call_args.kwargs["score_threshold"], 0.80)

    def test_reference_candidates_prefer_the_stage_finalization(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            finalized = root / "assets/character_heads/role_prime.png"
            source = root / "review/head_review/finalized_heads/role_prime.png"
            master = (
                root
                / "productions/609_style_heads_1_608_20261207/"
                "masters_1344x768/role_prime.png"
            )
            role_reference = root / "character_refs/role_reference.jpg"
            for path in (finalized, source, master, role_reference):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"image")

            references = quality._reference_candidates(
                root,
                role={
                    "reference": {
                        "kind": "image",
                        "relative_path": "character_refs/role_reference.jpg",
                    }
                },
                stage={"base_name": "role_prime"},
                existing={
                    "finalized_path": "assets/character_heads/role_prime.png",
                    "source_path": "review/head_review/finalized_heads/role_prime.png",
                },
            )

        self.assertEqual(
            references[:3],
            [finalized.resolve(), source.resolve(), master.resolve()],
        )

    def test_unverified_role_reference_is_not_used_as_identity_truth(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            reference = root / "character_refs/unverified.jpg"
            reference.parent.mkdir(parents=True)
            reference.write_bytes(b"image")

            references = quality._reference_candidates(
                root,
                role={
                    "reference": {
                        "kind": "image",
                        "relative_path": "character_refs/unverified.jpg",
                        "status": "unverified-source-metadata",
                    }
                },
                stage={"base_name": "role_prime"},
                existing=None,
            )

        self.assertNotIn(reference.resolve(), references)

    def test_style_reference_never_falls_back_to_historical_identity_source(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            style_board = root / "assets/style/609_final_style_board_no_face.png"
            historical = root / "character_refs/history.png"
            style_board.parent.mkdir(parents=True)
            historical.parent.mkdir(parents=True)
            style_board.write_bytes(b"style")
            historical.write_bytes(b"history")

            result = quality._style_reference_path(
                root,
                base_name="role_prime",
                finalized_path="",
            )

        self.assertEqual(result, str(style_board.resolve()))
        self.assertNotEqual(result, str(historical.resolve()))

    def test_style_alignment_detects_an_out_of_distribution_palette_and_flatness(
        self,
    ) -> None:
        reference = {
            "flat_ratio": 0.85,
            "edge_density": 0.03,
            "palette_80": 4,
        }
        matching = quality._style_alignment(reference, reference)
        mismatching = quality._style_alignment(
            {
                "flat_ratio": 0.61,
                "edge_density": 0.08,
                "palette_80": 20,
            },
            reference,
        )

        self.assertAlmostEqual(matching, 1.0)
        self.assertLess(mismatching, 0.25)

    def test_style_outside_positive_envelope_cannot_score_as_excellent(self) -> None:
        result = quality._quality_payload(
            kind="head",
            face_count=1,
            detection_score=0.95,
            face_area=180_000,
            identity_similarity=0.9,
            identity_reference="reference.png",
            style_metrics={
                **GOOD_STYLE,
                "flat_ratio": 0.61,
                "edge_density": 0.08,
                "palette_80": 20,
            },
            style_reference_metrics={
                "flat_ratio": 0.85,
                "edge_density": 0.03,
                "palette_80": 4,
            },
        )

        self.assertLess(result["score"], 60)
        self.assertEqual(result["grade"], "reject")
        self.assertIn("style_outside_positive_envelope", result["hard_failures"])
        self.assertLess(result["measurements"]["style_alignment"], 0.25)

    def test_scores_identity_style_and_face_with_transparent_components(self) -> None:
        result = quality._quality_payload(
            kind="head",
            face_count=1,
            detection_score=0.93,
            face_area=18_000,
            identity_similarity=0.64,
            identity_reference="reference.png",
            style_metrics=GOOD_STYLE,
        )

        self.assertEqual(result["grade"], "excellent")
        self.assertEqual(result["score_basis"], "identity_style_face")
        self.assertGreaterEqual(result["components"]["identity"], 75)
        self.assertGreaterEqual(result["components"]["style"], 75)
        self.assertGreaterEqual(result["components"]["face"], 75)
        self.assertEqual(result["hard_failures"], [])

    def test_marks_clear_face_identity_and_style_failures_for_pruning(self) -> None:
        result = quality._quality_payload(
            kind="head",
            face_count=2,
            detection_score=0.62,
            face_area=1_200,
            identity_similarity=0.08,
            identity_reference="reference.png",
            style_metrics={
                **GOOD_STYLE,
                "flat_ratio": 0.31,
                "edge_density": 0.19,
                "palette_80": 42,
            },
        )

        self.assertEqual(result["grade"], "reject")
        self.assertEqual(
            set(result["hard_failures"]),
            {
                "face_count_not_one",
                "face_area_below_floor",
                "identity_below_positive_floor",
                "flat_ratio_below_positive_floor",
                "edge_density_above_positive_ceiling",
                "palette_80_above_positive_ceiling",
            },
        )

    def test_uses_style_and_face_basis_when_no_identity_face_exists(self) -> None:
        result = quality._quality_payload(
            kind="head",
            face_count=1,
            detection_score=0.88,
            face_area=14_000,
            identity_similarity=None,
            identity_reference="",
            style_metrics=GOOD_STYLE,
        )

        self.assertEqual(result["score_basis"], "style_face")
        self.assertIsNone(result["components"]["identity"])
        self.assertGreater(result["score"], 70)

    def test_supports_explicit_style_only_scoring(self) -> None:
        result = quality._quality_payload(
            kind="head",
            face_count=0,
            detection_score=0.0,
            face_area=0,
            identity_similarity=None,
            identity_reference="",
            style_metrics=GOOD_STYLE,
            face_measured=False,
        )

        self.assertEqual(result["score_basis"], "style_only")
        self.assertIsNone(result["components"]["face"])
        self.assertNotIn("face_count_not_one", result["hard_failures"])
        self.assertNotIn("face_area_below_floor", result["hard_failures"])

    def test_missing_required_identity_cannot_receive_an_excellent_score(self) -> None:
        result = quality._quality_payload(
            kind="head",
            face_count=1,
            detection_score=0.95,
            face_area=180_000,
            identity_similarity=None,
            identity_reference="",
            style_metrics=GOOD_STYLE,
            identity_required=True,
        )

        self.assertEqual(result["score"], 0.0)
        self.assertEqual(result["grade"], "reject")
        self.assertIn("identity_unmeasurable", result["hard_failures"])
        self.assertIn("identity_unmeasurable", result["disqualifying_failures"])

    def test_unmeasured_face_cannot_receive_an_excellent_score(self) -> None:
        result = quality._quality_payload(
            kind="head",
            face_count=0,
            detection_score=0.0,
            face_area=0,
            identity_similarity=0.8,
            identity_reference="reference.png",
            style_metrics=GOOD_STYLE,
            face_measured=False,
            identity_required=True,
        )

        self.assertEqual(result["score"], 0.0)
        self.assertEqual(result["grade"], "reject")
        self.assertIn("face_unmeasurable", result["hard_failures"])
        self.assertIn("face_unmeasurable", result["disqualifying_failures"])

    def test_unmeasurable_reference_uses_style_face_basis(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            candidate = root / "candidate.png"
            reference = root / "reference.png"
            candidate.write_bytes(b"candidate")
            reference.write_bytes(b"reference")
            jobs = [
                {
                    "kind": "head",
                    "relative_path": "candidate.png",
                    "sha256": "candidate",
                    "reference_paths": [str(reference)],
                }
            ]

            def extractor(path: Path) -> dict[str, object]:
                if path.name == "reference.png":
                    raise ValueError("reference has no measurable face")
                return {
                    "face_count": 1,
                    "embedding": [1.0, 0.0],
                    "detection": {
                        "score": 0.95,
                        "bbox": [100, 100, 400, 500],
                    },
                }

            rows = quality._measure_batch(
                jobs,
                str(root),
                str(root / "models"),
                parallelism=1,
                extractor=extractor,
                style_reader=lambda _: dict(GOOD_STYLE),
            )

        self.assertEqual(rows[0]["quality"]["score_basis"], "style_face")
        self.assertGreaterEqual(rows[0]["quality"]["score"], 70)
        self.assertNotIn(
            "identity_unmeasurable",
            rows[0]["quality"]["disqualifying_failures"],
        )

    def test_nonstandard_size_is_a_warning_not_an_automatic_deletion(self) -> None:
        result = quality._quality_payload(
            kind="head",
            face_count=1,
            detection_score=0.95,
            face_area=180_000,
            identity_similarity=0.70,
            identity_reference="reference.png",
            style_metrics={
                **GOOD_STYLE,
                "width": 1024,
                "height": 1024,
            },
        )

        self.assertEqual(result["warnings"], ["image_size_not_1792x1024"])
        self.assertEqual(result["disqualifying_failures"], [])
        self.assertNotEqual(result["grade"], "reject")

    def test_uses_vertical_figure_profile_without_head_size_rejection(self) -> None:
        result = quality._quality_payload(
            kind="figure",
            face_count=1,
            detection_score=0.90,
            face_area=900,
            identity_similarity=0.55,
            identity_reference="head-master.png",
            style_metrics={
                "width": 736,
                "height": 1312,
                "flat_ratio": 0.61,
                "edge_density": 0.069,
                "palette_80": 12,
            },
        )

        self.assertEqual(result["kind"], "figure")
        self.assertNotIn("image_size_not_1792x1024", result["hard_failures"])
        self.assertNotIn("face_area_below_floor", result["hard_failures"])

    def test_reuses_previous_scores_only_for_the_same_kind_path_and_hash(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "candidate_quality.json"
            path.write_text(
                json.dumps(
                    {
                        "candidates": [
                            {
                                "quality_version": quality.QUALITY_VERSION,
                                "kind": "figure",
                                "relative_path": "review/candidate.png",
                                "sha256": "abc",
                                "score": 73.5,
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            index = quality._previous_quality_index(path)

        self.assertIn("figure:review/candidate.png:abc", index)
        self.assertEqual(index["figure:review/candidate.png:abc"]["score"], 73.5)
        self.assertNotIn("head:review/candidate.png:abc", index)

    def test_does_not_reuse_scores_from_the_previous_quality_version(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "candidate_quality.json"
            path.write_text(
                json.dumps(
                    {
                        "candidates": [
                            {
                                "quality_version": quality.QUALITY_VERSION - 1,
                                "kind": "head",
                                "relative_path": "review/candidate.png",
                                "sha256": "abc",
                                "score": 73.5,
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            index = quality._previous_quality_index(path)

        self.assertEqual(index, {})

    def test_legacy_style_only_scores_are_not_reused(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "candidate_quality.json"
            path.write_text(
                json.dumps(
                    {
                        "candidates": [
                            {
                                "kind": "head",
                                "relative_path": "review/candidate.png",
                                "sha256": "abc",
                                "score": 94.2,
                                "score_basis": "style_only",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            index = quality._previous_quality_index(path)

        self.assertEqual(index, {})

    def test_measure_batch_uses_face_and_identity_measurements(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            candidate = root / "candidate.png"
            reference = root / "reference.png"
            candidate.write_bytes(b"candidate")
            reference.write_bytes(b"reference")

            def extractor(path: Path) -> dict[str, object]:
                return {
                    "embedding": [1.0, 0.0],
                    "face_count": 1,
                    "detection": {
                        "score": 0.93,
                        "bbox": [10.0, 10.0, 130.0, 150.0],
                    },
                }

            def style_reader(_: Path) -> dict[str, object]:
                return {
                    **GOOD_STYLE,
                    "width": 736,
                    "height": 1312,
                    "flat_ratio": 0.61,
                    "edge_density": 0.069,
                    "palette_80": 12,
                }

            records = quality._measure_batch(
                [
                    {
                        "kind": "figure",
                        "relative_path": "candidate.png",
                        "reference_paths": [str(reference)],
                    }
                ],
                str(root),
                str(root / "models"),
                extractor=extractor,
                style_reader=style_reader,
            )

        result = records[0]["quality"]
        self.assertEqual(result["score_basis"], "identity_style_face")
        self.assertAlmostEqual(
            result["measurements"]["identity_similarity"],
            1.0,
        )
        self.assertTrue(result["measurements"]["face_measured"])

    def test_reapplying_a_report_recognizes_already_quarantined_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            report_path = root / "review/head_review/candidate_quality_report.json"
            output_path = root / "review/head_review/candidate_quality.json"
            quarantined = (
                root
                / "review/head_review/rejected_candidates/"
                "candidate/rejected.png"
            )
            quarantined.parent.mkdir(parents=True)
            quarantined.write_bytes(b"image")
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(
                json.dumps(
                    {
                        "rows": [
                            {
                                "kind": "head",
                                "relative_path": "candidate/rejected.png",
                                "sha256": "abc",
                                "action": "quarantine_pending",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            output_path.write_text(
                json.dumps(
                    {
                        "candidates": [
                            {
                                "kind": "head",
                                "relative_path": "candidate/rejected.png",
                                "sha256": "abc",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            report = quality.apply_quality_report(
                root,
                report_path=Path("review/head_review/candidate_quality_report.json"),
                output=Path("review/head_review/candidate_quality.json"),
                quarantine_root=Path(
                    "review/head_review/rejected_candidates"
                ),
            )
            manifest = json.loads(output_path.read_text(encoding="utf-8"))

        self.assertEqual(report["status"], "applied")
        self.assertEqual(report["quarantined_count"], 1)
        self.assertEqual(report["already_quarantined_count"], 1)
        self.assertEqual(report["rows"][0]["action"], "quarantined")
        self.assertEqual(manifest["candidates"], [])

    def test_finalized_and_formal_paths_are_protected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "review/head_review/state").mkdir(parents=True)
            (root / "character_refs").mkdir(parents=True)
            (root / "review/head_review/state/finalizations.json").write_text(
                json.dumps(
                    {
                        "assets": {
                            "asset": {
                                "source_path": "candidate/kept.png",
                                "sha256": "abc",
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            (root / "character_refs/_release_approvals.json").write_text(
                json.dumps(
                    {
                        "approvals": [
                            {
                                "path": "assets/character_heads/final.png",
                                "sha256": "def",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            paths, hashes = quality._protected_assets(root)

        self.assertTrue(
            quality._is_protected(
                {"relative_path": "candidate/kept.png", "sha256": "abc"},
                protected_paths=paths,
                protected_hashes=hashes,
            )
        )
        self.assertTrue(
            quality._is_protected(
                {
                    "relative_path": "assets/character_heads/final.png",
                    "sha256": "def",
                },
                protected_paths=paths,
                protected_hashes=hashes,
            )
        )
        self.assertFalse(
            quality._is_protected(
                {
                    "relative_path": "candidate/rejected.png",
                    "sha256": "ghi",
                },
                protected_paths=paths,
                protected_hashes=hashes,
            )
        )


if __name__ == "__main__":
    unittest.main()
