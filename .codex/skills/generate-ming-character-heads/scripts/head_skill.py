from __future__ import annotations

import argparse
import csv
import hashlib
import importlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image


STYLE_LOCK = (
    "Use hand-inked 2D animation-cel rendering with flat opaque gouache. "
    "Build the image from 6-9 large color masses, one flat base tone and at "
    "most one hard shade per surface. Use bold tapered black-brown contours, "
    "sparse facial lines and only subtle dry-brush grain. Do not use gradients, "
    "airbrush, pores, fabric weave, individual hair strands, ornament filigree, "
    "engraved texture, glossy highlights, 3D volume, cinematic light or depth "
    "of field. Show one centered frontal bust with the full face unobscured on "
    "a flat dark charcoal background, with no scenery, props, text or duplicate "
    "faces."
)
NEGATIVE_PROMPT = (
    "different person, duplicated identity, shared handsome-official template, "
    "identical faces, extra people, duplicate faces, collage, split panel, text, "
    "caption, watermark, logo, border, cropped face, obscured face, modern "
    "clothing, modern anime, chibi, giant eyes, 3D render, photorealistic, "
    "plastic skin, glossy highlights, cinematic lighting, depth of field, "
    "gradients, airbrush, pores, fabric weave, individual hair strands, busy "
    "ornament, engraved texture"
)
VARIANTS = (
    (
        "geometry",
        "gpt-image-2.6-sunburst",
        "Preserve the exact identity while making the unique bone structure, "
        "jaw width, cheek mass, brow ridge, eye spacing, nose and grooming "
        "silhouette readable at thumbnail size.",
    ),
    (
        "balanced",
        "gpt-image-2.6-flare",
        "Balance identity fidelity and 609 flat-gouache clarity. Keep every "
        "distinguishing facial and grooming feature visible without generic "
        "beautification.",
    ),
    (
        "stylized",
        "gpt-image-2.6",
        "Maximize 609 ink-cel simplification and silhouette readability while "
        "retaining the same person and the approved stage.",
    ),
)
CANVAS = (1792, 1024)
REQUEST_SIZE = "1792*1024"
PROVIDER = "new-api-image"
DEFAULT_SOURCE_PLAN = (
    Path("productions") / "609_882_head_candidates_20261206" / "plan.json"
)
DEFAULT_STYLE_BOARD = Path("assets") / "style" / "609_final_style_board_no_face.png"
DEFAULT_BIBLE = Path("character_refs") / "_character_bible.json"
DEFAULT_CARDS = Path("character_refs") / "_identity_cards.json"
DEFAULT_REFERENCE_AUDIT = Path("character_refs") / "_reference_audit.json"
DEFAULT_RELEASE_MANIFEST = Path("character_refs") / "_release_manifest.json"
DEFAULT_MODEL_DIR = Path("tmp") / "identity_models"
REQUIRED_PROJECT_FILES = (
    "scripts/generate_images.py",
    "scripts/select_identity_rebuild_candidates.py",
    "scripts/audit_identity_cards.py",
    "scripts/audit_identity_heads_v3.py",
    "scripts/release_manifest.py",
    "assets/style/609_final_style_board_no_face.png",
    "character_refs/_character_bible.json",
)


class HeadSkillError(RuntimeError):
    pass


def _project_root() -> Path:
    return Path(__file__).resolve().parents[4]


def _resolve_root(root: Path | None) -> Path:
    value = (root or _project_root()).resolve()
    if not (value / "character_refs" / "_character_bible.json").is_file():
        raise HeadSkillError(
            f"project root does not contain the character bible: {value}"
        )
    return value


def _load_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError as error:
        raise HeadSkillError(f"{label} is missing: {path}") from error
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise HeadSkillError(f"{label} cannot be decoded: {path}: {error}") from error
    if not isinstance(value, dict):
        raise HeadSkillError(f"{label} must be a JSON object: {path}")
    return value


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise HeadSkillError(f"{label} must be an object")
    return value


def _string(value: Any) -> str:
    return " ".join(str(value or "").split())


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _atomic_write_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _atomic_write_csv(
    path: Path,
    rows: Sequence[Mapping[str, Any]],
    fields: Sequence[str],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _safe_project_path(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def _ensure_candidate_output(root: Path, output_dir: Path) -> None:
    resolved = output_dir.resolve()
    protected = [
        (root / "assets" / "character_heads").resolve(),
        (root / "assets" / "character_figures_v1").resolve(),
        (root / "character_refs").resolve(),
    ]
    for path in protected:
        if resolved == path or path in resolved.parents:
            raise HeadSkillError(
                f"candidate output cannot target canonical path: {resolved}"
            )


def _iter_stage_records(bible: Mapping[str, Any]) -> list[dict[str, Any]]:
    roles = _mapping(bible.get("roles"), "character bible roles")
    records: list[dict[str, Any]] = []
    for role_id, raw_role in roles.items():
        role = _mapping(raw_role, f"character role {role_id}")
        stages = _mapping(role.get("stages"), f"character stages {role_id}")
        for stage_id, raw_stage in stages.items():
            stage = _mapping(raw_stage, f"character stage {role_id}_{stage_id}")
            records.append(
                {
                    "role_id": str(role_id),
                    "role": role,
                    "stage_id": str(stage_id),
                    "stage": stage,
                    "base_name": f"{role_id}_{stage_id}",
                    "first_episode": int(role.get("first_episode") or 0),
                }
            )
    return records


def _source_rows(plan: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    raw = plan.get("rows")
    if isinstance(raw, Mapping):
        return {
            str(key): _mapping(value, f"source plan row {key}")
            for key, value in raw.items()
        }
    if isinstance(raw, list):
        result: dict[str, Mapping[str, Any]] = {}
        for item in raw:
            row = _mapping(item, "source plan row")
            name = str(row.get("base_name") or row.get("name") or "")
            if name:
                result[name] = row
        return result
    return {}


def _approved_heads(manifest: Mapping[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    for raw in manifest.get("assets", []):
        if not isinstance(raw, Mapping) or raw.get("kind") != "head":
            continue
        role_id = str(raw.get("role_id") or "")
        stage_id = str(raw.get("stage_id") or "")
        path = str(raw.get("path") or "")
        if role_id and stage_id and path:
            result[f"{role_id}_{stage_id}"] = path
    return result


def _verified_role_references(
    audit: Mapping[str, Any],
) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for raw in audit.get("references", []):
        if not isinstance(raw, Mapping):
            continue
        if raw.get("status") != "verified":
            continue
        if raw.get("identity_confirmed") is not True:
            continue
        path = str(raw.get("local_file") or "")
        if not path:
            continue
        for role_id in raw.get("role_ids", []):
            result.setdefault(str(role_id), []).append(path)
    return result


def _reference_paths_from_row(row: Mapping[str, Any]) -> list[str]:
    values: list[str] = []
    raw_json = _string(row.get("ref_images_json"))
    if raw_json:
        try:
            parsed = json.loads(raw_json)
        except json.JSONDecodeError as error:
            raise HeadSkillError(f"invalid source ref_images_json: {error}") from error
        if isinstance(parsed, list):
            values.extend(str(value) for value in parsed if _string(value))
    if not values:
        for field in ("identity_reference", "ref_image"):
            value = _string(row.get(field))
            if value and value not in values:
                values.append(value)
    return values


def _conflict_text(
    role_id: str,
    role: Mapping[str, Any],
    card: Mapping[str, Any] | None,
    source_row: Mapping[str, Any] | None,
) -> tuple[list[str], str]:
    entries: list[tuple[str, str]] = []
    if card:
        for raw in card.get("visual_conflicts", []):
            if not isinstance(raw, Mapping):
                continue
            other = _string(raw.get("role_id"))
            traits = _string(raw.get("reserved_traits"))
            if other and traits and other != role_id:
                entries.append((other, traits))
    for value in role.get("do_not_resemble", []):
        text = _string(value)
        if text:
            entries.append(("do-not-resemble", text))
    if source_row:
        raw = _string(source_row.get("conflict_roles"))
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = []
            for other in parsed if isinstance(parsed, list) else []:
                role_name = _string(other)
                if role_name and role_name != role_id and not any(
                    role_name == entry[0] for entry in entries
                ):
                    entries.append((role_name, "distinct facial structure"))
    limited = entries[:4]
    if not limited:
        return [], "no unrelated shared face template or copied identity"
    roles = sorted({other for other, _ in limited if other != "do-not-resemble"})
    detail = "; ".join(f"{other}: {traits}" for other, traits in limited)
    return roles, detail


def _description_contract(
    role: Mapping[str, Any],
    card: Mapping[str, Any] | None,
) -> str:
    if card:
        face = _mapping(card.get("face", {}), "identity card face")
        face_text = "; ".join(
            f"{key.replace('_', ' ')}: {_string(value)}"
            for key, value in face.items()
            if _string(value)
        )
        traits = ", ".join(_string(value) for value in card.get("distinctive_traits", []))
        return (
            f"Project-designed identity card. Identity read: "
            f"{_string(card.get('identity_read'))}. Face: {face_text}. "
            f"Distinctive traits: {traits}. "
        )
    return (
        f"Structured identity DNA: {_string(role.get('identity_dna'))}. "
        f"Costume: {_string(role.get('costume'))}. "
        f"Bearing: {_string(role.get('archetype'))}. "
    )


def _fit_prompt(
    root: Path,
    prompt: str,
    negative: str,
    model: str,
) -> str:
    scripts_dir = str(root / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    generate_images = importlib.import_module("generate_images")
    normalized = " ".join(prompt.split())
    maximum = int(generate_images.MUSE2API_MAX_PROMPT_CHARS)
    suffix = (
        " Render one centered frontal bust with one unobscured face on a flat "
        "dark charcoal background."
    )
    while True:
        combined = generate_images.build_provider_prompt(
            normalized,
            negative,
            provider=PROVIDER,
        )
        if len(combined) <= maximum:
            break
        overage = len(combined) - maximum
        allowed = len(normalized) - overage - len(suffix) - 2
        if allowed <= 200:
            raise HeadSkillError("identity prompt cannot fit the provider budget")
        normalized = (
            normalized[:allowed].rsplit(" ", 1)[0].rstrip(" ,.;:") + suffix
        )
    generate_images.validate_image_request(
        normalized,
        negative,
        REQUEST_SIZE,
        provider=PROVIDER,
        model=model,
    )
    return normalized


def _resolve_target(
    record: Mapping[str, Any],
    *,
    root: Path,
    cards: Mapping[str, Any],
    source_row: Mapping[str, Any] | None,
    approved: Mapping[str, str],
    verified: Mapping[str, list[str]],
    explicit_reference: Path | None,
) -> dict[str, Any]:
    role_id = str(record["role_id"])
    stage_id = str(record["stage_id"])
    base_name = str(record["base_name"])
    role = _mapping(record["role"], f"character role {role_id}")
    stage = _mapping(record["stage"], f"character stage {base_name}")
    card = cards.get(role_id)
    card = _mapping(card, f"identity card {role_id}") if card is not None else None

    style_board = (root / DEFAULT_STYLE_BOARD).resolve()
    if not style_board.is_file():
        raise HeadSkillError(f"final 609 style board is missing: {style_board}")

    mode = ""
    reference = ""
    if explicit_reference is not None:
        candidate = _safe_project_path(root, explicit_reference).resolve()
        if not candidate.is_file():
            raise HeadSkillError(f"explicit identity reference is missing: {candidate}")
        mode = "identity_anchor"
        reference = str(candidate)
    elif source_row is not None:
        mode = _string(source_row.get("reference_mode"))
        references = _reference_paths_from_row(source_row)
        if mode == "description":
            reference = ""
        elif references:
            reference = str(_safe_project_path(root, references[0]).resolve())

    if not reference and base_name in approved:
        reference = str((root / approved[base_name]).resolve())
        mode = "approved_identity"
    if not reference:
        same_role = sorted(
            (
                (name, path)
                for name, path in approved.items()
                if name.startswith(f"{role_id}_")
            ),
            key=lambda item: (item[0] != base_name, item[0]),
        )
        if same_role:
            reference = str((root / same_role[0][1]).resolve())
            mode = "approved_same_role"
    if not reference and verified.get(role_id):
        reference = str(_safe_project_path(root, verified[role_id][0]).resolve())
        mode = "verified_reference"
    if not reference:
        if card is None:
            raise HeadSkillError(
                f"{base_name} has no approved head, verified reference or identity card"
            )
        mode = "description"

    if mode == "description":
        references = [str(style_board)]
    else:
        if not Path(reference).is_file():
            raise HeadSkillError(f"identity reference is missing: {reference}")
        references = [reference, str(style_board)]

    conflict_roles, conflict_text = _conflict_text(
        role_id, role, card, source_row
    )
    if mode == "description":
        identity_contract = _description_contract(role, card)
    else:
        identity_contract = (
            f"Identity DNA: {_string(role.get('identity_dna'))}. "
            f"Costume: {_string(role.get('costume'))}. "
            f"Bearing: {_string(role.get('archetype'))}. "
        )
        if card:
            identity_contract += _description_contract(role, card)
    stage_contract = (
        f"Stage {stage_id}: {_string(stage.get('age'))}. "
        f"{_string(stage.get('prompt'))}. "
    )
    return {
        "base_name": base_name,
        "role_id": role_id,
        "stage_id": stage_id,
        "display_name": _string(role.get("display_name")) or role_id,
        "stage_label": _string(stage.get("label")) or stage_id,
        "first_episode": int(record["first_episode"]),
        "reference_mode": mode,
        "references": references,
        "identity_reference": references[0],
        "conflict_roles": conflict_roles,
        "conflict_text": conflict_text,
        "identity_contract": identity_contract,
        "stage_contract": stage_contract,
    }


def build_plan(
    root: Path,
    *,
    bases: Sequence[str] = (),
    episode: int | None = None,
    source_plan: Path = DEFAULT_SOURCE_PLAN,
    explicit_reference: Path | None = None,
) -> dict[str, Any]:
    root = _resolve_root(root)
    bible = _load_json(root / DEFAULT_BIBLE, "character bible")
    cards_doc = _load_json(root / DEFAULT_CARDS, "identity cards")
    cards = _mapping(cards_doc.get("cards"), "identity cards")
    audit = _load_json(root / DEFAULT_REFERENCE_AUDIT, "reference audit")
    release = _load_json(root / DEFAULT_RELEASE_MANIFEST, "release manifest")
    source = _load_json(_safe_project_path(root, source_plan), "source candidate plan")
    source_rows = _source_rows(source)
    records = _iter_stage_records(bible)
    by_base = {str(record["base_name"]): record for record in records}

    requested = [base.strip() for base in bases if base.strip()]
    if requested and episode is not None:
        raise HeadSkillError("use --base-name or --episode, not both")
    if requested:
        missing = sorted(set(requested) - set(by_base))
        if missing:
            raise HeadSkillError("character bible has no stage: " + ", ".join(missing))
        selected = [by_base[base] for base in requested]
    elif episode is not None:
        selected = [
            record for record in records if int(record["first_episode"]) == episode
        ]
        if not selected:
            raise HeadSkillError(f"no character stage first appears in episode {episode}")
    else:
        raise HeadSkillError("provide at least one --base-name or --episode")
    if explicit_reference is not None and len(selected) != 1:
        raise HeadSkillError("--identity-reference requires exactly one target base")

    approved = _approved_heads(release)
    verified = _verified_role_references(audit)
    targets: dict[str, dict[str, Any]] = {}
    rows: list[dict[str, Any]] = []
    for record in selected:
        base_name = str(record["base_name"])
        target = _resolve_target(
            record,
            root=root,
            cards=cards,
            source_row=source_rows.get(base_name),
            approved=approved,
            verified=verified,
            explicit_reference=explicit_reference,
        )
        targets[base_name] = target
        for variant, model, instruction in VARIANTS:
            reference_contract = (
                "[image1] supplies only the established 609 ink-cel medium and "
                "face-free style board. Do not copy or invent a face from it; "
                "construct the face from the structured project identity below. "
                if target["reference_mode"] == "description"
                else (
                    "[image1] is the identity anchor. Preserve face outline, eye "
                    "spacing, brow ridge, nose, mouth, chin, ears, age, grooming "
                    "and beard relationships. [image2] supplies only the 609 "
                    "medium and must not contribute facial identity. "
                )
            )
            prompt = (
                f"Create one centered frontal bust of {target['display_name']} / "
                f"{target['role_id']} for the 609 animation style. "
                f"{STYLE_LOCK} {reference_contract}"
                f"Identity separation lock: do not resemble {target['conflict_text']}. "
                f"{instruction} {target['identity_contract']} "
                f"{target['stage_contract']}"
            )
            prompt = _fit_prompt(root, prompt, NEGATIVE_PROMPT, model)
            rows.append(
                {
                    "name": f"{base_name}__{variant}",
                    "base_name": base_name,
                    "role_id": target["role_id"],
                    "display_name": target["display_name"],
                    "stage_id": target["stage_id"],
                    "stage_label": target["stage_label"],
                    "first_episode": str(target["first_episode"]),
                    "variant": variant,
                    "reference_mode": target["reference_mode"],
                    "identity_reference": target["identity_reference"],
                    "ref_image": target["references"][0],
                    "ref_images_json": json.dumps(
                        target["references"], ensure_ascii=False
                    ),
                    "prompt": prompt,
                    "negative_prompt": NEGATIVE_PROMPT,
                    "size": REQUEST_SIZE,
                    "provider": PROVIDER,
                    "model": model,
                    "conflict_roles": json.dumps(
                        target["conflict_roles"], ensure_ascii=False
                    ),
                    "conflict_text": target["conflict_text"],
                }
            )
    return {
        "schema_version": 1,
        "skill": "generate-ming-character-heads",
        "style_board": str((root / DEFAULT_STYLE_BOARD).resolve()),
        "canvas": list(CANVAS),
        "provider": PROVIDER,
        "base_count": len(targets),
        "candidate_count": len(rows),
        "identity_optional_bases": sorted(
            base
            for base, target in targets.items()
            if target["reference_mode"] == "description"
        ),
        "targets": targets,
        "rows": rows,
    }


def write_plan(
    root: Path,
    plan: Mapping[str, Any],
    output_dir: Path,
    *,
    dry_run: bool,
) -> dict[str, Any]:
    root = _resolve_root(root)
    output = output_dir if output_dir.is_absolute() else root / output_dir
    _ensure_candidate_output(root, output)
    rows = plan.get("rows")
    if not isinstance(rows, list) or not rows:
        raise HeadSkillError("plan has no generation rows")
    manifest = output / "manifests" / "round1.csv"
    _atomic_write_json(output / "plan.json", plan)
    _atomic_write_csv(
        manifest,
        rows,
        (
            "name",
            "base_name",
            "role_id",
            "display_name",
            "stage_id",
            "stage_label",
            "first_episode",
            "variant",
            "reference_mode",
            "identity_reference",
            "ref_image",
            "ref_images_json",
            "prompt",
            "negative_prompt",
            "size",
            "provider",
            "model",
            "conflict_roles",
            "conflict_text",
        ),
    )
    report: dict[str, Any] = {
        "status": "planned",
        "base_count": int(plan.get("base_count") or 0),
        "candidate_count": len(rows),
        "manifest": str(manifest.resolve()),
        "identity_optional_bases": plan.get("identity_optional_bases", []),
    }
    if dry_run:
        scripts_dir = str(root / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        generate_images = importlib.import_module("generate_images")
        planned = generate_images.run_batch(
            manifest,
            output / "candidates",
            dry_run=True,
            min_interval=0,
        )
        if len(planned) != len(rows):
            raise HeadSkillError(
                f"dry-run planned {len(planned)} requests, expected {len(rows)}"
            )
        report["dry_run"] = "accepted"
    _atomic_write_json(output / "reports" / "plan_summary.json", report)
    return report


def verify_candidates(
    root: Path,
    *,
    manifest: Path,
    candidates_dir: Path,
    output: Path | None,
) -> dict[str, Any]:
    root = _resolve_root(root)
    manifest = _safe_project_path(root, manifest)
    candidates = _safe_project_path(root, candidates_dir)
    with manifest.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise HeadSkillError(f"candidate generation manifest is empty: {manifest}")
    issues: list[dict[str, Any]] = []
    hashes: dict[str, list[str]] = {}
    by_base: dict[str, int] = {}
    pool: list[dict[str, Any]] = []
    for row in rows:
        name = str(row.get("name") or "")
        path = candidates / f"{name}.png"
        by_base[str(row.get("base_name") or "")] = (
            by_base.get(str(row.get("base_name") or ""), 0) + 1
        )
        if not path.is_file():
            issues.append({"name": name, "code": "missing", "path": str(path)})
            continue
        try:
            with Image.open(path) as image:
                image.verify()
            with Image.open(path) as image:
                size = image.size
                image_format = image.format
        except (OSError, ValueError) as error:
            issues.append(
                {"name": name, "code": "decode_failed", "error": str(error)}
            )
            continue
        if image_format != "PNG" or size != CANVAS:
            issues.append(
                {
                    "name": name,
                    "code": "invalid_geometry",
                    "format": image_format,
                    "size": list(size),
                }
            )
            continue
        digest = _sha256(path)
        hashes.setdefault(digest, []).append(name)
        pool.append(
            {
                "name": name,
                "base_name": str(row.get("base_name") or ""),
                "role_id": str(row.get("role_id") or ""),
                "path": str(path.resolve()),
                "identity_reference": str(row.get("identity_reference") or ""),
                "reference_mode": str(row.get("reference_mode") or ""),
                "sha256": digest,
            }
        )
    duplicates = [names for names in hashes.values() if len(names) > 1]
    variant_violations = {
        base: count
        for base, count in by_base.items()
        if count != len(VARIANTS)
    }
    status = (
        "accepted"
        if not issues and not duplicates and not variant_violations
        else "rejected"
    )
    report = {
        "schema_version": 1,
        "status": status,
        "expected_candidates": len(rows),
        "valid_candidates": len(pool),
        "base_count": len(by_base),
        "duplicate_hashes": duplicates,
        "variant_violations": variant_violations,
        "issues": issues,
    }
    report_path = (
        _safe_project_path(root, output)
        if output is not None
        else manifest.parent.parent / "reports" / "generation_verification.json"
    )
    _atomic_write_json(report_path, report)
    pool_path = report_path.parent / "candidate_pool.csv"
    if status == "accepted":
        _atomic_write_csv(
            pool_path,
            pool,
            (
                "name",
                "base_name",
                "role_id",
                "path",
                "identity_reference",
                "reference_mode",
                "sha256",
            ),
        )
    elif pool_path.exists():
        pool_path.unlink()
    report["report"] = str(report_path.resolve())
    report["candidate_pool"] = (
        str(pool_path.resolve()) if status == "accepted" else None
    )
    return report


def doctor(root: Path) -> dict[str, Any]:
    root = _resolve_root(root)
    missing = [
        value for value in REQUIRED_PROJECT_FILES if not (root / value).is_file()
    ]
    model_files = sorted(
        path.name for path in (root / DEFAULT_MODEL_DIR).glob("*.onnx")
    )
    dependencies: dict[str, str] = {}
    for module in ("PIL", "numpy", "onnxruntime"):
        try:
            imported = importlib.import_module(module)
            dependencies[module] = str(
                getattr(imported, "__version__", "available")
            )
        except Exception as error:  # pragma: no cover - environment dependent
            dependencies[module] = f"missing: {error}"
    return {
        "schema_version": 1,
        "root": str(root),
        "status": (
            "accepted"
            if not missing and all(not value.startswith("missing:") for value in dependencies.values())
            else "rejected"
        ),
        "missing": missing,
        "dependencies": dependencies,
        "model_files": model_files,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Plan, validate and verify 609-style Ming character head candidates."
    )
    parser.add_argument("--root", type=Path, default=_project_root())
    subparsers = parser.add_subparsers(dest="command", required=True)

    doctor_parser = subparsers.add_parser("doctor")
    doctor_parser.add_argument("--output", type=Path)

    plan_parser = subparsers.add_parser("plan")
    plan_parser.add_argument("--base-name", action="append", default=[])
    plan_parser.add_argument("--episode", type=int)
    plan_parser.add_argument("--source-plan", type=Path, default=DEFAULT_SOURCE_PLAN)
    plan_parser.add_argument("--identity-reference", type=Path)
    plan_parser.add_argument("--output-dir", type=Path, required=True)
    plan_parser.add_argument("--skip-dry-run", action="store_true")

    verify_parser = subparsers.add_parser("verify")
    verify_parser.add_argument("--manifest", type=Path, required=True)
    verify_parser.add_argument("--candidates-dir", type=Path, required=True)
    verify_parser.add_argument("--output", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        root = _resolve_root(args.root)
        if args.command == "doctor":
            report = doctor(root)
            if args.output:
                _atomic_write_json(_safe_project_path(root, args.output), report)
        elif args.command == "plan":
            plan = build_plan(
                root,
                bases=tuple(args.base_name),
                episode=args.episode,
                source_plan=args.source_plan,
                explicit_reference=args.identity_reference,
            )
            report = write_plan(
                root,
                plan,
                args.output_dir,
                dry_run=not args.skip_dry_run,
            )
        else:
            report = verify_candidates(
                root,
                manifest=args.manifest,
                candidates_dir=args.candidates_dir,
                output=args.output,
            )
    except (HeadSkillError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report.get("status") in {"accepted", "planned"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
