from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from scripts import audit_1_608_style_pilot as module


class OneToSixOhEightStylePilotAuditTests(unittest.TestCase):
    @staticmethod
    def _positive_record(
        name: str,
        *,
        role_id: str,
        identity: float,
        embedding: list[float],
        flat_ratio: float,
        edge_density: float,
        palette_80: int,
    ) -> dict[str, object]:
        return {
            "name": name,
            "base_name": name,
            "role_id": role_id,
            "identity_similarity": identity,
            "embedding": embedding,
            "style_metrics": {
                "flat_ratio": flat_ratio,
                "edge_density": edge_density,
                "palette_80": palette_80,
            },
        }

    def test_selection_avoids_cross_role_collision(self) -> None:
        candidates = {
            "zhu_yuanzhang_monk": [
                {
                    "name": "a",
                    "role_id": "zhu_yuanzhang",
                    "face_count": 1,
                    "identity_similarity": 0.90,
                    "style_status": "accept/review",
                    "embedding": [1.0, 0.0],
                },
                {
                    "name": "b",
                    "role_id": "zhu_yuanzhang",
                    "face_count": 1,
                    "identity_similarity": 0.80,
                    "style_status": "accept/review",
                    "embedding": [0.0, 1.0],
                },
            ],
            "yu_qian_prime": [
                {
                    "name": "c",
                    "role_id": "yu_qian",
                    "face_count": 1,
                    "identity_similarity": 0.85,
                    "style_status": "accept/review",
                    "embedding": [1.0, 0.0],
                },
                {
                    "name": "d",
                    "role_id": "yu_qian",
                    "face_count": 1,
                    "identity_similarity": 0.75,
                    "style_status": "accept/review",
                    "embedding": [0.7, 0.7],
                },
            ],
        }

        selected = module.select_pilot_combination(candidates)

        self.assertEqual(selected["names"], ["b", "c"])
        self.assertEqual(selected["cross_violations"], 0)

    def test_selection_rejects_candidate_with_multiple_faces(self) -> None:
        candidates = {
            "only": [
                {
                    "name": "bad",
                    "role_id": "role",
                    "face_count": 2,
                    "identity_similarity": 0.95,
                    "style_status": "accept/review",
                    "embedding": [1.0, 0.0],
                },
                {
                    "name": "good",
                    "role_id": "role",
                    "face_count": 1,
                    "identity_similarity": 0.65,
                    "style_status": "review",
                    "embedding": [0.0, 1.0],
                },
            ]
        }

        selected = module.select_pilot_combination(candidates)

        self.assertEqual(selected["names"], ["good"])

    def test_selection_reports_base_without_identity_safe_candidate(self) -> None:
        candidates = {
            "safe": [
                {
                    "name": "ok",
                    "role_id": "safe",
                    "face_count": 1,
                    "identity_similarity": 0.80,
                    "style_status": "accept/review",
                    "embedding": [1.0, 0.0],
                }
            ],
            "unsafe": [
                {
                    "name": "bad",
                    "role_id": "unsafe",
                    "face_count": 1,
                    "identity_similarity": 0.04,
                    "style_status": "accept/review",
                    "embedding": [0.0, 1.0],
                }
            ],
        }

        selected = module.select_pilot_combination(candidates)

        self.assertEqual(selected["names"], ["ok"])
        self.assertEqual(selected["unmet_bases"], ["unsafe"])

    def test_relative_identity_mode_keeps_near_best_candidates(self) -> None:
        candidates = {
            "only": [
                {
                    "name": "best",
                    "role_id": "role",
                    "face_count": 1,
                    "identity_similarity": 0.45,
                    "style_status": "review",
                    "embedding": [1.0, 0.0],
                },
                {
                    "name": "near",
                    "role_id": "role",
                    "face_count": 1,
                    "identity_similarity": 0.38,
                    "style_status": "accept/review",
                    "embedding": [0.9, 0.1],
                },
                {
                    "name": "far",
                    "role_id": "role",
                    "face_count": 1,
                    "identity_similarity": 0.20,
                    "style_status": "review",
                    "embedding": [0.0, 1.0],
                },
            ]
        }

        selected = module.select_pilot_combination(
            candidates,
            min_identity=None,
            identity_margin=0.10,
        )

        self.assertIn(selected["names"][0], {"best", "near"})
        self.assertEqual(selected["selection_mode"], "relative_identity_margin")

    def test_variant_summary_reports_identity_and_style_tradeoff(self) -> None:
        records = [
            {
                "variant": "identity",
                "identity_similarity": 0.50,
                "face_count": 1,
                "style_status": "review_required",
            },
            {
                "variant": "identity",
                "identity_similarity": 0.40,
                "face_count": 1,
                "style_status": "accepted_for_review",
            },
            {
                "variant": "graphic",
                "identity_similarity": 0.30,
                "face_count": 1,
                "style_status": "accepted_for_review",
            },
        ]

        summary = module.summarize_variants(records)

        self.assertEqual(summary["identity"]["count"], 2)
        self.assertEqual(summary["identity"]["identity_median"], 0.45)
        self.assertEqual(summary["identity"]["style_accepted"], 1)
        self.assertEqual(summary["graphic"]["style_accepted"], 1)

    def test_variant_summary_supports_retry_variant_names(self) -> None:
        records = [
            {
                "variant": "geometry",
                "identity_similarity": 0.50,
                "face_count": 1,
                "style_status": "accepted_for_review",
            },
            {
                "variant": "balanced",
                "identity_similarity": 0.55,
                "face_count": 1,
                "style_status": "review_required",
            },
            {
                "variant": "stylized",
                "identity_similarity": 0.60,
                "face_count": 1,
                "style_status": "accepted_for_review",
            },
        ]

        summary = module.summarize_variants(
            records,
            variants=("geometry", "balanced", "stylized"),
        )

        self.assertEqual(
            set(summary),
            {"geometry", "balanced", "stylized"},
        )
        self.assertEqual(summary["geometry"]["style_accepted"], 1)

    def test_feasible_selection_blocks_when_cross_gate_has_no_solution(self) -> None:
        candidates = {
            "first": [
                {
                    "name": "a",
                    "role_id": "first",
                    "face_count": 1,
                    "identity_similarity": 0.80,
                    "style_status": "accepted_for_review",
                    "embedding": [1.0, 0.0],
                }
            ],
            "second": [
                {
                    "name": "b",
                    "role_id": "second",
                    "face_count": 1,
                    "identity_similarity": 0.80,
                    "style_status": "accepted_for_review",
                    "embedding": [1.0, 0.0],
                }
            ],
        }

        result = module.select_feasible_combination(
            candidates,
            min_identity=0.20,
            cross_threshold=0.55,
            stage_threshold=0.50,
        )

        self.assertEqual(result["status"], "blocked_no_feasible_combination")
        self.assertIsNone(result["selected"])
        self.assertEqual(result["best_infeasible"]["cross_violations"], 1)
        self.assertEqual(result["best_infeasible"]["stage_violations"], 0)
        self.assertEqual(
            result["best_infeasible"]["cross_pairs"][0]["similarity"],
            1.0,
        )

    def test_feasible_selection_prefers_higher_minimum_identity(self) -> None:
        candidates = {
            "first": [
                {
                    "name": "low",
                    "role_id": "first",
                    "face_count": 1,
                    "identity_similarity": 0.30,
                    "style_status": "accepted_for_review",
                    "embedding": [1.0, 0.0],
                },
                {
                    "name": "high",
                    "role_id": "first",
                    "face_count": 1,
                    "identity_similarity": 0.70,
                    "style_status": "accepted_for_review",
                    "embedding": [0.0, 1.0],
                },
            ],
            "second": [
                {
                    "name": "other",
                    "role_id": "second",
                    "face_count": 1,
                    "identity_similarity": 0.65,
                    "style_status": "accepted_for_review",
                    "embedding": [1.0, 0.0],
                }
            ],
        }

        result = module.select_feasible_combination(
            candidates,
            min_identity=0.20,
            cross_threshold=0.55,
            stage_threshold=0.50,
        )

        self.assertEqual(result["status"], "accepted")
        self.assertEqual(result["selected"]["names"], ["high", "other"])

    def test_feasible_selection_blocks_if_any_role_has_no_qualified_candidate(
        self,
    ) -> None:
        candidates = {
            "qualified": [
                {
                    "name": "ok",
                    "role_id": "qualified",
                    "face_count": 1,
                    "identity_similarity": 0.80,
                    "style_status": "accepted_for_review",
                    "embedding": [1.0, 0.0],
                }
            ],
            "style_failed": [
                {
                    "name": "bad-style",
                    "role_id": "style_failed",
                    "face_count": 1,
                    "identity_similarity": 0.80,
                    "style_status": "review_required",
                    "embedding": [0.0, 1.0],
                }
            ],
        }

        result = module.select_feasible_combination(
            candidates,
            min_identity=0.20,
            cross_threshold=0.55,
            stage_threshold=0.50,
        )

        self.assertEqual(result["status"], "blocked_no_qualified_candidate")
        self.assertIsNone(result["selected"])
        self.assertEqual(result["unmet_bases"], ["style_failed"])
        self.assertEqual(
            result["rejected"]["style_failed"][0]["reasons"],
            ["style_not_accepted"],
        )

    def test_calibration_derives_pilot_thresholds_from_positive_sample(self) -> None:
        records = [
            self._positive_record(
                "a",
                role_id="first",
                identity=0.42,
                embedding=[1.0, 0.0],
                flat_ratio=0.70,
                edge_density=0.060,
                palette_80=8,
            ),
            self._positive_record(
                "b",
                role_id="first",
                identity=0.19,
                embedding=[0.8, 0.2],
                flat_ratio=0.65,
                edge_density=0.083,
                palette_80=20,
            ),
            self._positive_record(
                "c",
                role_id="second",
                identity=0.51,
                embedding=[0.1, 0.9],
                flat_ratio=0.81,
                edge_density=0.045,
                palette_80=4,
            ),
        ]
        records[0]["path"] = "a.png"
        records[0]["sha256"] = "a" * 64

        calibration = module.calibrate_positive_sample(records)

        self.assertEqual(calibration["sample_count"], 3)
        self.assertEqual(
            calibration["pilot_thresholds"]["min_identity_similarity"],
            0.19,
        )
        self.assertEqual(
            calibration["pilot_thresholds"]["style"]["min_flat_ratio"],
            0.65,
        )
        self.assertEqual(
            calibration["pilot_thresholds"]["style"]["max_edge_density"],
            0.083,
        )
        self.assertEqual(
            calibration["pilot_thresholds"]["style"]["max_palette_80"],
            20,
        )
        self.assertEqual(
            calibration["release_thresholds"]["max_cross_role_similarity"],
            0.55,
        )
        self.assertEqual(
            calibration["release_thresholds"]["min_stage_similarity"],
            0.50,
        )
        self.assertEqual(calibration["pairwise"]["cross_role"]["count"], 2)
        self.assertEqual(calibration["pairwise"]["same_role"]["count"], 1)
        self.assertEqual(calibration["samples"][0]["path"], "a.png")
        self.assertEqual(calibration["samples"][0]["sha256"], "a" * 64)

    def test_calibrated_style_gate_remains_a_hard_filter(self) -> None:
        thresholds = {
            "min_flat_ratio": 0.65,
            "max_edge_density": 0.083,
            "max_palette_80": 20,
        }

        accepted = module.classify_style_with_thresholds(
            {
                "flat_ratio": 0.65,
                "edge_density": 0.083,
                "palette_80": 20,
            },
            thresholds,
        )
        rejected = module.classify_style_with_thresholds(
            {
                "flat_ratio": 0.6499,
                "edge_density": 0.0831,
                "palette_80": 21,
            },
            thresholds,
        )

        self.assertEqual(accepted["status"], "accepted_for_review")
        self.assertEqual(rejected["status"], "review_required")
        self.assertEqual(
            rejected["reasons"],
            [
                "flat_ratio_below_pilot_positive_floor",
                "palette_80_above_pilot_positive_ceiling",
                "edge_density_above_pilot_positive_ceiling",
            ],
        )

    def test_audit_writes_calibration_and_never_overwrites_positive_samples_when_blocked(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source_dir = root / "masters"
            selected_dir = root / "selected"
            candidate_dir = root / "candidates"
            for path in (source_dir, selected_dir, candidate_dir):
                path.mkdir()
            rows = []
            for base, role in (("alpha_prime", "alpha"), ("beta_prime", "beta")):
                source = source_dir / f"{base}.png"
                selected = selected_dir / f"{base}.png"
                candidate = candidate_dir / f"{base}__candidate.png"
                for path in (source, selected, candidate):
                    Image.new("RGB", (32, 24), (40, 34, 30)).save(path)
                rows.append(
                    {
                        "name": f"{base}__candidate",
                        "base_name": base,
                        "role_id": role,
                        "display_name": role,
                        "first_episode": "1",
                        "stage_id": "prime",
                        "variant": "identity",
                        "source_reference": str(source),
                    }
                )
            (root / "plan.json").write_text(
                json.dumps({"rows": rows}),
                encoding="utf-8",
            )

            def identity_extractor(path: Path) -> dict[str, object]:
                embedding = [1.0, 0.0] if "alpha" in path.name else [0.0, 1.0]
                return {"face_count": 1, "embedding": embedding}

            def style_reader(path: Path) -> dict[str, object]:
                failed = "candidates" in path.parts and "beta" in path.name
                return {
                    "flat_ratio": 0.80,
                    "edge_density": 0.09 if failed else 0.05,
                    "palette_80": 4,
                }

            report = module.audit_pilot(
                root,
                positive_dir=selected_dir,
                selection_dir=root / "feasible_selected",
                identity_extractor=identity_extractor,
                style_metrics_reader=style_reader,
                write_contact_sheets=False,
            )

            selected_names = sorted(path.name for path in selected_dir.iterdir())
            feasible_exists = (root / "feasible_selected").exists()
            calibration = json.loads(
                (root / "reports" / "calibration.json").read_text(encoding="utf-8")
            )
            saved = json.loads(
                (root / "reports" / "pilot_audit.json").read_text(encoding="utf-8")
            )
            gate_manifest = json.loads(
                (root / "reports" / "gate_manifest.json").read_text(encoding="utf-8")
            )

        self.assertEqual(report["status"], "blocked_no_qualified_candidate")
        self.assertEqual(selected_names, ["alpha_prime.png", "beta_prime.png"])
        self.assertFalse(feasible_exists)
        self.assertEqual(calibration["sample_count"], 2)
        self.assertEqual(saved["selection"]["status"], report["status"])
        self.assertEqual(len(gate_manifest["positive_samples"]), 2)
        self.assertEqual(len(gate_manifest["candidates"]), 2)
        self.assertTrue(gate_manifest["positive_samples"][0]["embedding"])
        self.assertEqual(len(gate_manifest["positive_samples"][0]["sha256"]), 64)
        self.assertEqual(len(gate_manifest["candidates"][0]["sha256"]), 64)

    def test_gate_manifest_record_normalizes_numpy_scalars(self) -> None:
        record = module._gate_manifest_record(
            {
                "name": "candidate",
                "base_name": "base",
                "role_id": "role",
                "path": "candidate.png",
                "face_count": np.int64(1),
                "identity_similarity": np.float32(0.75),
                "embedding": [np.float32(0.1), np.float32(0.2)],
                "style_metrics": {
                    "flat_ratio": np.float32(0.8),
                    "edge_density": np.float32(0.05),
                    "palette_80": np.int64(6),
                },
            }
        )

        encoded = json.dumps(record)

        self.assertIn('"identity_similarity": 0.75', encoded)
        self.assertEqual(record["face_count"], 1)


if __name__ == "__main__":
    unittest.main()
