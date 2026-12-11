from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image

try:
    from scripts.build_1_608_identity_rebuild import _fit_provider_prompt
    from scripts.generate_images import AINC_IMAGE_MODEL, validate_image_request
    from scripts import head_review_app
except ImportError:
    from build_1_608_identity_rebuild import _fit_provider_prompt  # type: ignore[no-redef]
    from generate_images import (  # type: ignore[no-redef]
        AINC_IMAGE_MODEL,
        validate_image_request,
    )
    import head_review_app  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
SOURCE_PLAN = ROOT / "productions" / "609_882_head_candidates_20261206" / "plan.json"
BIBLE = ROOT / "character_refs" / "_character_bible.json"
STYLE_BOARD = ROOT / "assets" / "style" / "609_final_style_board_no_face.png"
DEFAULT_OUTPUT = ROOT / "productions" / "621_882_head_candidates_20261209"
EPISODE_RANGE = (621, 882)
EXPECTED_BASE_COUNT = 132
EXPECTED_ROLE_COUNT = 128
EXPECTED_CANDIDATE_COUNT = 396
CANVAS = (1792, 1024)
PROVIDER = "ainc-image"
VARIANTS = (
    (
        "c01",
        (
            "Candidate 1: preserve the identifying bone structure exactly and "
            "use the clearest frontal thumbnail silhouette."
        ),
    ),
    (
        "c02",
        (
            "Candidate 2: keep the same person while strengthening the unique jaw, "
            "brow, eye-spacing and grooming relationships by one controlled step."
        ),
    ),
    (
        "c03",
        (
            "Candidate 3: maximize 609 flat-gouache clarity with the fewest facial "
            "lines while retaining every identity-defining feature."
        ),
    ),
)
NEGATIVE_FALLBACK = (
    "different person, duplicated identity, generic handsome face, identical "
    "faces, extra people, duplicate faces, collage, text, watermark, logo, "
    "modern clothing, modern anime, chibi, 3D render, photorealistic, "
    "cropped face, obscured face"
)
QUALITY_RETRY_NEGATIVE = (
    NEGATIVE_FALLBACK
    + ", fine linework, crosshatching, engraving, photoreal skin texture, "
    "high-frequency fabric texture, noisy background, busy ornamental detail, "
    "dense repetitive pattern, ink splatter, heavy shadows, cluttered silhouette"
)
QUALITY_RETRY_VARIANTS = (
    (
        "quality_c04",
        "Use broad clean color masses, a calm uncluttered silhouette and the "
        "minimum number of contour lines while preserving the exact identity.",
    ),
    (
        "quality_c05",
        "Simplify costume ornament into a few large readable shapes and keep "
        "hair, brows and beard as broad graphic masses without losing identity.",
    ),
    (
        "quality_c06",
        "Make the portrait flatter and quieter: plain background, large areas of "
        "near-uniform gouache, sparse tapered contour accents, no fine detail.",
    ),
    (
        "quality_c07",
        "Use a slightly closer centered head-and-shoulders composition with a "
        "large clear face, simple shoulders and a clean dark negative space.",
    ),
    (
        "quality_c08",
        "Give priority to thumbnail readability: exact identifying bone "
        "structure, few facial lines, broad grooming shapes and a simple costume.",
    ),
    (
        "quality_c09",
        "Create an alternate flat-gouache treatment with even fewer contours, "
        "unified color fields and no engraving-like texture, retaining identity.",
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
)


class WideCandidateError(RuntimeError):
    pass


def _load_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise WideCandidateError(f"{label} cannot be decoded: {path}: {error}") from error
    if not isinstance(value, dict):
        raise WideCandidateError(f"{label} must be a JSON object: {path}")
    return value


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
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _atomic_csv(
    path: Path,
    rows: Sequence[Mapping[str, Any]],
    fields: Sequence[str] = FIELDS,
) -> None:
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
            writer = csv.DictWriter(handle, fieldnames=list(fields))
            writer.writeheader()
            for row in rows:
                writer.writerow({field: row.get(field, "") for field in fields})
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _resolve_reference(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        path = ROOT / path
    return path.resolve(strict=False)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _reference_for_row(row: Mapping[str, Any], style_board: Path) -> Path:
    mode = str(row.get("reference_mode") or "")
    if mode == "description":
        reference = style_board.resolve()
    elif mode == "historical_reference":
        raw = str(row.get("ref_images_json") or "").strip()
        values: list[str] = []
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError as error:
                raise WideCandidateError(
                    f"invalid ref_images_json for {row.get('base_name', '<unknown>')}: {error}"
                ) from error
            if isinstance(parsed, list):
                values = [str(value) for value in parsed if value]
        if not values and row.get("ref_image"):
            values = [str(row["ref_image"])]
        references = [
            _resolve_reference(value)
            for value in values
            if _resolve_reference(value) != style_board.resolve()
        ]
        if not references:
            raise WideCandidateError(
                f"historical reference is missing for {row.get('base_name', '<unknown>')}"
            )
        reference = references[0]
    else:
        raise WideCandidateError(
            f"unsupported reference mode for {row.get('base_name', '<unknown>')}: {mode}"
        )
    if not reference.is_file():
        raise WideCandidateError(f"reference is missing: {reference}")
    return reference


def _review_targets() -> dict[str, dict[str, Any]]:
    data = head_review_app.build_review_data(head_review_app.ROOT)
    result: dict[str, dict[str, Any]] = {}
    for role in data.get("roles", []):
        if not isinstance(role, Mapping):
            continue
        for stage in role.get("stages", []):
            if not isinstance(stage, Mapping):
                continue
            appearances = [
                int(value)
                for value in stage.get("appearances", [])
                if isinstance(value, (int, float)) or str(value).isdigit()
            ]
            if not any(
                EPISODE_RANGE[0] <= episode <= EPISODE_RANGE[1]
                for episode in appearances
            ):
                continue
            base_name = str(stage.get("base_name") or "")
            if not base_name:
                continue
            result.setdefault(
                base_name,
                {
                    "role": role,
                    "stage": stage,
                    "appearances": appearances,
                },
            )
    return result


def build_plan(
    source_plan_path: Path = SOURCE_PLAN,
    *,
    bible_path: Path = BIBLE,
    style_board: Path = STYLE_BOARD,
) -> dict[str, Any]:
    source = _load_json(source_plan_path, "source candidate plan")
    bible = _load_json(bible_path, "character bible")
    source_rows = source.get("rows")
    bible_roles = bible.get("roles")
    if not isinstance(source_rows, Mapping):
        raise WideCandidateError("source plan has no rows object")
    if not isinstance(bible_roles, Mapping):
        raise WideCandidateError("character bible has no roles object")
    if not style_board.is_file():
        raise WideCandidateError(f"style board is missing: {style_board}")

    targets: dict[str, dict[str, Any]] = {}
    for base_name, target_record in sorted(_review_targets().items()):
        role = target_record["role"]
        stage = target_record["stage"]
        appearances = list(target_record["appearances"])
        raw = source_rows.get(base_name)
        if isinstance(raw, Mapping):
            row = {str(key): value for key, value in raw.items()}
        else:
            description = role.get("description")
            description = description if isinstance(description, Mapping) else {}
            reference = role.get("reference")
            reference = reference if isinstance(reference, Mapping) else {}
            reference_mode = (
                "historical_reference"
                if reference.get("kind") == "image"
                else "description"
            )
            reference_path = (
                str(reference.get("relative_path") or "")
                if reference_mode == "historical_reference"
                else str(style_board)
            )
            row = {
                "role_id": str(role.get("role_id") or ""),
                "stage_id": str(stage.get("stage_id") or ""),
                "first_episode": int(role.get("first_episode") or 0),
                "display_name": str(role.get("display_name") or ""),
                "reference_mode": reference_mode,
                "ref_images_json": json.dumps(
                    [str(_resolve_reference(reference_path))],
                    ensure_ascii=False,
                ),
                "prompt": (
                    f"Project-designed Ming identity bust. Identity: "
                    f"{description.get('identity_dna') or role.get('identity_dna') or ''}. "
                    f"Costume: {description.get('costume') or role.get('costume') or ''}. "
                    f"Archetype: {description.get('archetype') or role.get('archetype') or ''}. "
                    f"Stage: {stage.get('prompt') or ''}. One person, centered "
                    "front bust, full unobscured face."
                ),
                "negative_prompt": NEGATIVE_FALLBACK,
            }
        role_id = str(row.get("role_id") or role.get("role_id") or "")
        stage_id = str(row.get("stage_id") or stage.get("stage_id") or "")
        first_episode = int(row.get("first_episode") or role.get("first_episode") or 0)
        if not role_id or not stage_id or base_name != f"{role_id}_{stage_id}":
            raise WideCandidateError(f"invalid role-stage base: {base_name}")
        if not appearances:
            raise WideCandidateError(f"target has no appearances: {base_name}")
        reference = _reference_for_row(row, style_board)
        prompt = " ".join(str(row.get("prompt") or "").split())
        negative = " ".join(
            str(row.get("negative_prompt") or NEGATIVE_FALLBACK).split()
        )
        if not prompt:
            raise WideCandidateError(f"source prompt is empty: {base_name}")
        targets[base_name] = {
            "base_name": base_name,
            "asset_key": f"609_882:{role_id}:{stage_id}:head",
            "role_id": role_id,
            "display_name": str(row.get("display_name") or role.get("display_name") or role_id),
            "first_episode": first_episode,
            "appearances": appearances,
            "stage_id": stage_id,
            "stage_label": str(stage.get("label") or stage_id),
            "reference_mode": str(row.get("reference_mode") or ""),
            "identity_reference": str(reference),
            "source_prompt": prompt,
            "negative_prompt": negative,
        }

    rows: list[dict[str, Any]] = []
    for base_name, target in sorted(targets.items()):
        historical = target["reference_mode"] == "historical_reference"
        for variant, instruction in VARIANTS:
            contract = (
                (
                    "Use [image1] as the exact historical identity portrait. "
                    "Preserve face outline, eye spacing, brow ridge, nose, mouth, "
                    "chin, ears, age, grooming and beard pattern. Convert only "
                    "the medium to 609 ink-cel flat gouache. "
                )
                if historical
                else (
                    "Use [image1] only as the face-free 609 ink-cel style board. "
                    "Do not copy or infer a face from the board; construct the "
                    "identity from the structured project card below. "
                )
            )
            prompt = (
                "Create one centered frontal bust of exactly one person with a "
                "fully unobscured face, flat opaque gouache, large clean color "
                "masses, tapered ink contours and a flat dark charcoal background. "
                + contract
                + instruction
                + " Structured identity and stage contract: "
                + target["source_prompt"]
            )
            negative = target["negative_prompt"]
            prompt = _fit_provider_prompt(
                prompt,
                negative,
                provider=PROVIDER,
            )
            validate_image_request(
                prompt,
                negative,
                "1792*1024",
                provider=PROVIDER,
                model=AINC_IMAGE_MODEL,
            )
            rows.append(
                {
                    "name": f"{base_name}__{variant}",
                    "base_name": base_name,
                    "asset_key": target["asset_key"],
                    "prompt": prompt,
                    "size": "1792*1024",
                    "negative_prompt": negative,
                    "ref_image": target["identity_reference"],
                    "ref_images_json": json.dumps(
                        [target["identity_reference"]],
                        ensure_ascii=False,
                    ),
                    "provider": PROVIDER,
                    "model": AINC_IMAGE_MODEL,
                    "role_id": target["role_id"],
                    "display_name": target["display_name"],
                    "first_episode": str(target["first_episode"]),
                    "stage_id": target["stage_id"],
                    "stage_label": target["stage_label"],
                    "variant": variant,
                    "reference_mode": target["reference_mode"],
                    "identity_reference": target["identity_reference"],
                }
            )

    roles = sorted({target["role_id"] for target in targets.values()})
    if len(targets) != EXPECTED_BASE_COUNT:
        raise WideCandidateError(
            f"expected {EXPECTED_BASE_COUNT} bases, got {len(targets)}"
        )
    if len(roles) != EXPECTED_ROLE_COUNT:
        raise WideCandidateError(
            f"expected {EXPECTED_ROLE_COUNT} roles, got {len(roles)}"
        )
    if len(rows) != EXPECTED_CANDIDATE_COUNT:
        raise WideCandidateError(
            f"expected {EXPECTED_CANDIDATE_COUNT} rows, got {len(rows)}"
        )
    return {
        "schema_version": 1,
        "episode_range": list(EPISODE_RANGE),
        "source_plan": str(source_plan_path.resolve()),
        "style_board": str(style_board.resolve()),
        "base_count": len(targets),
        "role_count": len(roles),
        "candidate_count": len(rows),
        "variants": [variant for variant, _ in VARIANTS],
        "targets": targets,
        "rows": rows,
    }


def write_outputs(plan: Mapping[str, Any], output_root: Path) -> dict[str, Any]:
    rows = plan.get("rows")
    targets = plan.get("targets")
    if not isinstance(rows, list) or len(rows) != EXPECTED_CANDIDATE_COUNT:
        raise WideCandidateError("plan does not contain 366 candidate rows")
    if not isinstance(targets, Mapping) or len(targets) != EXPECTED_BASE_COUNT:
        raise WideCandidateError("plan does not contain 122 targets")
    output_root.mkdir(parents=True, exist_ok=True)
    _atomic_json(output_root / "plan.json", plan)
    _atomic_csv(output_root / "manifests" / "round1.csv", rows)
    for variant in ("c01", "c02", "c03"):
        _atomic_csv(
            output_root / "manifests" / f"round1_{variant}.csv",
            [row for row in rows if row.get("variant") == variant],
        )
    summary = {
        "schema_version": 1,
        "status": "planned",
        "episode_range": list(EPISODE_RANGE),
        "base_count": len(targets),
        "role_count": int(plan.get("role_count") or 0),
        "candidate_count": len(rows),
        "manifest": str((output_root / "manifests" / "round1.csv").resolve()),
    }
    _atomic_json(output_root / "reports" / "plan_summary.json", summary)
    return summary


def build_quality_retry_rows(
    plan: Mapping[str, Any],
    *,
    unmet_bases: Sequence[str],
    source_paths: Mapping[str, Path],
    variants: Sequence[tuple[str, str]] = QUALITY_RETRY_VARIANTS,
) -> list[dict[str, Any]]:
    targets = plan.get("targets")
    if not isinstance(targets, Mapping):
        raise WideCandidateError("plan has no targets object")
    rows: list[dict[str, Any]] = []
    for raw_base_name in unmet_bases:
        base_name = str(raw_base_name)
        target = targets.get(base_name)
        if not isinstance(target, Mapping):
            raise WideCandidateError(f"quality retry target is missing: {base_name}")
        reference = source_paths.get(base_name)
        if reference is None or not reference.is_file():
            raise WideCandidateError(f"quality retry reference is missing: {base_name}")
        for variant, instruction in variants:
            prompt = (
                "Use [image1] as the exact identity and costume anchor. Preserve "
                "face outline, eye spacing, brow ridge, nose, mouth, chin, ears, "
                "age, grooming and beard pattern. Create exactly one centered "
                "front-facing head-and-shoulders bust of the same person. "
                "Render in clean 2D 609 ink-cel flat gouache: broad opaque color "
                "masses, simple dark background, restrained tapered contour lines "
                "and a silhouette readable at thumbnail size. Avoid fine texture, "
                "engraving, busy patterns and clutter. "
                + instruction
                + " Structured identity and stage contract: "
                + str(target["source_prompt"])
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
            rows.append(
                {
                    "name": f"{base_name}__{variant}",
                    "base_name": base_name,
                    "asset_key": target["asset_key"],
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
                    "role_id": target["role_id"],
                    "display_name": target["display_name"],
                    "first_episode": str(target["first_episode"]),
                    "stage_id": target["stage_id"],
                    "stage_label": target["stage_label"],
                    "variant": variant,
                    "reference_mode": "quality_retry",
                    "identity_reference": str(reference.resolve()),
                }
            )
    return rows


def write_quality_retry_manifest(
    plan: Mapping[str, Any],
    *,
    assessment_path: Path,
    source_map_path: Path,
    output_manifest: Path,
    variants: Sequence[tuple[str, str]] = QUALITY_RETRY_VARIANTS,
) -> dict[str, Any]:
    assessment = _load_json(assessment_path, "quality assessment")
    source_map = _load_json(source_map_path, "quality source map")
    unmet = assessment.get("unmet_bases")
    raw_sources = source_map.get("sources")
    if not isinstance(unmet, list) or not unmet:
        raise WideCandidateError("quality assessment has no unmet_bases")
    if not isinstance(raw_sources, Mapping):
        raise WideCandidateError("quality source map has no sources object")
    source_paths: dict[str, Path] = {}
    for raw_base_name in unmet:
        base_name = str(raw_base_name)
        values = raw_sources.get(base_name)
        if not isinstance(values, list) or not values:
            raise WideCandidateError(
                f"quality source map has no reference for {base_name}"
            )
        source_paths[base_name] = _resolve_reference(str(values[0]))
    rows = build_quality_retry_rows(
        plan,
        unmet_bases=[str(value) for value in unmet],
        source_paths=source_paths,
        variants=variants,
    )
    _atomic_csv(output_manifest, rows)
    return {
        "schema_version": 1,
        "status": "planned",
        "base_count": len(unmet),
        "candidate_count": len(rows),
        "manifest": str(output_manifest.resolve()),
    }


def verify_generation(
    plan: Mapping[str, Any],
    output_root: Path,
) -> dict[str, Any]:
    rows = plan.get("rows")
    if not isinstance(rows, list) or len(rows) != EXPECTED_CANDIDATE_COUNT:
        raise WideCandidateError("plan does not contain 366 candidate rows")
    missing: list[str] = []
    invalid: list[dict[str, str]] = []
    hashes: dict[str, list[str]] = {}
    for row in rows:
        name = str(row["name"])
        path = output_root / "candidates" / f"{name}.png"
        if not path.is_file():
            missing.append(name)
            continue
        try:
            with Image.open(path) as image:
                valid = str(image.format or "").upper() == "PNG" and image.size == CANVAS
        except Exception as error:
            valid = False
            detail = str(error)
        else:
            detail = f"{getattr(image, 'format', '')} {getattr(image, 'size', '')}"
        if not valid:
            invalid.append({"name": name, "detail": detail})
            continue
        digest = _sha256(path)
        hashes.setdefault(digest, []).append(name)
    duplicates = [
        {"sha256": digest, "names": names}
        for digest, names in sorted(hashes.items())
        if len(names) > 1
    ]
    result = {
        "schema_version": 1,
        "status": "accepted" if not missing and not invalid and not duplicates else "rejected",
        "expected_count": EXPECTED_CANDIDATE_COUNT,
        "valid_count": sum(len(names) for names in hashes.values()),
        "unique_hashes": len(hashes),
        "missing": missing,
        "invalid": invalid,
        "duplicate_hashes": duplicates,
    }
    _atomic_json(output_root / "reports" / "generation_verification.json", result)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build and verify 621-882 AINC head candidate requests."
    )
    parser.add_argument("command", choices=("plan", "verify", "quality-retry"))
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--source-plan", type=Path, default=SOURCE_PLAN)
    parser.add_argument(
        "--assessment",
        type=Path,
        default=ROOT / "review" / "head_review" / "quality_621_882.json",
    )
    parser.add_argument(
        "--source-map",
        type=Path,
        default=(
            DEFAULT_OUTPUT
            / "manifests"
            / "quality_remaining_sources.json"
        ),
    )
    parser.add_argument(
        "--retry-manifest",
        type=Path,
        default=DEFAULT_OUTPUT / "manifests" / "quality_retry_final.csv",
    )
    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            result = write_outputs(build_plan(args.source_plan), args.output_root)
        elif args.command == "verify":
            plan = _load_json(args.output_root / "plan.json", "wide plan")
            result = verify_generation(plan, args.output_root)
        else:
            plan = _load_json(args.output_root / "plan.json", "wide plan")
            result = write_quality_retry_manifest(
                plan,
                assessment_path=args.assessment,
                source_map_path=args.source_map,
                output_manifest=args.retry_manifest,
            )
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
