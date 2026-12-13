from __future__ import annotations

import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.collect_character_references import apply_manifest_to_bibles


ROOT = Path(__file__).resolve().parents[1]
AUDIT_PATH = ROOT / "character_refs" / "_reference_audit.json"
CSV_PATH = ROOT / "character_refs" / "人物造型参考总表.csv"


class ReferenceAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.audit = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))
        with CSV_PATH.open(encoding="utf-8-sig", newline="") as handle:
            cls.rows = list(csv.DictReader(handle))

    def test_audit_manifest_is_complete_and_internally_consistent(self) -> None:
        references = self.audit["references"]
        self.assertEqual(len(references), 248)
        self.assertEqual(
            sum(record["status"] == "verified" for record in references),
            132,
        )
        self.assertEqual(
            sum(record["status"] == "rejected" for record in references),
            116,
        )
        for record in references:
            self.assertIn(record["status"], {"verified", "rejected"})
            if record["status"] == "verified":
                self.assertTrue(record["source_confirmed"])
                self.assertTrue(record["verified_source_page"].startswith("http"))
                local_path = ROOT / record["local_file"]
                self.assertTrue(local_path.is_file(), local_path)
                self.assertEqual(
                    hashlib.sha256(local_path.read_bytes()).hexdigest(),
                    record["sha256"],
                )
                self.assertTrue(record["person_or_statue"])
                self.assertTrue(record["identity_confirmed"])
            else:
                self.assertTrue(
                    record.get("rejection_reason") or record.get("reason")
                )

    def test_table_contains_only_verified_reference_images(self) -> None:
        verified_paths = {
            str(Path(record["local_file"]))
            for record in self.audit["references"]
            if record["status"] == "verified"
        }
        table_paths = {
            str(Path(row["参考图路径"]))
            for row in self.rows
            if row["参考图路径"].strip()
        }

        self.assertEqual(table_paths, verified_paths)
        self.assertEqual(len(table_paths), 132)

    def test_rejected_references_are_marked_without_source(self) -> None:
        rejected = {
            tuple(record["role_ids"]): record
            for record in self.audit["references"]
            if record["status"] == "rejected"
        }
        rows_by_ids = {
            tuple(value.strip() for value in row["角色ID"].split("/")): row
            for row in self.rows
        }

        self.assertEqual(set(rejected), set(rows_by_ids) & set(rejected))
        for role_ids, record in rejected.items():
            row = rows_by_ids[role_ids]
            self.assertEqual(row["参考图路径"], "")
            self.assertEqual(row["来源链接"], "")
            self.assertEqual(row["参考类型"], "无参考图")
            self.assertIn(
                record.get("rejection_reason") or record.get("reason"),
                row["备注"],
            )

    def test_rejected_references_are_cleared_from_character_bibles(self) -> None:
        rejected_keys = {
            record["role_ids"][0]
            for record in self.audit["references"]
            if record["status"] == "rejected"
        }
        found: set[str] = set()
        for relative in (
            "character_refs/_character_bible_1_608.json",
            "character_refs/_character_bible.json",
        ):
            data = json.loads((ROOT / relative).read_text(encoding="utf-8"))
            for key in rejected_keys & set(data.get("roles", {})):
                role = data["roles"][key]
                found.add(key)
                self.assertIn(
                    role["reference_status"],
                    {"rejected-reference", "no-reliable-portrait"},
                )
                self.assertEqual(role["reference_file"], "")
                self.assertEqual(role["reference_url"], "")
                self.assertTrue(role["reference_audit_reason"])
                self.assertTrue(role["rejected_reference"]["local_file"])
        self.assertEqual(found, rejected_keys)

    def test_rejected_references_are_cleared_from_ai_manifests(self) -> None:
        rejected_keys = {
            record["role_ids"][0]
            for record in self.audit["references"]
            if record["status"] == "rejected"
        }
        manifest_files = (
            "ai_manifests/character_heads_1_608.csv",
            "ai_manifests/character_figures_1_608.csv",
            "ai_manifests/character_reference_heads.csv",
            "ai_manifests/character_figures_v1.csv",
        )
        found: set[str] = set()
        for relative in manifest_files:
            with (ROOT / relative).open(
                encoding="utf-8-sig", newline=""
            ) as handle:
                for row in csv.DictReader(handle):
                    role_id = next(
                        (
                            candidate
                            for candidate in rejected_keys
                            if row["name"].startswith(f"{candidate}_")
                        ),
                        "",
                    )
                    if role_id:
                        found.add(role_id)
                        self.assertEqual(row["ref_image"], "", row["name"])

        self.assertEqual(found, rejected_keys)

    def test_every_displayed_reference_is_a_person_or_person_statue(self) -> None:
        for record in self.audit["references"]:
            if record["local_file"] in {
                row["参考图路径"] for row in self.rows if row["参考图路径"]
            }:
                self.assertTrue(record["person_or_statue"], record)

    def test_reference_collection_cannot_restore_rejected_bible_reference(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bible_path = root / "bible.json"
            audit_path = root / "audit.json"
            bible_path.write_text(
                json.dumps(
                    {
                        "roles": {
                            "rejected_role": {
                                "reference_status": "rejected-reference",
                                "reference_file": "",
                                "reference_url": "",
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            audit_path.write_text(
                json.dumps(
                    {
                        "references": [
                            {
                                "role_ids": ["rejected_role"],
                                "status": "rejected",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            manifest = {
                "roles": [
                    {
                        "key": "rejected_role",
                        "local_file": "bad.jpg",
                        "source_page": "https://example.test/bad",
                    }
                ]
            }

            updated = apply_manifest_to_bibles(
                [bible_path],
                manifest,
                reference_audit_path=audit_path,
            )
            role = json.loads(bible_path.read_text(encoding="utf-8"))["roles"][
                "rejected_role"
            ]

        self.assertEqual(updated, 0)
        self.assertEqual(role["reference_status"], "rejected-reference")
        self.assertEqual(role["reference_file"], "")
        self.assertEqual(role["reference_url"], "")


if __name__ == "__main__":
    unittest.main()
