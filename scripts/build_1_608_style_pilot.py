from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
BIBLE = ROOT / "character_refs" / "_character_bible_1_608.json"
SOURCE_MASTERS = (
    ROOT / "productions" / "609_style_heads_1_608_20261207" / "masters_1344x768"
)
STYLE_BOARD = ROOT / "assets" / "style" / "609_final_style_board_no_face.png"
DEFAULT_OUTPUT = (
    ROOT / "productions" / "609_style_heads_1_608_pilot_20261207"
)
NEGATIVE_PREFIX = "\nNegative constraints (never render these): "
NEGATIVE_PROMPT = (
    "different person, generic shared face, copied style-board face, extra people, "
    "duplicate faces, collage, text, watermark, logo, 3D render, photorealistic, "
    "plastic skin, modern anime, chibi, gradients, airbrush, pores, individual hair "
    "strands, fabric weave, microtexture, glossy highlights, cinematic lighting, "
    "depth of field, scenery, props, cropped face"
)
SUBJECTS = (
    ("zhu_yuanzhang", "monk"),
    ("zhu_yuanzhang", "emperor"),
    ("zhu_di", "emperor"),
    ("zhu_zhanji", "prince"),
    ("yu_qian", "prime"),
    ("zhang_fu", "prime"),
    ("wang_shouren", "general"),
    ("wang_shouren", "philosopher"),
    ("zhang_jing", "prime"),
    ("tang_yin", "prime"),
)
VARIANTS = (
    {
        "variant": "identity",
        "model": "gpt-image-2.6",
        "instruction": (
            "Prioritize the exact source identity and stage age. Change only the "
            "rendering medium, costume simplification, and background."
        ),
    },
    {
        "variant": "standard",
        "model": "gpt-image-2.6-flare",
        "instruction": (
            "Balance identity fidelity with the final 609 cel surface. "
            "Use large clean shapes and restrained facial caricature."
        ),
    },
    {
        "variant": "graphic",
        "model": "gpt-image-2.6-sunburst",
        "instruction": (
            "Use the clearest 609 graphic treatment: 5-7 large masses, stronger "
            "tapered contours and flatter costume planes while preserving identity."
        ),
    },
)
MANIFEST_FIELDS = (
    "name",
    "base_name",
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
    "source_reference",
    "style_reference",
)


def build_pilot_plan() -> dict[str, Any]:
    bible = json.loads(BIBLE.read_text(encoding="utf-8"))
    roles = bible.get("roles")
    if not isinstance(roles, Mapping):
        raise ValueError("1-608 bible has no roles")
    rows: list[dict[str, str]] = []
    subjects: list[dict[str, Any]] = []
    for role_id, stage_id in SUBJECTS:
        role = roles.get(role_id)
        if not isinstance(role, Mapping):
            raise ValueError(f"missing role in bible: {role_id}")
        stages = role.get("stages")
        if not isinstance(stages, Mapping) or not isinstance(
            stages.get(stage_id), Mapping
        ):
            raise ValueError(f"missing stage in bible: {role_id}_{stage_id}")
        stage = stages[stage_id]
        base = f"{role_id}_{stage_id}"
        identity_reference = SOURCE_MASTERS / f"{base}.png"
        if not identity_reference.is_file():
            raise ValueError(f"identity master is missing: {identity_reference}")
        if not STYLE_BOARD.is_file():
            raise ValueError(f"609 style board is missing: {STYLE_BOARD}")
        subject = {
            "base_name": base,
            "role_id": role_id,
            "display_name": str(role.get("display_name") or role_id),
            "first_episode": int(role.get("first_episode") or 0),
            "stage_id": stage_id,
            "stage_label": str(stage.get("label") or stage_id),
            "identity_dna": str(role.get("identity_dna") or ""),
            "costume": str(role.get("costume") or ""),
            "stage_prompt": str(stage.get("prompt") or ""),
            "reference_mode": str(role.get("reference_status") or ""),
            "identity_reference": str(identity_reference.resolve()),
            "style_reference": str(STYLE_BOARD.resolve()),
        }
        subjects.append(subject)
        for variant in VARIANTS:
            style_contract = (
                "Preserve [image1] facial geometry, age, grooming and beard pattern; "
                "never copy another person's face. Use [image2] only for the final "
                "609 cel style; never reproduce its masked face area. "
                "Render a hand-inked 2D animation bust with flat opaque gouache, "
                "6-9 large color masses, one hard shade per surface, bold tapered "
                "black-brown contours, sparse facial lines and subtle dry-brush "
                "grain. Flat dark charcoal background, centered frontal bust, full "
                "face unobscured, one person. "
                f"{variant['instruction']} "
            )
            subject_text = (
                f"Subject: {subject['display_name']} / {role_id}, "
                f"stage {subject['stage_label']}. Identity: {subject['identity_dna']}. "
                f"Costume: {subject['costume']}. "
                f"Stage detail: {subject['stage_prompt']}."
            )
            prompt = style_contract + subject_text
            if len(prompt) + len(NEGATIVE_PROMPT) + len(NEGATIVE_PREFIX) > 1600:
                available = 1600 - len(NEGATIVE_PROMPT) - len(NEGATIVE_PREFIX)
                prompt = prompt[:available].rsplit(" ", 1)[0]
            references = [
                subject["identity_reference"],
                subject["style_reference"],
            ]
            rows.append(
                {
                    "name": f"{base}__{variant['variant']}",
                    "base_name": base,
                    "prompt": prompt,
                    "size": "1792*1024",
                    "negative_prompt": NEGATIVE_PROMPT,
                    "ref_image": references[0],
                    "ref_images_json": json.dumps(references, ensure_ascii=False),
                    "provider": "new-api-image",
                    "model": str(variant["model"]),
                    "role_id": role_id,
                    "display_name": subject["display_name"],
                    "first_episode": str(subject["first_episode"]),
                    "stage_id": stage_id,
                    "stage_label": subject["stage_label"],
                    "variant": str(variant["variant"]),
                    "source_reference": str(identity_reference.resolve()),
                    "style_reference": str(STYLE_BOARD.resolve()),
                }
            )
    return {
        "schema_version": 1,
        "row_count": len(rows),
        "subjects": subjects,
        "variants": [dict(item) for item in VARIANTS],
        "style_board": str(STYLE_BOARD.resolve()),
        "source_masters": str(SOURCE_MASTERS.resolve()),
        "rows": rows,
    }


def _atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def write_pilot_outputs(
    plan: Mapping[str, Any],
    output_root: Path,
) -> dict[str, Any]:
    rows = plan.get("rows")
    if not isinstance(rows, list):
        raise ValueError("pilot plan has no rows")
    output_root.mkdir(parents=True, exist_ok=True)
    manifest = output_root / "manifests" / "pilot_30.csv"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{manifest.name}.",
        suffix=".tmp",
        dir=manifest.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(
            descriptor,
            "w",
            encoding="utf-8-sig",
            newline="",
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, manifest)
    finally:
        temporary.unlink(missing_ok=True)
    _atomic_text(
        output_root / "plan.json",
        json.dumps(plan, ensure_ascii=False, indent=2) + "\n",
    )
    return {
        "schema_version": 1,
        "row_count": len(rows),
        "manifest": str(manifest),
        "output_root": str(output_root),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the 10-subject, 30-candidate 1-608 style pilot."
    )
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    try:
        plan = build_pilot_plan()
        report = write_pilot_outputs(plan, args.output_root)
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
