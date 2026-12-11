from __future__ import annotations

import argparse
import csv
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence

try:
    from scripts.build_1_608_identity_rebuild import _fit_provider_prompt
    from scripts.build_621_882_head_candidates import QUALITY_RETRY_NEGATIVE
    from scripts.generate_images import AINC_IMAGE_MODEL, validate_image_request
except ImportError:
    from build_1_608_identity_rebuild import _fit_provider_prompt  # type: ignore[no-redef]
    from build_621_882_head_candidates import (  # type: ignore[no-redef]
        QUALITY_RETRY_NEGATIVE,
    )
    from generate_images import (  # type: ignore[no-redef]
        AINC_IMAGE_MODEL,
        validate_image_request,
    )


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_ROOT = ROOT / "productions" / "621_882_head_candidates_20261209"
DEFAULT_MANIFEST = OUTPUT_ROOT / "manifests" / "wang_zhi_style_rebuild_20261210.csv"
DEFAULT_REPORT = OUTPUT_ROOT / "reports" / "wang_zhi_style_rebuild_plan.json"
HISTORICAL_REFERENCE = ROOT / "character_refs" / "web_source" / "wang_zhi_reference.jpg"
STYLE_WRONG_REFERENCE = (
    OUTPUT_ROOT
    / "candidates"
    / "wang_zhi_prime__boost_s2_p92.png"
)
STYLE_BOARD = ROOT / "assets" / "style" / "609_final_style_board_no_face.png"
PROVIDER = "ainc-image"
ROLE_ID = "wang_zhi"
BASE_NAME = "wang_zhi_prime"
IDENTITY_AND_STAGE = (
    "汪直，明代海商兼海盗首领。Display name 汪直; mid 40s. "
    "Broad heavy face with wide cheekbones, thick level brows, shrewd narrow "
    "eyes, broad nose, full mouth, short dense black beard and moustache, "
    "sea-weathered skin. Expensive dark teal sea-merchant robe over a red "
    "under-layer, broad black sash, silver ring, weatherproof captain's cloak. "
    "Commanding merchant-pirate bearing, pragmatic, vain, strategically patient, "
    "rich confident half-smile. Not an imperial official, not a eunuch, not a "
    "generic handsome man."
)
VARIANTS = (
    (
        "c01",
        "Closest canonical 609 treatment: broad opaque gouache color masses, "
        "clean dark charcoal background, restrained tapered ink contours and "
        "minimal facial detail.",
    ),
    (
        "c02",
        "Slightly more graphic 609 treatment: fewer contour lines, larger "
        "single-color planes, simpler robe trim and the same calm silhouette.",
    ),
    (
        "c03",
        "Alternate restrained color balance within the same 609 palette: teal, "
        "muted red and charcoal masses, identical line language and rendering.",
    ),
)
FIELDS = (
    "name",
    "base_name",
    "asset_key",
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
    "stage_label",
    "variant",
    "reference_mode",
    "identity_reference",
    "path",
    "source_kind",
)


def _atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _atomic_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(
            descriptor,
            "w",
            encoding="utf-8-sig",
            newline="",
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=list(FIELDS))
            writer.writeheader()
            for row in rows:
                writer.writerow({field: row.get(field, "") for field in FIELDS})
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def build_rows(
    *,
    historical_reference: Path = HISTORICAL_REFERENCE,
    style_wrong_reference: Path = STYLE_WRONG_REFERENCE,
    style_board: Path = STYLE_BOARD,
) -> list[dict[str, str]]:
    for path in (historical_reference, style_wrong_reference, style_board):
        if not path.is_file():
            raise FileNotFoundError(path)
    sources = (
        (
            "refstyle",
            historical_reference,
            "historical_reference",
            (
                "Use [image1] only for the historical facial likeness: face "
                "outline, cheekbones, brow spacing, eye shape, nose, mouth, chin, "
                "beard pattern and age. Discard the photograph's rendering, "
                "lighting, background, costume colors and texture completely. "
                "Rebuild the image from scratch in the canonical project style."
            ),
        ),
        (
            "anchorstyle",
            style_wrong_reference,
            "style_incompatible_identity",
            (
                "Use [image1] only as an identity geometry anchor. Its current "
                "rendering is style-incompatible and must not be preserved. "
                "Discard its line quality, edge treatment, palette, shading, "
                "background and costume simplification. Rebuild the same face "
                "from scratch using the canonical project style below."
            ),
        ),
    )
    rows: list[dict[str, str]] = []
    for source_kind, reference, reference_mode, source_instruction in sources:
        for variant, variant_instruction in VARIANTS:
            prompt = " ".join(
                (
                    "Create exactly one centered head-and-shoulders bust of one "
                    "person with a fully unobscured frontal face. Canonical 609 "
                    "production style only: 2D ink-cel flat gouache, broad opaque "
                    "color masses, restrained tapered dark contours, large clean "
                    "shapes, minimal facial lines, flat dark charcoal background, "
                    "no fine texture and no engraving-like detail.",
                    source_instruction,
                    variant_instruction,
                    "Structured identity and costume contract:",
                    IDENTITY_AND_STAGE,
                )
            )
            prompt = _fit_provider_prompt(
                prompt,
                QUALITY_RETRY_NEGATIVE,
                provider=PROVIDER,
            )
            validate_image_request(
                prompt,
                QUALITY_RETRY_NEGATIVE,
                "1792*1024",
                provider=PROVIDER,
                model=AINC_IMAGE_MODEL,
            )
            name = f"{BASE_NAME}__{source_kind}_{variant}"
            output_path = OUTPUT_ROOT / "candidates" / f"{name}.png"
            rows.append(
                {
                    "name": name,
                    "base_name": BASE_NAME,
                    "asset_key": "609_882:wang_zhi:prime:head",
                    "prompt": prompt,
                    "size": "1792*1024",
                    "negative_prompt": QUALITY_RETRY_NEGATIVE,
                    "ref_image": str(reference.resolve()),
                    "ref_images_json": json.dumps(
                        [str(reference.resolve())],
                        ensure_ascii=False,
                    ),
                    "provider": PROVIDER,
                    "model": AINC_IMAGE_MODEL,
                    "role_id": ROLE_ID,
                    "display_name": "汪直",
                    "first_episode": "624",
                    "stage_id": "prime",
                    "stage_label": "海商",
                    "variant": f"{source_kind}_{variant}",
                    "reference_mode": reference_mode,
                    "identity_reference": str(reference.resolve()),
                    "path": str(output_path.resolve()),
                    "source_kind": source_kind,
                }
            )
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build two-source 609-style rebuild candidates for pirate Wang Zhi."
    )
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args(argv)
    try:
        rows = build_rows()
        _atomic_csv(args.manifest, rows)
        report = {
            "schema_version": 1,
            "status": "planned",
            "base_name": BASE_NAME,
            "candidate_count": len(rows),
            "source_counts": {
                source_kind: sum(row["source_kind"] == source_kind for row in rows)
                for source_kind in ("refstyle", "anchorstyle")
            },
            "manifest": str(args.manifest.resolve()),
            "sources": {
                "historical_reference": str(HISTORICAL_REFERENCE.resolve()),
                "style_wrong_reference": str(STYLE_WRONG_REFERENCE.resolve()),
                "style_board": str(STYLE_BOARD.resolve()),
            },
        }
        _atomic_json(args.report, report)
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
