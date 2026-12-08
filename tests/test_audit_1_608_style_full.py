from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scripts import audit_1_608_style_full as module


class OneToSixOhEightStyleFullAuditTests(unittest.TestCase):
    def _write_json(self, path: Path, value: object) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(value, ensure_ascii=False),
            encoding="utf-8",
        )

    def _build_fixture(self, root: Path) -> None:
        rows = []
        for index, role_id in enumerate(("first", "second"), 1):
            name = f"{role_id}_prime__ainc"
            rows.append(
                {
                    "name": name,
                    "base_name": f"{role_id}_prime",
                    "role_id": role_id,
                    "display_name": role_id,
                    "first_episode": str(index),
                    "stage_id": "prime",
                    "stage_label": "prime",
                    "variant": "ainc",
                    "source_reference": str(root / f"{role_id}_source.png"),
                }
            )
        self._write_json(
            root / "manifests" / "full_ainc_143_plan.json",
            {"rows": rows},
        )
        self._write_json(
            root / "reports" / "calibration.json",
            {
                "pilot_thresholds": {
                    "min_identity_similarity": 0.19,
                    "style": {
                        "min_flat_ratio": 0.60,
                        "max_edge_density": 0.09,
                        "max_palette_80": 20,
                    },
                },
                "release_thresholds": {
                    "max_cross_role_similarity": 0.55,
                    "min_stage_similarity": 0.50,
                },
            },
        )
        state_lines = []
        for index, row in enumerate(rows, 1):
            candidate = root / "candidates" / f"{row['name']}.png"
            candidate.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (32, 16), (20 + index, 30, 40)).save(candidate)
            state_lines.append(
                json.dumps(
                    {
                        "name": row["name"],
                        "status": "success",
                        "provider": "ainc-image",
                        "model": "gpt-image-2.6",
                    }
                )
            )
        state = root / "generation" / "full_ainc_state.jsonl"
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text("\n".join(state_lines) + "\n", encoding="utf-8")

    def test_complete_inventory_is_verified(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._build_fixture(root)

            def identity(path: Path) -> dict[str, object]:
                if "first" in path.name:
                    return {"face_count": 1, "embedding": [1.0, 0.0]}
                return {"face_count": 1, "embedding": [0.0, 1.0]}

            report = module.audit_full(
                root,
                expected_size=(32, 16),
                expected_count=2,
                identity_extractor=identity,
                style_metrics_reader=lambda path: {
                    "flat_ratio": 0.8,
                    "edge_density": 0.04,
                    "palette_80": 8,
                },
                write_contact_sheets=False,
            )

        self.assertEqual(report["present_count"], 2)
        self.assertEqual(report["inventory_verified_count"], 2)
        self.assertEqual(report["unique_sha256_count"], 2)
        self.assertEqual(report["single_face_count"], 2)
        self.assertEqual(report["status"], "inventory_complete_review_passed")

    def test_dimension_mismatch_marks_inventory_review_required(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._build_fixture(root)

            report = module.audit_full(
                root,
                expected_size=(64, 32),
                expected_count=2,
                identity_extractor=lambda path: {
                    "face_count": 1,
                    "embedding": [1.0, float(len(path.name))],
                },
                style_metrics_reader=lambda path: {
                    "flat_ratio": 0.8,
                    "edge_density": 0.04,
                    "palette_80": 8,
                },
                write_contact_sheets=False,
            )

        self.assertEqual(report["inventory_verified_count"], 0)
        self.assertEqual(report["status"], "inventory_incomplete")

    def test_pairwise_excludes_approved_family_pairs(self) -> None:
        report = module._pairwise(
            [
                {
                    "name": "yan_song_elder__ainc",
                    "role_id": "yan_song",
                    "embedding": [1.0, 0.0],
                },
                {
                    "name": "yan_shifan_prime__ainc",
                    "role_id": "yan_shifan",
                    "embedding": [1.0, 0.0],
                },
            ],
            cross_threshold=0.55,
            stage_threshold=0.50,
        )

        self.assertEqual(report["cross_role_violation_count"], 0)
        self.assertEqual(report["blood_related_similar_pair_count"], 1)
        self.assertEqual(
            report["blood_related_similar_pairs"][0]["similarity"],
            1.0,
        )


if __name__ == "__main__":
    unittest.main()
