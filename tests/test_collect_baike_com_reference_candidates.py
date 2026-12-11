from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts import collect_baike_com_reference_candidates as module
from scripts import identity_qa


class PrefetchParsingTests(unittest.TestCase):
    def test_extracts_head_and_content_images_with_captions(self) -> None:
        data = {
            "DocMeta": {"Title": "李三才"},
            "VersionContent": {
                "Title": "李三才",
                "Subtitle": "明代官员",
                "HeadImageList": [
                    {
                        "ID": "head",
                        "URL": "//example.test/head.png",
                        "Width": 625,
                        "Height": 420,
                        "Note": (
                            '[{"type":"paragraph","children":'
                            '[{"type":"text","text":"李三才像"}]}]'
                        ),
                    }
                ],
                "ImageMap": {
                    "head": {"URL": "//example.test/head.png"},
                    "body": {"URL": "//example.test/body.png"},
                },
                "Content": json.dumps(
                    [
                        {
                            "type": "block_image",
                            "attrs": {
                                "id": "body",
                                "url": "//example.test/body.png",
                                "width": 800,
                                "height": 900,
                                "note": [
                                    {
                                        "type": "paragraph",
                                        "children": [
                                            {
                                                "type": "text",
                                                "text": "李三才半身像",
                                            }
                                        ],
                                    }
                                ],
                            },
                        }
                    ]
                ),
            },
        }
        page = (
            "<script>var __prefetch_doc_data__ = "
            + json.dumps(data, ensure_ascii=False)
            + ";var next = 1;</script>"
        )

        parsed = module.extract_prefetch_data(page)
        title, description, candidates = module.extract_candidates(
            parsed,
            source_page="https://www.baike.com/wikiid/1",
        )

        self.assertEqual(title, "李三才")
        self.assertEqual(description, "明代官员")
        self.assertEqual([candidate.image_kind for candidate in candidates], ["head", "content"])
        self.assertEqual(candidates[0].image_url, "https://example.test/head.png")
        self.assertEqual(candidates[0].caption, "李三才像")
        self.assertEqual(candidates[1].caption, "李三才半身像")


class MetadataGateTests(unittest.TestCase):
    def test_rejects_actor_still_and_group_scene(self) -> None:
        actor = module.ImageCandidate(
            image_url="https://example.test/a.jpg",
            source_page="https://www.baike.com/wikiid/1",
            page_title="高迎祥",
            caption="2003《江山风雨情》高迎祥 刘培清饰",
            image_id="1",
            image_name="",
            image_kind="content",
            declared_width=800,
            declared_height=600,
        )
        group = module.ImageCandidate(
            image_url="https://example.test/b.jpg",
            source_page="https://www.baike.com/wikiid/1",
            page_title="高迎祥",
            caption="高迎祥起义",
            image_id="2",
            image_name="",
            image_kind="head",
            declared_width=800,
            declared_height=600,
        )

        self.assertIn("media-term:饰", module.image_metadata_rejections(actor))
        self.assertIn(
            "group-or-context-term:起义",
            module.image_metadata_rejections(group),
        )

    def test_historical_page_context_is_required(self) -> None:
        role = module.RoleTarget(
            role_id="shi_xing",
            display_name="石星",
            aliases=("石星",),
            first_episode=701,
            base_names=("shi_xing_prime",),
        )

        wrong_reasons, wrong_terms = module.context_rejections(
            role=role,
            page_text="石星是一种天文学名词。",
        )
        right_reasons, right_terms = module.context_rejections(
            role=role,
            page_text="石星，明朝兵部尚书，参加援朝东征。",
        )

        self.assertIn("historical-context-not-confirmed", wrong_reasons)
        self.assertEqual(wrong_terms, [])
        self.assertEqual(right_reasons, [])
        self.assertIn("明朝", right_terms)

    def test_alias_title_must_match_exact_normalized_name(self) -> None:
        role = module.RoleTarget(
            role_id="role",
            display_name="王锡爵",
            aliases=("王锡爵", "文肃公"),
            first_episode=688,
            base_names=("role_prime",),
        )

        self.assertTrue(module.title_matches_role("王锡爵（明）", role)[0])
        self.assertFalse(module.title_matches_role("王锡爵的后人", role)[0])


class FrontalGeometryTests(unittest.TestCase):
    @staticmethod
    def _detection(landmarks: tuple[tuple[float, float], ...]) -> identity_qa.FaceDetection:
        return identity_qa.FaceDetection(
            bbox=(10, 10, 90, 110),
            landmarks=landmarks,
            score=0.9,
        )

    def test_frontal_landmarks_score_above_profile(self) -> None:
        frontal = self._detection(
            (
                (30, 40),
                (70, 40),
                (50, 65),
                (35, 85),
                (65, 85),
            )
        )
        profile = self._detection(
            (
                (28, 45),
                (62, 31),
                (76, 61),
                (36, 88),
                (60, 75),
            )
        )

        self.assertGreater(
            module.frontal_geometry_score(frontal),
            module.frontal_geometry_score(profile),
        )
        self.assertGreater(module.frontal_geometry_score(frontal), 0.9)
        self.assertLess(module.frontal_geometry_score(profile), 0.65)


class ScopeTests(unittest.TestCase):
    def test_plan_scope_contains_only_description_mode_roles(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bible = root / "bible.json"
            plan = root / "plan.json"
            bible.write_text(
                json.dumps(
                    {
                        "roles": {
                            "role_a": {
                                "display_name": "甲",
                                "first_episode": 621,
                                "aliases": ["甲公"],
                            },
                            "role_b": {
                                "display_name": "乙",
                                "first_episode": 622,
                                "aliases": ["乙"],
                            },
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            plan.write_text(
                json.dumps(
                    {
                        "rows": [
                            {
                                "base_name": "role_a_prime",
                                "role_id": "role_a",
                                "display_name": "甲",
                                "first_episode": 621,
                                "reference_mode": "description",
                            },
                            {
                                "base_name": "role_b_prime",
                                "role_id": "role_b",
                                "display_name": "乙",
                                "first_episode": 622,
                                "reference_mode": "historical_reference",
                            },
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            targets = module.role_targets_from_plan(
                bible_path=bible,
                plan_path=plan,
            )

            self.assertEqual([target.role_id for target in targets], ["role_a"])
            self.assertEqual(targets[0].aliases, ("甲", "甲公"))
            self.assertEqual(targets[0].base_names, ("role_a_prime",))

    def test_ambiguous_documents_are_ranked_by_role_context(self) -> None:
        role = module.RoleTarget(
            role_id="zhang_jing",
            display_name="张经",
            aliases=("张经",),
            first_episode=619,
            base_names=("zhang_jing_prime",),
        )
        documents = [
            {
                "doc_id": "modern",
                "title": "张经",
                "subtitle": "华东师范大学教授、博士生导师",
            },
            {
                "doc_id": "right",
                "title": "张经",
                "subtitle": "明朝中期抗倭将领",
            },
            {
                "doc_id": "other",
                "title": "张经",
                "subtitle": "明朝浙江道监察御史",
            },
        ]

        ranked = module.rank_ambiguous_documents(documents, role=role)

        self.assertEqual(ranked[0][1]["doc_id"], "right")
        self.assertGreater(ranked[0][0], ranked[1][0])


if __name__ == "__main__":
    unittest.main()
