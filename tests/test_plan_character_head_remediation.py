from __future__ import annotations

import unittest
from pathlib import Path

from scripts import plan_character_head_remediation as planner


class FailedHeadSelectionTests(unittest.TestCase):
    def test_select_failed_heads_unions_every_issue_source(self) -> None:
        report = {
            "missing_heads": ["missing_prime"],
            "detection_issues": [{"head": "a_prime"}],
            "cross_role_violations": [{"heads": ["b_prime", "c_prime"]}],
            "stage_continuity_issues": [{"heads": ["d_prime", "e_prime"]}],
            "reference_ranking_issues": [{"head": "f_prime"}],
        }

        selected = planner.select_failed_heads(report)

        self.assertEqual(
            selected,
            {
                "a_prime",
                "b_prime",
                "c_prime",
                "d_prime",
                "e_prime",
                "f_prime",
                "missing_prime",
            },
        )


class PromptTests(unittest.TestCase):
    def test_prompt_and_negative_budgets_fit_new_api_combined_limit(self) -> None:
        self.assertLessEqual(
            planner.MAX_PROMPT_CHARS + planner.MAX_NEGATIVE_PROMPT_CHARS,
            1600,
        )

    def test_description_prompt_includes_stage_and_conflicts(self) -> None:
        prompt = planner.build_generation_prompt(
            display_name="陆炳",
            role_id="lu_bing",
            role={
                "identity_dna": "square face, severe jaw, deep-set watchful eyes",
                "costume": "black Jinyiwei uniform",
                "archetype": "composed and dangerous",
                "stages": {
                    "prime": {
                        "age": "early 40s",
                        "prompt": "short moustache and controlled menace",
                    }
                },
                "do_not_resemble": [
                    "Qiu Luan's soft smug jowls",
                ],
            },
            stage_id="prime",
            reference_mode="description",
            conflict_roles={
                "qiu_luan": (
                    "broad soft-jowled face with small smug half-lidded eyes"
                )
            },
        )

        self.assertIn("early 40s", prompt)
        self.assertIn("square face", prompt)
        self.assertIn("Qiu Luan", prompt)
        self.assertIn("broad soft-jowled face", prompt)
        self.assertIn("do not copy", prompt.lower())
        self.assertIn("dark neutral background", prompt.lower())
        self.assertLessEqual(len(prompt), planner.MAX_PROMPT_CHARS)

    def test_reference_prompt_requires_exact_geometry_conversion(self) -> None:
        prompt = planner.build_generation_prompt(
            display_name="徐阶",
            role_id="xu_jie",
            role={
                "identity_dna": "long pale oval face, narrow hooded eyes",
                "costume": "black gauze cap and blue official robe",
                "archetype": "patient strategist",
                "stages": {
                    "prime": {
                        "age": "mid 40s",
                        "prompt": "temple grey and courtly alertness",
                    }
                },
            },
            stage_id="prime",
            reference_mode="historical_reference",
            conflict_roles={},
        )

        lowered = prompt.lower()
        self.assertIn("exact historical identity head reference", lowered)
        self.assertIn("preserve the source facial geometry", lowered)
        self.assertIn("change only the rendering medium", lowered)
        self.assertIn("flat dark neutral charcoal background", lowered)
        self.assertIn("[image2]", lowered)
        self.assertIn("do not copy its facial identity", lowered)
        self.assertLessEqual(len(prompt), planner.MAX_PROMPT_CHARS)


class BatchingTests(unittest.TestCase):
    def test_partition_entries_preserves_order_and_batch_size(self) -> None:
        entries = [
            planner.RemediationEntry(
                head_name=f"role_{index}",
                role_id=f"role_{index}",
                display_name=f"角色{index}",
                first_episode=index,
                stage_id="prime",
            )
            for index in range(5)
        ]

        batches = planner.partition_entries(entries, batch_size=2)

        self.assertEqual(
            [[entry.head_name for entry in batch] for batch in batches],
            [
                ["role_0", "role_1"],
                ["role_2", "role_3"],
                ["role_4"],
            ],
        )

    def test_filter_entries_by_first_episode_excludes_609(self) -> None:
        entries = [
            planner.RemediationEntry("a", "a", "甲", 608, "prime"),
            planner.RemediationEntry("b", "b", "乙", 609, "prime"),
            planner.RemediationEntry("c", "c", "丙", 611, "prime"),
        ]

        filtered = planner.filter_entries_by_episode(
            entries,
            minimum=610,
        )

        self.assertEqual([entry.head_name for entry in filtered], ["c"])


class ReferenceCropTests(unittest.TestCase):
    def test_historical_reference_uses_identity_then_style(self) -> None:
        paths = planner.build_reference_paths(
            mode="historical_reference",
            identity_reference=Path("identity.png"),
            style_reference=Path("style.png"),
        )

        self.assertEqual(paths, [Path("identity.png"), Path("style.png")])

    def test_expand_head_bbox_returns_square_with_margin(self) -> None:
        crop_box = planner.expand_head_bbox(
            (100.0, 100.0, 200.0, 200.0),
            image_size=(400, 400),
            scale=2.0,
        )

        self.assertEqual(crop_box, (50, 50, 250, 250))

    def test_failed_reference_crop_falls_back_to_description_mode(self) -> None:
        choice = planner.ReferenceChoice(
            tier="C",
            source=Path("source.jpg"),
            mode="historical_reference",
        )

        def fail_crop(_source: Path, _output: Path) -> dict[str, object]:
            raise ValueError("no face")

        tier, mode, reference, record = planner.prepare_reference_for_generation(
            choice,
            role_id="guo_zixing",
            crop_dir=Path("crops"),
            style_exemplar=Path("style.png"),
            crop_factory=fail_crop,
        )

        self.assertEqual(tier, "C")
        self.assertEqual(mode, "description")
        self.assertEqual(reference, Path("style.png"))
        self.assertEqual(record["status"], "crop_failed")


if __name__ == "__main__":
    unittest.main()
