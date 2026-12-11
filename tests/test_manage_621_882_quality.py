from __future__ import annotations

import hashlib
import csv
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scripts import manage_621_882_quality as subject


def candidate(
    base_name: str,
    role_id: str,
    score: float,
    *,
    protected: bool = False,
    width: int = 1792,
    height: int = 1024,
    face_count: int = 1,
    hard_failures: list[str] | None = None,
    disqualifying_failures: list[str] | None = None,
    sha256: str | None = None,
    relative_path: str | None = None,
) -> dict[str, object]:
    return {
        "candidate_id": f"{base_name}-{score}",
        "base_name": base_name,
        "role_id": role_id,
        "stage_id": "prime",
        "kind": "head",
        "relative_path": (
            relative_path
            if relative_path is not None
            else f"productions/candidates/{base_name}-{score}.png"
        ),
        "sha256": sha256 if sha256 is not None else f"{score:064.0f}"[-64:],
        "protected": protected,
        "quality": {
            "score": score,
            "grade": "excellent" if score >= 75 else "good",
            "measurements": {
                "width": width,
                "height": height,
                "face_count": face_count,
            },
            "hard_failures": hard_failures or [],
            "disqualifying_failures": disqualifying_failures or [],
        },
    }


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def standard_image(path: Path, color: tuple[int, int, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (1792, 1024), color).save(path)


class QualityScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.repository_targets = subject.target_bases()

    def test_repository_scope_has_132_stages_and_128_roles(self) -> None:
        self.assertEqual(len(self.repository_targets), 132)
        self.assertEqual(
            len({item["role_id"] for item in self.repository_targets.values()}),
            128,
        )
        self.assertIn("xie_jin_prime", self.repository_targets)
        self.assertIn("jiajing_prime", self.repository_targets)

    def test_episode_range_can_be_narrowed_while_preserving_unique_stages(self) -> None:
        targets = subject.target_bases(episode_range=(621, 700))
        quality = json.loads(
            (
                subject.ROOT
                / "review"
                / "head_review"
                / "quality_621_882.json"
            ).read_text(encoding="utf-8-sig")
        )

        result = subject.assess_quality(
            {"rows": []},
            targets,
            episode_range=(621, 700),
        )

        self.assertEqual(result["episode_range"], [621, 700])
        self.assertEqual(result["target_count"], len(targets))
        self.assertLess(result["target_count"], 132)
        self.assertGreater(result["target_count"], 0)
        self.assertEqual(
            result["target_count"],
            len(
                {
                    base_name
                    for base_name, item in quality["coverage"].items()
                    if any(
                        621 <= int(episode) <= 700
                        for episode in item.get("appearances", [])
                    )
                }
            ),
        )

    def test_requires_three_candidates_at_or_above_70(self) -> None:
        targets = {
            "role_prime": {
                "base_name": "role_prime",
                "role_id": "role",
                "stage_id": "prime",
                "display_name": "Role",
                "stage_label": "prime",
                "first_episode": 621,
            }
        }
        report = {
            "rows": [
                candidate("role_prime", "role", 70),
                candidate("role_prime", "role", 80),
                candidate("role_prime", "role", 90),
                candidate("role_prime", "role", 69.9),
            ]
        }

        result = subject.assess_quality(report, targets)

        self.assertEqual(result["status"], "accepted")
        self.assertEqual(result["coverage"]["role_prime"]["qualified_count"], 3)
        self.assertEqual(result["low_candidate_count"], 1)

    def test_protected_low_quality_is_reported_but_not_cleared(self) -> None:
        targets = {
            "role_prime": {
                "base_name": "role_prime",
                "role_id": "role",
                "stage_id": "prime",
                "display_name": "Role",
                "stage_label": "prime",
                "first_episode": 621,
            }
        }
        report = {
            "rows": [
                candidate("role_prime", "role", 69, protected=True),
                candidate("role_prime", "role", 71),
            ]
        }

        result = subject.assess_quality(report, targets)

        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["protected_low_count"], 1)
        self.assertEqual(result["low_candidate_count"], 0)

    def test_strict_gate_requires_size_single_face_and_no_hard_failure(self) -> None:
        targets = {
            "role_prime": {
                "base_name": "role_prime",
                "role_id": "role",
                "stage_id": "prime",
                "display_name": "Role",
                "stage_label": "prime",
                "first_episode": 621,
            }
        }
        rows = [
            candidate("role_prime", "role", 99, hard_failures=["edge"]),
            candidate("role_prime", "role", 98, hard_failures=["flat"]),
            candidate("role_prime", "role", 97, hard_failures=["palette"]),
            candidate("role_prime", "role", 96, hard_failures=["identity"]),
            candidate("role_prime", "role", 95, face_count=2),
            candidate("role_prime", "role", 94, width=1312, height=736),
            candidate("role_prime", "role", 93, disqualifying_failures=["face"]),
            candidate("role_prime", "role", 80),
            candidate("role_prime", "role", 75),
        ]

        result = subject.assess_quality({"rows": rows}, targets)

        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["coverage"]["role_prime"]["qualified_count"], 2)
        self.assertEqual(result["low_candidate_count"], 7)
        rejected = {
            item["score"]: item["strict_failures"]
            for item in result["low_candidates"]
        }
        self.assertEqual(rejected[95], ["face_count_not_one"])
        self.assertEqual(rejected[94], ["image_size_not_1792x1024"])
        self.assertEqual(rejected[93], ["face"])

    def test_duplicate_hash_counts_once_per_stage(self) -> None:
        targets = {
            "role_prime": {
                "base_name": "role_prime",
                "role_id": "role",
                "stage_id": "prime",
                "display_name": "Role",
                "stage_label": "prime",
                "first_episode": 621,
            }
        }
        digest = "a" * 64
        report = {
            "rows": [
                candidate("role_prime", "role", 90, sha256=digest),
                candidate("role_prime", "role", 89, sha256=digest),
                candidate("role_prime", "role", 88),
                candidate("role_prime", "role", 87),
            ]
        }

        result = subject.assess_quality(report, targets)

        self.assertEqual(result["status"], "accepted")
        self.assertEqual(result["coverage"]["role_prime"]["qualified_count"], 3)
        self.assertEqual(result["low_candidate_count"], 1)
        self.assertEqual(
            result["low_candidates"][0]["strict_failures"],
            ["duplicate_sha256"],
        )

    def test_geometrically_warped_head_is_never_qualified(self) -> None:
        targets = {
            "role_prime": {
                "base_name": "role_prime",
                "role_id": "role",
                "stage_id": "prime",
                "display_name": "Role",
                "stage_label": "prime",
                "first_episode": 621,
            }
        }
        report = {
            "rows": [
                candidate(
                    "role_prime",
                    "role",
                    99,
                    relative_path=(
                        "productions/candidates/"
                        "role_prime__warp_broad_1234567890.png"
                    ),
                ),
                candidate("role_prime", "role", 80),
            ]
        }

        result = subject.assess_quality(report, targets)

        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["coverage"]["role_prime"]["qualified_count"], 1)
        self.assertEqual(
            result["low_candidates"][0]["strict_failures"],
            ["geometric_warp_not_allowed"],
        )

    def test_cleanup_dry_run_does_not_move_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "productions" / "candidates" / "low.png"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"low")
            assessment = {
                "low_candidates": [
                    {
                        "relative_path": "productions/candidates/low.png",
                        "score": 20,
                    }
                ]
            }

            result = subject.cleanup_low_quality(
                assessment,
                root=root,
                quarantine_root=root / "review" / "rejected",
                apply=False,
            )

            self.assertTrue(source.is_file())
            self.assertEqual(result["status"], "dry_run")
            self.assertEqual(result["candidates"][0]["action"], "would_quarantine")

    def test_quarantine_audit_links_moved_files_to_quality_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            relative = "productions/candidates/low.png"
            quarantined = root / "review" / "rejected" / relative
            quarantined.parent.mkdir(parents=True)
            quarantined.write_bytes(b"image")
            manifest = root / "quality.json"
            manifest.write_text(
                __import__("json").dumps(
                    {
                        "candidates": [
                            {
                                "relative_path": relative,
                                "sha256": "a" * 64,
                                "quality": {
                                    "score": 42,
                                    "grade": "weak",
                                    "measurements": {
                                        "width": 1792,
                                        "height": 1024,
                                        "face_count": 1,
                                    },
                                    "hard_failures": ["edge_density"],
                                    "disqualifying_failures": [],
                                },
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            result = subject.audit_quarantine(
                root=root,
                quarantine_root=root / "review" / "rejected",
                manifest_path=manifest,
            )

            self.assertEqual(result["status"], "accepted")
            self.assertEqual(result["candidate_count"], 1)
            self.assertEqual(result["candidates"][0]["score"], 42)

    def test_materializes_top_three_qualified_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate_dir = root / "productions" / "candidates"
            qualified = []
            for index, score in enumerate((95, 85, 75, 72), 1):
                path = candidate_dir / f"candidate_{index}.png"
                standard_image(path, (index, 20, 30))
                qualified.append(
                    {
                        "candidate_id": f"c{index}",
                        "relative_path": path.relative_to(root).as_posix(),
                        "sha256": sha256(path),
                        "score": score,
                        "width": 1792,
                        "height": 1024,
                        "face_count": 1,
                        "hard_failures": [],
                        "disqualifying_failures": [],
                    }
                )
            assessment = {
                "status": "accepted",
                "coverage": {
                    "role_prime": {
                        "display_name": "Role",
                        "stage_id": "prime",
                        "stage_label": "prime",
                        "first_episode": 621,
                        "appearances": [621],
                        "qualified": qualified,
                    }
                },
            }

            result = subject.materialize_top_three(
                assessment,
                root=root,
                selection_root=root / "selected",
                report_path=root / "reports" / "selection.json",
                preferred_sha256={
                    "role_prime": qualified[2]["sha256"],
                },
            )

            self.assertEqual(result["base_count"], 1)
            self.assertEqual(result["selected_count"], 3)
            self.assertEqual(len(list((root / "selected").glob("*.png"))), 3)
            self.assertEqual(result["minimum_score"], 75)
            selection_report = __import__("json").loads(
                (root / "reports" / "selection.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                selection_report["records"][0]["sha256"],
                qualified[2]["sha256"],
            )
            verification = subject.verify_selection(
                assessment,
                selection_report,
                root=root,
            )
            self.assertEqual(verification["status"], "accepted")
            self.assertEqual(verification["selected_count"], 3)
            self.assertEqual(verification["unique_sha256_count"], 3)
            sheets = subject.render_selection_contact_sheets(
                selection_report,
                root=root,
                output_dir=root / "review",
            )
            self.assertEqual(len(sheets), 1)
            self.assertTrue(Path(sheets[0]["path"]).is_file())

            template = root / "template.csv"
            template.write_text(
                "name,base_name,role_id,path,identity_reference,origin\n"
                "old,role_prime,role,old.png,reference.png,old\n",
                encoding="utf-8",
            )
            identity_manifest = root / "all_measurement.csv"
            manifest_result = subject.write_identity_measurement_manifest(
                selection_report,
                template,
                identity_manifest,
                root=root,
            )
            self.assertEqual(manifest_result["base_count"], 1)
            self.assertEqual(manifest_result["row_count"], 3)
            with identity_manifest.open(encoding="utf-8-sig", newline="") as handle:
                identity_rows = list(csv.DictReader(handle))
            self.assertEqual(len(identity_rows), 3)
            self.assertEqual(
                {row["identity_reference"] for row in identity_rows},
                {"reference.png"},
            )

    def test_materialization_requires_standard_size_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate_dir = root / "productions" / "candidates"
            qualified = []
            for index, (score, width, height) in enumerate(
                (
                    (99, 1312, 736),
                    (90, 1792, 1024),
                    (80, 1792, 1024),
                ),
                1,
            ):
                path = candidate_dir / f"candidate_{index}.png"
                if (width, height) == (1792, 1024):
                    standard_image(path, (index, 20, 30))
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    Image.new("RGB", (width, height), (index, 20, 30)).save(path)
                qualified.append(
                    {
                        "candidate_id": f"c{index}",
                        "relative_path": path.relative_to(root).as_posix(),
                        "sha256": sha256(path),
                        "score": score,
                        "width": width,
                        "height": height,
                        "face_count": 1,
                        "hard_failures": [],
                        "disqualifying_failures": [],
                    }
                )
            assessment = {
                "status": "accepted",
                "coverage": {
                    "role_prime": {
                        "display_name": "Role",
                        "stage_id": "prime",
                        "stage_label": "prime",
                        "first_episode": 621,
                        "appearances": [621],
                        "qualified": qualified,
                    }
                },
            }

            with self.assertRaisesRegex(ValueError, "three unique strict"):
                subject.materialize_top_three(
                    assessment,
                    root=root,
                    selection_root=root / "selected",
                    report_path=root / "reports" / "selection.json",
                )

    def test_materialization_uses_style_distance_for_remaining_two(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate_dir = root / "productions" / "candidates"
            scores = (95, 90, 85, 80, 75)
            styles = (
                (0.80, 0.030, 4, 60, 0.20),
                (0.55, 0.075, 18, 110, 0.62),
                (0.58, 0.070, 17, 102, 0.58),
                (0.79, 0.031, 4, 61, 0.21),
                (0.81, 0.029, 4, 59, 0.19),
            )
            qualified = []
            style_rows = []
            for index, (score, style) in enumerate(
                zip(scores, styles, strict=True),
                1,
            ):
                path = candidate_dir / f"candidate_{index}.png"
                standard_image(path, (index * 20, 20, 30))
                digest = sha256(path)
                qualified.append(
                    {
                        "candidate_id": f"c{index}",
                        "relative_path": path.relative_to(root).as_posix(),
                        "sha256": digest,
                        "score": score,
                        "width": 1792,
                        "height": 1024,
                        "face_count": 1,
                        "hard_failures": [],
                        "disqualifying_failures": [],
                    }
                )
                style_rows.append(
                    {
                        "sha256": digest,
                        "style_metrics": {
                            "flat_ratio": style[0],
                            "edge_density": style[1],
                            "palette_80": style[2],
                            "mean_luma": style[3],
                            "mean_saturation": style[4],
                        },
                    }
                )
            style_path = root / "reports" / "styles.json"
            style_path.parent.mkdir(parents=True)
            style_path.write_text(
                __import__("json").dumps(style_rows),
                encoding="utf-8",
            )
            assessment = {
                "status": "accepted",
                "coverage": {
                    "role_prime": {
                        "display_name": "Role",
                        "stage_id": "prime",
                        "stage_label": "prime",
                        "first_episode": 621,
                        "appearances": [621],
                        "qualified": qualified,
                    }
                },
            }

            result = subject.materialize_top_three(
                assessment,
                root=root,
                selection_root=root / "selected",
                report_path=root / "reports" / "selection.json",
                preferred_sha256={
                    "role_prime": qualified[0]["sha256"],
                },
                style_measurements=style_path,
            )

            selection = __import__("json").loads(
                (root / "reports" / "selection.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(
                [record["score"] for record in selection["records"]],
                [95, 80, 75],
            )
            self.assertEqual(result["selected_count"], 3)
            self.assertTrue(
                all(
                    record["style_distance_to_anchor"] is not None
                    for record in selection["records"]
                )
            )

    def test_style_index_reads_candidate_quality_report_rows(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "candidate_quality_report.json"
            path.write_text(
                __import__("json").dumps(
                    {
                        "rows": [
                            {
                                "sha256": "a" * 64,
                                "quality": {
                                    "measurements": {
                                        "flat_ratio": 0.8,
                                        "edge_density": 0.03,
                                        "palette_80": 4,
                                    }
                                },
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            index = subject._load_style_metrics_index(path)

            self.assertEqual(index["a" * 64]["flat_ratio"], 0.8)
            self.assertEqual(index["a" * 64]["palette_80"], 4)

    def test_candidate_path_filter_restricts_a_base_before_style_selection(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate_dir = root / "productions" / "candidates"
            qualified = []
            styles = []
            for index in range(1, 6):
                path = candidate_dir / f"role_prime__variant_{index}.png"
                standard_image(path, (index * 20, 20, 30))
                digest = sha256(path)
                qualified.append(
                    {
                        "candidate_id": f"c{index}",
                        "relative_path": path.relative_to(root).as_posix(),
                        "sha256": digest,
                        "score": 100 - index,
                        "width": 1792,
                        "height": 1024,
                        "face_count": 1,
                        "hard_failures": [],
                        "disqualifying_failures": [],
                    }
                )
                styles.append(
                    {
                        "sha256": digest,
                        "style_metrics": {
                            "flat_ratio": 0.80,
                            "edge_density": 0.03,
                            "palette_80": index,
                            "mean_luma": 60,
                            "mean_saturation": 0.20,
                        },
                    }
                )
            style_path = root / "styles.json"
            style_path.write_text(json.dumps(styles), encoding="utf-8")
            assessment = {
                "status": "accepted",
                "coverage": {
                    "role_prime": {
                        "display_name": "Role",
                        "stage_id": "prime",
                        "stage_label": "prime",
                        "first_episode": 621,
                        "appearances": [621],
                        "qualified": qualified,
                    }
                },
            }

            subject.materialize_top_three(
                assessment,
                root=root,
                selection_root=root / "selected",
                report_path=root / "selection.json",
                style_measurements=style_path,
                candidate_path_filters={
                    "role_prime": ("variant_3", "variant_4", "variant_5"),
                },
            )

            selection = json.loads(
                (root / "selection.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                {
                    Path(record["source_path"]).stem
                    for record in selection["records"]
                },
                {
                    "role_prime__variant_3",
                    "role_prime__variant_4",
                    "role_prime__variant_5",
                },
            )

    def test_selection_verifier_rejects_tampered_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate_dir = root / "productions" / "candidates"
            qualified = []
            for index, score in enumerate((95, 90, 85), 1):
                path = candidate_dir / f"candidate_{index}.png"
                standard_image(path, (index, 20, 30))
                qualified.append(
                    {
                        "candidate_id": f"c{index}",
                        "relative_path": path.relative_to(root).as_posix(),
                        "sha256": sha256(path),
                        "score": score,
                        "width": 1792,
                        "height": 1024,
                        "face_count": 1,
                        "hard_failures": [],
                        "disqualifying_failures": [],
                    }
                )
            assessment = {
                "status": "accepted",
                "target_count": 1,
                "minimum_candidates": 3,
                "coverage": {
                    "role_prime": {
                        "display_name": "Role",
                        "stage_id": "prime",
                        "stage_label": "prime",
                        "first_episode": 621,
                        "appearances": [621],
                        "qualified": qualified,
                    }
                },
            }
            selection = subject.materialize_top_three(
                assessment,
                root=root,
                selection_root=root / "selected",
                report_path=root / "reports" / "selection.json",
            )
            self.assertEqual(selection["selected_count"], 3)
            selected_file = next((root / "selected").glob("*.png"))
            selected_file.write_bytes(b"tampered")
            report = __import__("json").loads(
                (root / "reports" / "selection.json").read_text(encoding="utf-8")
            )

            verification = subject.verify_selection(
                assessment,
                report,
                root=root,
            )

            self.assertEqual(verification["status"], "rejected")
            self.assertIn(
                "sha256_mismatch",
                {item["reason"] for item in verification["issues"]},
            )

    def test_qualified_identity_manifest_includes_every_strict_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            template = root / "template.csv"
            template.write_text(
                "name,base_name,role_id,path,identity_reference,origin\n"
                "old,role_prime,role,old.png,reference.png,old\n",
                encoding="utf-8",
            )
            assessment = {
                "coverage": {
                    "role_prime": {
                        "qualified": [
                            {
                                "relative_path": "a.png",
                                "sha256": "a" * 64,
                            },
                            {
                                "relative_path": "b.png",
                                "sha256": "b" * 64,
                            },
                        ]
                    }
                }
            }
            output = root / "qualified.csv"

            result = subject.write_qualified_identity_manifest(
                assessment,
                template,
                output,
                root=root,
            )

            self.assertEqual(result["row_count"], 2)
            with output.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(
                {row["name"] for row in rows},
                {
                    "role_prime__qualified_aaaaaaaaaaaa",
                    "role_prime__qualified_bbbbbbbbbbbb",
                },
            )

    def test_materialization_rejects_duplicate_hashes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate_dir = root / "productions" / "candidates"
            qualified = []
            digest = "b" * 64
            for index, score in enumerate((95, 90, 85), 1):
                path = candidate_dir / f"candidate_{index}.png"
                standard_image(path, (index, 20, 30))
                qualified.append(
                    {
                        "candidate_id": f"c{index}",
                        "relative_path": path.relative_to(root).as_posix(),
                        "sha256": digest,
                        "score": score,
                        "width": 1792,
                        "height": 1024,
                        "face_count": 1,
                        "hard_failures": [],
                        "disqualifying_failures": [],
                    }
                )
            assessment = {
                "status": "accepted",
                "coverage": {
                    "role_prime": {
                        "display_name": "Role",
                        "stage_id": "prime",
                        "stage_label": "prime",
                        "first_episode": 621,
                        "appearances": [621],
                        "qualified": qualified,
                    }
                },
            }

            with self.assertRaisesRegex(ValueError, "three unique strict"):
                subject.materialize_top_three(
                    assessment,
                    root=root,
                    selection_root=root / "selected",
                    report_path=root / "reports" / "selection.json",
                )


if __name__ == "__main__":
    unittest.main()
