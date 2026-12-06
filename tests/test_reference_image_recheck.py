from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
REVIEW_DIR = ROOT / "character_refs" / "_review_candidates" / "2026-12-06"
MANIFEST = REVIEW_DIR / "manifest.json"
METADATA = REVIEW_DIR / "_image_metadata.json"
REPORT = ROOT / "docs" / "REFERENCE_IMAGE_RECHECK_2026-12-06.md"


class ReferenceImageRecheckTests(unittest.TestCase):
    def test_candidate_manifest_matches_staged_files(self) -> None:
        document = json.loads(MANIFEST.read_text(encoding="utf-8"))

        self.assertFalse(document["production_reference_changed"])
        self.assertEqual(
            {candidate["role_id"] for candidate in document["candidates"]},
            {"deng_zilong", "wang_zhi"},
        )
        for candidate in document["candidates"]:
            path = ROOT / candidate["file"]
            self.assertTrue(path.is_file(), path)
            self.assertEqual(
                hashlib.sha256(path.read_bytes()).hexdigest(),
                candidate["sha256"],
            )
            with Image.open(path) as image:
                self.assertEqual(image.size, (candidate["width"], candidate["height"]))

        for contact in document["contact_sheets"]:
            path = ROOT / contact["file"]
            self.assertTrue(path.is_file(), path)
            self.assertEqual(
                hashlib.sha256(path.read_bytes()).hexdigest(),
                contact["sha256"],
            )

        wang_zhi = next(
            candidate
            for candidate in document["candidates"]
            if candidate["role_id"] == "wang_zhi"
        )
        self.assertEqual((wang_zhi["width"], wang_zhi["height"]), (1800, 1200))
        self.assertEqual(
            wang_zhi["source_page"],
            "https://www.hirado-net.com/area/detail.php?id=39",
        )

    def test_image_metadata_matches_staged_assets(self) -> None:
        document = json.loads(METADATA.read_text(encoding="utf-8"))
        self.assertEqual(document["image_count"], 6)
        self.assertEqual(len(document["images"]), 6)

        for image in document["images"]:
            path = ROOT / image["path"]
            self.assertTrue(path.is_file(), path)
            self.assertEqual(
                hashlib.sha256(path.read_bytes()).hexdigest(),
                image["sha256"],
            )
            with Image.open(path) as opened:
                self.assertEqual(opened.size, (image["width"], image["height"]))

    def test_report_records_image_and_transport_rechecks(self) -> None:
        report = REPORT.read_text(encoding="utf-8")

        self.assertIn("人物雕像与影视截图复核", report)
        self.assertIn("现有文件是现代彩色人物图，不是铜像", report)
        self.assertIn("汪直平户官方铜像 1800×1200 候选", report)
        self.assertIn("邓子龙 906×1006 铜像候选", report)
        self.assertIn("影视截图复核", report)
        self.assertIn("崔呈秀、王翠翘、赵文华并非“认错角色”", report)
        self.assertIn("413 Payload Too Large", report)
        self.assertIn("400 reasoning_content must be passed back", report)
        self.assertIn("36 个测试通过", report)
        self.assertIn("341 个测试通过", report)


if __name__ == "__main__":
    unittest.main()
