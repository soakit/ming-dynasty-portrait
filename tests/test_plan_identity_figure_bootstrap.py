from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts import plan_identity_figure_bootstrap as module


class IdentityFigureBootstrapTests(unittest.TestCase):
    def _bible(self) -> dict:
        return {
            "roles": {
                "role_a": {
                    "display_name": "角色甲",
                    "identity_dna": "long severe face",
                    "costume": "deep blue robe",
                    "stages": {
                        "prime": {
                            "label": "壮年",
                            "prompt": "stern at forty",
                        }
                    },
                }
            }
        }

    def test_discover_identity_roles_maps_approved_head_to_bible_stage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            heads = root / "heads"
            heads.mkdir()
            (heads / "role_a_prime.png").write_bytes(b"head")

            roles = module.discover_identity_roles(self._bible(), heads)

        self.assertEqual(tuple(roles), ("role_a_prime",))
        self.assertEqual(roles["role_a_prime"].role_id, "role_a")
        self.assertEqual(roles["role_a_prime"].stage_id, "prime")
        self.assertEqual(
            roles["role_a_prime"].head_path,
            (heads / "role_a_prime.png").resolve(),
        )

    def test_build_bust_rows_uses_only_head_as_identity_anchor(self) -> None:
        role = module.IdentityRole(
            base_name="role_a_prime",
            role_id="role_a",
            display_name="角色甲",
            identity_dna="long severe face",
            costume="deep blue robe",
            stage_label="壮年",
            stage_prompt="stern at forty",
            head_path=Path("role_a_prime.png"),
        )

        rows = module.build_bust_rows(
            {"role_a_prime": role},
            candidates=2,
            provider="new-api-image",
            model="gpt-image-2.6-flare",
        )

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["base_name"], "role_a_prime")
        self.assertEqual(json.loads(rows[0]["ref_images_json"]), ["role_a_prime.png"])
        self.assertEqual(rows[0]["size"], "1312*736")
        self.assertIn("upper-body identity anchor", rows[0]["prompt"])
        self.assertIn(
            "Do not redesign or reinterpret the face",
            rows[0]["prompt"],
        )

    def test_build_figure_rows_requires_selected_same_person_bust(self) -> None:
        role = module.IdentityRole(
            base_name="role_a_prime",
            role_id="role_a",
            display_name="角色甲",
            identity_dna="long severe face",
            costume="deep blue robe",
            stage_label="壮年",
            stage_prompt="stern at forty",
            head_path=Path("role_a_prime.png"),
        )

        rows = module.build_figure_rows(
            {"role_a_prime": role},
            anchors={"role_a_prime": Path("selected/role_a_prime.png")},
            candidates=2,
            provider="new-api-image",
            model="gpt-image-2.6-flare",
        )

        self.assertEqual(len(rows), 2)
        self.assertEqual(
            json.loads(rows[0]["ref_images_json"]),
            [
                "role_a_prime.png",
                Path("selected/role_a_prime.png").resolve().as_posix(),
            ],
        )
        self.assertIn("same-person verified upper-body anchor", rows[0]["prompt"])
        self.assertIn("one eighth of total height", rows[0]["prompt"])
        self.assertIn(
            "Do not redesign or reinterpret the face",
            rows[0]["prompt"],
        )

    def test_anchor_selection_requires_top_one_margin_and_threshold(self) -> None:
        records = [
            {
                "base_name": "role_a_prime",
                "candidate": "wrong",
                "identity_similarity": 0.72,
                "identity_margin": 0.10,
                "identity": {"best_role": "role_b_prime", "accepted": False},
            },
            {
                "base_name": "role_a_prime",
                "candidate": "below_floor",
                "identity_similarity": 0.59,
                "identity_margin": 0.10,
                "identity": {"best_role": "role_a_prime", "accepted": True},
            },
            {
                "base_name": "role_a_prime",
                "candidate": "passing",
                "identity_similarity": 0.63,
                "identity_margin": 0.09,
                "identity": {"best_role": "role_a_prime", "accepted": True},
            },
        ]

        selected = module.select_anchor_records(records)

        self.assertEqual(selected["role_a_prime"]["candidate"], "passing")


if __name__ == "__main__":
    unittest.main()
