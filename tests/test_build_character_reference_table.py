from __future__ import annotations

import json
import tempfile
import unittest
import copy
from pathlib import Path

from openpyxl import load_workbook
from PIL import Image

from scripts import build_character_reference_table as module


def role(
    display_name: str,
    first_episode: int,
    *,
    aliases: list[str] | None = None,
    stages: dict | None = None,
    identity_dna: str = "broad face, stern brows",
    costume: str = "Ming official robe",
    archetype: str = "official",
) -> dict:
    return {
        "display_name": display_name,
        "first_episode": first_episode,
        "aliases": aliases or [],
        "identity_dna": identity_dna,
        "costume": costume,
        "archetype": archetype,
        "stages": stages
        or {"prime": {"label": "壮年", "age": "mid 40s", "prompt": "stern"}},
    }


def manifest_record(
    key: str,
    display_name: str,
    *,
    source_kind: str = "baidu-baike",
    title: str = "",
    local_file: str = "",
) -> dict:
    return {
        "key": key,
        "display_name": display_name,
        "first_episode": 1,
        "aliases": [],
        "stages": ["prime"],
        "title": title or f"{display_name} historical figure",
        "description": "",
        "source_kind": source_kind,
        "source_page": f"https://example.test/{key}",
        "image_url": f"https://example.test/{key}.jpg",
        "local_file": local_file,
        "license": "Unknown",
        "match_scope": "identity",
    }


class CharacterReferenceTableTests(unittest.TestCase):
    def test_user_provided_direct_image_is_accepted_as_person_reference(self) -> None:
        image, reference_type, confidence, is_imagined = module._approved_image(
            manifest_record(
                "chen_youliang",
                "Chen Youliang",
                source_kind="user-provided-direct-image",
                local_file="provided.jpg",
            ),
            ["Chen Youliang"],
        )

        self.assertEqual(image, "provided.jpg")
        self.assertEqual(reference_type, "历史画像／雕塑")
        self.assertEqual(confidence, "B-用户提供人物参考")
        self.assertEqual(is_imagined, "部分")

    def test_table_merges_jiajing_and_zhu_houcong_but_not_two_wang_zhi(self) -> None:
        bibles = [
            {
                "roles": {
                    "jiajing": role("嘉靖帝", 300),
                    "zhu_houcong": role("朱厚熜", 300),
                    "wang_zhi_eunuch": role(
                        "汪直", 319, archetype="palace eunuch"
                    ),
                    "wang_zhi": role("汪直", 624, archetype="merchant pirate"),
                }
            }
        ]
        manifest = {
            "roles": [
                manifest_record("jiajing", "嘉靖帝"),
                manifest_record("zhu_houcong", "朱厚熜"),
                manifest_record("wang_zhi_eunuch", "汪直"),
                manifest_record("wang_zhi", "汪直"),
            ]
        }

        rows = module.build_table_rows(bibles, manifest)

        jiajing = next(row for row in rows if "jiajing" in row["role_ids"])
        self.assertEqual(jiajing["role_ids"], ("jiajing", "zhu_houcong"))
        self.assertEqual(jiajing["person"], "朱厚熜（嘉靖帝）")
        wang_rows = [row for row in rows if row["role_ids"][0].startswith("wang_zhi")]
        self.assertEqual(len(wang_rows), 2)
        self.assertEqual(
            {row["person"] for row in wang_rows},
            {"汪直（西厂宦官）", "汪直（徽商／海盗）"},
        )

    def test_building_identity_rows_does_not_mutate_input_stage_counts(self) -> None:
        bibles = [
            {"roles": {"role_a": role("角色甲", 1, stages={"young": {"label": "青年", "age": "20", "prompt": ""}})}},
            {"roles": {"role_a": role("角色甲", 10, stages={"old": {"label": "老年", "age": "70", "prompt": ""}})}},
        ]
        before = copy.deepcopy(bibles)

        module.build_table_rows(bibles, {"roles": []})

        self.assertEqual(bibles, before)

    def test_film_context_and_generic_scene_images_are_not_used(self) -> None:
        bibles = [
            {
                "roles": {
                    "film_role": role("影视角色", 10),
                    "scene_role": role("场景角色", 11),
                }
            }
        ]
        manifest = {
            "roles": [
                manifest_record(
                    "film_role",
                    "影视角色",
                    source_kind="360-image-search",
                    title="《大明王朝1566》剧照",
                    local_file="film.jpg",
                ),
                manifest_record(
                    "scene_role",
                    "场景角色",
                    source_kind="360-image-search",
                    title="明朝抗倭名臣胡宗宪",
                    local_file="scene.jpg",
                ),
            ]
        }

        rows = module.build_table_rows(bibles, manifest)

        self.assertEqual({row["reference_type"] for row in rows}, {"人物想象"})
        self.assertTrue(all(row["reference_image"] == "" for row in rows))
        self.assertTrue(all("想象" in row["appearance"] for row in rows))

    def test_no_reference_row_uses_structured_identity_card(self) -> None:
        bibles = [{"roles": {"role_a": role("角色甲", 610)}}]
        card = {
            "review_policy": "no_reference_project_design",
            "visual_basis": {
                "identity_pressure": (
                    "bureaucratic scrutiny rewards composure over open emotion"
                ),
                "social_silhouette": (
                    "narrow official column held by a black cap and plain robe"
                ),
                "age_and_weathering": (
                    "middle-aged indoor skin with faint ink shadow"
                ),
                "costume_construction": (
                    "black gauze cap sits over a stiff crossed official collar"
                ),
                "habitual_motion": (
                    "he squares a document before looking up"
                ),
                "non_generic_detail": (
                    "two writing brushes are tucked behind the right sleeve"
                ),
            },
            "review_zh": (
                "角色以窄而紧的方颌、平直眉和克制眼神作为识别核心，"
                "面颊不靠夸张伤疤区分。中年官吏阶段只留下浅而干的皮相，"
                "黑帽、素色官袍和窄领共同收束肩颈，长时间案牍使头略前伸但不佝偻，"
                "僵直站姿来自谨慎服从的性格。造型依据来自身份、年龄、服饰和气质，"
                "属于项目原创设计，不主张历史真人长相。"
            ),
            "differentiation": {
                "anchors": {
                    "structure": "narrow square jaw and close-set watchful eyes",
                    "surface": "dry middle-aged skin with a clipped moustache",
                    "bearing": "rigid bureaucratic neck with squared shoulders",
                },
            },
            "basis": {
                "kind": "project_inference",
                "historical_claim": False,
                "confidence": "project_design_only",
                "historical_appearance_evidence": "none_verified",
                "rationale_zh": (
                    "角色处于中年官吏阶段，身份要求长期值守、克制和服从；"
                    "窄方颌与平直眉形成唯一结构识别点，黑帽、素色官袍和窄领约束服饰轮廓，"
                    "僵直肩颈与低视线来自谨慎性格和长期案牍经历；"
                    "皮相只保留轻微干燥，不借用夸张伤疤制造辨识度。"
                ),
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
                "A rigid young official reads first through a narrow watchful face "
                "and squared shoulders, with a black cap and plain robe making the "
                "bureaucratic pressure visible in his silhouette."
            ),
            "face": {
                "silhouette_jaw": "square jaw silhouette",
                "forehead_cheekbones": "flat forehead cheeks",
                "brows": "heavy level brows",
                "eyes": "small watchful eyes",
                "nose": "broad straight nose",
                "mouth": "thin hard mouth",
                "chin_facial_hair": "clean chin moustache",
                "skin_age": "weathered middle age",
                "build_neck_posture": "rigid official neck",
                "costume_cues": "black gauze cap",
            },
            "distinctive_traits": ["small watchful eyes"],
            "visual_conflicts": [
                {"role_id": "role_b", "reserved_traits": "soft round cheeks"},
                {"role_id": "role_c", "reserved_traits": "long narrow jaw"},
                {"role_id": "role_d", "reserved_traits": "loose sloped shoulders"},
            ],
        }

        rows = module.build_table_rows(
            bibles,
            {"roles": []},
            identity_cards={"role_a": card},
        )

        for value in card["face"].values():
            self.assertIn(value, rows[0]["appearance"])
        self.assertIn(card["identity_read"], rows[0]["appearance"])
        self.assertIn(card["review_zh"], rows[0]["appearance"])
        self.assertIn("视觉依据", rows[0]["notes"])
        self.assertTrue(rows[0]["appearance"].startswith("未见可靠单人画像"))

    def test_historical_text_and_explicit_portrait_are_classified(self) -> None:
        bibles = [
            {
                "roles": {
                    "zhu_yuanzhang": role("朱元璋", 1),
                    "xu_youzhen": role("徐有贞", 300),
                }
            }
        ]
        manifest = {
            "roles": [
                manifest_record(
                    "zhu_yuanzhang",
                    "朱元璋",
                    source_kind="360-image-search",
                    title="朱元璋画像",
                    local_file="zhuyuanzhang.jpg",
                ),
                manifest_record(
                    "xu_youzhen",
                    "徐有贞",
                    source_kind="360-image-search",
                    title="徐有贞塑像",
                    local_file="xuyouzheng.jpg",
                ),
            ]
        }

        rows = module.build_table_rows(bibles, manifest)
        by_id = {row["role_ids"][0]: row for row in rows}

        self.assertIn("史书", by_id["zhu_yuanzhang"]["reference_type"])
        self.assertIn("姿貌雄杰", by_id["zhu_yuanzhang"]["appearance"])
        self.assertEqual(by_id["xu_youzhen"]["reference_type"], "历史画像／雕塑")
        self.assertEqual(by_id["xu_youzhen"]["reference_image"], "xuyouzheng.jpg")

    def test_historical_text_row_retains_structured_identity_read(self) -> None:
        root = Path(__file__).resolve().parents[1]
        card = json.loads(
            (root / "character_refs" / "_identity_cards.json").read_text(
                encoding="utf-8"
            )
        )["cards"]["zhang_xianzhong"]
        bibles = [{"roles": {"zhang_xianzhong": role("zhang_xianzhong", 865)}}]
        manifest = {
            "roles": [
                manifest_record(
                    "zhang_xianzhong",
                    "zhang_xianzhong",
                    source_kind="wikidata-p18",
                    local_file="museum.jpg",
                )
            ]
        }

        rows = module.build_table_rows(
            bibles,
            manifest,
            identity_cards={"zhang_xianzhong": card},
        )

        self.assertIn(card["identity_read"], rows[0]["appearance"])
        self.assertTrue(rows[0]["historical_basis"])
        self.assertIn("视觉依据", rows[0]["notes"])

    def test_preferred_wikimedia_image_replaces_lower_tier_source(self) -> None:
        bibles = [{"roles": {"zhu_yuanzhang": role("朱元璋", 1)}}]
        fallback = {
            "roles": [
                manifest_record(
                    "zhu_yuanzhang",
                    "朱元璋",
                    source_kind="baidu-baike",
                    local_file="baike.jpg",
                )
            ]
        }
        preferred = {
            "roles": [
                manifest_record(
                    "zhu_yuanzhang",
                    "朱元璋",
                    source_kind="wikidata-p18",
                    title="Portrait of Hongwu Emperor",
                    local_file="museum.jpg",
                )
            ]
        }

        rows = module.build_table_rows(
            bibles, fallback, preferred_manifest=preferred
        )

        self.assertEqual(rows[0]["reference_image"], "museum.jpg")
        self.assertEqual(rows[0]["confidence"], "A-公开历史图像")

    def test_reference_audit_rejects_wrong_person_source(self) -> None:
        bibles = [{"roles": {"ma_lin": role("ma_lin", 805)}}]
        manifest = {
            "roles": [
                manifest_record(
                    "ma_lin",
                    "ma_lin",
                    source_kind="wikidata-p18",
                    title="File:Wrong person.jpg",
                    local_file="wrong.jpg",
                )
            ]
        }
        audit = {
            "references": [
                {
                    "role_ids": ["ma_lin"],
                    "local_file": "wrong.jpg",
                    "status": "rejected",
                    "person_or_statue": True,
                    "reason": "source identifies a different person",
                }
            ]
        }

        rows = module.build_table_rows(
            bibles, manifest, reference_audit=audit
        )

        self.assertEqual(rows[0]["reference_image"], "")
        self.assertIn("source identifies a different person", rows[0]["notes"])

    def test_reference_audit_accepts_verified_person_and_source_override(self) -> None:
        bibles = [{"roles": {"xu_da": role("xu_da", 5)}}]
        manifest = {
            "roles": [
                manifest_record(
                    "xu_da",
                    "xu_da",
                    source_kind="wikidata-p18",
                    title="File:Xu Da.jpg",
                    local_file="xu_da.jpg",
                )
            ]
        }
        audit = {
            "references": [
                {
                    "role_ids": ["xu_da"],
                    "local_file": "xu_da.jpg",
                    "status": "verified",
                    "person_or_statue": True,
                    "verified_source_page": (
                        "https://commons.wikimedia.org/wiki/File:Xu_Da.jpg"
                    ),
                }
            ]
        }

        rows = module.build_table_rows(
            bibles, manifest, reference_audit=audit
        )

        self.assertEqual(rows[0]["reference_image"], "xu_da.jpg")
        self.assertEqual(
            rows[0]["source_url"],
            "https://commons.wikimedia.org/wiki/File:Xu_Da.jpg",
        )

    def test_reference_audit_fails_closed_for_unaudited_image(self) -> None:
        bibles = [{"roles": {"new_role": role("new_role", 1)}}]
        manifest = {
            "roles": [
                manifest_record(
                    "new_role",
                    "new_role",
                    source_kind="wikidata-p18",
                    local_file="new.jpg",
                )
            ]
        }

        rows = module.build_table_rows(
            bibles,
            manifest,
            reference_audit={"references": []},
        )

        self.assertEqual(rows[0]["reference_image"], "")

    def test_baike_scene_without_single_portrait_face_is_rejected(self) -> None:
        bibles = [{"roles": {"guo_zixing": role("郭子兴", 1)}}]
        with tempfile.TemporaryDirectory() as directory:
            image_path = Path(directory) / "scene.jpg"
            Image.new("RGB", (800, 500), (180, 150, 120)).save(image_path)
            fallback = {
                "roles": [
                    manifest_record(
                        "guo_zixing",
                        "郭子兴",
                        source_kind="baidu-baike",
                        local_file=str(image_path),
                    )
                ]
            }

            rows = module.build_table_rows(bibles, fallback)

        self.assertEqual(rows[0]["reference_image"], "")
        self.assertEqual(rows[0]["reference_type"], "人物想象")
        self.assertIn("未见可靠单人画像", rows[0]["appearance"])

    def test_writes_readable_excel_workbook_with_summary_sheet(self) -> None:
        rows = [
            {
                "number": 1,
                "person": "朱厚熜（嘉靖帝）",
                "role_ids": ("jiajing", "zhu_houcong"),
                "first_episode": "300",
                "reference_type": "历史画像",
                "reference_image": "",
                "source": "",
                "source_url": "",
                "appearance": "长脸薄须",
                "costume": "明黄龙袍",
                "stages": "壮年",
                "historical_basis": "",
                "confidence": "A",
                "is_imagined": "否",
                "notes": "不得引用影视剧形象",
            }
        ]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "references.xlsx"

            module.write_xlsx(rows, output)
            workbook = load_workbook(output)

        self.assertEqual(
            workbook.sheetnames,
            ["人物造型总表", "AI生成阶段图", "来源统计", "说明"],
        )
        sheet = workbook["人物造型总表"]
        self.assertEqual(sheet["A1"].value, "序号")
        self.assertEqual(sheet["D2"].value, "朱厚熜（嘉靖帝）")

    def test_generated_stage_rows_include_head_figure_and_age(self) -> None:
        bibles = [
            {
                "roles": {
                    "role_a": role(
                        "角色甲",
                        10,
                        stages={
                            "monk": {
                                "label": "游僧",
                                "age": "early 20s",
                                "prompt": "gaunt",
                            }
                        },
                    )
                }
            }
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            heads = root / "heads"
            figures = root / "figures"
            heads.mkdir()
            figures.mkdir()
            Image.new("RGB", (160, 90), (100, 50, 40)).save(
                heads / "role_a_monk.png"
            )
            Image.new("RGB", (90, 160), (80, 60, 40)).save(
                figures / "role_a_monk.png"
            )

            rows = module.build_generated_stage_rows(
                bibles,
                sources=[
                    ("测试批次", heads, figures),
                ],
            )

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["person"], "角色甲")
        self.assertEqual(rows[0]["stage"], "游僧")
        self.assertEqual(rows[0]["age"], "early 20s")
        self.assertTrue(rows[0]["head_image"].endswith("role_a_monk.png"))
        self.assertTrue(rows[0]["figure_image"].endswith("role_a_monk.png"))

    def test_generated_stage_sheet_renders_consistency_evidence(self) -> None:
        generated_rows = [
            {
                "batch": "测试批次",
                "person": "角色甲",
                "role_id": "role_a",
                "stage_id": "elder",
                "occupation": "晚年",
                "age": "late 50s",
                "first_episode": "10",
                "head_image": "",
                "figure_image": "",
                "head_exists": False,
                "figure_exists": False,
                "stage_identity_status": "元数据完整",
                "stage_similarity_status": "通过（最低 0.61）",
                "same_stage_similarity": "0.67",
            }
        ]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "references.xlsx"

            module.write_xlsx([], output, generated_rows=generated_rows)
            workbook = load_workbook(output)

        stage_sheet = workbook["AI生成阶段图"]
        self.assertEqual(stage_sheet["M1"].value, "阶段身份校验")
        self.assertEqual(stage_sheet["N1"].value, "同人物跨阶段")
        self.assertEqual(stage_sheet["O1"].value, "头像-全身同阶段")
        self.assertEqual(stage_sheet["M2"].value, "元数据完整")
        self.assertEqual(stage_sheet["N2"].value, "通过（最低 0.61）")
        self.assertEqual(stage_sheet["O2"].value, "0.67")

    def test_stage_consistency_annotation_marks_low_pair_for_review(self) -> None:
        rows = [
            {
                "role_id": "role_a",
                "stage_id": "young",
                "head_exists": True,
                "figure_exists": True,
            },
            {
                "role_id": "role_a",
                "stage_id": "elder",
                "head_exists": True,
                "figure_exists": True,
            },
        ]
        report = {
            "roles": [
                {
                    "role_id": "role_a",
                    "complete_stage_count": 2,
                    "metadata_issues": [],
                    "similarity_records": [
                        {
                            "comparison": "figure_cross_stage",
                            "similarity": 0.45,
                            "passed": False,
                        },
                        {
                            "comparison": "same_stage_head_figure",
                            "stage_id": "young",
                            "similarity": 0.67,
                            "passed": True,
                        },
                    ],
                }
            ]
        }

        module.annotate_stage_consistency(rows, report)

        self.assertEqual(
            rows[0]["stage_similarity_status"],
            "待复核（最低 0.450）",
        )
        self.assertEqual(rows[1]["same_stage_similarity"], "人脸未检出")


if __name__ == "__main__":
    unittest.main()
