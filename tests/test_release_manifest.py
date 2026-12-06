from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from PIL import Image

from scripts import release_manifest as module


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPOSITORY_ROOT / "scripts" / "release_manifest.py"


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def write_png(path: Path, color: tuple[int, int, int]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 64), color).save(path)
    return file_sha256(path)


def run_cli(*args: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *(str(arg) for arg in args)],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def make_fixture(
    root: Path,
    *,
    second_role: bool = False,
) -> tuple[Path, Path, Path, Path, dict[str, Any]]:
    roles = {
        "yan_song": {
            "display_name": "严嵩",
            "stages": {"elder": {"label": "老年"}},
        }
    }
    if second_role:
        roles["zhang_cong"] = {
            "display_name": "张璁",
            "stages": {"elder": {"label": "老年"}},
        }
    bible = root / "character_refs" / "_character_bible.json"
    write_json(bible, {"schema_version": 1, "roles": roles})

    head_report = root / "reports" / "head_approval.json"
    figure_report = root / "reports" / "figure_approval.json"
    write_json(
        head_report,
        {
            "schema_version": 1,
            "status": "approved",
            "human_approval": {"approved": True, "approved_at": "2026-12-05"},
        },
    )
    write_json(
        figure_report,
        {
            "schema_version": 2,
            "status": "approved_installed",
            "human_approval": {"approved": True, "approved_at": "2026-12-05"},
        },
    )

    head = root / "assets" / "character_heads" / "yan_song_elder.png"
    figure = root / "assets" / "character_figures_v1" / "yan_song_elder.png"
    head_sha256 = write_png(head, (50, 60, 70))
    figure_sha256 = write_png(figure, (80, 70, 60))
    approvals = {
        "schema_version": 1,
        "approvals": [
            {
                "role_id": "yan_song",
                "stage_id": "elder",
                "kind": "head",
                "path": "assets/character_heads/yan_song_elder.png",
                "sha256": head_sha256,
                "approval_report": "reports/head_approval.json",
                "approval_report_sha256": file_sha256(head_report),
                "operator": "human-review",
                "reason": "Approved canonical identity head",
                "approved_at": "2026-12-05T00:00:00+08:00",
            },
            {
                "role_id": "yan_song",
                "stage_id": "elder",
                "kind": "figure",
                "path": "assets/character_figures_v1/yan_song_elder.png",
                "sha256": figure_sha256,
                "approval_report": "reports/figure_approval.json",
                "approval_report_sha256": file_sha256(figure_report),
                "operator": "human-review",
                "reason": "Approved canonical full-body figure",
                "approved_at": "2026-12-05T00:00:00+08:00",
            },
        ],
    }
    approvals_path = root / "character_refs" / "_release_approvals.json"
    write_json(approvals_path, approvals)
    return bible, approvals_path, head, figure, approvals


class ReleaseManifestCliTests(unittest.TestCase):
    def test_cli_help_lists_build_and_validate(self) -> None:
        result = run_cli("--help")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("build", result.stdout)
        self.assertIn("validate", result.stdout)

    def test_build_writes_portable_hash_bound_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bible, approvals, _, _, _ = make_fixture(root)
            manifest = root / "character_refs" / "_release_manifest.json"
            report = root / "character_refs" / "_release_manifest_report.json"

            result = run_cli(
                "build",
                "--root",
                root,
                "--bible",
                bible,
                "--approvals",
                approvals,
                "--output",
                manifest,
                "--report",
                report,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            value = json.loads(manifest.read_text(encoding="utf-8"))
            summary = json.loads(report.read_text(encoding="utf-8"))
            self.assertTrue(value["ready_for_release"])
            self.assertEqual(len(value["assets"]), 2)
            self.assertEqual(
                {(item["role_id"], item["stage_id"], item["kind"]) for item in value["assets"]},
                {
                    ("yan_song", "elder", "head"),
                    ("yan_song", "elder", "figure"),
                },
            )
            self.assertTrue(
                all(not Path(item["path"]).is_absolute() for item in value["assets"])
            )
            self.assertEqual(summary["approved_count"], 2)
            self.assertEqual(summary["missing"], [])

    def test_build_rejects_tampered_asset_before_writing_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bible, approvals, head, _, _ = make_fixture(root)
            write_png(head, (1, 2, 3))
            manifest = root / "character_refs" / "_release_manifest.json"
            report = root / "character_refs" / "_release_manifest_report.json"

            result = run_cli(
                "build",
                "--root",
                root,
                "--bible",
                bible,
                "--approvals",
                approvals,
                "--output",
                manifest,
                "--report",
                report,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("SHA-256 mismatch", result.stderr)
            self.assertFalse(manifest.exists())
            self.assertFalse(report.exists())

    def test_build_rejects_asset_outside_formal_kind_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bible, approvals, _, _, value = make_fixture(root)
            candidate = root / "generated" / "candidates" / "yan_song_elder.png"
            candidate_sha256 = write_png(candidate, (90, 20, 10))
            value["approvals"][0]["path"] = "generated/candidates/yan_song_elder.png"
            value["approvals"][0]["sha256"] = candidate_sha256
            write_json(approvals, value)

            result = run_cli(
                "build",
                "--root",
                root,
                "--bible",
                bible,
                "--approvals",
                approvals,
                "--output",
                root / "manifest.json",
                "--report",
                root / "report.json",
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("not under assets/character_heads", result.stderr)

    def test_build_marks_missing_bible_assets_not_ready_and_validate_enforces_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bible, approvals, _, _, _ = make_fixture(root, second_role=True)
            manifest = root / "character_refs" / "_release_manifest.json"
            report = root / "character_refs" / "_release_manifest_report.json"

            build = run_cli(
                "build",
                "--root",
                root,
                "--bible",
                bible,
                "--approvals",
                approvals,
                "--output",
                manifest,
                "--report",
                report,
            )

            self.assertEqual(build.returncode, 0, build.stderr)
            value = json.loads(manifest.read_text(encoding="utf-8"))
            summary = json.loads(report.read_text(encoding="utf-8"))
            self.assertFalse(value["ready_for_release"])
            self.assertEqual(
                set(summary["missing"]),
                {
                    "primary:zhang_cong:elder:head",
                    "primary:zhang_cong:elder:figure",
                },
            )

            validate = run_cli(
                "validate",
                "--root",
                root,
                "--bible",
                bible,
                "--manifest",
                manifest,
                "--require-ready",
            )
            self.assertNotEqual(validate.returncode, 0)
            self.assertIn("release is not ready", validate.stderr)

    def test_validate_rejects_manifest_hash_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bible, approvals, _, _, _ = make_fixture(root)
            manifest = root / "character_refs" / "_release_manifest.json"
            report = root / "character_refs" / "_release_manifest_report.json"
            build = run_cli(
                "build",
                "--root",
                root,
                "--bible",
                bible,
                "--approvals",
                approvals,
                "--output",
                manifest,
                "--report",
                report,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            value = json.loads(manifest.read_text(encoding="utf-8"))
            value["assets"][0]["sha256"] = "0" * 64
            write_json(manifest, value)

            validate = run_cli(
                "validate",
                "--root",
                root,
                "--bible",
                bible,
                "--manifest",
                manifest,
            )

            self.assertNotEqual(validate.returncode, 0)
            self.assertIn("manifest SHA-256 mismatch", validate.stderr)

    def test_build_supports_multiple_libraries_with_distinct_asset_roots(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            primary_bible, approvals, _, _, value = make_fixture(root)
            pre_bible = root / "character_refs" / "_character_bible_1_608.json"
            write_json(
                pre_bible,
                {
                    "schema_version": 1,
                    "roles": {
                        "xu_da": {
                            "display_name": "徐达",
                            "stages": {"prime": {"label": "壮年"}},
                        }
                    },
                },
            )
            pre_head = (
                root
                / "assets"
                / "character_heads_1_608"
                / "xu_da_prime.png"
            )
            pre_figure = (
                root
                / "assets"
                / "character_figures_v1_1_608"
                / "xu_da_prime.png"
            )
            head_sha256 = write_png(pre_head, (20, 40, 60))
            figure_sha256 = write_png(pre_figure, (60, 40, 20))
            for entry in value["approvals"]:
                entry["library_id"] = "609_882"
            head_report = root / "reports" / "head_approval.json"
            figure_report = root / "reports" / "figure_approval.json"
            value["approvals"].extend(
                [
                    {
                        "library_id": "1_608",
                        "role_id": "xu_da",
                        "stage_id": "prime",
                        "kind": "head",
                        "path": "assets/character_heads_1_608/xu_da_prime.png",
                        "sha256": head_sha256,
                        "approval_report": "reports/head_approval.json",
                        "approval_report_sha256": file_sha256(head_report),
                        "operator": "human-review",
                        "reason": "Approved 1-608 canonical identity head",
                        "approved_at": "2026-12-05T00:00:00+08:00",
                    },
                    {
                        "library_id": "1_608",
                        "role_id": "xu_da",
                        "stage_id": "prime",
                        "kind": "figure",
                        "path": "assets/character_figures_v1_1_608/xu_da_prime.png",
                        "sha256": figure_sha256,
                        "approval_report": "reports/figure_approval.json",
                        "approval_report_sha256": file_sha256(figure_report),
                        "operator": "human-review",
                        "reason": "Approved 1-608 canonical full-body figure",
                        "approved_at": "2026-12-05T00:00:00+08:00",
                    },
                ]
            )
            write_json(approvals, value)
            libraries = root / "character_refs" / "_release_libraries.json"
            write_json(
                libraries,
                {
                    "schema_version": 1,
                    "libraries": [
                        {
                            "library_id": "609_882",
                            "bible": "character_refs/_character_bible.json",
                            "head_root": "assets/character_heads",
                            "figure_root": "assets/character_figures_v1",
                        },
                        {
                            "library_id": "1_608",
                            "bible": "character_refs/_character_bible_1_608.json",
                            "head_root": "assets/character_heads_1_608",
                            "figure_root": "assets/character_figures_v1_1_608",
                        },
                    ],
                },
            )
            manifest = root / "character_refs" / "_release_manifest.json"
            report = root / "character_refs" / "_release_manifest_report.json"

            result = run_cli(
                "build",
                "--root",
                root,
                "--libraries",
                libraries,
                "--approvals",
                approvals,
                "--output",
                manifest,
                "--report",
                report,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            value = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertTrue(value["ready_for_release"])
            self.assertEqual(
                {item["library_id"] for item in value["assets"]},
                {"609_882", "1_608"},
            )
            self.assertEqual(
                {
                    item["path"]
                    for item in value["assets"]
                    if item["library_id"] == "1_608"
                },
                {
                    "assets/character_heads_1_608/xu_da_prime.png",
                    "assets/character_figures_v1_1_608/xu_da_prime.png",
                },
            )


class SelectionValidationTests(unittest.TestCase):
    def test_accepts_approved_subset_while_global_release_is_unready(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bible, approvals, _, _, _ = make_fixture(root, second_role=True)
            manifest = root / "character_refs" / "_release_manifest.json"
            report = root / "character_refs" / "_release_manifest_report.json"
            build = run_cli(
                "build",
                "--root",
                root,
                "--bible",
                bible,
                "--approvals",
                approvals,
                "--output",
                manifest,
                "--report",
                report,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            requirements = root / "requirements.json"
            write_json(
                requirements,
                {
                    "schema_version": 1,
                    "assets": [
                        {
                            "library_id": "primary",
                            "role_id": "yan_song",
                            "stage_id": "elder",
                            "kind": "head",
                        }
                    ],
                },
            )

            summary = module.validate_release_selection(
                root,
                None,
                manifest,
                requirements,
            )

        self.assertEqual(summary["status"], "accepted")
        self.assertEqual(summary["requested_count"], 1)
        self.assertFalse(summary["global_ready"])
        self.assertEqual(summary["missing"], [])

    def test_reports_every_missing_requested_key(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bible, approvals, _, _, _ = make_fixture(root, second_role=True)
            manifest = root / "character_refs" / "_release_manifest.json"
            report = root / "character_refs" / "_release_manifest_report.json"
            build = run_cli(
                "build",
                "--root",
                root,
                "--bible",
                bible,
                "--approvals",
                approvals,
                "--output",
                manifest,
                "--report",
                report,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            requirements = root / "requirements.json"
            write_json(
                requirements,
                {
                    "schema_version": 1,
                    "assets": [
                        {
                            "library_id": "primary",
                            "role_id": "yan_song",
                            "stage_id": "elder",
                            "kind": "head",
                        },
                        {
                            "library_id": "primary",
                            "role_id": "zhang_cong",
                            "stage_id": "elder",
                            "kind": "head",
                        },
                        {
                            "library_id": "primary",
                            "role_id": "zhang_cong",
                            "stage_id": "elder",
                            "kind": "figure",
                        },
                    ],
                },
            )

            summary = module.validate_release_selection(
                root,
                None,
                manifest,
                requirements,
            )

        self.assertEqual(summary["status"], "rejected")
        self.assertEqual(summary["requested_count"], 3)
        self.assertEqual(
            summary["missing"],
            [
                "primary:zhang_cong:elder:figure",
                "primary:zhang_cong:elder:head",
            ],
        )

    def test_rejects_duplicate_requirement_key(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            requirements = Path(directory) / "requirements.json"
            item = {
                "library_id": "primary",
                "role_id": "yan_song",
                "stage_id": "elder",
                "kind": "head",
            }
            write_json(
                requirements,
                {
                    "schema_version": 1,
                    "assets": [item, dict(item)],
                },
            )

            with self.assertRaisesRegex(
                module.ReleaseManifestError,
                "duplicate selection requirement",
            ):
                module.load_selection_requirements(requirements)

    def test_cli_writes_rejected_selection_report(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bible, approvals, _, _, _ = make_fixture(root, second_role=True)
            manifest = root / "character_refs" / "_release_manifest.json"
            release_report = root / "character_refs" / "_release_manifest_report.json"
            build = run_cli(
                "build",
                "--root",
                root,
                "--bible",
                bible,
                "--approvals",
                approvals,
                "--output",
                manifest,
                "--report",
                release_report,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            requirements = root / "requirements.json"
            write_json(
                requirements,
                {
                    "schema_version": 1,
                    "assets": [
                        {
                            "library_id": "primary",
                            "role_id": "zhang_cong",
                            "stage_id": "elder",
                            "kind": "head",
                        }
                    ],
                },
            )
            selection_report = root / "selection-report.json"

            result = run_cli(
                "validate-selection",
                "--root",
                root,
                "--manifest",
                manifest,
                "--requirements",
                requirements,
                "--report",
                selection_report,
            )

            self.assertEqual(result.returncode, 2)
            value = json.loads(selection_report.read_text(encoding="utf-8"))
            self.assertEqual(value["status"], "rejected")
            self.assertEqual(
                value["missing"],
                ["primary:zhang_cong:elder:head"],
            )


if __name__ == "__main__":
    unittest.main()
