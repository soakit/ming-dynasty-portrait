from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts import identity_cards as module
from scripts import plan_character_head_remediation as planner


def complete_card() -> dict:
    return {
        "review_policy": "no_reference_project_design",
        "visual_basis": {
            "identity_pressure": (
                "constant night watch turns rank into a rigid shoulder line"
            ),
            "social_silhouette": (
                "compact guard silhouette with a narrow belt and square cap"
            ),
            "age_and_weathering": (
                "middle age shows as dry lips and shallow sleep creases"
            ),
            "costume_construction": (
                "black uniform layers a stiff collar over a short padded jacket"
            ),
            "habitual_motion": (
                "he checks a corridor with a small head turn before stepping"
            ),
            "non_generic_detail": (
                "white chalk dust caught in the left cuff seam identifies his post"
            ),
        },
        "review_zh": (
            "这个角色以窄而紧的方颌、较小的深眼窝和僵直的颈线作为识别核心，"
            "面部起伏不依赖夸张的伤疤。其皮相呈中年长期值夜后的干冷质感，"
            "短髭修得整齐，黑帽与深色制服压住肩线，使静止也带有监视感。"
            "这些特征来自职业功能、年龄、服饰轮廓与克制性格的共同约束，"
            "属于项目原创设计，不主张历史真人长相。"
        ),
        "differentiation": {
            "anchors": {
                "structure": "narrow square jaw with close-set deep eyes",
                "surface": "dry night-watch skin and a precisely cropped moustache",
                "bearing": "rigid neck and motionless surveillance stance",
            },
        },
        "basis": {
            "kind": "project_inference",
            "historical_claim": False,
            "confidence": "project_design_only",
            "historical_appearance_evidence": "none_verified",
            "rationale_zh": (
                "本角色处于中年看守阶段，职业要求长期保持清醒和克制；"
                "窄方颌、深眼窝与短髭负责身份识别，黑帽和深色制服收束轮廓，"
                "僵直颈线则来自少言而警觉的性格。全部为项目原创造型，"
                "不以历史真人长相为依据。"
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
            "costume": "dark official robe",
            "archetype": "watchful official",
            "stages": {
                "prime": {
                    "age": "early 40s",
                    "prompt": "controlled and severe",
                }
            },
        }
    return {"roles": roles}


class IdentityCardValidationTests(unittest.TestCase):
    def test_audit_accepts_complete_card(self) -> None:
        report = module.audit_cards(
            {"role_a": complete_card()},
            bible(),
            required_roles={"role_a"},
        )

        self.assertEqual(report["status"], "accepted")
        self.assertEqual(report["checked"], 1)
        self.assertEqual(report["basis"]["identity_read_min_chars"], 180)
        self.assertEqual(
            set(report["basis"]["required_inference_rules"]),
            {
                "function_shapes_build_and_posture",
                "climate_and_service_shape_skin_and_weathering",
                "stage_age_controls_soft_tissue_and_grooming",
                "costume_silhouette_supports_recognition",
                "avoid_ethnic_religious_and_moral_physiognomy",
                "avoid_actor_and_film_likeness",
            },
        )
        self.assertEqual(
            report["basis"]["required_differentiation_axes"],
            ["structure", "surface", "bearing"],
        )
        self.assertEqual(report["basis"]["visual_conflict_min_roles"], 3)
        self.assertEqual(report["basis"]["review_zh_min_chars"], 100)
        self.assertEqual(report["basis"]["rationale_zh_min_chars"], 80)
        self.assertEqual(report["basis"]["no_reference_review_policy"], "no_reference_project_design")

    def test_audit_rejects_missing_card(self) -> None:
        report = module.audit_cards(
            {},
            bible(),
            required_roles={"role_a"},
        )

        self.assertEqual(report["status"], "rejected")
        self.assertEqual(report["issues"][0]["code"], "missing_identity_card")

    def test_audit_rejects_historical_claim(self) -> None:
        card = complete_card()
        card["basis"]["historical_claim"] = True

        report = module.audit_cards(
            {"role_a": card},
            bible(),
            required_roles={"role_a"},
        )

        self.assertEqual(report["status"], "rejected")
        self.assertIn("historical_claim", report["issues"][0]["message"])

    def test_audit_rejects_missing_inference_rules(self) -> None:
        card = complete_card()
        card["basis"]["inference_rules"] = []

        report = module.audit_cards(
            {"role_a": card},
            bible(),
            required_roles={"role_a"},
        )

        self.assertEqual(report["status"], "rejected")
        self.assertIn("inference_rules", report["issues"][0]["message"])

    def test_audit_rejects_generic_identity_read(self) -> None:
        card = complete_card()
        card["identity_read"] = "square face, thick brows and a beard"

        report = module.audit_cards(
            {"role_a": card},
            bible(),
            required_roles={"role_a"},
        )

        self.assertEqual(report["status"], "rejected")
        self.assertIn("identity_read", report["issues"][0]["message"])

    def test_audit_rejects_missing_chinese_review(self) -> None:
        card = complete_card()
        card.pop("review_zh")
        report = module.audit_cards(
            {"role_a": card},
            bible(),
            required_roles={"role_a"},
        )

        self.assertEqual(report["status"], "rejected")
        self.assertEqual(report["issues"][0]["code"], "invalid_identity_card")
        self.assertIn("review_zh", report["issues"][0]["message"])

    def test_audit_rejects_missing_visual_basis(self) -> None:
        card = complete_card()
        card.pop("visual_basis")

        report = module.audit_cards(
            {"role_a": card},
            bible(),
            required_roles={"role_a"},
        )

        self.assertEqual(report["status"], "rejected")
        self.assertEqual(report["issues"][0]["code"], "invalid_identity_card")
        self.assertIn("visual_basis", report["issues"][0]["message"])

    def test_audit_rejects_missing_differentiation_anchors(self) -> None:
        card = complete_card()
        card.pop("differentiation")
        report = module.audit_cards(
            {"role_a": card},
            bible(),
            required_roles={"role_a"},
        )

        self.assertEqual(report["status"], "rejected")
        self.assertEqual(report["issues"][0]["code"], "invalid_identity_card")
        self.assertIn("differentiation", report["issues"][0]["message"])

    def test_audit_rejects_missing_chinese_styling_basis(self) -> None:
        card = complete_card()
        card["basis"].pop("rationale_zh")
        report = module.audit_cards(
            {"role_a": card},
            bible(),
            required_roles={"role_a"},
        )

        self.assertEqual(report["status"], "rejected")
        self.assertEqual(report["issues"][0]["code"], "invalid_identity_card")
        self.assertIn("rationale_zh", report["issues"][0]["message"])

    def test_reference_backed_card_does_not_require_no_reference_enrichment(
        self,
    ) -> None:
        card = complete_card()
        card.pop("review_zh")
        card.pop("differentiation")
        card.pop("review_policy")
        card["basis"].pop("rationale_zh")

        report = module.audit_cards(
            {"role_a": card},
            bible(),
            required_roles={"role_a"},
        )

        self.assertEqual(report["status"], "accepted")

    def test_audit_rejects_duplicate_differentiation_anchor(self) -> None:
        first = complete_card()
        second = complete_card()
        second["identity_read"] = (
            "A narrow porcelain scholar turns every sentence into a measured "
            "ritual, using unhurried diction and folded hands to hide impatience. "
            "His immaculate posture makes silence feel administratively binding."
        )
        second["visual_conflicts"] = [
            {"role_id": "role_a", "reserved_traits": "rigid night watch jaw"},
            {"role_id": "role_c", "reserved_traits": "long narrow jaw"},
            {"role_id": "role_d", "reserved_traits": "blind left eye"},
        ]

        report = module.audit_cards(
            {"role_a": first, "role_b": second},
            bible(),
            required_roles={"role_a", "role_b"},
        )

        self.assertEqual(report["status"], "rejected")
        self.assertEqual(
            report["issues"][0]["code"],
            "duplicate_differentiation_anchor",
        )

    def test_audit_rejects_duplicate_visual_basis_axis(self) -> None:
        first = complete_card()
        second = complete_card()
        second["identity_read"] = (
            "A porcelain administrator turns every greeting into a measured "
            "ritual, hiding irritation behind folded hands and exact diction. "
            "The immaculate posture makes silence feel administratively binding, "
            "while a small recessed jaw and ink-stained fingertips keep the "
            "portrait visibly clerical rather than martial or theatrical."
        )
        second["review_zh"] = (
            "这个人物以修长的瓷白脸、内收的小颌和长期执笔形成的干净指尖为识别，"
            "眼睑安静、嘴角克制，站姿端正而略向前倾。深色文官袍和窄玉带收住"
            "肩线，笔墨与纸张的细屑表明其工作环境；整体来自案牍职业、年龄、"
            "服饰与谨慎性格，不主张历史真人长相。"
        )
        second["differentiation"]["anchors"] = {
            "structure": "porcelain cheek plane with a recessed triangular jaw",
            "surface": "ink-stained fingertips under shaved immaculate skin",
            "bearing": "folded hands and a perfectly level administrative head",
        }
        second["visual_basis"] = dict(first["visual_basis"])
        second["visual_conflicts"] = [
            {"role_id": "role_a", "reserved_traits": "rigid night-watch jaw"},
            {"role_id": "role_c", "reserved_traits": "long narrow jaw"},
            {"role_id": "role_d", "reserved_traits": "blind left eye"},
        ]

        report = module.audit_cards(
            {"role_a": first, "role_b": second},
            bible(),
            required_roles={"role_a", "role_b"},
        )

        self.assertEqual(report["status"], "rejected")
        self.assertEqual(
            report["issues"][0]["code"],
            "duplicate_visual_basis_axis",
        )

    def test_audit_rejects_near_duplicate_chinese_reviews(self) -> None:
        first = complete_card()
        second = complete_card()
        second["identity_read"] = (
            "A porcelain administrator turns every greeting into a measured "
            "ritual, hiding irritation behind folded hands and exact diction. "
            "The immaculate posture makes silence feel administratively binding, "
            "while a small recessed jaw and ink-stained fingertips keep the "
            "portrait visibly clerical rather than martial or theatrical."
        )
        second["differentiation"]["anchors"] = {
            "structure": "long porcelain cheek plane with a small recessed jaw",
            "surface": "ink-stained fingertips and immaculate shaved skin",
            "bearing": "folded hands and a head held perfectly level",
        }
        second["visual_basis"] = {
            "identity_pressure": "document work rewards exactness over speed",
            "social_silhouette": "thin clerk frame wrapped by a narrow blue robe",
            "age_and_weathering": "indoor skin marked by ink shadow under the eyes",
            "costume_construction": "stiff crossing collar and a close jade belt",
            "habitual_motion": "fingers align a page edge before answering",
            "non_generic_detail": "two red seal strings hang from the left lapel",
        }
        second["visual_conflicts"] = [
            {"role_id": "role_a", "reserved_traits": "rigid night watch jaw"},
            {"role_id": "role_c", "reserved_traits": "long narrow jaw"},
            {"role_id": "role_d", "reserved_traits": "blind left eye"},
        ]

        report = module.audit_cards(
            {"role_a": first, "role_b": second},
            bible(),
            required_roles={"role_a", "role_b"},
        )

        self.assertEqual(report["status"], "rejected")
        self.assertEqual(report["issues"][0]["code"], "near_duplicate_review_zh")

    def test_audit_rejects_near_duplicate_identity_reads(self) -> None:
        first = complete_card()
        second = complete_card()
        second["face"]["eyes"] = "wide alarmed eyes"
        second["differentiation"]["anchors"] = {
            "structure": "porcelain cheek plane with a recessed triangular jaw",
            "surface": "ink-stained fingertips under shaved immaculate skin",
            "bearing": "folded hands and a perfectly level administrative head",
        }
        second["visual_basis"] = {
            "identity_pressure": "document work rewards exactness over speed",
            "social_silhouette": "thin clerk frame wrapped by a narrow blue robe",
            "age_and_weathering": "indoor skin marked by ink shadow under the eyes",
            "costume_construction": "stiff crossing collar and a close jade belt",
            "habitual_motion": "fingers align a page edge before answering",
            "non_generic_detail": "two red seal strings hang from the left lapel",
        }
        second["review_zh"] = (
            "这个角色像一间整理过度的书房：长而薄的颊面、向后收的三角下颌，"
            "与完全剃净的皮肤组成冷而干净的轮廓。指尖残留墨痕，双手总在腹前叠放，"
            "头颈保持水平，像把不耐烦也编进公文秩序。它来自文吏身份、官袍约束、"
            "中年阶段与克制性格，是项目原创设计而非历史真人长相。"
        )
        second["visual_conflicts"] = [
            {"role_id": "role_a", "reserved_traits": "small watchful eyes"},
            {"role_id": "role_c", "reserved_traits": "long narrow jaw"},
            {"role_id": "role_d", "reserved_traits": "blind left eye"},
        ]
        second["identity_read"] = first["identity_read"]

        report = module.audit_cards(
            {"role_a": first, "role_b": second},
            bible(),
            required_roles={"role_a", "role_b"},
        )

        self.assertEqual(report["status"], "rejected")
        self.assertEqual(report["issues"][0]["code"], "near_duplicate_identity_read")

    def test_audit_rejects_fewer_than_three_conflicts(self) -> None:
        card = complete_card()
        card["visual_conflicts"] = card["visual_conflicts"][:2]

        report = module.audit_cards(
            {"role_a": card},
            bible(),
            required_roles={"role_a"},
        )

        self.assertEqual(report["status"], "rejected")
        self.assertIn("three distinct", report["issues"][0]["message"])

    def test_load_document_reads_cards(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cards.json"
            path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "cards": {"role_a": complete_card()},
                    }
                ),
                encoding="utf-8",
            )

            cards = module.load_document(path)

        self.assertEqual(tuple(cards), ("role_a",))


class DescriptionPromptTests(unittest.TestCase):
    def test_description_mode_uses_face_free_style_board(self) -> None:
        references = planner.build_reference_paths(
            mode="description",
            identity_reference=Path("identity.png"),
            style_reference=Path("head-with-face.png"),
            description_style_reference=Path("style-board.png"),
        )

        self.assertEqual(references, [Path("style-board.png")])

    def test_prompt_contains_all_positive_fields_and_conflict_ids(self) -> None:
        card = complete_card()
        role = bible()["roles"]["role_a"]
        role["identity_card"] = card

        prompt = module.build_description_prompt(
            display_name="角色甲",
            role_id="role_a",
            role=role,
            stage_id="prime",
        )

        for value in card["face"].values():
            self.assertIn(value, prompt)
        for conflict in card["visual_conflicts"]:
            self.assertIn(conflict["role_id"], prompt)
        self.assertIn(card["identity_read"], prompt)
        self.assertIn("project-designed", prompt)
        self.assertIn("not a historical likeness", prompt)
        self.assertNotIn(".;", prompt)
        self.assertIn("full face unobscured", prompt)
        self.assertLessEqual(len(prompt), module.MAX_PROMPT_CHARS)

    def test_prompt_contains_visual_basis(self) -> None:
        card = complete_card()
        role = bible()["roles"]["role_a"]
        role["identity_card"] = card

        prompt = module.build_description_prompt(
            display_name="角色甲",
            role_id="role_a",
            role=role,
            stage_id="prime",
        )

        for value in card["visual_basis"].values():
            self.assertIn(value, prompt)

    def test_negative_prompt_contains_all_reserved_traits(self) -> None:
        card = complete_card()
        role = bible()["roles"]["role_a"]
        role["identity_card"] = card

        negative = module.build_description_negative_prompt(role)

        for conflict in card["visual_conflicts"]:
            self.assertIn(conflict["reserved_traits"], negative)
        self.assertLessEqual(len(negative), module.MAX_NEGATIVE_PROMPT_CHARS)

    def test_repository_cards_cover_current_description_tasks(self) -> None:
        root = Path(__file__).resolve().parents[1]
        cards = module.load_document(
            root / "character_refs" / "_identity_cards.json"
        )
        bible_value = json.loads(
            (root / "character_refs" / "_character_bible.json").read_text(
                encoding="utf-8"
            )
        )
        bible_1_608 = json.loads(
            (
                root / "character_refs" / "_character_bible_1_608.json"
            ).read_text(encoding="utf-8")
        )
        bible_value["roles"].update(bible_1_608["roles"])
        report = module.audit_cards(
            cards,
            bible_value,
            required_roles=set(cards),
        )

        self.assertEqual(report["status"], "accepted", report["issues"])
        self.assertEqual(report["checked"], 126)
        for role_id, card in cards.items():
            self.assertGreaterEqual(
                len(card.get("identity_read", "")),
                module.MIN_IDENTITY_READ_CHARS,
                role_id,
            )
            self.assertTrue(card["basis"].get("inference_rules"), role_id)


if __name__ == "__main__":
    unittest.main()
