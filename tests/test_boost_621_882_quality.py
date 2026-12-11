from __future__ import annotations

import unittest
import tempfile
from pathlib import Path

from PIL import Image
from scripts import boost_621_882_quality as subject


def row(
    base_name: str,
    path: str,
    *,
    score: float,
    identity: float | None,
    face_count: int = 1,
) -> dict[str, object]:
    return {
        "kind": "head",
        "base_name": base_name,
        "relative_path": path,
        "sha256": path,
        "protected": False,
        "quality": {
            "score": score,
            "measurements": {
                "face_count": face_count,
                "identity_similarity": identity,
            },
        },
    }


class QualityBoostTests(unittest.TestCase):
    def test_prefers_identity_then_score_when_identity_is_available(self) -> None:
        rows = [
            row("role_prime", "a.png", score=95, identity=0.25),
            row("role_prime", "b.png", score=65, identity=0.70),
            row("role_prime", "c.png", score=68, identity=0.60),
            row("different_prime", "d.png", score=99, identity=0.90),
            row("role_prime", "e.png", score=99, identity=None, face_count=2),
        ]

        selected = subject.select_boost_sources(rows, "role_prime", limit=2)

        self.assertEqual([item["relative_path"] for item in selected], ["b.png", "c.png"])

    def test_falls_back_to_score_when_no_identity_is_measurable(self) -> None:
        rows = [
            row("role_prime", "a.png", score=75, identity=None),
            row("role_prime", "b.png", score=91, identity=None),
        ]

        selected = subject.select_boost_sources(rows, "role_prime", limit=2)

        self.assertEqual([item["relative_path"] for item in selected], ["b.png", "a.png"])

    def test_explicit_source_mapping_is_deterministic(self) -> None:
        rows = [
            row("role_prime", "preferred.png", score=91, identity=0.60),
            row("role_prime", "explicit.png", score=75, identity=0.45),
        ]

        selected = subject.select_boost_sources(rows, "role_prime", limit=1)

        self.assertEqual(selected[0]["relative_path"], "preferred.png")
        self.assertEqual(rows[1]["relative_path"], "explicit.png")

    def test_restores_original_face_region_into_flattened_output(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            styled = root / "styled.png"
            Image.new("RGB", (160, 100), (0, 0, 0)).save(source)
            Image.new("RGB", (160, 100), (255, 0, 0)).save(styled)

            subject.restore_face_region(
                styled,
                source,
                face_box=(50, 20, 110, 80),
                source_weight=1.0,
                face_mask_scale=1.0,
            )

            with Image.open(styled) as output:
                self.assertEqual(output.getpixel((80, 50)), (0, 0, 0))
                self.assertEqual(output.getpixel((5, 5)), (255, 0, 0))


if __name__ == "__main__":
    unittest.main()
