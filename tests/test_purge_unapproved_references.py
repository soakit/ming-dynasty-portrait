from __future__ import annotations

import csv
import hashlib
import tempfile
import unittest
from pathlib import Path

from scripts import purge_unapproved_references as module


def role(
    display_name: str,
    *,
    reference_file: str = "",
    identity_dna: str = "broad face with steady eyes and a firm mouth",
    costume: str = "black official cap and dark blue robe",
    archetype: str = "cautious official",
) -> dict[str, object]:
    return {
        "display_name": display_name,
        "first_episode": 1,
        "reference_status": (
            "verified-name-matched-reference"
            if reference_file
            else "no-reliable-portrait"
        ),
        "reference_file": reference_file,
        "reference_url": "https://example.test/reference" if reference_file else "",
        "reference_source_kind": "test-source",
        "identity_dna": identity_dna,
        "costume": costume,
        "archetype": archetype,
        "stages": {
            "prime": {
                "label": "Prime",
                "age": "late 30s",
                "prompt": "weathering and responsibility sharpen the gaze",
            }
        },
    }


class PurgePlanTests(unittest.TestCase):
    def test_only_unapproved_active_references_are_selected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            web = root / "character_refs/web_source"
            web.mkdir(parents=True)
            (web / "purge.jpg").write_bytes(b"purge")
            (web / "keep.jpg").write_bytes(b"keep")
            (web / "verified.jpg").write_bytes(b"verified")

            bibles = {
                "test": {
                    "roles": {
                        "purge_role": role(
                            "Purge Role",
                            reference_file=(
                                "character_refs/web_source/purge.jpg"
                            ),
                        ),
                        "keep_role": role(
                            "Keep Role",
                            reference_file=(
                                "character_refs/web_source/keep.jpg"
                            ),
                        ),
                        "verified_role": role(
                            "Verified Role",
                            reference_file=(
                                "character_refs/web_source/verified.jpg"
                            ),
                        ),
                    }
                }
            }
            table = {
                "purge_role": {"角色ID": "purge_role", "参考图路径": ""},
                "keep_role": {
                    "角色ID": "keep_role",
                    "参考图路径": "character_refs/web_source/keep.jpg",
                },
                "verified_role": {"角色ID": "verified_role", "参考图路径": ""},
            }
            audit = {
                "references": [
                    {
                        "role_ids": ["verified_role"],
                        "status": "verified",
                        "person_or_statue": True,
                        "local_file": "character_refs/web_source/verified.jpg",
                        "reviewed_at": "2026-12-10",
                    }
                ]
            }

            targets = module.find_purge_targets(
                bibles=bibles,
                table_rows=table,
                audit=audit,
                root=root,
            )

        self.assertEqual(set(targets), {"purge_role"})
        self.assertEqual(
            targets["purge_role"].sha256,
            hashlib.sha256(b"purge").hexdigest(),
        )

    def test_missing_active_file_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bibles = {
                "test": {
                    "roles": {
                        "purge_role": role(
                            "Purge Role",
                            reference_file="character_refs/web_source/missing.jpg",
                        )
                    }
                }
            }
            with self.assertRaisesRegex(ValueError, "missing"):
                module.find_purge_targets(
                    bibles=bibles,
                    table_rows={
                        "purge_role": {
                            "角色ID": "purge_role",
                            "参考图路径": "",
                        }
                    },
                    audit={"references": []},
                    root=root,
                )


class DocumentApplicationTests(unittest.TestCase):
    def test_purge_clears_reference_and_updates_all_indexes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            web = root / "character_refs/web_source"
            web.mkdir(parents=True)
            source = web / "purge.jpg"
            source.write_bytes(b"purge")
            relative = "character_refs/web_source/purge.jpg"

            role_document = role(
                "Guo Zixing",
                reference_file=relative,
                identity_dna=(
                    "broad weathered face, thick beard, quick suspicious eyes "
                    "and a heavy pugnacious jaw"
                ),
                costume=(
                    "red rebel commander coat, simple lamellar armor and a dark "
                    "cloth head wrap"
                ),
                archetype=(
                    "fractious rebel patron, courageous, jealous and politically "
                    "volatile"
                ),
            )
            bibles = {
                "test": {
                    "roles": {
                        "guo_zixing": role_document,
                        "conflict_a": role(
                            "Conflict A",
                            identity_dna="narrow long face and severe brows",
                            costume="black robe",
                            archetype="stern minister",
                        ),
                        "conflict_b": role(
                            "Conflict B",
                            identity_dna="round soft face and mild eyes",
                            costume="green robe",
                            archetype="patient administrator",
                        ),
                        "conflict_c": role(
                            "Conflict C",
                            identity_dna="sharp face and fierce moustache",
                            costume="red armor",
                            archetype="bold commander",
                        ),
                    }
                }
            }
            for role_id in ("conflict_a", "conflict_b", "conflict_c"):
                bibles["test"]["roles"][role_id]["reference_status"] = (
                    "verified-name-matched-reference"
                )
            targets = module.find_purge_targets(
                bibles=bibles,
                table_rows={
                    "guo_zixing": {
                        "角色ID": "guo_zixing",
                        "参考图路径": "",
                    }
                },
                audit={"references": []},
                root=root,
            )
            cards, generated = module.build_identity_cards(
                targets=targets,
                roles=module.merge_roles(bibles),
                cards_document={"schema_version": 1, "cards": {}},
            )
            audit = {"schema_version": 1, "references": []}
            manifest = {
                "roles": [
                    {
                        "key": "guo_zixing",
                        "local_file": relative,
                        "image_url": "https://example.test/image.jpg",
                        "thumbnail_url": "",
                        "bytes": source.stat().st_size,
                        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                        "source_page": "https://example.test/page",
                        "title": "Guo Zixing",
                        "source_kind": "test-source",
                    }
                ]
            }
            metadata = {
                "image_count": 1,
                "images": [{"path": relative}],
            }
            collection = {
                "ready": True,
                "summary": {"collected": 1, "missing": 0},
                "missing": [],
            }

            updated_bibles, audit, manifest, moves = (
                module.apply_purge_to_documents(
                    bibles=bibles,
                    audit=audit,
                    source_manifest=manifest,
                    cards_document=cards,
                    image_metadata=metadata,
                    collection_report=collection,
                    targets=targets,
                    quarantine_root=root / "quarantine",
                    reviewed_at="2026-12-10",
                    root=root,
                )
            )
            module.execute_file_moves(moves, root=root)

            cleaned = updated_bibles["test"]["roles"]["guo_zixing"]
            self.assertEqual(cleaned["reference_status"], "no-reliable-portrait")
            self.assertEqual(cleaned["reference_file"], "")
            self.assertEqual(cleaned["reference_url"], "")
            self.assertIn("identity_card", cleaned)
            self.assertEqual(
                cleaned["rejected_reference"]["reason_code"],
                module.REJECTION_CODE,
            )
            self.assertFalse(source.exists())
            self.assertTrue(Path(moves[0]["quarantine_path"]).is_file())
            self.assertEqual(audit["references"][0]["status"], "rejected")
            self.assertFalse(audit["references"][0]["person_or_statue"])
            self.assertEqual(manifest["roles"][0]["local_file"], "")
            self.assertEqual(manifest["summary"]["collected"], 0)
            self.assertEqual(metadata["image_count"], 0)
            self.assertFalse(collection["ready"])
            self.assertEqual(collection["missing"], ["guo_zixing"])
            self.assertEqual(generated, ["guo_zixing"])

    def test_generation_manifests_switch_to_no_person_style_reference(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            style = root / "assets/style/609_style_board_no_face.png"
            style.parent.mkdir(parents=True)
            style.write_bytes(b"style")
            ai_manifest = root / "ai_manifests/heads.csv"
            ai_manifest.parent.mkdir(parents=True)
            ai_manifest.write_text(
                "name,ref_image,ref_images_json\n"
                'guo_zixing_prime,old.jpg,"[\\"old.jpg\\"]"\n'
                'keep_prime,keep.jpg,"[\\"keep.jpg\\"]"\n',
                encoding="utf-8-sig",
            )
            planned = (
                root
                / "productions/non_609_head_rebuild/planned/manifests/batch.csv"
            )
            planned.parent.mkdir(parents=True)
            planned.write_text(
                "name,role_id,ref_image,ref_images_json,reference_mode,"
                "reference_tier,reference_source\n"
                'guo_zixing_prime,guo_zixing,old.jpg,"[\\"old.jpg\\"]",'
                "historical_reference,C,old.jpg\n",
                encoding="utf-8-sig",
            )

            result = module.update_generation_manifests(
                role_ids={"guo_zixing"},
                root=root,
            )

            with ai_manifest.open(encoding="utf-8-sig", newline="") as handle:
                ai_rows = list(csv.DictReader(handle))
            with planned.open(encoding="utf-8-sig", newline="") as handle:
                planned_rows = list(csv.DictReader(handle))
            ai_guo = next(
                row for row in ai_rows if row["name"] == "guo_zixing_prime"
            )
            ai_keep = next(
                row for row in ai_rows if row["name"] == "keep_prime"
            )
            self.assertEqual(ai_guo["ref_image"], "")
            self.assertEqual(
                ai_guo["ref_images_json"],
                "[]",
            )
            self.assertEqual(
                ai_keep["ref_image"],
                "keep.jpg",
            )
            rewritten = next(
                row
                for row in planned_rows
                if row.get("name") == "guo_zixing_prime"
            )
            self.assertEqual(
                Path(rewritten["ref_image"]),
                style.resolve(),
            )
            self.assertEqual(rewritten["reference_mode"], "description")
            self.assertEqual(rewritten["reference_tier"], "E")
            self.assertEqual(result["ai_manifest_rows_cleared"], 1)
            self.assertEqual(result["description_manifest_rows_rewritten"], 1)


if __name__ == "__main__":
    unittest.main()
