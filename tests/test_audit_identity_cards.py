from __future__ import annotations

import csv
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from scripts import audit_identity_cards as module


def identity_card() -> dict:
    return {
        "basis": {
            "kind": "project_inference",
            "historical_claim": False,
            "confidence": "project_design_only",
            "historical_appearance_evidence": "none_verified",
            "source_fields": [
                "identity_dna",
                "stage_prompts",
                "costume",
                "archetype",
            ],
            "inference_rules": [
                "function_shapes_build_and_posture",
                "climate_and_service_shape_skin_and_weathering",
                "stage_age_controls_soft_tissue_and_grooming",
                "costume_silhouette_supports_recognition",
                "avoid_ethnic_religious_and_moral_physiognomy",
                "avoid_actor_and_film_likeness",
            ],
        },
        "identity_read": (
            "A compact watchful guard reads first through an immobile square jaw "
            "and small deep-set eyes, then through a rigid neck and black uniform "
            "that makes his stillness feel like controlled threat."
        ),
        "face": {
            "silhouette_jaw": "square face with a broad jaw",
            "forehead_cheekbones": "flat forehead and high cheeks",
            "brows": "heavy straight brows",
            "eyes": "small watchful eyes",
            "nose": "broad straight nose",
            "mouth": "thin level mouth",
            "chin_facial_hair": "clean chin and short moustache",
            "skin_age": "weathered middle age",
            "build_neck_posture": "compact build and rigid neck",
            "costume_cues": "black guard cap and dark uniform",
        },
        "distinctive_traits": ["small watchful eyes", "broad jaw"],
        "visual_conflicts": [
            {"role_id": "role_b", "reserved_traits": "soft round cheeks"},
            {"role_id": "role_c", "reserved_traits": "long narrow jaw"},
            {"role_id": "role_d", "reserved_traits": "blind left eye"},
        ],
    }


def bible() -> dict:
    roles = {}
    for role_id in ("role_a", "role_b", "role_c", "role_d"):
        roles[role_id] = {
            "display_name": role_id,
            "identity_dna": "project-designed identity",
            "stages": {"prime": {"prompt": "prime stage"}},
        }
    return {"roles": roles}


class AuditIdentityCardsCliTests(unittest.TestCase):
    def test_repository_cards_cover_every_description_manifest_row(self) -> None:
        root = Path(__file__).resolve().parents[1]
        cards = module.identity_cards.load_document(
            root / "character_refs" / "_identity_cards.json"
        )
        bible = json.loads(
            (root / "character_refs" / "_character_bible.json").read_text(
                encoding="utf-8"
            )
        )
        required = module.description_roles_from_manifests(
            root
            / "productions"
            / "non_609_head_rebuild"
            / "planned"
            / "manifests"
        )

        report = module.identity_cards.audit_cards(
            cards,
            bible,
            required_roles=required,
        )

        self.assertEqual(report["status"], "accepted", report["issues"])
        self.assertEqual(report["required"], 50)
        self.assertEqual(report["checked"], 50)

    def test_main_writes_accepted_report_for_manifest_description_roles(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bible_path = root / "bible.json"
            cards_path = root / "cards.json"
            manifests = root / "manifests"
            manifests.mkdir()
            output = root / "report.json"
            bible_path.write_text(json.dumps(bible()), encoding="utf-8")
            cards_path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "cards": {"role_a": identity_card()},
                    }
                ),
                encoding="utf-8",
            )
            with (manifests / "batch_01.csv").open(
                "w",
                encoding="utf-8-sig",
                newline="",
            ) as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=["role_id", "reference_mode"],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "role_id": "role_a",
                        "reference_mode": "description",
                    }
                )

            with redirect_stdout(StringIO()):
                exit_code = module.main(
                    [
                        "--bible",
                        str(bible_path),
                        "--cards",
                        str(cards_path),
                        "--manifests-dir",
                        str(manifests),
                        "--output",
                        str(output),
                    ]
                )

            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(exit_code, 0)
            self.assertEqual(report["status"], "accepted")
            self.assertEqual(report["required"], 1)

    def test_main_returns_two_when_a_required_card_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bible_path = root / "bible.json"
            cards_path = root / "cards.json"
            manifests = root / "manifests"
            manifests.mkdir()
            output = root / "report.json"
            bible_path.write_text(json.dumps(bible()), encoding="utf-8")
            cards_path.write_text(
                json.dumps({"schema_version": 1, "cards": {}}),
                encoding="utf-8",
            )
            with (manifests / "batch_01.csv").open(
                "w",
                encoding="utf-8-sig",
                newline="",
            ) as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=["role_id", "reference_mode"],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "role_id": "role_a",
                        "reference_mode": "description",
                    }
                )

            with redirect_stdout(StringIO()):
                exit_code = module.main(
                    [
                        "--bible",
                        str(bible_path),
                        "--cards",
                        str(cards_path),
                        "--manifests-dir",
                        str(manifests),
                        "--output",
                        str(output),
                    ]
                )

            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(exit_code, 2)
            self.assertEqual(report["status"], "rejected")
            self.assertEqual(
                report["issues"][0]["code"],
                "missing_identity_card",
            )


if __name__ == "__main__":
    unittest.main()
