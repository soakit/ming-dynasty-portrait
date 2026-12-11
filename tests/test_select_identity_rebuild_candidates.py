from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts import select_identity_rebuild_candidates as module


def record(
    name: str,
    base_name: str,
    role_id: str,
    embedding: list[float],
    *,
    identity: float = 0.4,
    face_count: int = 1,
    face_area: int = 50000,
    flat_ratio: float = 0.7,
    edge_density: float = 0.06,
    palette_80: int = 8,
) -> dict[str, object]:
    return {
        "name": name,
        "base_name": base_name,
        "role_id": role_id,
        "path": f"{name}.png",
        "sha256": name,
        "face_count": face_count,
        "face_area": face_area,
        "identity_similarity": identity,
        "embedding": embedding,
        "style_metrics": {
            "width": 1792,
            "height": 1024,
            "flat_ratio": flat_ratio,
            "edge_density": edge_density,
            "palette_80": palette_80,
        },
    }


class SelectIdentityRebuildCandidatesTests(unittest.TestCase):
    def test_default_detector_score_matches_fixed_identity_floor(self) -> None:
        self.assertEqual(module.DEFAULT_DETECTOR_SCORE, 0.85)

    def test_merge_candidate_manifests_writes_one_sorted_pool(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            source.write_bytes(b"source")
            first = root / "first.csv"
            second = root / "second.csv"
            first.write_text(
                "name,base_name,role_id,path,identity_reference,origin\n"
                f"b_prime__ainc,b_prime,b,{source},{source},baseline\n",
                encoding="utf-8-sig",
            )
            second.write_text(
                "name,base_name,role_id,path,identity_reference,origin\n"
                f"a_prime__new,a_prime,a,{source},{source},round1\n",
                encoding="utf-8-sig",
            )
            output = root / "combined_pool.csv"

            report = module.merge_candidate_manifests(
                (second, first),
                output=output,
            )
            with output.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))

        self.assertEqual(report["row_count"], 2)
        self.assertEqual(report["base_count"], 2)
        self.assertEqual([row["name"] for row in rows], ["a_prime__new", "b_prime__ainc"])
        self.assertEqual(rows[0]["origin"], "round1")
        self.assertEqual(rows[0]["identity_reference"], str(source))

    def test_merge_candidate_manifests_rejects_duplicate_names(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            source.write_bytes(b"source")
            manifest = root / "pool.csv"
            manifest.write_text(
                "name,base_name,role_id,path,identity_reference,origin\n"
                f"a_prime__x,a_prime,a,{source},{source},first\n"
                f"a_prime__x,a_prime,a,{source},{source},second\n",
                encoding="utf-8-sig",
            )

            with self.assertRaisesRegex(ValueError, "candidate names must be unique"):
                module.merge_candidate_manifests(
                    (manifest,),
                    output=root / "combined.csv",
                )

    def test_merge_candidate_manifests_deduplicates_identical_rows(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            source.write_bytes(b"source")
            first = root / "first.csv"
            second = root / "second.csv"
            content = (
                "name,base_name,role_id,path,identity_reference,origin\n"
                f"a_prime__x,a_prime,a,{source},{source},test\n"
            )
            first.write_text(content, encoding="utf-8-sig")
            second.write_text(content, encoding="utf-8-sig")
            output = root / "combined.csv"

            report = module.merge_candidate_manifests(
                (first, second),
                output=output,
            )

        self.assertEqual(report["row_count"], 1)
        self.assertEqual(report["base_count"], 1)

    def test_merge_candidate_manifests_rejects_role_changes_for_a_base(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            source.write_bytes(b"source")
            first = root / "first.csv"
            second = root / "second.csv"
            first.write_text(
                "name,base_name,role_id,path,identity_reference,origin\n"
                f"a_prime__x,a_prime,a,{source},{source},first\n",
                encoding="utf-8-sig",
            )
            second.write_text(
                "name,base_name,role_id,path,identity_reference,origin\n"
                f"a_prime__y,a_prime,other,{source},{source},second\n",
                encoding="utf-8-sig",
            )

            with self.assertRaisesRegex(ValueError, "inconsistent role"):
                module.merge_candidate_manifests(
                    (first, second),
                    output=root / "combined.csv",
                )

    def test_cli_merge_mode_writes_requested_pool(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            source.write_bytes(b"source")
            manifest = root / "candidates.csv"
            manifest.write_text(
                "name,base_name,role_id,path,identity_reference,origin\n"
                f"a_prime__x,a_prime,a,{source},{source},test\n",
                encoding="utf-8-sig",
            )
            output = root / "combined_pool.csv"

            exit_code = module.main(
                [
                    "--merge-manifest",
                    str(manifest),
                    "--merge-output",
                    str(output),
                ]
            )

            self.assertEqual(exit_code, 0)
            self.assertTrue(output.is_file())

    def test_selects_one_candidate_per_base_after_qualification(self) -> None:
        measurements = [
            record("a_prime__c1", "a_prime", "a", [1.0, 0.0]),
            record("a_prime__c2", "a_prime", "a", [0.8, 0.2], identity=0.5),
            record("b_prime__c1", "b_prime", "b", [0.0, 1.0]),
        ]

        report = module.select_measured_candidates(
            measurements,
            identity_floor=0.19,
            style_thresholds=module.DEFAULT_STYLE_THRESHOLDS,
            cross_threshold=0.55,
            stage_threshold=0.50,
            beam_width=32,
            min_face_area=1,
        )

        self.assertEqual(report["status"], "accepted")
        self.assertEqual(report["selected_count"], 2)
        self.assertEqual(report["cross_violations"], 0)
        self.assertEqual(report["group_issues"], [])

    def test_geometric_warp_candidate_is_never_selected(self) -> None:
        measurements = [
            record("a_prime__c1", "a_prime", "a", [1.0, 0.0]),
            record(
                "a_prime__warp_broad_1234567890",
                "a_prime",
                "a",
                [1.0, 0.0],
                identity=0.9,
            ),
        ]

        report = module.select_measured_candidates(
            measurements,
            identity_floor=0.19,
            style_thresholds=module.DEFAULT_STYLE_THRESHOLDS,
            cross_threshold=0.55,
            stage_threshold=0.50,
            beam_width=32,
            min_face_area=1,
        )

        self.assertEqual(report["status"], "accepted")
        self.assertEqual(report["selected"]["a_prime"]["name"], "a_prime__c1")
        self.assertEqual(
            report["rejected"]["a_prime"][0]["reasons"],
            ["geometric_warp_not_allowed"],
        )

    def test_milp_selects_a_feasible_combination(self) -> None:
        measurements = [
            record("a_prime__c1", "a_prime", "a", [1.0, 0.0]),
            record("b_prime__c1", "b_prime", "b", [0.0, 1.0]),
        ]

        report = module.select_measured_candidates_milp(
            measurements,
            expected_bases=("a_prime", "b_prime"),
            identity_floor=0.19,
            style_thresholds=module.DEFAULT_STYLE_THRESHOLDS,
            cross_threshold=0.55,
            stage_threshold=0.50,
            min_face_area=1,
            time_limit=10,
        )

        self.assertEqual(report["status"], "accepted")
        self.assertEqual(report["selected_count"], 2)
        self.assertEqual(report["solver_status"], 0)

    def test_milp_reports_complete_infeasibility(self) -> None:
        measurements = [
            record("a_prime__c1", "a_prime", "a", [1.0, 0.0]),
            record("a_prime__c2", "a_prime", "a", [0.7071, 0.7071]),
            record("b_prime__c1", "b_prime", "b", [1.0, 0.0]),
            record("b_prime__c2", "b_prime", "b", [0.7071, 0.7071]),
        ]

        report = module.select_measured_candidates_milp(
            measurements,
            expected_bases=("a_prime", "b_prime"),
            identity_floor=0.19,
            style_thresholds=module.DEFAULT_STYLE_THRESHOLDS,
            cross_threshold=0.55,
            stage_threshold=0.50,
            min_face_area=1,
            time_limit=10,
        )

        self.assertEqual(report["status"], "blocked_no_feasible_combination")
        self.assertEqual(report["solver_status"], 2)

    def test_rejects_a_base_when_all_candidates_fail_style_or_identity(self) -> None:
        measurements = [
            record("a_prime__c1", "a_prime", "a", [1.0, 0.0]),
            record(
                "b_prime__c1",
                "b_prime",
                "b",
                [0.0, 1.0],
                identity=0.1,
                flat_ratio=0.5,
            ),
        ]

        report = module.select_measured_candidates(
            measurements,
            identity_floor=0.19,
            style_thresholds=module.DEFAULT_STYLE_THRESHOLDS,
            cross_threshold=0.55,
            stage_threshold=0.50,
            beam_width=32,
            min_face_area=1,
        )

        self.assertEqual(report["status"], "blocked_no_qualified_candidate")
        self.assertEqual(report["unmet_bases"], ["b_prime"])
        self.assertEqual(
            report["rejected"]["b_prime"][0]["reasons"],
            ["identity_below_floor", "flat_ratio_below_floor"],
        )

    def test_rejects_candidate_with_wrong_image_size(self) -> None:
        measurements = [
            record("a_prime__c1", "a_prime", "a", [1.0, 0.0]),
            record("b_prime__c1", "b_prime", "b", [0.0, 1.0]),
        ]
        measurements[0]["style_metrics"]["width"] = 1344
        measurements[0]["style_metrics"]["height"] = 768

        report = module.select_measured_candidates(
            measurements,
            identity_floor=0.19,
            style_thresholds=module.DEFAULT_STYLE_THRESHOLDS,
            cross_threshold=0.55,
            stage_threshold=0.50,
            beam_width=32,
            min_face_area=1,
        )

        self.assertEqual(report["status"], "blocked_no_qualified_candidate")
        self.assertEqual(report["unmet_bases"], ["a_prime"])
        self.assertIn(
            "image_size_not_1792x1024",
            report["rejected"]["a_prime"][0]["reasons"],
        )

    def test_rejects_candidate_with_small_face_area(self) -> None:
        measurements = [
            record("a_prime__c1", "a_prime", "a", [1.0, 0.0], face_area=100),
            record("b_prime__c1", "b_prime", "b", [0.0, 1.0]),
        ]

        report = module.select_measured_candidates(
            measurements,
            expected_bases=("a_prime", "b_prime"),
            identity_floor=0.19,
            style_thresholds=module.DEFAULT_STYLE_THRESHOLDS,
            cross_threshold=0.55,
            stage_threshold=0.50,
            beam_width=32,
            min_face_area=4096,
        )

        self.assertEqual(report["status"], "blocked_no_qualified_candidate")
        self.assertEqual(report["unmet_bases"], ["a_prime"])
        self.assertIn(
            "face_area_below_floor",
            report["rejected"]["a_prime"][0]["reasons"],
        )

    def test_rejects_a_combination_with_unrelated_high_similarity(self) -> None:
        measurements = [
            record("a_prime__c1", "a_prime", "a", [1.0, 0.0]),
            record("b_prime__c1", "b_prime", "b", [0.99, 0.05]),
        ]

        report = module.select_measured_candidates(
            measurements,
            identity_floor=0.19,
            style_thresholds=module.DEFAULT_STYLE_THRESHOLDS,
            cross_threshold=0.30,
            stage_threshold=0.50,
            beam_width=32,
            min_face_area=1,
        )

        self.assertEqual(report["status"], "rejected")
        self.assertGreater(report["cross_violations"], 0)

    def test_measure_candidate_records_identity_style_and_hash(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            candidate = root / "candidate.png"
            source.write_bytes(b"source")
            candidate.write_bytes(b"candidate")

            def extractor(path: Path) -> dict[str, object]:
                return {
                    "face_count": 1,
                    "embedding": [1.0, 0.0]
                    if path == source
                    else [0.8, 0.6],
                }

            record = module.measure_candidate(
                path=candidate,
                base_name="a_prime",
                role_id="a",
                identity_reference=source,
                identity_extractor=extractor,
                style_reader=lambda _: {
                    "flat_ratio": 0.7,
                    "edge_density": 0.06,
                    "palette_80": 8,
                },
            )

        self.assertEqual(record["face_count"], 1)
        self.assertAlmostEqual(record["identity_similarity"], 0.8)
        self.assertEqual(record["style_metrics"]["palette_80"], 8)
        self.assertEqual(len(record["sha256"]), 64)

    def test_measurement_manifest_requires_identity_reference(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "candidates.csv"
            manifest.write_text(
                "name,base_name,role_id,path\n"
                "a_prime__c1,a_prime,a,a.png\n",
                encoding="utf-8-sig",
            )

            with self.assertRaisesRegex(ValueError, "identity_reference"):
                module.read_measurement_manifest(manifest)

    def test_expected_bases_prevent_accepting_a_narrower_scope(self) -> None:
        measurements = [
            record("a_prime__c1", "a_prime", "a", [1.0, 0.0]),
        ]

        report = module.select_measured_candidates(
            measurements,
            expected_bases=("a_prime", "b_prime"),
            identity_floor=0.19,
            style_thresholds=module.DEFAULT_STYLE_THRESHOLDS,
            cross_threshold=0.55,
            stage_threshold=0.50,
            beam_width=32,
            min_face_area=1,
        )

        self.assertEqual(report["status"], "blocked_no_qualified_candidate")
        self.assertEqual(report["unmet_bases"], ["b_prime"])

    def test_rejects_low_same_role_stage_continuity(self) -> None:
        measurements = [
            record("a_prime__c1", "a_prime", "a", [1.0, 0.0]),
            record("a_elder__c1", "a_elder", "a", [0.0, 1.0]),
        ]

        report = module.select_measured_candidates(
            measurements,
            expected_bases=("a_prime", "a_elder"),
            identity_floor=0.19,
            style_thresholds=module.DEFAULT_STYLE_THRESHOLDS,
            cross_threshold=0.55,
            stage_threshold=0.50,
            beam_width=32,
            min_face_area=1,
        )

        self.assertEqual(report["status"], "rejected")
        self.assertLess(report["stage_min"], 0.50)

    def test_measure_manifest_preserves_manifest_candidate_names(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            source.write_bytes(b"source")
            first_dir = root / "first"
            second_dir = root / "second"
            first_dir.mkdir()
            second_dir.mkdir()
            first = first_dir / "same.png"
            second = second_dir / "same.png"
            first.write_bytes(b"first")
            second.write_bytes(b"second")
            manifest = root / "manifest.csv"
            manifest.write_text(
                "name,base_name,role_id,path,identity_reference,origin\n"
                f"prefixed__first,a_prime,a,{first},{source},test\n"
                f"prefixed__second,a_prime,a,{second},{source},test\n",
                encoding="utf-8-sig",
            )

            records = module.measure_manifest(
                manifest,
                output=root / "measurements.json",
                state_file=root / "measurements.jsonl",
                identity_extractor=lambda _: {
                    "face_count": 1,
                    "embedding": [1.0, 0.0],
                },
                style_reader=lambda _: {
                    "flat_ratio": 0.7,
                    "edge_density": 0.06,
                    "palette_80": 8,
                },
            )

        self.assertEqual(
            [record["name"] for record in records],
            ["prefixed__first", "prefixed__second"],
        )

    def test_seed_measurement_state_reuses_only_hash_current_records(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            candidate = root / "candidate.png"
            stale = root / "stale.png"
            source.write_bytes(b"source")
            candidate.write_bytes(b"candidate")
            stale.write_bytes(b"stale-current")
            current_hash = module._sha256(candidate)
            manifest = root / "manifest.csv"
            manifest.write_text(
                "name,base_name,role_id,path,identity_reference,origin\n"
                f"a_prime__candidate,a_prime,a,{candidate},{source},test\n"
                f"a_prime__stale,a_prime,a,{stale},{source},test\n",
                encoding="utf-8-sig",
            )
            reports = root / "reports.json"
            reports.write_text(
                json.dumps(
                    [
                        {
                            "name": "old_candidate_name",
                            "base_name": "a_prime",
                            "role_id": "a",
                            "path": str(root / "old" / "candidate.png"),
                            "sha256": current_hash,
                            "face_count": 1,
                            "embedding": [0.8, 0.6],
                            "style_metrics": {
                                "flat_ratio": 0.7,
                                "edge_density": 0.06,
                                "palette_80": 8,
                            },
                        },
                        {
                            "name": "a_prime__stale",
                            "base_name": "a_prime",
                            "role_id": "a",
                            "path": str(stale),
                            "sha256": "0" * 64,
                            "face_count": 1,
                            "embedding": [1.0, 0.0],
                            "style_metrics": {
                                "flat_ratio": 0.7,
                                "edge_density": 0.06,
                                "palette_80": 8,
                            },
                        },
                    ]
                ),
                encoding="utf-8",
            )
            state = root / "state.jsonl"

            report = module.seed_measurement_state(
                manifest,
                report_paths=(reports,),
                state_file=state,
                identity_extractor=lambda path: {
                    "face_count": 1,
                    "embedding": [1.0, 0.0]
                    if path.resolve() == source.resolve()
                    else [0.8, 0.6],
                },
            )
            records = [
                json.loads(line)
                for line in state.read_text(encoding="utf-8").splitlines()
            ]

        self.assertEqual(report["seeded_count"], 1)
        self.assertEqual(report["needs_measurement_count"], 1)
        self.assertEqual(records[0]["name"], "a_prime__candidate")
        self.assertEqual(records[0]["identity_reference"], str(source.resolve()))
        self.assertAlmostEqual(records[0]["identity_similarity"], 0.8)

    def test_measure_manifest_measures_only_rows_not_seeded(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            seeded_path = root / "seeded.png"
            fresh_path = root / "fresh.png"
            source.write_bytes(b"source")
            seeded_path.write_bytes(b"seeded")
            fresh_path.write_bytes(b"fresh")
            manifest = root / "manifest.csv"
            manifest.write_text(
                "name,base_name,role_id,path,identity_reference,origin\n"
                f"a_prime__seeded,a_prime,a,{seeded_path},{source},seed\n"
                f"b_prime__fresh,b_prime,b,{fresh_path},{source},fresh\n",
                encoding="utf-8-sig",
            )
            seed_report = root / "seed.json"
            seed_report.write_text(
                json.dumps(
                    [
                        {
                            "name": "a_prime__seeded",
                            "base_name": "a_prime",
                            "role_id": "a",
                            "path": str(seeded_path),
                            "sha256": module._sha256(seeded_path),
                            "face_count": 1,
                            "embedding": [1.0, 0.0],
                            "style_metrics": {
                                "flat_ratio": 0.7,
                                "edge_density": 0.06,
                                "palette_80": 8,
                            },
                        }
                    ]
                ),
                encoding="utf-8",
            )
            extractor_calls: list[Path] = []

            def identity_extractor(path: Path) -> dict[str, object]:
                extractor_calls.append(path.resolve())
                return {"face_count": 1, "embedding": [1.0, 0.0]}

            records = module.measure_manifest(
                manifest,
                output=root / "measurements.json",
                state_file=root / "measurements.jsonl",
                identity_extractor=identity_extractor,
                style_reader=lambda _: {
                    "flat_ratio": 0.7,
                    "edge_density": 0.06,
                    "palette_80": 8,
                },
                seed_reports=(seed_report,),
            )

        self.assertEqual({record["name"] for record in records}, {"a_prime__seeded", "b_prime__fresh"})
        self.assertIn(fresh_path.resolve(), extractor_calls)

    def test_optional_identity_base_still_requires_face_style_and_cross_gates(
        self,
    ) -> None:
        measurements = [
            record("a_prime__c1", "a_prime", "a", [1.0, 0.0]),
            record(
                "b_prime__c1",
                "b_prime",
                "b",
                [0.0, 1.0],
                identity=None,
            ),
        ]

        report = module.select_measured_candidates(
            measurements,
            expected_bases=("a_prime", "b_prime"),
            identity_optional_bases=("b_prime",),
            identity_floor=0.19,
            style_thresholds=module.DEFAULT_STYLE_THRESHOLDS,
            cross_threshold=0.55,
            stage_threshold=0.50,
            beam_width=32,
            min_face_area=1,
        )

        self.assertEqual(report["status"], "accepted")
        self.assertEqual(report["selected_count"], 2)

    def test_optional_identity_base_ignores_below_floor_when_no_anchor_exists(
        self,
    ) -> None:
        measurements = [
            record("a_prime__c1", "a_prime", "a", [1.0, 0.0]),
            record("b_prime__c1", "b_prime", "b", [0.0, 1.0], identity=0.05),
        ]

        report = module.select_measured_candidates(
            measurements,
            expected_bases=("a_prime", "b_prime"),
            identity_optional_bases=("b_prime",),
            identity_floor=0.19,
            style_thresholds=module.DEFAULT_STYLE_THRESHOLDS,
            cross_threshold=0.55,
            stage_threshold=0.50,
            beam_width=32,
            min_face_area=1,
        )

        self.assertEqual(report["status"], "accepted")

    def test_measure_candidate_keeps_candidate_when_identity_anchor_fails(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            candidate = root / "candidate.png"
            source.write_bytes(b"source")
            candidate.write_bytes(b"candidate")

            def extractor(path: Path) -> dict[str, object]:
                if path == source:
                    raise ValueError("anchor has no face")
                return {"face_count": 1, "embedding": [1.0, 0.0]}

            measured = module.measure_candidate(
                path=candidate,
                base_name="b_prime",
                role_id="b",
                identity_reference=source,
                identity_extractor=extractor,
                style_reader=lambda _: {
                    "flat_ratio": 0.7,
                    "edge_density": 0.06,
                    "palette_80": 8,
                },
            )

        self.assertEqual(measured["face_count"], 1)
        self.assertIsNone(measured["identity_similarity"])
        self.assertEqual(measured["identity_error"], "anchor has no face")


if __name__ == "__main__":
    unittest.main()
