from __future__ import annotations

import json
import csv
import tempfile
import unittest
from pathlib import Path

from scripts import curate_no_reference_portraits as curation
from scripts import expand_character_bible_631_882 as expansion
from scripts import identity_cards


def _card() -> dict[str, object]:
    return {
        "review_policy": "no_reference_project_design",
        "visual_basis": {
            "identity_pressure": (
                "secret orders require endurance without visible rank"
            ),
            "social_silhouette": (
                "compact wedge of shoulders under a short envoy cape"
            ),
            "age_and_weathering": (
                "flat windburned cheeks and salt dust along the jaw"
            ),
            "costume_construction": (
                "plain officer robe fitted with a narrow travel cape and satchel"
            ),
            "habitual_motion": (
                "he steps forward first and lets his gaze settle afterward"
            ),
            "non_generic_detail": (
                "satchel corners are polished by repeated courier duty"
            ),
        },
        "review_zh": (
            "夏正的面部识别不依靠浓眉大眼，而是紧凑方颌、平直低眉和持续直视的眼睛。"
            "晒伤的额头与干裂嘴角说明他长期在外执行使命，短须和短披风保持行动利落，"
            "前倾肩线则体现少言、守责和随时出发的性格。造型来自身份、年龄、服饰与气质，"
            "属于项目原创设计，不主张历史真人长相。"
        ),
        "differentiation": {
            "anchors": {
                "structure": "compact square jaw with broad flat cheek planes",
                "surface": "salt-weathered forehead and dry mouth corners",
                "bearing": "forward envoy stance with controlled direct focus",
            },
        },
        "basis": {
            "kind": "project_inference",
            "historical_claim": False,
            "source_fields": [
                "identity_dna",
                "stage_prompts",
                "costume",
                "archetype",
            ],
            "confidence": "project_design_only",
            "historical_appearance_evidence": "none_verified",
            "rationale_zh": (
                "夏正处于中年使者阶段，职业要求他少言、守责并随时出发；"
                "紧凑方颌和直视眼神形成冷静识别点，深色短披风与皮包收束行动轮廓，"
                "晒伤皮肤和前倾肩线来自长期奔走的经历与克制性格。"
            ),
            "inference_rules": [
                "function_shapes_build_and_posture",
                "climate_and_service_shape_skin_and_weathering",
                "stage_age_controls_soft_tissue_and_grooming",
                "costume_silhouette_supports_recognition",
                "avoid_ethnic_religious_and_moral_physiognomy",
                "avoid_actor_and_film_likeness",
            ],
        },
        "face": {
            "silhouette_jaw": "compact square face with a disciplined jaw",
            "forehead_cheekbones": "broad forehead and flat weather-worn cheeks",
            "brows": "straight low brows",
            "eyes": "steady dark eyes with direct focus",
            "nose": "broad straight nose",
            "mouth": "firm compressed mouth",
            "chin_facial_hair": "clean chin and close-cropped black beard",
            "skin_age": "mid-thirties salt-weathered skin",
            "build_neck_posture": "compact shoulders and forward envoy stance",
            "costume_cues": "plain dark officer robe, short cape and leather satchel",
        },
        "distinctive_traits": [
            "disciplined square jaw",
            "steady unblinking eyes",
            "compact envoy posture",
        ],
        "visual_conflicts": [
            {
                "role_id": "gao_gong",
                "reserved_traits": "imperious grand-secretary bearing and dense beard",
            },
            {
                "role_id": "gu_xiancheng",
                "reserved_traits": "long scholar face and literary restraint",
            },
            {
                "role_id": "hai_rui",
                "reserved_traits": "severe ascetic gaze and rigid moral posture",
            },
        ],
        "identity_read": (
            "Xia Zheng reads as a disciplined envoy carrying danger without display: "
            "a compact square jaw, flat weathered cheeks and steady direct eyes "
            "anchor a plain officer silhouette. The close-cropped beard, short cape "
            "and forward stance make loyalty look practical, fatalistic and calm."
        ),
    }


class DocumentApplicationTests(unittest.TestCase):
    def test_curation_clears_reference_and_attaches_identity_card(self) -> None:
        bible = {
            "roles": {
                "xia_zheng": {
                    "display_name": "夏正",
                    "first_episode": 628,
                    "reference_status": "verified-name-matched-reference",
                    "reference_file": "character_refs/web_source/xia_zheng_reference.jpg",
                    "reference_url": "https://example.invalid/xia-zheng",
                    "identity_dna": "old description",
                    "costume": "old costume",
                    "archetype": "old archetype",
                    "stages": {
                        "prime": {
                            "label": "使者",
                            "age": "mid 30s",
                            "prompt": "old prompt",
                        }
                    },
                }
            }
        }
        audit = {
            "references": [
                {
                    "role_ids": ["xia_zheng"],
                    "status": "verified",
                    "person_or_statue": True,
                    "identity_confirmed": True,
                    "source_confirmed": True,
                }
            ]
        }
        manifest = {
            "generated_at": "2026-12-05T00:00:00+00:00",
            "roles": [
                {
                    "key": "xia_zheng",
                    "display_name": "夏正",
                    "local_file": "character_refs/web_source/xia_zheng_reference.jpg",
                    "image_url": "https://example.invalid/image.jpg",
                    "source_page": "https://example.invalid/xia-zheng",
                    "title": "胡宗宪影视剧截图",
                    "source_kind": "360-image-search",
                    "confidence": "contextual-reference-needs-review",
                    "match_scope": "contextual",
                }
            ],
            "summary": {"collected": 1, "missing": 0},
        }
        cards = {"schema_version": 1, "cards": {}}
        curation_doc = {
            "reviewed_at": "2026-12-06",
            "roles": {
                "xia_zheng": {
                    "reason_code": "modern-media-image",
                    "reason": "影视剧截图不是夏正肖像",
                    "reviewed_at": "2026-12-08",
                    "identity_dna": (
                        "compact square face, flat brows, steady direct eyes, "
                        "broad nose and close-cropped beard"
                    ),
                    "costume": "plain dark officer robe, short cape and leather satchel",
                    "archetype": "laconic trusted envoy, loyal and fatalistically brave",
                    "stage_prompts": {
                        "prime": (
                            "mid 30s, close-cropped beard, level gaze and compact "
                            "disciplined envoy bearing"
                        )
                    },
                    "identity_card": _card(),
                }
            },
        }

        result = curation.apply_curation_to_documents(
            curation_doc,
            bibles={"609_882": bible},
            reference_audit=audit,
            source_manifest=manifest,
            cards_document=cards,
        )

        role = result.bibles["609_882"]["roles"]["xia_zheng"]
        self.assertEqual(role["reference_status"], "no-reliable-portrait")
        self.assertEqual(role["reference_file"], "")
        self.assertEqual(role["reference_url"], "")
        self.assertEqual(role["identity_card"], _card())
        self.assertIn("中文审阅", role["portrait_description"])
        self.assertIn(_card()["review_zh"], role["portrait_description"])
        self.assertEqual(
            role["rejected_reference"]["reason_code"],
            "modern-media-image",
        )
        self.assertEqual(
            role["rejected_reference"]["local_file"],
            "character_refs/web_source/xia_zheng_reference.jpg",
        )
        self.assertEqual(
            role["rejected_reference"]["reviewed_at"],
            "2026-12-08",
        )
        self.assertEqual(result.reference_audit["references"][0]["status"], "rejected")
        self.assertEqual(
            result.reference_audit["references"][0]["reviewed_at"],
            "2026-12-08",
        )
        self.assertFalse(result.reference_audit["references"][0]["identity_confirmed"])
        self.assertEqual(result.source_manifest["roles"][0]["local_file"], "")
        self.assertEqual(
            result.source_manifest["roles"][0]["confidence"],
            "rejected-reference",
        )
        self.assertIn("xia_zheng", result.identity_cards["cards"])
        self.assertEqual(
            result.source_manifest["summary"]["collected"],
            0,
        )
        self.assertEqual(result.source_manifest["summary"]["missing"], 1)
        role["rejected_reference"]["quarantine_path"] = "quarantine/xia_zheng.jpg"
        result.source_manifest["roles"][0]["rejection"]["quarantine_path"] = (
            "quarantine/xia_zheng.jpg"
        )
        repeated = curation.apply_curation_to_documents(
            curation_doc,
            bibles=result.bibles,
            reference_audit=result.reference_audit,
            source_manifest=result.source_manifest,
            cards_document=result.identity_cards,
        )
        repeated_role = repeated.bibles["609_882"]["roles"]["xia_zheng"]
        self.assertEqual(
            repeated_role["rejected_reference"]["previous"]["reference_file"],
            "character_refs/web_source/xia_zheng_reference.jpg",
        )
        self.assertEqual(
            repeated.source_manifest["roles"][0]["rejection"]["previous_local_file"],
            "character_refs/web_source/xia_zheng_reference.jpg",
        )
        self.assertEqual(
            repeated_role["rejected_reference"]["quarantine_path"],
            "quarantine/xia_zheng.jpg",
        )
        self.assertEqual(
            repeated.source_manifest["roles"][0]["rejection"]["quarantine_path"],
            "quarantine/xia_zheng.jpg",
        )


class DefaultCurationTests(unittest.TestCase):
    def test_default_curation_has_all_high_risk_roles_and_cards(self) -> None:
        document = curation.load_curation(curation.DEFAULT_CURATION)

        self.assertEqual(set(document["roles"]), set(curation.HIGH_RISK_ROLE_IDS))
        self.assertEqual(len(document["roles"]), 38)
        self.assertIn("chou_luan", document["roles"])
        for role_id, entry in document["roles"].items():
            self.assertTrue(entry["reason_code"], role_id)
            self.assertTrue(entry["display_name"], role_id)
            self.assertTrue(entry["identity_dna"], role_id)
            self.assertTrue(entry["costume"], role_id)
            self.assertGreaterEqual(len(entry["identity_card"]["identity_read"]), 180)
            self.assertGreaterEqual(
                len(entry["identity_card"]["review_zh"]),
                identity_cards.MIN_REVIEW_ZH_CHARS,
            )
            self.assertEqual(
                set(entry["identity_card"]["differentiation"]["anchors"]),
                {"structure", "surface", "bearing"},
            )
            self.assertGreaterEqual(
                len(entry["identity_card"]["basis"]["rationale_zh"]),
                80,
            )

    def test_default_curation_prompts_fit_current_budget(self) -> None:
        document = curation.load_curation()
        bible = json.loads(
            (curation.ROOT / "character_refs" / "_character_bible.json").read_text(
                encoding="utf-8"
            )
        )
        bible_1_608 = json.loads(
            (
                curation.ROOT
                / "character_refs"
                / "_character_bible_1_608.json"
            ).read_text(encoding="utf-8")
        )
        bible["roles"].update(bible_1_608["roles"])
        for role_id, entry in document["roles"].items():
            role = bible["roles"][role_id]
            role = dict(role)
            role["identity_card"] = entry["identity_card"]
            for stage_id in role["stages"]:
                prompt = identity_cards.build_description_prompt(
                    display_name=entry["display_name"],
                    role_id=role_id,
                    role=role,
                    stage_id=stage_id,
                )
                self.assertLessEqual(len(prompt), identity_cards.MAX_PROMPT_CHARS)

    def test_head_plan_only_receives_roles_from_its_own_scope(self) -> None:
        plan = {"reference_crops": {"role_609": {"status": "pending"}}}
        curation_doc = {
            "reviewed_at": "2026-12-06",
            "roles": {
                "role_609": {
                    "reason_code": "modern-media-image",
                    "reason": "not a historical portrait",
                },
                "role_1_608": {
                    "reason_code": "wrong-person-source",
                    "reason": "wrong person",
                },
            },
        }

        curation.update_head_plan_document(
            plan,
            curation_doc=curation_doc,
            style_reference=curation.ROOT / "assets" / "style" / "board.png",
            roles={"role_609": {}},
        )

        self.assertEqual(set(plan["reference_crops"]), {"role_609"})
        self.assertEqual(plan["no_reference_curation"]["roles"], ["role_609"])


class AuditCreationTests(unittest.TestCase):
    def test_identity_enrichment_copies_visual_basis(self) -> None:
        visual_basis = {
            "identity_pressure": "duty compresses the shoulders",
            "social_silhouette": "narrow officer coat and rigid belt",
            "age_and_weathering": "late summer heat reddens the cheeks",
            "costume_construction": "layered cotton collar under plain armor",
            "habitual_motion": "listens with the right ear angled forward",
            "non_generic_detail": "salt bloom marks the sword scabbard tip",
        }
        card = {"basis": {}}
        enrichment = {
            "review_zh": "完整中文审阅",
            "rationale_zh": "完整造型依据",
            "anchors": {
                "structure": "structure",
                "surface": "surface",
                "bearing": "bearing",
            },
            "visual_basis": visual_basis,
        }

        enriched = curation.apply_identity_enrichment(
            card,
            enrichment,
            role_id="role_a",
        )

        self.assertEqual(enriched["visual_basis"], visual_basis)

    def test_missing_reference_audit_rows_are_created_as_rejected(self) -> None:
        audit = {"references": []}
        curation_doc = {
            "reviewed_at": "2026-12-06",
            "roles": {
                "xia_zheng": {
                    "reason_code": "modern-media-image",
                    "reason": "影视剧截图不是夏正肖像",
                }
            },
        }

        curation._update_reference_audit(audit, curation_doc)

        self.assertEqual(len(audit["references"]), 1)
        self.assertEqual(audit["references"][0]["role_ids"], ["xia_zheng"])
        self.assertEqual(audit["references"][0]["status"], "rejected")
        self.assertEqual(audit["summary"]["verified_references"], 0)
        self.assertEqual(audit["summary"]["rejected_references"], 1)


class CollectionReportTests(unittest.TestCase):
    def test_collection_report_tracks_newly_missing_references(self) -> None:
        report = {
            "ready": True,
            "summary": {"collected": 2, "missing": 0},
            "missing": [],
        }
        manifest = {
            "roles": [
                {"key": "keep", "local_file": "keep.jpg", "sha256": "abc"},
                {"key": "reject", "local_file": "", "sha256": ""},
            ]
        }

        curation._update_collection_report(report, manifest)

        self.assertFalse(report["ready"])
        self.assertEqual(report["summary"]["collected"], 1)
        self.assertEqual(report["summary"]["missing"], 1)
        self.assertEqual(report["missing"], ["reject"])


class ImageMetadataTests(unittest.TestCase):
    def test_image_metadata_filters_removed_basenames_from_legacy_paths(self) -> None:
        metadata = {
            "image_count": 2,
            "images": [
                {"path": "D:/old/tools/character_refs/web_source/xia_zheng.jpg"},
                {"path": "D:/old/tools/character_refs/web_source/keep.jpg"},
            ],
        }

        curation._filter_image_metadata(
            metadata,
            removed_paths={Path("D:/current/character_refs/web_source/xia_zheng.jpg")},
        )

        self.assertEqual(metadata["image_count"], 1)
        self.assertEqual(
            metadata["images"],
            [{"path": "D:/old/tools/character_refs/web_source/keep.jpg"}],
        )


class QuarantineTests(unittest.TestCase):
    def test_reference_quarantine_preserves_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "assets" / "ref.jpg"
            source.parent.mkdir()
            source.write_bytes(b"reference-bytes")
            destination = curation.move_reference_to_quarantine(
                source,
                source_root=source.parent,
                quarantine_root=root / "quarantine",
            )

            self.assertFalse(source.exists())
            self.assertEqual(destination.read_bytes(), b"reference-bytes")

    def test_reference_crop_files_are_quarantined_by_role(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            crops = root / "crops"
            crops.mkdir()
            crop = crops / "xia_zheng.png"
            crop.write_bytes(b"crop")

            moved = curation.quarantine_reference_crops(
                ["xia_zheng"],
                crop_root=crops,
                quarantine_root=root / "quarantine",
            )

            self.assertFalse(crop.exists())
            self.assertEqual(moved["xia_zheng"].read_bytes(), b"crop")


class MarkdownTests(unittest.TestCase):
    def test_markdown_states_that_descriptions_are_project_design(self) -> None:
        document = {
            "reviewed_at": "2026-12-06",
            "roles": {
                "xia_zheng": {
                    "reason_code": "modern-media-image",
                    "reason": "影视剧截图不是夏正肖像",
                    "identity_dna": "compact square face",
                    "costume": "dark officer robe",
                    "archetype": "trusted envoy",
                    "stage_prompts": {"prime": "steady gaze"},
                    "identity_card": _card(),
                }
            },
        }

        markdown = curation.render_curation_markdown(document)

        self.assertIn("无可靠参考图", markdown)
        self.assertIn("项目想象", markdown)
        self.assertIn("xia_zheng", markdown)
        self.assertIn("中文审阅", markdown)
        self.assertIn(_card()["review_zh"], markdown)
        self.assertIn("结构锚点", markdown)
        self.assertIn("六维视觉依据", markdown)
        for value in _card()["visual_basis"].values():
            self.assertIn(value, markdown)
        self.assertIn("现代影视", markdown)


class HeadPlanTests(unittest.TestCase):
    def test_high_risk_plan_rows_switch_to_curated_description_mode(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = root / "batch.csv"
            fields = [
                "name",
                "prompt",
                "size",
                "negative_prompt",
                "ref_image",
                "ref_images_json",
                "provider",
                "model",
                "role_id",
                "display_name",
                "first_episode",
                "stage_id",
                "reference_tier",
                "reference_mode",
                "reference_source",
                "conflict_roles",
            ]
            with manifest.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerow(
                    {
                        "name": "xia_zheng_prime",
                        "prompt": "old movie prompt",
                        "size": "16*9",
                        "negative_prompt": "old",
                        "ref_image": "old.jpg",
                        "ref_images_json": '["old.jpg"]',
                        "provider": "new-api-image",
                        "model": "gpt-image-2.6-flare",
                        "role_id": "xia_zheng",
                        "display_name": "夏正",
                        "first_episode": "628",
                        "stage_id": "prime",
                        "reference_tier": "C",
                        "reference_mode": "historical_reference",
                        "reference_source": "old.jpg",
                        "conflict_roles": '["old"]',
                    }
                )
            curation_doc = curation.load_curation()
            role = {
                "display_name": "夏正",
                "identity_dna": "compact square envoy face",
                "costume": "dark officer robe and short cape",
                "archetype": "disciplined trusted envoy",
                "stages": {
                    "prime": {
                        "label": "使者",
                        "age": "mid 30s",
                        "prompt": "steady compact envoy bearing",
                    }
                },
                "identity_card": curation_doc["roles"]["xia_zheng"]["identity_card"],
            }

            curation.update_head_plan_manifests(
                [manifest],
                roles={"xia_zheng": role},
                curation_doc=curation_doc,
                style_reference=Path("assets/style/609_style_board_no_face.png"),
            )

            with manifest.open("r", encoding="utf-8-sig", newline="") as handle:
                updated = next(csv.DictReader(handle))

        self.assertEqual(updated["reference_mode"], "description")
        self.assertTrue(
            updated["ref_image"].endswith(
                "assets/style/609_style_board_no_face.png"
            )
        )
        self.assertIn("Xia Zheng reads as a disciplined envoy", updated["prompt"])
        self.assertIn("different person", updated["negative_prompt"])
        self.assertNotIn("old.jpg", updated["ref_images_json"])


class ExpansionPreservationTests(unittest.TestCase):
    def test_bible_expansion_preserves_no_reference_curation(self) -> None:
        existing = {
            "nikan_wailan": {
                "display_name": "尼堪外兰",
                "reference_status": "no-reliable-portrait",
                "identity_dna": "curated description",
                "reference_file": "",
                "stages": {"prime": {"prompt": "curated prompt"}},
            }
        }

        expansion.merge_role_specs(existing)

        self.assertEqual(
            existing["nikan_wailan"]["reference_status"],
            "no-reliable-portrait",
        )
        self.assertEqual(
            existing["nikan_wailan"]["identity_dna"],
            "curated description",
        )
        self.assertEqual(
            existing["nikan_wailan"]["stages"]["prime"]["prompt"],
            "curated prompt",
        )


if __name__ == "__main__":
    unittest.main()
