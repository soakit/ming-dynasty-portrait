from __future__ import annotations

import argparse
import csv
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
MANIFEST_NAME = "full_ainc_143.csv"
PLAN_NAME = "full_ainc_143_plan.json"
PROVIDER = "ainc-image"
MODEL = "gpt-image-2.6"
VARIANT = "ainc"
NEGATIVE_PREFIX = "\nNegative constraints (never render these): "
NEGATIVE_PROMPT = (
    "different person, generic shared face, copied style-board face, extra people, "
    "duplicate faces, collage, text, watermark, logo, 3D render, photorealistic, "
    "plastic skin, modern anime, chibi, gradients, airbrush, pores, individual hair "
    "strands, fabric weave, microtexture, glossy highlights, cinematic lighting, "
    "depth of field, scenery, props, cropped face"
)
STYLE_CONTRACT = (
    "Use [image1] as the exact canonical identity and stage reference. Preserve "
    "the source facial geometry, face outline, forehead, brow ridge, eye spacing "
    "and shape, nose, mouth, chin, ears, age, grooming and beard pattern. Never "
    "copy another person's face. Change only the rendering medium, costume "
    "simplification and background. Render a hand-inked 2D animation bust with "
    "flat opaque gouache, 6-9 large color masses, one hard shade per surface, "
    "bold tapered black-brown contours, sparse facial lines and subtle dry-brush "
    "grain. Flat dark charcoal background, centered frontal bust, full face "
    "unobscured, one person. "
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
    "reference_mode",
)


def _fit_prompt(subject: Mapping[str, Any]) -> str:
    identity = str(subject["identity_dna"]).strip()
    costume = str(subject["costume"]).strip()
    stage = str(subject["stage_prompt"]).strip()
    subject_prefix = (
        f"Subject: {subject['display_name']} / {subject['role_id']}, "
        f"stage {subject['stage_label']}. Identity: {identity}. "
    )
    full_suffix = f"Costume: {costume}. Stage detail: {stage}."
    candidate = STYLE_CONTRACT + subject_prefix + full_suffix
    maximum = (
        1600
        - len(NEGATIVE_PROMPT)
        - len(NEGATIVE_PREFIX)
    )
    if len(candidate) <= maximum:
        return candidate

    stage_first = STYLE_CONTRACT + subject_prefix + f"Stage detail: {stage}."
    if len(stage_first) <= maximum:
        return stage_first

    header = (
        f"Subject: {subject['display_name']} / {subject['role_id']}, "
        f"stage {subject['stage_label']}. Identity: "
    )
    suffix = f" Stage detail: {stage}."
    available = maximum - len(STYLE_CONTRACT) - len(header) - len(suffix)
    if available < 20:
        raise ValueError(
            f"prompt budget is too small for {subject['base_name']}"
        )
    trimmed_identity = identity[:available].rsplit(" ", 1)[0]
    return STYLE_CONTRACT + header + trimmed_identity + suffix


def build_full_plan(
    *,
    bible_path: Path = BIBLE,
    source_masters: Path = SOURCE_MASTERS,
    style_board: Path = STYLE_BOARD,
) -> dict[str, Any]:
    bible = json.loads(bible_path.read_text(encoding="utf-8"))
    roles = bible.get("roles")
    if not isinstance(roles, Mapping):
        raise ValueError("1-608 bible has no roles")
    if not style_board.is_file():
        raise ValueError(f"609 style board is missing: {style_board}")

    rows: list[dict[str, str]] = []
    subjects: list[dict[str, Any]] = []
    for role_id, role_value in roles.items():
        if not isinstance(role_value, Mapping):
            raise ValueError(f"invalid role in bible: {role_id}")
        stages = role_value.get("stages")
        if not isinstance(stages, Mapping) or not stages:
            raise ValueError(f"role has no stages: {role_id}")
        first_episode = int(role_value.get("first_episode") or 0)
        if first_episode < 1 or first_episode > 608:
            raise ValueError(
                f"role is outside the 1-608 range: {role_id} ({first_episode})"
            )
        for stage_id, stage_value in stages.items():
            if not isinstance(stage_value, Mapping):
                raise ValueError(f"invalid stage in bible: {role_id}_{stage_id}")
            base_name = f"{role_id}_{stage_id}"
            reference = source_masters / f"{base_name}.png"
            if not reference.is_file():
                raise ValueError(f"identity master is missing: {reference}")
            subject = {
                "base_name": base_name,
                "role_id": str(role_id),
                "display_name": str(
                    role_value.get("display_name") or role_id
                ),
                "first_episode": first_episode,
                "stage_id": str(stage_id),
                "stage_label": str(stage_value.get("label") or stage_id),
                "identity_dna": str(role_value.get("identity_dna") or ""),
                "costume": str(role_value.get("costume") or ""),
                "stage_prompt": str(stage_value.get("prompt") or ""),
                "reference_mode": str(
                    role_value.get("reference_status") or ""
                ),
                "identity_reference": str(reference.resolve()),
                "style_reference": str(style_board.resolve()),
            }
            prompt = _fit_prompt(subject)
            if len(prompt) + len(NEGATIVE_PROMPT) + len(NEGATIVE_PREFIX) > 1600:
                raise ValueError(f"prompt exceeds AINC budget: {base_name}")
            row = {
                "name": f"{base_name}__{VARIANT}",
                "base_name": base_name,
                "prompt": prompt,
                "size": "1792*1024",
                "negative_prompt": NEGATIVE_PROMPT,
                "ref_image": subject["identity_reference"],
                "ref_images_json": json.dumps(
                    [subject["identity_reference"]],
                    ensure_ascii=False,
                ),
                "provider": PROVIDER,
                "model": MODEL,
                "role_id": subject["role_id"],
                "display_name": subject["display_name"],
                "first_episode": str(first_episode),
                "stage_id": subject["stage_id"],
                "stage_label": subject["stage_label"],
                "variant": VARIANT,
                "source_reference": subject["identity_reference"],
                "style_reference": subject["style_reference"],
                "reference_mode": subject["reference_mode"],
            }
            rows.append(row)
            subjects.append(subject)

    base_names = [row["base_name"] for row in rows]
    if len(set(base_names)) != len(base_names):
        raise ValueError("full plan contains duplicate base names")
    return {
        "schema_version": 1,
        "row_count": len(rows),
        "subject_count": len(subjects),
        "provider": PROVIDER,
        "model": MODEL,
        "variant": VARIANT,
        "source_masters": str(source_masters.resolve()),
        "style_board": str(style_board.resolve()),
        "candidate_dir": str((DEFAULT_OUTPUT / "candidates").resolve()),
        "subjects": subjects,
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


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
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
            writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def write_full_outputs(
    plan: Mapping[str, Any],
    output_root: Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    rows = plan.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("full plan has no rows")
    manifest = output_root / "manifests" / MANIFEST_NAME
    saved_plan = output_root / "manifests" / PLAN_NAME
    coverage = output_root / "reports" / "full_ainc_coverage_plan.json"
    _write_csv(manifest, rows)
    _atomic_text(
        saved_plan,
        json.dumps(plan, ensure_ascii=False, indent=2) + "\n",
    )
    expected = [
        {
            "name": row["name"],
            "base_name": row["base_name"],
            "output": str((output_root / "candidates" / f"{row['name']}.png").resolve()),
        }
        for row in rows
    ]
    _atomic_text(
        coverage,
        json.dumps(
            {
                "schema_version": 1,
                "status": "planned",
                "expected_count": len(expected),
                "manifest": str(manifest.resolve()),
                "candidate_dir": str((output_root / "candidates").resolve()),
                "expected": expected,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
    )
    return {
        "schema_version": 1,
        "row_count": len(rows),
        "manifest": str(manifest.resolve()),
        "plan": str(saved_plan.resolve()),
        "coverage": str(coverage.resolve()),
        "output_root": str(output_root.resolve()),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the complete 143-stage AINC candidate manifest."
    )
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    try:
        plan = build_full_plan()
        report = write_full_outputs(plan, args.output_root)
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
