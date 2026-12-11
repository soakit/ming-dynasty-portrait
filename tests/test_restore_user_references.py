from __future__ import annotations

import csv
import hashlib
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scripts import restore_user_references as module


def _write_image(path: Path, size: tuple[int, int] = (120, 80)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, "#7b4b3a").save(path, format="JPEG")


class MaterializeReferenceTests(unittest.TestCase):
    def test_uncropped_source_is_preserved_byte_for_byte(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "tmp/source.jpg"
            _write_image(source)
            payload = source.read_bytes()

            material = module.materialize_reference(
                role_id="role_a",
                entry={
                    "source_url": "https://example.test/source.jpg",
                    "local_source": "tmp/source.jpg",
                    "source_archive": "character_refs/_review_candidates/source.jpg",
                    "reference_file": "character_refs/web_source/role_a.jpg",
                    "crop": None,
                    "verification_note": "single-person statue",
                },
                root=root,
            )

            output = root / material["reference_file"]
            self.assertEqual(output.read_bytes(), payload)
            self.assertEqual(material["width"], 120)
            self.assertEqual(material["height"], 80)

    def test_crop_is_written_as_single_canonical_reference(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "tmp/source.jpg"
            _write_image(source)
            material = module.materialize_reference(
                role_id="role_a",
                entry={
                    "source_url": "https://example.test/source.jpg",
                    "local_source": "tmp/source.jpg",
                    "source_archive": "character_refs/_review_candidates/source.jpg",
                    "reference_file": "character_refs/web_source/role_a.jpg",
                    "crop": [10, 5, 90, 75],
                    "verification_note": "cropped",
                },
                root=root,
            )

            output = root / material["reference_file"]
            with Image.open(output) as image:
                self.assertEqual(image.size, (80, 70))
            self.assertEqual(
                material["sha256"],
                hashlib.sha256(output.read_bytes()).hexdigest(),
            )
            self.assertTrue(
                (root / material["archive_path"]).is_file()
            )


class DocumentRestorationTests(unittest.TestCase):
    def test_superseded_web_reference_is_quarantined(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "character_refs/web_source/role_a_reference.webp"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"old-reference")

            moved = module.quarantine_superseded_files(
                spec={
                    "roles": {
                        "role_a": {
                            "superseded_files": [
                                "character_refs/web_source/role_a_reference.webp"
                            ]
                        }
                    }
                },
                root=root,
                quarantine_root=root / "quarantine",
            )

            self.assertFalse(source.exists())
            self.assertEqual(len(moved), 1)
            self.assertEqual(
                Path(moved[0]["quarantine_path"]).read_bytes(),
                b"old-reference",
            )

    def test_verified_reference_replaces_rejected_state(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bibles = {
                "test": {
                    "roles": {
                        "role_a": {
                            "reference_status": "no-reliable-portrait",
                            "reference_file": "",
                            "reference_url": "",
                            "rejected_reference": {"local_file": "old.jpg"},
                        }
                    }
                }
            }
            audit = {
                "references": [
                    {
                        "role_ids": ["role_a"],
                        "status": "rejected",
                        "person_or_statue": False,
                        "reviewed_at": "2026-12-10",
                    }
                ]
            }
            manifest = {
                "roles": [
                    {
                        "key": "role_a",
                        "local_file": "",
                        "image_url": "",
                        "bytes": 0,
                        "sha256": "",
                        "rejection": {"reason": "old"},
                    }
                ]
            }
            metadata = {"image_count": 0, "images": []}
            collection = {"ready": False, "summary": {}, "missing": ["role_a"]}
            material = {
                "role_id": "role_a",
                "source_url": "https://example.test/source.jpg",
                "archive_path": "character_refs/_review_candidates/source.jpg",
                "reference_file": "character_refs/web_source/role_a.jpg",
                "sha256": "abc123",
                "bytes": 123,
                "width": 80,
                "height": 70,
                "format": "JPEG",
                "mode": "RGB",
                "verification_note": "single face",
            }

            updated, audit, manifest = module.apply_restoration(
                spec={
                    "reviewed_at": "2026-12-10",
                    "roles": {"role_a": {}},
                },
                materials={"role_a": material},
                bibles=bibles,
                audit=audit,
                manifest=manifest,
                image_metadata=metadata,
                collection_report=collection,
                root=root,
            )

            role = updated["test"]["roles"]["role_a"]
            self.assertEqual(
                role["reference_status"],
                "verified-name-matched-reference",
            )
            self.assertEqual(
                role["reference_file"],
                "character_refs/web_source/role_a.jpg",
            )
            self.assertNotIn("rejected_reference", role)
            self.assertEqual(audit["references"][0]["status"], "verified")
            self.assertTrue(audit["references"][0]["person_or_statue"])
            self.assertEqual(
                manifest["roles"][0]["local_file"],
                "character_refs/web_source/role_a.jpg",
            )
            self.assertNotIn("rejection", manifest["roles"][0])
            self.assertEqual(metadata["image_count"], 1)

    def test_generation_manifests_are_repopulated_with_verified_reference(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest_path = root / "ai_manifests/heads.csv"
            manifest_path.parent.mkdir(parents=True)
            manifest_path.write_text(
                "name,ref_image,ref_images_json\n"
                'role_a_prime,,"[]"\n'
                'role_b_prime,keep.jpg,"[\\"keep.jpg\\"]"\n',
                encoding="utf-8-sig",
            )
            material = {
                "reference_file": "character_refs/web_source/role_a.jpg"
            }

            changed = module.update_generation_manifests(
                materials={"role_a": material},
                root=root,
            )

            with manifest_path.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            role_a = next(row for row in rows if row["name"] == "role_a_prime")
            role_b = next(row for row in rows if row["name"] == "role_b_prime")
            expected = (
                root / "character_refs/web_source/role_a.jpg"
            ).resolve().as_posix()
            self.assertEqual(role_a["ref_image"], expected)
            self.assertIn("role_a.jpg", role_a["ref_images_json"])
            self.assertEqual(role_b["ref_image"], "keep.jpg")
            self.assertEqual(changed, 1)


if __name__ == "__main__":
    unittest.main()
