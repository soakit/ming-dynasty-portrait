from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image

try:
    from scripts import identity_cards, identity_qa
except ImportError:  # Direct CLI execution.
    import identity_cards  # type: ignore[no-redef]
    import identity_qa  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL_DIR = ROOT / "tmp" / "identity_models"
DEFAULT_STYLE_EXEMPLAR = ROOT / "assets" / "character_heads" / "hu_zongxian_prime.png"
DEFAULT_DESCRIPTION_STYLE_REFERENCE = (
    ROOT / "assets" / "style" / "609_style_board_no_face.png"
)
DEFAULT_IDENTITY_CARDS = ROOT / "character_refs" / "_identity_cards.json"
MAX_PROMPT_CHARS = 900
MAX_NEGATIVE_PROMPT_CHARS = 350
GENERAL_NEGATIVE_PROMPT = (
    "different person, duplicated identity, generic handsome face, round cookie-cutter "
    "face, identical faces, extra people, duplicate faces, collage, text, watermark, "
    "logo, modern clothing, modern anime, chibi, 3D render, photorealistic"
)


@dataclass(frozen=True)
class RemediationEntry:
    head_name: str
    role_id: str
    display_name: str
    first_episode: int
    stage_id: str


@dataclass(frozen=True)
class ReferenceChoice:
    tier: str
    source: Path | None
    mode: str


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"cannot read JSON {path}: {error}") from error
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def select_failed_heads(report: Mapping[str, Any]) -> set[str]:
    selected = {str(value) for value in report.get("missing_heads", [])}
    for item in report.get("detection_issues", []):
        selected.add(str(item["head"]))
    for item in report.get("cross_role_violations", []):
        selected.update(str(value) for value in item.get("heads", []))
    for item in report.get("stage_continuity_issues", []):
        selected.update(str(value) for value in item.get("heads", []))
    for item in report.get("reference_ranking_issues", []):
        selected.add(str(item["head"]))
    return selected


def _string(value: Any) -> str:
    return str(value or "").strip()


def build_generation_prompt(
    *,
    display_name: str,
    role_id: str,
    role: Mapping[str, Any],
    stage_id: str,
    reference_mode: str,
    conflict_roles: Mapping[str, str],
) -> str:
    stages = role.get("stages")
    if not isinstance(stages, Mapping):
        raise ValueError(f"role {role_id} has no stages")
    stage = stages.get(stage_id)
    if not isinstance(stage, Mapping):
        raise ValueError(f"role {role_id} has no stage {stage_id}")
    identity = _string(role.get("identity_dna"))
    costume = _string(role.get("costume"))
    archetype = _string(role.get("archetype"))
    stage_prompt = _string(stage.get("prompt"))
    stage_age = _string(stage.get("age"))
    excluded = [
        _string(value)
        for value in role.get("do_not_resemble", [])
        if _string(value)
    ]
    conflicts = [
        f"{other_role}: {description}"
        for other_role, description in conflict_roles.items()
        if _string(description)
    ]
    constraints = "; ".join(excluded + conflicts)
    if reference_mode == "historical_reference":
        prefix = (
            f"Use [image1] as the exact historical identity head reference for "
            f"{display_name} / {role_id}. Preserve the source facial geometry, "
            f"face outline, forehead, brow ridge, eye spacing and shape, nose, "
            f"mouth, chin, ear shape and grooming relationships. Change only the "
            f"rendering medium to dense tapered ink-cel contours, flat gouache, "
            f"restrained Ming mineral palette, subtle aged-paper grain and adult "
            f"caricature. Replace the paper or palace background with a flat "
            f"dark neutral charcoal background. Use [image2] only as the "
            f"established 609 flat ink-cel style reference: line weight, simple "
            f"flat-gouache color blocks, minimal facial shading, dark neutral "
            f"background and bust composition. Do not copy its facial identity. "
            f"Adjust age and costume to "
            f"{stage_age or stage_prompt}. "
        )
    else:
        prefix = (
            f"Ming historical 2D animation identity head of {display_name} / "
            f"{role_id}. Use [image1] only for the established ink-cel line "
            f"weight, flat-gouache texture, restrained palette, dark neutral "
            f"background and bust composition. Do not copy its facial identity. "
            f"Structured identity card: {identity}. "
        )
    body = (
        f"Stage: {stage_age}. {stage_prompt}. "
        f"Costume: {costume}. Bearing: {archetype}. "
        f"Reserve distinct traits against these nearest conflicts: {constraints}. "
        f"Centered single bust, one person, no text, no collage, no duplicate faces."
    )
    return _fit_prompt(prefix + body)


def _fit_prompt(value: str) -> str:
    normalized = " ".join(value.split())
    if len(normalized) <= MAX_PROMPT_CHARS:
        return normalized
    suffix = " Centered single bust, one person, no text, no collage."
    budget = MAX_PROMPT_CHARS - len(suffix)
    return normalized[:budget].rstrip(" ,;:.") + suffix


def build_negative_prompt(
    role: Mapping[str, Any],
    conflict_roles: Mapping[str, str],
) -> str:
    values = [GENERAL_NEGATIVE_PROMPT]
    values.extend(
        _string(value)
        for value in role.get("do_not_resemble", [])
        if _string(value)
    )
    values.extend(
        f"{role_id} traits: {description}"
        for role_id, description in conflict_roles.items()
        if _string(description)
    )
    value = ", ".join(values)
    if len(value) <= MAX_NEGATIVE_PROMPT_CHARS:
        return value
    return value[: MAX_NEGATIVE_PROMPT_CHARS - 3].rstrip(" ,;:.") + "..."


def build_stage_index(
    bible: Mapping[str, Any],
) -> dict[str, tuple[str, Mapping[str, Any], str, Mapping[str, Any]]]:
    roles = bible.get("roles")
    if not isinstance(roles, Mapping):
        raise ValueError("character bible has no roles object")
    index: dict[str, tuple[str, Mapping[str, Any], str, Mapping[str, Any]]] = {}
    for role_id, role in roles.items():
        stages = role.get("stages")
        if not isinstance(stages, Mapping):
            continue
        for stage_id, stage in stages.items():
            if not isinstance(stage, Mapping):
                continue
            head_name = f"{role_id}_{stage_id}"
            index[head_name] = (str(role_id), role, str(stage_id), stage)
    return index


def entries_for_heads(
    bible: Mapping[str, Any],
    head_names: Sequence[str],
    *,
    presentation_only: set[str] | None = None,
) -> list[RemediationEntry]:
    index = build_stage_index(bible)
    ignored = presentation_only or set()
    missing = sorted(set(head_names) - set(index))
    if missing:
        raise ValueError("bible has no stage for heads: " + ", ".join(missing))
    entries: list[RemediationEntry] = []
    for head_name in head_names:
        if head_name in ignored:
            continue
        role_id, role, stage_id, _ = index[head_name]
        entries.append(
            RemediationEntry(
                head_name=head_name,
                role_id=role_id,
                display_name=_string(role.get("display_name")) or role_id,
                first_episode=int(role.get("first_episode") or 0),
                stage_id=stage_id,
            )
        )
    return sorted(
        entries,
        key=lambda entry: (
            entry.first_episode,
            entry.role_id,
            entry.stage_id,
        ),
    )


def partition_entries(
    entries: Sequence[RemediationEntry],
    *,
    batch_size: int,
) -> list[list[RemediationEntry]]:
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    return [
        list(entries[index : index + batch_size])
        for index in range(0, len(entries), batch_size)
    ]


def filter_entries_by_episode(
    entries: Sequence[RemediationEntry],
    *,
    minimum: int | None = None,
    maximum: int | None = None,
) -> list[RemediationEntry]:
    return [
        entry
        for entry in entries
        if (minimum is None or entry.first_episode >= minimum)
        and (maximum is None or entry.first_episode <= maximum)
    ]


def expand_head_bbox(
    bbox: Sequence[float],
    *,
    image_size: tuple[int, int],
    scale: float = 2.0,
) -> tuple[int, int, int, int]:
    if len(bbox) != 4:
        raise ValueError("face bbox must contain four values")
    if scale < 1:
        raise ValueError("crop scale must be at least one")
    width, height = image_size
    x1, y1, x2, y2 = (float(value) for value in bbox)
    center_x = (x1 + x2) / 2.0
    center_y = (y1 + y2) / 2.0
    side = max(x2 - x1, y2 - y1) * scale
    left = max(0, round(center_x - side / 2.0))
    top = max(0, round(center_y - side / 2.0))
    right = min(width, round(center_x + side / 2.0))
    bottom = min(height, round(center_y + side / 2.0))
    current_side = min(right - left, bottom - top)
    left = max(0, min(left, width - current_side))
    top = max(0, min(top, height - current_side))
    return left, top, left + current_side, top + current_side


def load_preferred_roles(manifest_path: Path) -> dict[str, dict[str, Any]]:
    value = _load_json(manifest_path)
    roles = value.get("roles")
    if not isinstance(roles, list):
        raise ValueError("preferred-reference manifest has no roles list")
    result: dict[str, dict[str, Any]] = {}
    for item in roles:
        if not isinstance(item, Mapping):
            continue
        role_id = _string(item.get("key"))
        local_file = _string(item.get("local_file"))
        if not role_id or not local_file:
            continue
        path = Path(local_file)
        if not path.is_absolute():
            path = ROOT / path
        result[role_id] = {**dict(item), "path": path.resolve()}
    return result


def choose_reference(
    *,
    role_id: str,
    role: Mapping[str, Any],
    preferred: Mapping[str, Mapping[str, Any]],
    style_exemplar: Path,
) -> ReferenceChoice:
    if role_id in preferred:
        source = Path(str(preferred[role_id]["path"]))
        return ReferenceChoice("A", source if source.is_file() else None, "historical_reference")
    status = _string(role.get("reference_status"))
    raw_reference = _string(role.get("reference_file"))
    source = Path(raw_reference) if raw_reference else None
    if source is not None and not source.is_absolute():
        source = ROOT / source
    if status in {"confirmed portrait", "verified-public-source"}:
        return ReferenceChoice(
            "B",
            source.resolve() if source and source.is_file() else None,
            "historical_reference",
        )
    if status in {
        "verified-name-matched-reference",
        "contextual-reference-needs-review",
    }:
        return ReferenceChoice(
            "C",
            source.resolve() if source and source.is_file() else None,
            "historical_reference",
        )
    return ReferenceChoice(
        "D" if status == "unverified-source-metadata" else "E",
        style_exemplar.resolve(),
        "description",
    )


def build_reference_paths(
    *,
    mode: str,
    identity_reference: Path,
    style_reference: Path,
    description_style_reference: Path | None = None,
) -> list[Path]:
    if mode == "historical_reference":
        return [identity_reference, style_reference]
    return [description_style_reference or style_reference]


def conflict_roles_for_head(
    head_name: str,
    report: Mapping[str, Any],
    role_by_head: Mapping[str, str],
    bible: Mapping[str, Any],
) -> dict[str, str]:
    current_role = role_by_head.get(head_name)
    if not current_role:
        return {}
    conflict_roles: set[str] = set()
    for item in report.get("cross_role_violations", []):
        heads = list(item.get("heads", []))
        roles = list(item.get("roles", []))
        if head_name not in heads and current_role not in roles:
            continue
        for other in roles:
            if other != current_role:
                conflict_roles.add(str(other))
        for other_head in heads:
            other_role = role_by_head.get(str(other_head))
            if other_role and other_role != current_role:
                conflict_roles.add(other_role)
    result: dict[str, str] = {}
    bible_roles = bible.get("roles", {})
    for role_id in sorted(conflict_roles)[:3]:
        role = bible_roles.get(role_id)
        if isinstance(role, Mapping):
            result[role_id] = _string(role.get("identity_dna"))
    return result


def _load_face_sessions(model_dir: Path) -> tuple[Any, Any]:
    for spec in (identity_qa.YUNET, identity_qa.SFACE):
        identity_qa.ensure_model(
            model_dir / str(spec["name"]),
            url=str(spec["url"]),
            expected_bytes=int(spec["bytes"]),
            expected_sha256=str(spec["sha256"]),
        )
    return (
        identity_qa._onnx_session(model_dir / str(identity_qa.YUNET["name"])),
        identity_qa._onnx_session(model_dir / str(identity_qa.SFACE["name"])),
    )


def make_head_reference(
    source: Path,
    output: Path,
    *,
    detector: Any,
    size: int = 768,
) -> dict[str, Any]:
    with Image.open(source) as opened:
        opened.load()
        image = opened.convert("RGB")
    try:
        detections = identity_qa.detect_faces(
            image,
            detector,
            score_threshold=0.35,
            min_face_pixels=12,
        )
        if not detections:
            raise ValueError(f"no face found for head reference crop: {source}")
        primary = max(
            detections,
            key=lambda detection: identity_qa._detection_bbox_area(detection),
        )
        crop_box = expand_head_bbox(
            primary.bbox,
            image_size=image.size,
            scale=2.35,
        )
        cropped = image.crop(crop_box).resize(
            (size, size),
            Image.Resampling.LANCZOS,
        )
    finally:
        image.close()
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(f".{output.name}.{os.getpid()}.part")
    try:
        cropped.save(temporary, format="PNG")
        cropped.close()
        os.replace(temporary, output)
    finally:
        if temporary.exists():
            temporary.unlink()
    return {
        "source": str(source),
        "output": str(output),
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "output_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "crop_box": list(crop_box),
    }


def prepare_reference_for_generation(
    choice: ReferenceChoice,
    *,
    role_id: str,
    crop_dir: Path,
    style_exemplar: Path,
    crop_factory: Any,
) -> tuple[str, str, Path, dict[str, Any]]:
    if choice.mode != "historical_reference" or choice.source is None:
        return (
            choice.tier,
            "description",
            style_exemplar,
            {"status": "description_style_reference"},
        )
    crop_path = crop_dir / f"{role_id}.png"
    if crop_path.is_file():
        return choice.tier, choice.mode, crop_path, {"status": "reused"}
    try:
        record = crop_factory(choice.source, crop_path)
    except (OSError, ValueError, identity_qa.IdentityQaError) as error:
        return (
            choice.tier,
            "description",
            style_exemplar,
            {
                "status": "crop_failed",
                "source": str(choice.source),
                "error": str(error),
            },
        )
    return choice.tier, choice.mode, crop_path, {
        "status": "created",
        **record,
    }


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".part",
        dir=path.parent,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    finally:
        temporary = Path(temporary_name)
        if temporary.exists():
            temporary.unlink()


def write_manifest(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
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
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def plan_remediation(
    *,
    bible_path: Path,
    audit_path: Path,
    identity_cards_path: Path = DEFAULT_IDENTITY_CARDS,
    preferred_manifest: Path,
    output_dir: Path,
    scope: str,
    batch_size: int,
    model_dir: Path,
    style_exemplar: Path,
    description_style_reference: Path = DEFAULT_DESCRIPTION_STYLE_REFERENCE,
    model_reference: str,
    model_description: str,
    first_episode_min: int | None = None,
    first_episode_max: int | None = None,
) -> dict[str, Any]:
    bible = _load_json(bible_path)
    cards = identity_cards.load_document(identity_cards_path)
    identity_cards.attach_to_bible(bible, cards)
    report = _load_json(audit_path)
    preferred = load_preferred_roles(preferred_manifest)
    role_by_head = {
        head_name: values[0]
        for head_name, values in build_stage_index(bible).items()
    }
    if scope == "failed":
        selected = select_failed_heads(report)
    elif scope == "all":
        selected = set(role_by_head)
    else:
        raise ValueError("scope must be failed or all")
    presentation_only = {"shen_lian_exile"}
    entries = entries_for_heads(
        bible,
        sorted(selected),
        presentation_only=presentation_only,
    )
    entries = filter_entries_by_episode(
        entries,
        minimum=first_episode_min,
        maximum=first_episode_max,
    )
    batches = partition_entries(entries, batch_size=batch_size)
    detector, _ = _load_face_sessions(model_dir)
    crop_dir = output_dir / "reference_heads"
    plan_batches: list[dict[str, Any]] = []
    reference_records: dict[str, dict[str, Any]] = {}
    description_roles: set[str] = set()
    for batch_index, batch in enumerate(batches, 1):
        rows: list[dict[str, Any]] = []
        for entry in batch:
            index = build_stage_index(bible)[entry.head_name]
            role = index[1]
            choice = choose_reference(
                role_id=entry.role_id,
                role=role,
                preferred=preferred,
                style_exemplar=style_exemplar,
            )
            reference_path = choice.source
            if choice.mode == "historical_reference" and reference_path is not None:
                (
                    choice_tier,
                    reference_mode,
                    reference_path,
                    reference_record,
                ) = prepare_reference_for_generation(
                    choice,
                    role_id=entry.role_id,
                    crop_dir=crop_dir,
                    style_exemplar=style_exemplar,
                    crop_factory=lambda source, output: make_head_reference(
                        source,
                        output,
                        detector=detector,
                    ),
                )
                choice = ReferenceChoice(
                    tier=choice_tier,
                    source=choice.source,
                    mode=reference_mode,
                )
                reference_records[entry.role_id] = reference_record
            conflicts = conflict_roles_for_head(
                entry.head_name,
                report,
                role_by_head,
                bible,
            )
            if choice.mode == "description":
                prompt = identity_cards.build_description_prompt(
                    display_name=entry.display_name,
                    role_id=entry.role_id,
                    role=role,
                    stage_id=entry.stage_id,
                )
                negative = identity_cards.build_description_negative_prompt(role)
                conflicts = {
                    role_id: ""
                    for role_id in identity_cards.conflict_role_ids(
                        role,
                        role_id=entry.role_id,
                    )
                }
                description_roles.add(entry.role_id)
            else:
                prompt = build_generation_prompt(
                    display_name=entry.display_name,
                    role_id=entry.role_id,
                    role=role,
                    stage_id=entry.stage_id,
                    reference_mode=choice.mode,
                    conflict_roles=conflicts,
                )
                negative = build_negative_prompt(role, conflicts)
            reference_paths = build_reference_paths(
                mode=choice.mode,
                identity_reference=reference_path,
                style_reference=style_exemplar.resolve(),
                description_style_reference=description_style_reference.resolve(),
            )
            rows.append(
                {
                    "name": entry.head_name,
                    "prompt": prompt,
                    "size": "16*9",
                    "negative_prompt": negative,
                    "ref_image": str(reference_paths[0]),
                    "ref_images_json": json.dumps(
                        [str(path.resolve()) for path in reference_paths],
                        separators=(",", ":"),
                    ),
                    "provider": "new-api-image",
                    "model": (
                        model_reference
                        if choice.mode == "historical_reference"
                        else model_description
                    ),
                    "role_id": entry.role_id,
                    "display_name": entry.display_name,
                    "first_episode": entry.first_episode,
                    "stage_id": entry.stage_id,
                    "reference_tier": choice.tier,
                    "reference_mode": choice.mode,
                    "reference_source": str(choice.source) if choice.source else "",
                    "conflict_roles": json.dumps(
                        sorted(conflicts),
                        separators=(",", ":"),
                    ),
                }
            )
        manifest = output_dir / "manifests" / f"batch_{batch_index:02d}.csv"
        write_manifest(manifest, rows)
        plan_batches.append(
            {
                "batch": batch_index,
                "manifest": str(manifest.resolve()),
                "output_dir": str((output_dir / "candidates" / f"batch_{batch_index:02d}").resolve()),
                "tasks": len(rows),
                "first_episode_min": min(row["first_episode"] for row in rows),
                "first_episode_max": max(row["first_episode"] for row in rows),
            }
        )
    cards_audit = identity_cards.audit_cards(
        cards,
        bible,
        required_roles=description_roles,
    )
    if cards_audit["status"] != "accepted":
        raise ValueError(
            "identity-card audit failed: "
            + json.dumps(cards_audit["issues"], ensure_ascii=False)
        )
    plan = {
        "schema_version": 1,
        "scope": scope,
        "bible": str(bible_path.resolve()),
        "audit": str(audit_path.resolve()),
        "identity_cards": str(identity_cards_path.resolve()),
        "identity_cards_audit": cards_audit,
        "selected_heads": len(entries),
        "skipped_presentation_only": sorted(selected & presentation_only),
        "batch_size": batch_size,
        "batches": plan_batches,
        "reference_crops": reference_records,
        "models": {
            "historical_reference": model_reference,
            "description": model_description,
        },
    }
    _atomic_json(output_dir / "plan.json", plan)
    return plan


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Plan reference-conditioned character-head remediation batches."
    )
    parser.add_argument("--bible", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument(
        "--identity-cards",
        type=Path,
        default=DEFAULT_IDENTITY_CARDS,
    )
    parser.add_argument(
        "--preferred-manifest",
        type=Path,
        default=ROOT / "character_refs" / "preferred_refs" / "_manifest.json",
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--scope", choices=("failed", "all"), default="failed")
    parser.add_argument("--batch-size", type=int, default=24)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    parser.add_argument("--style-exemplar", type=Path, default=DEFAULT_STYLE_EXEMPLAR)
    parser.add_argument(
        "--description-style-reference",
        type=Path,
        default=DEFAULT_DESCRIPTION_STYLE_REFERENCE,
    )
    parser.add_argument("--model-reference", default="gpt-image-2.6-flare")
    parser.add_argument("--model-description", default="gpt-image-2.6-flare")
    parser.add_argument("--first-episode-min", type=int)
    parser.add_argument("--first-episode-max", type=int)
    args = parser.parse_args(argv)
    try:
        plan = plan_remediation(
            bible_path=args.bible,
            audit_path=args.audit,
            identity_cards_path=args.identity_cards,
            preferred_manifest=args.preferred_manifest,
            output_dir=args.output_dir,
            scope=args.scope,
            batch_size=args.batch_size,
            model_dir=args.model_dir,
            style_exemplar=args.style_exemplar,
            description_style_reference=args.description_style_reference,
            model_reference=args.model_reference,
            model_description=args.model_description,
            first_episode_min=args.first_episode_min,
            first_episode_max=args.first_episode_max,
        )
    except (OSError, ValueError, identity_qa.IdentityQaError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "selected_heads": plan["selected_heads"],
                "batches": len(plan["batches"]),
                "plan": str(args.output_dir / "plan.json"),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
