from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

from scripts import head_review_app


def write_png(
    path: Path,
    color: str = "#9b2f2b",
    size: tuple[int, int] = (320, 180),
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, format="PNG")


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


class HeadReviewFixture:
    def __init__(self, root: Path) -> None:
        self.root = root
        write_json(
            root / "character_refs/_character_bible.json",
            {
                "schema_version": 2,
                "batch": {"start_episode": 609, "end_episode": 882},
                "roles": {
                    "chou_luan": {
                        "display_name": "仇鸾",
                        "first_episode": 611,
                        "identity_dna": "soft heavy jowls and half-lidded eyes",
                        "costume": "dark red military robe",
                        "archetype": "arrogant opportunist",
                        "reference_status": "verified-name-matched-reference",
                        "reference_file": "",
                        "stages": {
                            "prime": {
                                "label": "专权",
                                "age": "mid 40s",
                                "prompt": "pompous military bearing",
                            },
                            "decline": {
                                "label": "失势",
                                "age": "around 50",
                                "prompt": "fear and paranoia",
                            },
                        },
                    },
                    "xu_jie": {
                        "display_name": "徐阶",
                        "first_episode": 611,
                        "identity_dna": "long pale oval face and narrow hooded eyes",
                        "costume": "black gauze cap and deep blue-purple robe",
                        "archetype": "patient strategist",
                        "reference_status": "verified-name-matched-reference",
                        "reference_file": "character_refs/xu_jie_reference.jpg",
                        "stages": {
                            "young": {
                                "label": "青年",
                                "age": "early 30s",
                                "prompt": "black hair and calm eyes",
                            }
                        },
                    },
                    "hu_zongxian": {
                        "display_name": "胡宗宪",
                        "first_episode": 620,
                        "identity_dna": "narrow vertical face and heavy-lidded eyes",
                        "costume": "dark blue official robe",
                        "archetype": "pragmatic strategist",
                        "reference_status": "no-reliable-portrait",
                        "reference_file": (
                            "character_refs/web_source/"
                            "hu_zongxian_rejected_reference.jpg"
                        ),
                        "stages": {
                            "prime": {
                                "label": "壮年",
                                "age": "early 40s",
                                "prompt": "short pointed goatee",
                            }
                        },
                    },
                },
            },
        )
        write_json(
            root / "character_refs/_character_bible_1_608.json",
            {
                "schema_version": 2,
                "batch": {"start_episode": 1, "end_episode": 608},
                "roles": {
                    "zhu_yuanzhang": {
                        "display_name": "朱元璋",
                        "first_episode": 1,
                        "identity_dna": "long decisive face with a strong jaw",
                        "costume": "red rebel commander robe",
                        "archetype": "disciplined rebel commander",
                        "reference_status": "verified-name-matched-reference",
                        "reference_file": "",
                        "stages": {
                            "prime": {
                                "label": "义军",
                                "age": "early 30s",
                                "prompt": "resolute rebel commander",
                            }
                        },
                    }
                },
            },
        )
        write_png(root / "character_refs/xu_jie_reference.jpg")
        preferred_reference = (
            root / "character_refs/preferred_refs/xu_jie_reference.jpg"
        )
        rejected_reference = (
            root
            / "character_refs/web_source/"
            "hu_zongxian_rejected_reference.jpg"
        )
        write_png(preferred_reference, "#5f4a7a")
        write_png(rejected_reference, "#2f6f6a")
        write_json(
            root / "character_refs/_reference_audit.json",
            {
                "schema_version": 1,
                "references": [
                    {
                        "role_ids": ["xu_jie"],
                        "person": "Xu Jie",
                        "local_file": (
                            "character_refs/preferred_refs/"
                            "xu_jie_reference.jpg"
                        ),
                        "sha256": hashlib.sha256(
                            preferred_reference.read_bytes()
                        ).hexdigest(),
                        "status": "verified",
                        "person_or_statue": True,
                        "identity_confirmed": True,
                        "source_confirmed": True,
                        "verified_source_page": (
                            "https://example.test/xu-jie"
                        ),
                        "reviewed_at": "2026-12-10",
                    },
                    {
                        "role_ids": ["hu_zongxian"],
                        "local_file": (
                            "character_refs/web_source/"
                            "hu_zongxian_rejected_reference.jpg"
                        ),
                        "sha256": hashlib.sha256(
                            rejected_reference.read_bytes()
                        ).hexdigest(),
                        "status": "rejected",
                        "person_or_statue": False,
                        "identity_confirmed": False,
                        "source_confirmed": False,
                        "rejection_code": "non-portrait-reference",
                        "rejection_reason": "测试：原图是地图，不是人物图。",
                        "reviewed_at": "2026-12-10",
                    },
                ],
            },
        )
        write_json(
            root / "ai_manifests/第611集_manifest.csv.json",
            {},
        )
        (root / "ai_manifests").mkdir(parents=True, exist_ok=True)
        (root / "ai_manifests/第611集_manifest.csv").write_text(
            "name,prompt,size\n611_001,徐阶与仇鸾在殿中陈词,1920*1080\n",
            encoding="utf-8",
        )
        (root / "ai_manifests/第620集_manifest.csv").write_text(
            "name,prompt,size\n620_001,胡宗宪与赵文华,1920*1080\n",
            encoding="utf-8",
        )
        write_png(root / "assets/character_heads/xu_jie_young.png", "#465a72")
        write_png(
            root / "assets/character_figures_v1/xu_jie_young.png",
            "#274a62",
            (180, 320),
        )
        write_png(
            root / "assets/character_half_bodies/hu_zongxian_prime.png",
            "#4b5b36",
            (220, 280),
        )
        write_png(
            root / "productions/609_882_head_candidates_20261206/candidates/xu_jie_young.png",
            "#7a3e32",
        )
        write_png(
            root / "productions/609_882_head_candidates_20261206/candidates/chou_luan_prime.png",
            "#6f4f32",
        )
        write_png(
            root / "productions/609_882_head_candidates_20261206/candidates/hu_zongxian_prime.png",
            "#365f4a",
        )
        write_png(
            root
            / "productions/609_style_heads_1_608_20261207/"
            "heads_final_1792x1024/zhu_yuanzhang_prime.png",
            "#6e352e",
        )
        write_png(
            root / "productions/609_882_head_style_postpass_20261207/heads_style_balanced_final_1792x1024/xu_jie_young.png",
            "#9c6f28",
        )
        write_json(
            root / "productions/609_882_head_candidates_20261206/plan.json",
            {
                "rows": {
                    "chou_luan_prime": {
                        "name": "chou_luan_prime",
                        "prompt": "Ming bust prompt for Chou Luan",
                        "negative_prompt": "no text",
                        "size": "1792*1024",
                        "ref_image": str(
                            root / "assets/style/609_style_board_no_face.png"
                        ),
                        "ref_images_json": "[]",
                        "provider": "new-api-image",
                        "model": "gpt-image-2.6-flare",
                        "role_id": "chou_luan",
                        "display_name": "仇鸾",
                        "first_episode": "611",
                        "stage_id": "prime",
                    },
                    "xu_jie_young": {
                        "name": "xu_jie_young",
                        "prompt": "Ming bust prompt for Xu Jie",
                        "negative_prompt": "no text",
                        "size": "1792*1024",
                        "ref_image": str(
                            root / "character_refs/xu_jie_reference.jpg"
                        ),
                        "ref_images_json": json.dumps(
                            [str(root / "character_refs/xu_jie_reference.jpg")]
                        ),
                        "provider": "new-api-image",
                        "model": "gpt-image-2.6-flare",
                        "role_id": "xu_jie",
                        "display_name": "徐阶",
                        "first_episode": "611",
                        "stage_id": "young",
                    },
                    "hu_zongxian_prime": {
                        "name": "hu_zongxian_prime",
                        "prompt": "Ming bust prompt for Hu Zongxian",
                        "negative_prompt": "no text",
                        "size": "1792*1024",
                        "ref_image": str(
                            root / "assets/style/609_style_board_no_face.png"
                        ),
                        "ref_images_json": "[]",
                        "provider": "new-api-image",
                        "model": "gpt-image-2.6-flare",
                        "role_id": "hu_zongxian",
                        "display_name": "胡宗宪",
                        "first_episode": "620",
                        "stage_id": "prime",
                    },
                }
            },
        )
        write_png(root / "assets/style/609_style_board_no_face.png")
        approved_path = root / "assets/character_heads/xu_jie_young.png"
        approved_figure_path = root / "assets/character_figures_v1/xu_jie_young.png"
        write_json(
            root / "character_refs/_release_approvals.json",
            {
                "schema_version": 1,
                "approvals": [
                    {
                        "role_id": "xu_jie",
                        "stage_id": "young",
                        "kind": "head",
                        "path": "assets/character_heads/xu_jie_young.png",
                        "sha256": hashlib.sha256(
                            approved_path.read_bytes()
                        ).hexdigest(),
                        "operator": "human-review",
                        "reason": "Approved canonical identity head",
                        "approved_at": "2026-12-05T00:00:00+08:00",
                        "library_id": "609_882",
                    },
                    {
                        "role_id": "xu_jie",
                        "stage_id": "young",
                        "kind": "figure",
                        "path": "assets/character_figures_v1/xu_jie_young.png",
                        "sha256": hashlib.sha256(
                            approved_figure_path.read_bytes()
                        ).hexdigest(),
                        "operator": "human-review",
                        "reason": "Approved canonical full-body figure",
                        "approved_at": "2026-12-05T00:00:00+08:00",
                        "library_id": "609_882",
                    },
                ],
            },
        )


class HeadReviewDataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        HeadReviewFixture(self.root)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_builds_stage_candidates_references_and_episode_map(self) -> None:
        data = head_review_app.build_review_data(self.root)

        self.assertEqual(data["episode_range"]["start"], 1)
        self.assertEqual(data["episode_range"]["end"], 882)
        self.assertEqual(
            data["episode_range"]["manifest_episodes"],
            [611, 620],
        )
        roles = {role["role_id"]: role for role in data["roles"]}
        self.assertEqual(roles["zhu_yuanzhang"]["library_id"], "1_608")
        self.assertEqual(roles["zhu_yuanzhang"]["first_episode"], 1)
        self.assertEqual(roles["xu_jie"]["reference"]["kind"], "image")
        self.assertEqual(
            roles["xu_jie"]["reference"]["relative_path"],
            "character_refs/preferred_refs/xu_jie_reference.jpg",
        )
        self.assertEqual(roles["xu_jie"]["reference"]["status"], "verified")
        self.assertEqual(roles["hu_zongxian"]["reference"]["kind"], "missing")
        stages = {
            stage["asset_key"]: stage
            for role in data["roles"]
            for stage in role["stages"]
        }
        xu_stage = stages["609_882:xu_jie:young:head"]
        self.assertEqual(xu_stage["appearances"], [611])
        self.assertEqual(
            {candidate["source"] for candidate in xu_stage["candidates"]},
            {"当前正式版", "609 定稿风格", "初轮候选"},
        )
        self.assertEqual(len(xu_stage["candidates"]), 3)
        self.assertEqual(
            len({candidate["sha256"] for candidate in xu_stage["candidates"]}),
            3,
        )

    def test_rejected_non_portrait_reference_is_not_exposed(self) -> None:
        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        reference = roles["hu_zongxian"]["reference"]

        self.assertEqual(reference["kind"], "missing")
        self.assertEqual(reference["status"], "rejected")
        self.assertEqual(reference["rejection_code"], "non-portrait-reference")
        self.assertIn("不是人物图", reference["reason"])
        self.assertNotIn("id", reference)
        self.assertNotIn("thumb_url", reference)

    def test_reference_missing_from_audit_fails_closed(self) -> None:
        audit_path = self.root / "character_refs/_reference_audit.json"
        audit = json.loads(audit_path.read_text(encoding="utf-8"))
        audit["references"] = [
            record
            for record in audit["references"]
            if record["role_ids"] != ["xu_jie"]
        ]
        write_json(audit_path, audit)

        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        reference = roles["xu_jie"]["reference"]

        self.assertEqual(reference["kind"], "missing")
        self.assertIn("未列入", reference["reason"])
        self.assertEqual(
            roles["xu_jie"]["description"]["reference_status"],
            "not-audited",
        )
        self.assertEqual(
            reference["role_status"],
            "verified-name-matched-reference",
        )

    def test_reference_hash_mismatch_fails_closed(self) -> None:
        write_png(
            self.root / "character_refs/preferred_refs/xu_jie_reference.jpg",
            "#aa3366",
        )

        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        reference = roles["xu_jie"]["reference"]

        self.assertEqual(reference["kind"], "missing")
        self.assertEqual(reference["status"], "audit-hash-mismatch")
        self.assertIn("SHA-256", reference["reason"])

    def test_verified_reference_still_requires_person_confirmation(self) -> None:
        audit_path = self.root / "character_refs/_reference_audit.json"
        audit = json.loads(audit_path.read_text(encoding="utf-8"))
        xu_record = next(
            record
            for record in audit["references"]
            if record["role_ids"] == ["xu_jie"]
        )
        xu_record["person_or_statue"] = False
        write_json(audit_path, audit)

        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        reference = roles["xu_jie"]["reference"]

        self.assertEqual(reference["kind"], "missing")
        self.assertEqual(reference["status"], "rejected-non-person")
        self.assertIn("目标人物画像", reference["reason"])

    def test_loads_621_700_head_candidates(self) -> None:
        write_png(
            self.root
            / "productions/621_700_head_candidates_20261209/candidates/"
            "xu_jie_young__geometry.png",
            "#8a5b36",
        )

        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        stage = roles["xu_jie"]["stages"][0]

        self.assertIn(
            "621-700 本轮",
            {candidate["source"] for candidate in stage["candidates"]},
        )

    def test_strict_621_700_delivery_replaces_fallback_candidate_pool(self) -> None:
        write_png(
            self.root
            / "productions/621_700_head_candidates_20261209/candidates/"
            "xu_jie_young__geometry.png",
            "#8a5b36",
        )
        for index in range(1, 4):
            write_png(
                self.root
                / (
                    "productions/621_700_head_candidates_20261209/"
                    f"selected_621_700_strict/xu_jie_young__q{index:02d}.png"
                ),
                f"#{80 + index:02x}5b36",
            )

        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        stage = roles["xu_jie"]["stages"][0]

        self.assertEqual(stage["candidate_count"], 4)
        self.assertEqual(
            [candidate["source"] for candidate in stage["candidates"]].count(
                "621-700 严格合格"
            ),
            3,
        )
        self.assertIn(
            "已定稿归档",
            {candidate["source"] for candidate in stage["candidates"]},
        )

        audit_data = head_review_app.build_review_data(
            self.root,
            strict_delivery=False,
        )
        audit_roles = {role["role_id"]: role for role in audit_data["roles"]}
        audit_stage = audit_roles["xu_jie"]["stages"][0]
        self.assertIn(
            "621-700 本轮",
            {candidate["source"] for candidate in audit_stage["candidates"]},
        )

    def test_strict_621_882_delivery_takes_precedence_over_621_700_delivery(self) -> None:
        for relative_root, label in (
            (
                "productions/621_700_head_candidates_20261209/"
                "selected_621_700_strict",
                "621-700 严格合格",
            ),
            (
                "productions/621_882_head_candidates_20261209/selected_621_882_strict",
                "621-882 严格合格",
            ),
        ):
            for index in range(1, 4):
                write_png(
                    self.root / relative_root / f"xu_jie_young__q{index:02d}.png",
                    f"#{80 + index:02x}5b36",
                )

        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        stage = roles["xu_jie"]["stages"][0]

        self.assertEqual(stage["candidate_count"], 4)
        self.assertEqual(
            [candidate["source"] for candidate in stage["candidates"]].count(
                "621-882 严格合格"
            ),
            3,
        )
        self.assertIn(
            "已定稿归档",
            {candidate["source"] for candidate in stage["candidates"]},
        )

    def test_loads_621_882_head_candidates(self) -> None:
        write_png(
            self.root
            / "productions/621_882_head_candidates_20261209/candidates/"
            "xu_jie_young__c01.png",
            "#754c2f",
        )

        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        stage = roles["xu_jie"]["stages"][0]

        self.assertIn(
            "621-882 本轮",
            {candidate["source"] for candidate in stage["candidates"]},
        )

    def test_loads_621_882_style_postpass_candidates(self) -> None:
        write_png(
            self.root
            / "productions/621_882_head_candidates_20261209/style_postpass/"
            "xu_jie_young__c02.png",
            "#674a2e",
        )

        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        stage = roles["xu_jie"]["stages"][0]

        self.assertIn(
            "621-882 风格修正",
            {candidate["source"] for candidate in stage["candidates"]},
        )

    def test_loads_621_882_candidates_in_1_608_library(self) -> None:
        write_png(
            self.root
            / "productions/621_882_head_candidates_20261209/candidates/"
            "zhu_yuanzhang_prime__c03.png",
            "#664b30",
        )

        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        stage = roles["zhu_yuanzhang"]["stages"][0]

        self.assertIn(
            "621-882 本轮",
            {candidate["source"] for candidate in stage["candidates"]},
        )

    def test_attaches_quality_scores_and_sorts_candidates(self) -> None:
        candidate_paths = [
            self.root
            / "productions/609_882_head_candidates_20261206/candidates/"
            "xu_jie_young.png",
            self.root
            / "productions/609_882_head_style_postpass_20261207/"
            "heads_style_balanced_final_1792x1024/xu_jie_young.png",
        ]
        quality_rows = []
        for index, path in enumerate(candidate_paths):
            quality_rows.append(
                {
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "relative_path": path.relative_to(self.root).as_posix(),
                    "protected": index == 0,
                    "score": 61.0 + index * 20,
                    "grade": "good",
                    "score_basis": "identity_style_face",
                    "components": {
                        "identity": 70.0,
                        "style": 82.0,
                        "face": 91.0,
                    },
                    "measurements": {},
                    "hard_failures": [],
                }
            )
        write_json(
            self.root / "review/head_review/candidate_quality.json",
            {"schema_version": 1, "candidates": quality_rows},
        )

        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        stage = roles["xu_jie"]["stages"][0]
        scored = [
            candidate
            for candidate in stage["candidates"]
            if candidate.get("quality") and not candidate["quality"].get("provisional")
        ]

        self.assertEqual(len(scored), 2)
        self.assertGreaterEqual(
            scored[0]["quality"]["score"],
            scored[1]["quality"]["score"],
        )
        self.assertEqual(scored[0]["quality"]["score"], 81.0)
        self.assertTrue(
            all(candidate.get("quality") for candidate in stage["candidates"])
        )

    def test_duplicate_hash_quality_uses_the_highest_score(self) -> None:
        path = (
            self.root
            / "productions/609_882_head_style_postpass_20261207/"
            "heads_style_balanced_final_1792x1024/xu_jie_young.png"
        )
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        write_json(
            self.root / "review/head_review/candidate_quality.json",
            {
                "schema_version": 1,
                "candidates": [
                    {
                        "sha256": digest,
                        "relative_path": (
                            "productions/609_882_head_style_postpass_20261207/"
                            "heads_style_balanced_final_1792x1024/"
                            "xu_jie_young.png"
                        ),
                        "score": 61.0,
                        "grade": "good",
                        "score_basis": "identity_style_face",
                        "components": {},
                        "measurements": {},
                        "hard_failures": [],
                    },
                    {
                        "sha256": digest,
                        "relative_path": (
                            "productions/621_700_head_candidates_20261209/"
                            "candidates/copied_xu_jie_young.png"
                        ),
                        "score": 93.0,
                        "grade": "excellent",
                        "score_basis": "identity_style_face",
                        "components": {},
                        "measurements": {},
                        "hard_failures": [],
                    },
                ],
            },
        )

        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        stage = roles["xu_jie"]["stages"][0]
        candidate = next(
            (
                item
                for item in stage["candidates"]
                if item["filename"] == "xu_jie_young.png"
                and item["source"].startswith("609 ")
            ),
            None,
        )
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate["quality"]["score"], 93.0)
        return
        candidate = next(
            item
            for item in stage["candidates"]
            if item["filename"] == "xu_jie_young.png"
            and item["source"] == "609 瀹氱椋庢牸"
        )

        self.assertEqual(candidate["quality"]["score"], 93.0)

    def test_provisional_quality_never_presents_style_only_as_a_score(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "candidate.png"
            write_png(path, size=(1792, 1024))

            quality = head_review_app._provisional_candidate_quality(path, "head")

        self.assertTrue(quality["provisional"])
        self.assertIsNone(quality["score"])
        self.assertIn(quality["grade"], {"unscored", "reject"})
        self.assertEqual(quality["score_basis"], "style_only")
        self.assertIn("identity_unmeasured", quality["warnings"])

    def test_collects_all_1_608_candidate_batches_including_suffixed_files(
        self,
    ) -> None:
        write_png(
            self.root
            / "productions/609_style_heads_1_608_pilot_20261207/"
            "candidates/zhu_yuanzhang_prime__ainc.png",
            "#7b3d48",
        )
        write_png(
            self.root
            / "productions/609_style_heads_1_608_pilot_20261207/"
            "local_hybrid/candidates/zhu_yuanzhang_prime__identity.png",
            "#496b55",
        )
        write_png(
            self.root
            / "productions/609_style_heads_1_608_retry_20261207/"
            "candidates/zhu_yuanzhang_prime__balanced.png",
            "#355f82",
        )
        write_png(
            self.root
            / "productions/609_style_heads_1_608_round3_20261207/"
            "candidates/zhu_yuanzhang_prime__graphic.png",
            "#89623b",
        )

        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        zhu_stage = roles["zhu_yuanzhang"]["stages"][0]

        self.assertEqual(zhu_stage["candidate_count"], 5)
        self.assertEqual(
            {candidate["source"] for candidate in zhu_stage["candidates"]},
            {
                "609 定稿风格",
                "AINC 全量候选",
                "本地混合候选",
                "定向返工",
                "第三轮返工",
            },
        )

    def test_collects_609_style_refinement_and_identity_rebuild_candidates(
        self,
    ) -> None:
        write_png(
            self.root
            / "productions/609_882_head_style_refinement_20261207/"
            "candidates/xu_jie_young.png",
            "#6e4c7a",
        )
        write_png(
            self.root
            / "productions/609_identity_global_rebuild_20261208/"
            "candidates/xu_jie_young__balanced.png",
            "#2f7567",
        )
        write_png(
            self.root
            / "productions/609_identity_global_rebuild_20261208/"
            "conflictfix_round1_candidates/"
            "conflictfix__xu_jie_young__geometry.png",
            "#754f35",
        )

        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        xu_stage = roles["xu_jie"]["stages"][0]

        self.assertEqual(xu_stage["candidate_count"], 6)
        self.assertEqual(
            {candidate["source"] for candidate in xu_stage["candidates"]},
            {
                "当前正式版",
                "609 定稿风格",
                "初轮候选",
                "风格重绘候选",
                "身份重建候选",
                "身份重建·conflictfix_round1",
            },
        )

    def test_shows_generated_head_and_figure_candidates_in_the_matching_views(
        self,
    ) -> None:
        write_png(
            self.root
            / "review/head_review/candidates/"
            "xu_jie_young__regen__test.png",
            "#4f6b62",
        )
        write_png(
            self.root
            / "review/head_review/candidates/"
            "xu_jie_young__figure__c01__test.png",
            "#6b4e72",
            (736, 1312),
        )

        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        stage = roles["xu_jie"]["stages"][0]

        self.assertIn(
            "页面重生成",
            {candidate["source"] for candidate in stage["assets"]["head"]["candidates"]},
        )
        self.assertNotIn(
            "页面生成全身候选",
            {candidate["source"] for candidate in stage["assets"]["head"]["candidates"]},
        )
        self.assertIn(
            "页面生成全身候选",
            {candidate["source"] for candidate in stage["assets"]["figure"]["candidates"]},
        )
        self.assertNotIn(
            "页面重生成",
            {candidate["source"] for candidate in stage["assets"]["figure"]["candidates"]},
        )

    def test_presentation_state_reuses_identity_candidates(self) -> None:
        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        decline = next(
            stage
            for stage in roles["chou_luan"]["stages"]
            if stage["stage_id"] == "decline"
        )

        self.assertGreater(decline["candidate_count"], 0)
        self.assertEqual(
            decline["candidates"][0]["source"],
            "复用「专权」身份",
        )

    def test_release_approved_head_counts_as_finalized(self) -> None:
        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        stage = roles["xu_jie"]["stages"][0]
        approved_candidate = next(
            candidate
            for candidate in stage["candidates"]
            if candidate["source"] == "当前正式版"
        )

        self.assertEqual(data["summary"]["finalized_count"], 1)
        self.assertEqual(stage["finalization"]["approval_kind"], "release_approval")
        self.assertEqual(
            stage["finalization"]["candidate_id"],
            approved_candidate["id"],
        )
        self.assertEqual(
            stage["finalization"]["finalized_path"],
            "assets/character_heads/xu_jie_young.png",
        )

    def test_release_approval_matches_strict_copy_by_sha256(self) -> None:
        write_png(
            self.root
            / "productions/621_700_head_candidates_20261209/"
            "selected_621_700_strict/xu_jie_young__q01.png",
            "#465a72",
        )

        data = head_review_app.build_review_data(self.root)
        stage = next(
            stage
            for role in data["roles"]
            for stage in role["stages"]
            if stage["asset_key"] == "609_882:xu_jie:young:head"
        )
        strict_candidate = next(
            candidate
            for candidate in stage["candidates"]
            if candidate["filename"] == "xu_jie_young__q01.png"
        )

        self.assertEqual(stage["finalization"]["approval_kind"], "release_approval")
        self.assertEqual(
            stage["finalization"]["candidate_id"],
            strict_candidate["id"],
        )

    def test_workspace_finalization_inherits_across_library_duplicates(self) -> None:
        bible_path = self.root / "character_refs/_character_bible_1_608.json"
        bible = json.loads(bible_path.read_text(encoding="utf-8"))
        main_bible = json.loads(
            (self.root / "character_refs/_character_bible.json").read_text(
                encoding="utf-8"
            )
        )
        bible["roles"]["xu_jie"] = main_bible["roles"]["xu_jie"]
        write_json(bible_path, bible)
        write_png(
            self.root
            / "productions/621_700_head_candidates_20261209/"
            "selected_621_700_strict/xu_jie_young__q01.png",
            "#465a72",
        )
        approved = self.root / "assets/character_heads/xu_jie_young.png"
        write_json(
            self.root / "review/head_review/state/finalizations.json",
            {
                "schema_version": 1,
                "assets": {
                    "609_882:xu_jie:young:head": {
                        "library_id": "609_882",
                        "role_id": "xu_jie",
                        "display_name": "Xu Jie",
                        "stage_id": "young",
                        "stage_label": "Young",
                        "kind": "head",
                        "candidate_id": "old-candidate",
                        "candidate_source": "old source",
                        "source_path": (
                            "assets/character_heads/xu_jie_young.png"
                        ),
                        "sha256": hashlib.sha256(
                            approved.read_bytes()
                        ).hexdigest(),
                        "finalized_path": (
                            "review/head_review/finalized_heads/"
                            "xu_jie_young.png"
                        ),
                        "finalized_at": "2026-12-09T00:00:00+00:00",
                    }
                },
            },
        )

        data = head_review_app.build_review_data(self.root)
        stages = {
            stage["asset_key"]: stage
            for role in data["roles"]
            for stage in role["stages"]
        }

        for asset_key in (
            "609_882:xu_jie:young:head",
            "1_608:xu_jie:young:head",
        ):
            stage = stages[asset_key]
            strict_candidate = next(
                candidate
                for candidate in stage["candidates"]
                if candidate["filename"] == "xu_jie_young__q01.png"
            )
            self.assertEqual(
                stage["finalization"]["approval_kind"],
                "workspace_finalization",
            )
            self.assertEqual(
                stage["finalization"]["candidate_id"],
                strict_candidate["id"],
            )

    def test_finalized_asset_outside_strict_three_is_kept_as_archive(self) -> None:
        write_png(
            self.root
            / "productions/621_700_head_candidates_20261209/"
            "selected_621_700_strict/xu_jie_young__q01.png",
            "#123456",
        )
        finalized_path = (
            self.root
            / "review/head_review/finalized_heads/xu_jie_young.png"
        )
        write_png(finalized_path, "#abcdef")
        finalized_sha256 = hashlib.sha256(finalized_path.read_bytes()).hexdigest()
        write_json(
            self.root / "review/head_review/state/finalizations.json",
            {
                "schema_version": 1,
                "assets": {
                    "609_882:xu_jie:young:head": {
                        "library_id": "609_882",
                        "role_id": "xu_jie",
                        "display_name": "Xu Jie",
                        "stage_id": "young",
                        "stage_label": "Young",
                        "kind": "head",
                        "candidate_id": "old-candidate",
                        "candidate_source": "old source",
                        "source_path": (
                            "assets/character_heads/xu_jie_young.png"
                        ),
                        "sha256": finalized_sha256,
                        "finalized_path": (
                            "review/head_review/finalized_heads/"
                            "xu_jie_young.png"
                        ),
                        "finalized_at": "2026-12-09T00:00:00+00:00",
                    }
                },
            },
        )

        data = head_review_app.build_review_data(self.root)
        stage = next(
            stage
            for role in data["roles"]
            for stage in role["stages"]
            if stage["asset_key"] == "609_882:xu_jie:young:head"
        )
        archive = next(
            candidate
            for candidate in stage["candidates"]
            if candidate["source"] == "已定稿归档"
        )

        self.assertEqual(archive["sha256"], finalized_sha256)
        self.assertEqual(
            stage["finalization"]["candidate_id"],
            archive["id"],
        )

    def test_exposes_only_head_and_figure_asset_kinds(self) -> None:
        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        xu_stage = roles["xu_jie"]["stages"][0]
        hu_stage = roles["hu_zongxian"]["stages"][0]
        kinds = {item["id"]: item for item in data["asset_kinds"]}

        self.assertEqual(kinds["head"]["available_count"], 5)
        self.assertEqual(kinds["figure"]["available_count"], 1)
        self.assertEqual(set(kinds), {"head", "figure"})
        self.assertEqual(
            xu_stage["assets"]["figure"]["candidates"][0]["relative_path"],
            "assets/character_figures_v1/xu_jie_young.png",
        )
        self.assertEqual(
            xu_stage["assets"]["figure"]["finalization"]["approval_kind"],
            "release_approval",
        )
        self.assertNotIn("figure", hu_stage["assets"])
        self.assertNotIn("half_body", hu_stage["assets"])

    def test_finalize_supports_figure_asset_kind(self) -> None:
        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        figure_asset = roles["xu_jie"]["stages"][0]["assets"]["figure"]

        result = head_review_app.finalize_selections(
            self.root,
            [
                {
                    "asset_key": figure_asset["asset_key"],
                    "candidate_id": figure_asset["candidates"][0]["id"],
                }
            ],
            data=data,
        )

        record = result["assets"][figure_asset["asset_key"]]
        self.assertEqual(record["kind"], "figure")
        self.assertTrue(
            record["finalized_path"].startswith(
                "review/head_review/finalized_figures/"
            )
        )

    def test_finalize_copies_selected_candidate_and_records_hash(self) -> None:
        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        stage = roles["xu_jie"]["stages"][0]
        candidate = next(
            item for item in stage["candidates"] if item["source"] == "609 定稿风格"
        )

        result = head_review_app.finalize_selections(
            self.root,
            [{"asset_key": stage["asset_key"], "candidate_id": candidate["id"]}],
            data=data,
        )

        record = result["assets"][stage["asset_key"]]
        finalized = self.root / record["finalized_path"]
        self.assertTrue(finalized.is_file())
        self.assertEqual(
            hashlib.sha256(finalized.read_bytes()).hexdigest(),
            candidate["sha256"],
        )
        state = json.loads(
            (
                self.root
                / "review/head_review/state/finalizations.json"
            ).read_text(encoding="utf-8")
        )
        self.assertEqual(
            state["assets"][stage["asset_key"]]["candidate_id"],
            candidate["id"],
        )

    def test_finalize_rejects_candidate_from_another_stage(self) -> None:
        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        first = roles["xu_jie"]["stages"][0]
        second = roles["hu_zongxian"]["stages"][0]
        foreign_candidate = second["candidates"][0]["id"]

        with self.assertRaisesRegex(ValueError, "candidate does not belong"):
            head_review_app.finalize_selections(
                self.root,
                [
                    {
                        "asset_key": first["asset_key"],
                        "candidate_id": foreign_candidate,
                    }
                ],
                data=data,
            )

    def test_delete_candidate_moves_file_to_recoverable_quarantine(self) -> None:
        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        stage = roles["xu_jie"]["stages"][0]
        candidate = next(
            item for item in stage["candidates"] if item["source"] == "初轮候选"
        )
        source_path = self.root / candidate["relative_path"]
        self.assertTrue(candidate["deletable"])
        self.assertTrue(source_path.is_file())

        result = head_review_app.delete_review_candidate(
            self.root,
            asset_key=stage["asset_key"],
            candidate_id=candidate["id"],
            data=data,
        )

        self.assertFalse(source_path.exists())
        trash_path = self.root / result["trash_path"]
        self.assertTrue(trash_path.is_file())
        self.assertEqual(
            hashlib.sha256(trash_path.read_bytes()).hexdigest(),
            candidate["sha256"],
        )
        record = json.loads(
            (self.root / result["deletion_record_path"]).read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(record["asset_key"], stage["asset_key"])
        self.assertEqual(record["candidate_id"], candidate["id"])
        self.assertEqual(record["original_path"], candidate["relative_path"])
        self.assertTrue(record["recoverable"])

        refreshed = head_review_app.build_review_data(self.root)
        refreshed_roles = {role["role_id"]: role for role in refreshed["roles"]}
        refreshed_candidate_ids = {
            item["id"]
            for item in refreshed_roles["xu_jie"]["stages"][0]["candidates"]
        }
        self.assertNotIn(candidate["id"], refreshed_candidate_ids)

    def test_delete_candidate_rejects_finalized_and_formal_assets(self) -> None:
        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        stage = roles["xu_jie"]["stages"][0]
        candidate = next(
            item for item in stage["candidates"] if item["source"] == "当前正式版"
        )

        self.assertFalse(candidate["deletable"])
        with self.assertRaisesRegex(
            head_review_app.ProtectedCandidateError,
            "正式",
        ):
            head_review_app.delete_review_candidate(
                self.root,
                asset_key=stage["asset_key"],
                candidate_id=candidate["id"],
                data=data,
            )
        self.assertTrue((self.root / candidate["relative_path"]).is_file())

    def test_delete_candidate_rejects_candidate_from_another_stage(self) -> None:
        data = head_review_app.build_review_data(self.root)
        roles = {role["role_id"]: role for role in data["roles"]}
        first = roles["xu_jie"]["stages"][0]
        second = roles["hu_zongxian"]["stages"][0]
        foreign_candidate = second["candidates"][0]

        with self.assertRaisesRegex(ValueError, "candidate does not belong"):
            head_review_app.delete_review_candidate(
                self.root,
                asset_key=first["asset_key"],
                candidate_id=foreign_candidate["id"],
                data=data,
            )
        self.assertTrue(
            (self.root / foreign_candidate["relative_path"]).is_file()
        )

    def test_builds_real_regeneration_tasks_from_plan(self) -> None:
        data = head_review_app.build_review_data(self.root)
        asset_key = "609_882:hu_zongxian:prime:head"

        rows = head_review_app.build_regeneration_rows(
            self.root,
            data,
            [asset_key],
        )

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["asset_key"], asset_key)
        self.assertEqual(rows[0]["name"], "hu_zongxian_prime")
        self.assertEqual(rows[0]["provider"], "new-api-image")
        self.assertEqual(rows[0]["model"], "gpt-image-2.6-flare")
        self.assertEqual(rows[0]["size"], "1792*1024")
        self.assertIn("Ming bust prompt", rows[0]["prompt"])
        self.assertIn("no text", rows[0]["negative_prompt"])
        self.assertEqual(
            Path(rows[0]["reference_paths"][0]).resolve(),
            (self.root / "assets/style/609_style_board_no_face.png").resolve(),
        )

    def test_regenerating_presentation_state_uses_reused_identity_plan(self) -> None:
        data = head_review_app.build_review_data(self.root)

        rows = head_review_app.build_regeneration_rows(
            self.root,
            data,
            ["609_882:chou_luan:decline:head"],
        )

        self.assertEqual(rows[0]["asset_key"], "609_882:chou_luan:decline:head")
        self.assertEqual(rows[0]["name"], "chou_luan_prime")
        self.assertEqual(rows[0]["source_base_name"], "chou_luan_prime")

    def test_media_resolver_blocks_paths_outside_known_sources(self) -> None:
        data = head_review_app.build_review_data(self.root)
        registry = head_review_app.MediaRegistry(self.root, data)

        roles = {role["role_id"]: role for role in data["roles"]}
        candidate_id = roles["xu_jie"]["stages"][0]["candidates"][0]["id"]
        resolved = registry.resolve(candidate_id)

        self.assertTrue(resolved.is_file())
        self.assertTrue(resolved.is_relative_to(self.root.resolve()))
        with self.assertRaisesRegex(ValueError, "unknown media id"):
            registry.resolve("../../character_refs/_character_bible.json")


class HeadReviewHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        HeadReviewFixture(self.root)
        self.opened_paths: list[Path] = []
        self.app = head_review_app.ReviewApplication(
            self.root,
            folder_opener=self.opened_paths.append,
        )
        self.server = self.app.create_server(host="127.0.0.1", port=0)
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            daemon=True,
        )
        self.thread.start()
        host, port = self.server.server_address
        self.base_url = f"http://{host}:{port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.temp.cleanup()

    def test_server_cli_help_imports_from_script_path(self) -> None:
        result = subprocess.run(
            [sys.executable, "scripts/head_review_app.py", "--help"],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--port", result.stdout)

    def request_json(
        self,
        path: str,
        *,
        method: str = "GET",
        body: object | None = None,
    ) -> tuple[int, object]:
        data = None
        headers = {}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            self.base_url + path,
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.loads(error.read().decode("utf-8"))

    def test_http_api_returns_review_data_and_finalizes_candidate(self) -> None:
        status, data = self.request_json("/api/data")
        self.assertEqual(status, 200)
        initial_finalized = data["summary"]["finalized_count"]
        stage = data["roles"][0]["stages"][0]
        candidate = stage["candidates"][0]

        status, result = self.request_json(
            "/api/finalize",
            method="POST",
            body={
                "items": [
                    {
                        "asset_key": stage["asset_key"],
                        "candidate_id": candidate["id"],
                    }
                ]
            },
        )

        self.assertEqual(status, 200)
        self.assertEqual(
            result["assets"][stage["asset_key"]]["candidate_id"],
            candidate["id"],
        )
        status, refreshed = self.request_json("/api/data")
        self.assertEqual(status, 200)
        self.assertEqual(
            refreshed["summary"]["finalized_count"],
            initial_finalized + 1,
        )

    def test_http_rejects_invalid_finalization_payload(self) -> None:
        status, result = self.request_json(
            "/api/finalize",
            method="POST",
            body={"items": []},
        )

        self.assertEqual(status, 400)
        self.assertIn("error", result)

    def test_http_deletes_candidate_and_refreshes_review_data(self) -> None:
        _, data = self.request_json("/api/data")
        role, stage, candidate = next(
            (role, stage, item)
            for role in data["roles"]
            for stage in role["stages"]
            for item in stage["candidates"]
            if item["source"] == "初轮候选"
        )
        source_path = self.root / candidate["relative_path"]

        status, result = self.request_json(
            "/api/delete-candidate",
            method="POST",
            body={
                "asset_key": stage["asset_key"],
                "candidate_id": candidate["id"],
            },
        )

        self.assertEqual(status, 200)
        self.assertEqual(result["candidate_id"], candidate["id"])
        self.assertFalse(source_path.exists())
        self.assertTrue((self.root / result["trash_path"]).is_file())
        _, refreshed = self.request_json("/api/data")
        refreshed_candidate_ids = {
            item["id"]
            for value in refreshed["roles"]
            for refreshed_stage in value["stages"]
            for item in refreshed_stage["candidates"]
        }
        self.assertNotIn(
            candidate["id"],
            refreshed_candidate_ids,
        )

    def test_http_returns_conflict_for_protected_candidate(self) -> None:
        _, data = self.request_json("/api/data")
        _, stage, candidate = next(
            (role, stage, item)
            for role in data["roles"]
            for stage in role["stages"]
            for item in stage["candidates"]
            if item["source"] == "当前正式版"
        )

        status, result = self.request_json(
            "/api/delete-candidate",
            method="POST",
            body={
                "asset_key": stage["asset_key"],
                "candidate_id": candidate["id"],
            },
        )

        self.assertEqual(status, 409)
        self.assertIn("error", result)
        self.assertTrue((self.root / candidate["relative_path"]).is_file())

    def test_media_endpoint_serves_thumbnail_with_cache_headers(self) -> None:
        _, data = self.request_json("/api/data")
        candidate = data["roles"][0]["stages"][0]["candidates"][0]

        with urllib.request.urlopen(
            self.base_url + candidate["thumb_url"],
            timeout=10,
        ) as response:
            content = response.read()
            content_type = response.headers["Content-Type"]
            cache_control = response.headers["Cache-Control"]

        self.assertEqual(content_type, "image/jpeg")
        self.assertIn("max-age", cache_control)
        with Image.open(__import__("io").BytesIO(content)) as image:
            self.assertLessEqual(max(image.size), 960)

    def test_http_opens_candidate_folder_at_selected_file(self) -> None:
        _, data = self.request_json("/api/data")
        candidate = data["roles"][0]["stages"][0]["candidates"][0]

        status, result = self.request_json(
            "/api/open-folder",
            method="POST",
            body={"media_id": candidate["id"]},
        )

        self.assertEqual(status, 200)
        self.assertEqual(result["filename"], candidate["filename"])
        self.assertEqual(
            self.opened_paths,
            [(self.root / candidate["relative_path"]).resolve()],
        )

    def test_http_rejects_unknown_media_folder_request(self) -> None:
        status, result = self.request_json(
            "/api/open-folder",
            method="POST",
            body={"media_id": "../character_refs/_character_bible.json"},
        )

        self.assertEqual(status, 404)
        self.assertIn("error", result)
        self.assertEqual(self.opened_paths, [])

    def test_regeneration_job_runs_injected_runner(self) -> None:
        calls: list[dict[str, object]] = []

        def fake_runner(rows, output_dir, state_file):
            calls.append(
                {
                    "rows": rows,
                    "output_dir": output_dir,
                    "state_file": state_file,
                }
            )
            return [{"status": "success", "name": rows[0]["name"]}]

        app = head_review_app.ReviewApplication(
            self.root,
            generation_runner=fake_runner,
        )
        job = app.start_regeneration(
            ["609_882:xu_jie:young:head"],
        )
        deadline = time.monotonic() + 5
        while job["status"] in {"queued", "running"} and time.monotonic() < deadline:
            time.sleep(0.02)
            job = app.get_job(job["id"])

        self.assertEqual(job["status"], "succeeded")
        self.assertEqual(job["completed"], 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["rows"][0]["asset_key"], "609_882:xu_jie:young:head")
        self.assertTrue(Path(calls[0]["output_dir"]).is_dir())
        self.assertEqual(
            Path(calls[0]["state_file"]).name,
            "generation_state.jsonl",
        )


if __name__ == "__main__":
    unittest.main()
