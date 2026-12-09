from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image

try:
    from scripts.audit_1_608_style_pilot import _write_contact_sheet
    from scripts.build_1_608_identity_rebuild import (
        _fit_provider_prompt,
        finalize_selection,
    )
    from scripts.build_609_882_head_candidate_pass import _compact_prompt
    from scripts.generate_images import build_provider_prompt, validate_image_request
except ImportError:
    from audit_1_608_style_pilot import _write_contact_sheet  # type: ignore[no-redef]
    from build_1_608_identity_rebuild import (  # type: ignore[no-redef]
        _fit_provider_prompt,
        finalize_selection,
    )
    from build_609_882_head_candidate_pass import _compact_prompt  # type: ignore[no-redef]
    from generate_images import build_provider_prompt, validate_image_request  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
SOURCE_PLAN = (
    ROOT
    / "productions"
    / "609_882_head_candidates_20261206"
    / "plan.json"
)
SOURCE_QA = (
    ROOT
    / "productions"
    / "609_882_head_candidates_20261206"
    / "reports"
    / "qa.json"
)
BIBLE = ROOT / "character_refs" / "_character_bible.json"
IDENTITY_CARDS = ROOT / "character_refs" / "_identity_cards.json"
STYLE_BOARD = ROOT / "assets" / "style" / "609_final_style_board_no_face.png"
DEFAULT_OUTPUT = ROOT / "productions" / "621_700_head_candidates_20261209"
EPISODE_RANGE = (621, 700)
WAVE_NAMES = ("621_630", "631_700")
EXPECTED_BASE_COUNT = 46
EXPECTED_ROLE_COUNT = 43
EXPECTED_VARIANT_COUNT = 138
CANVAS = (1792, 1024)
PROVIDER = "new-api-image"
VARIANTS = (
    {
        "variant": "geometry",
        "model": "gpt-image-2.6-sunburst",
        "instruction": (
            "Variant A, geometry-first: exaggerate the unique bone structure "
            "by one controlled caricature step. Make face length, jaw width, "
            "cheek mass, brow ridge, eye spacing, nose shape and beard silhouette "
            "read clearly at thumbnail size while preserving the same person."
        ),
    },
    {
        "variant": "balanced",
        "model": "gpt-image-2.6-flare",
        "instruction": (
            "Variant B, balanced: preserve the structured identity card and "
            "render a bold frontal bust with clean flat-gouache masses. Avoid "
            "the shared handsome-official template and keep every distinguishing "
            "feature visible."
        ),
    },
    {
        "variant": "stylized",
        "model": "gpt-image-2.6",
        "instruction": (
            "Variant C, stylized: maximize recognizable silhouette and 609 "
            "ink-cel flatness without changing the person. Use the fewest facial "
            "lines possible while retaining the unique structure and grooming."
        ),
    },
)
NEGATIVE_FALLBACK = (
    "generic shared handsome face, same template face, different person, copied "
    "style-board face, extra people, duplicate faces, collage, text, watermark, "
    "logo, 3D render, photorealistic, plastic skin, modern anime, chibi, "
    "gradients, airbrush, individual hair strands, fabric weave, microtexture, "
    "glossy highlights, cinematic lighting, depth of field, scenery, props, "
    "cropped face"
)
POOL_FIELDS = ("name", "base_name", "role_id", "path", "identity_reference", "origin")
GENERATION_FIELDS = (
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
    "conflict_roles",
    "conflict_text",
)
DEFAULT_POOL_ROOTS = (
    ROOT
    / "productions"
    / "non_609_head_rebuild"
    / "planned"
    / "heads_1792x1024",
    ROOT / "productions" / "609_882_head_candidates_20261206" / "candidates",
    ROOT
    / "productions"
    / "609_882_head_style_refinement_20261207"
    / "heads_1792x1024",
    ROOT
    / "productions"
    / "609_882_head_style_postpass_20261207"
    / "heads_style_balanced_final_1792x1024",
    ROOT / "review" / "head_review" / "candidates",
)


class RangeCandidateError(RuntimeError):
    pass


def _load_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise RangeCandidateError(f"{label} cannot be decoded: {path}: {error}") from error
    if not isinstance(value, dict):
        raise RangeCandidateError(f"{label} must be a JSON object: {path}")
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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
    fields: Sequence[str],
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


def _row_references(row: Mapping[str, Any], style_board: Path) -> list[Path]:
    references: list[Path] = []
    raw = str(row.get("ref_images_json") or "").strip()
    if raw:
        try:
            values = json.loads(raw)
        except json.JSONDecodeError as error:
            raise RangeCandidateError(
                f"invalid ref_images_json for {row.get('base_name', '<unknown>')}: {error}"
            ) from error
        if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
            raise RangeCandidateError(
                f"ref_images_json must be a string list for {row.get('base_name', '<unknown>')}"
            )
        references.extend(_resolve_reference(value) for value in values if value)
    elif row.get("ref_image"):
        references.append(_resolve_reference(str(row["ref_image"])))
    mode = str(row.get("reference_mode") or "")
    if mode == "description":
        return [style_board.resolve()]
    identity_references = [
        path for path in references if path.resolve() != style_board.resolve()
    ]
    if not identity_references:
        raise RangeCandidateError(
            f"historical reference is missing for {row.get('base_name', '<unknown>')}"
        )
    selected = identity_references[0]
    if not selected.is_file():
        raise RangeCandidateError(f"identity reference is missing: {selected}")
    return [selected, style_board.resolve()]


def _scope_names(source: Mapping[str, Any]) -> list[str]:
    waves = source.get("waves")
    rows = source.get("rows")
    if not isinstance(waves, Mapping) or not isinstance(rows, Mapping):
        raise RangeCandidateError("source plan has no waves or rows object")
    names: list[str] = []
    for wave in WAVE_NAMES:
        values = waves.get(wave)
        if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
            raise RangeCandidateError(f"source plan wave has no string list: {wave}")
        names.extend(values)
    if len(names) != len(set(names)):
        raise RangeCandidateError("621-700 source waves contain duplicate bases")
    if set(names) != set(rows).intersection(names):
        raise RangeCandidateError("621-700 source waves reference missing rows")
    if len(names) != EXPECTED_BASE_COUNT:
        raise RangeCandidateError(
            f"expected {EXPECTED_BASE_COUNT} bases in 621-700, got {len(names)}"
        )
    return names


def _internal_conflicts(
    qa: Mapping[str, Any],
    scoped_bases: set[str],
) -> dict[str, list[tuple[float, str]]]:
    violations = qa.get("violations")
    if not isinstance(violations, list):
        return {}
    result: dict[str, list[tuple[float, str]]] = defaultdict(list)
    for item in violations:
        if not isinstance(item, Mapping) or item.get("code") != "cross_role_similarity":
            continue
        names = item.get("base_names")
        if not isinstance(names, list) or len(names) != 2:
            continue
        first, second = str(names[0]), str(names[1])
        if first not in scoped_bases or second not in scoped_bases:
            continue
        similarity = float(item.get("similarity") or 0.0)
        result[first].append((similarity, second))
        result[second].append((similarity, first))
    for values in result.values():
        values.sort(key=lambda item: (-item[0], item[1]))
    return result


def _compact_conflict_text(value: str, maximum: int = 420) -> str:
    normalized = " ".join(value.split())
    if len(normalized) <= maximum:
        return normalized
    return normalized[: maximum - 4].rsplit(" ", 1)[0].rstrip(" ,.;:") + " ..."


def _conflict_lock(
    base_name: str,
    role_id: str,
    rows: Mapping[str, Mapping[str, Any]],
    cards: Mapping[str, Mapping[str, Any]],
    conflicts: Mapping[str, Sequence[tuple[float, str]]],
) -> tuple[list[str], str]:
    candidates: list[str] = []
    for _, other_base in conflicts.get(base_name, ()):
        other_role = str(rows[other_base].get("role_id") or "")
        if other_role and other_role != role_id and other_role not in candidates:
            candidates.append(other_role)
        if len(candidates) == 4:
            break
    if not candidates:
        raw = rows[base_name].get("conflict_roles") or "[]"
        try:
            parsed = json.loads(str(raw))
        except json.JSONDecodeError:
            parsed = []
        if isinstance(parsed, list):
            candidates = [
                str(value)
                for value in parsed
                if str(value) and str(value) != role_id
            ][:4]
    details: list[str] = []
    for other_role in candidates:
        card = cards.get(other_role)
        if isinstance(card, Mapping):
            traits = card.get("distinctive_traits")
            if isinstance(traits, list) and traits:
                detail = ", ".join(str(value) for value in traits[:2])
            else:
                detail = str(card.get("identity_read") or "distinct facial structure")
        else:
            detail = "distinct facial structure"
        display_name = str(rows.get(f"{other_role}_prime", {}).get("display_name") or other_role)
        details.append(f"{display_name}/{other_role} ({detail})")
    if not details:
        return [], "no unrelated face template"
    return candidates, _compact_conflict_text("; ".join(details))


def build_range_plan(
    source_plan_path: Path = SOURCE_PLAN,
    qa_report_path: Path = SOURCE_QA,
    *,
    bible_path: Path = BIBLE,
    cards_path: Path = IDENTITY_CARDS,
    style_board: Path = STYLE_BOARD,
) -> dict[str, Any]:
    source = _load_json(source_plan_path, "source candidate plan")
    qa = _load_json(qa_report_path, "source QA report")
    bible = _load_json(bible_path, "character bible")
    cards_document = _load_json(cards_path, "identity cards")
    source_rows = source.get("rows")
    bible_roles = bible.get("roles")
    cards = cards_document.get("cards")
    if not isinstance(source_rows, Mapping):
        raise RangeCandidateError("source plan rows must be an object")
    if not isinstance(bible_roles, Mapping):
        raise RangeCandidateError("character bible roles must be an object")
    if not isinstance(cards, Mapping):
        raise RangeCandidateError("identity cards document has no cards object")
    if not style_board.is_file():
        raise RangeCandidateError(f"face-free style board is missing: {style_board}")

    names = _scope_names(source)
    scoped_bases = set(names)
    conflicts = _internal_conflicts(qa, scoped_bases)
    targets: dict[str, dict[str, Any]] = {}
    generation_rows: list[dict[str, Any]] = []

    for base_name in names:
        raw = source_rows.get(base_name)
        if not isinstance(raw, Mapping):
            raise RangeCandidateError(f"source row is not an object: {base_name}")
        row = {str(key): value for key, value in raw.items()}
        role_id = str(row.get("role_id") or "").strip()
        stage_id = str(row.get("stage_id") or "").strip()
        first_episode = int(row.get("first_episode") or 0)
        mode = str(row.get("reference_mode") or "").strip()
        if row.get("base_name") not in (None, "", base_name) or row.get("name") not in (None, "", base_name):
            raise RangeCandidateError(f"source base name mismatch: {base_name}")
        if not role_id or not stage_id or base_name != f"{role_id}_{stage_id}":
            raise RangeCandidateError(f"invalid role-stage base: {base_name}")
        if not (EPISODE_RANGE[0] <= first_episode <= EPISODE_RANGE[1]):
            raise RangeCandidateError(f"base is outside 621-700: {base_name}")
        role = bible_roles.get(role_id)
        if not isinstance(role, Mapping):
            raise RangeCandidateError(f"character bible has no role: {role_id}")
        stage = role.get("stages", {}).get(stage_id) if isinstance(role.get("stages"), Mapping) else None
        if not isinstance(stage, Mapping):
            raise RangeCandidateError(f"character bible has no stage for {base_name}")
        references = _row_references(row, style_board)
        if mode == "description" and references != [style_board.resolve()]:
            raise RangeCandidateError(
                f"description mode must use only the face-free style board: {base_name}"
            )
        if mode not in {"description", "historical_reference"}:
            raise RangeCandidateError(f"unsupported reference mode for {base_name}: {mode}")
        conflict_roles, conflict_text = _conflict_lock(
            base_name,
            role_id,
            source_rows,
            cards,
            conflicts,
        )
        source_prompt = _compact_prompt(str(row.get("prompt") or ""), maximum=980)
        if not source_prompt:
            raise RangeCandidateError(f"source prompt is empty: {base_name}")
        negative = _compact_prompt(
            str(row.get("negative_prompt") or NEGATIVE_FALLBACK),
            maximum=650,
        )
        if not negative:
            negative = NEGATIVE_FALLBACK
        targets[base_name] = {
            "base_name": base_name,
            "role_id": role_id,
            "stage_id": stage_id,
            "stage_label": str(stage.get("label") or stage_id),
            "display_name": str(row.get("display_name") or role.get("display_name") or role_id),
            "first_episode": first_episode,
            "reference_mode": mode,
            "identity_optional": mode == "description",
            "identity_reference": str(references[0]),
            "references": [str(path) for path in references],
            "conflict_roles": conflict_roles,
            "conflict_text": conflict_text,
            "source_prompt": source_prompt,
            "negative_prompt": negative,
        }

        for variant in VARIANTS:
            contract = (
                "Create one centered frontal bust for the 609 animation style. "
                "Use exactly one person with an unobscured full face, flat opaque "
                "gouache, large clean color masses, tapered ink contours and a flat "
                "dark charcoal background. "
            )
            reference_contract = (
                "[image1] is the exact historical identity reference; preserve "
                "its facial geometry. [image2] supplies only the established 609 "
                "medium and must not contribute facial identity. "
                if mode != "description"
                else (
                    "[image1] supplies only the established 609 ink-cel medium and "
                    "flat-gouache treatment. It is the face-free style board; do "
                    "not copy or invent a face from it. Build the face from the "
                    "structured identity prompt below. "
                )
            )
            prompt = (
                contract
                + reference_contract
                + " Identity separation lock: the result must not resemble "
                + conflict_text
                + ". "
                + str(variant["instruction"])
                + " Structured identity and stage contract: "
                + source_prompt
            )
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
                model=str(variant["model"]),
            )
            generation_rows.append(
                {
                    "name": f"{base_name}__{variant['variant']}",
                    "base_name": base_name,
                    "prompt": prompt,
                    "size": "1792*1024",
                    "negative_prompt": negative,
                    "ref_image": str(references[0]),
                    "ref_images_json": json.dumps(
                        [str(path) for path in references],
                        ensure_ascii=False,
                    ),
                    "provider": PROVIDER,
                    "model": variant["model"],
                    "role_id": role_id,
                    "display_name": targets[base_name]["display_name"],
                    "first_episode": str(first_episode),
                    "stage_id": stage_id,
                    "stage_label": targets[base_name]["stage_label"],
                    "variant": variant["variant"],
                    "source_reference": str(references[0]),
                    "conflict_roles": json.dumps(conflict_roles, ensure_ascii=False),
                    "conflict_text": conflict_text,
                }
            )

    roles = sorted({target["role_id"] for target in targets.values()})
    if len(roles) != EXPECTED_ROLE_COUNT:
        raise RangeCandidateError(
            f"expected {EXPECTED_ROLE_COUNT} roles in 621-700, got {len(roles)}"
        )
    if len(generation_rows) != EXPECTED_VARIANT_COUNT:
        raise RangeCandidateError(
            f"expected {EXPECTED_VARIANT_COUNT} generation rows, "
            f"got {len(generation_rows)}"
        )
    return {
        "schema_version": 1,
        "episode_range": list(EPISODE_RANGE),
        "source_plan": str(source_plan_path.resolve()),
        "source_qa": str(qa_report_path.resolve()),
        "style_board": str(style_board.resolve()),
        "expected_bases": names,
        "role_count": len(roles),
        "base_count": len(targets),
        "row_count": len(generation_rows),
        "identity_optional_bases": sorted(
            base
            for base, target in targets.items()
            if bool(target["identity_optional"])
        ),
        "variants": [dict(item) for item in VARIANTS],
        "targets": targets,
        "rows": generation_rows,
    }


def write_range_outputs(plan: Mapping[str, Any], output_root: Path) -> dict[str, Any]:
    rows = plan.get("rows")
    targets = plan.get("targets")
    if not isinstance(rows, list) or len(rows) != EXPECTED_VARIANT_COUNT:
        raise RangeCandidateError("range plan does not have 138 generation rows")
    if not isinstance(targets, Mapping) or len(targets) != EXPECTED_BASE_COUNT:
        raise RangeCandidateError("range plan does not have 46 target bases")
    output_root.mkdir(parents=True, exist_ok=True)
    _atomic_json(output_root / "plan.json", plan)
    _atomic_csv(
        output_root / "manifests" / "round1.csv",
        rows,
        GENERATION_FIELDS,
    )
    for variant in VARIANTS:
        variant_name = str(variant["variant"])
        variant_rows = [row for row in rows if row.get("variant") == variant_name]
        _atomic_csv(
            output_root / "manifests" / f"round1_{variant_name}.csv",
            variant_rows,
            GENERATION_FIELDS,
        )
    summary = {
        "schema_version": 1,
        "status": "planned",
        "episode_range": list(EPISODE_RANGE),
        "base_count": len(targets),
        "role_count": int(plan.get("role_count") or 0),
        "generation_rows": len(rows),
        "identity_optional_bases": list(plan.get("identity_optional_bases") or []),
        "manifest": str((output_root / "manifests" / "round1.csv").resolve()),
        "plan": str((output_root / "plan.json").resolve()),
    }
    _atomic_json(output_root / "reports" / "plan_summary.json", summary)
    return summary


def _valid_png(path: Path) -> bool:
    try:
        with Image.open(path) as image:
            return str(image.format or "").upper() == "PNG" and image.size == CANVAS
    except Exception:
        return False


def _file_origin(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT.resolve()))
    except ValueError:
        return str(path.resolve())


def collect_candidate_pool(
    plan: Mapping[str, Any],
    output_root: Path,
    *,
    pool_roots: Sequence[Path] = DEFAULT_POOL_ROOTS,
) -> dict[str, Any]:
    targets = plan.get("targets")
    if not isinstance(targets, Mapping):
        raise RangeCandidateError("range plan has no targets object")
    bases = set(str(value) for value in targets)
    roots = list(pool_roots) + [output_root / "candidates"]
    discovered: dict[str, list[Path]] = defaultdict(list)
    for root in roots:
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.png")):
            stem = path.stem
            matched = next(
                (
                    base
                    for base in bases
                    if stem == base or stem.startswith(f"{base}__")
                ),
                None,
            )
            if matched is not None:
                discovered[matched].append(path)

    rows: list[dict[str, str]] = []
    rejected: list[dict[str, str]] = []
    seen_hashes: dict[str, str] = {}
    used_names: set[str] = set()
    for base_name in sorted(bases):
        target = targets[base_name]
        if not isinstance(target, Mapping):
            raise RangeCandidateError(f"target must be an object: {base_name}")
        identity_reference = str(target.get("identity_reference") or "")
        if not identity_reference or not Path(identity_reference).is_file():
            raise RangeCandidateError(f"identity reference is missing for {base_name}")
        for path in sorted(discovered.get(base_name, []), key=lambda item: str(item)):
            if not _valid_png(path):
                rejected.append(
                    {
                        "base_name": base_name,
                        "path": _file_origin(path),
                        "reason": "not_1792x1024_png",
                    }
                )
                continue
            digest = _sha256(path)
            if digest in seen_hashes:
                rejected.append(
                    {
                        "base_name": base_name,
                        "path": _file_origin(path),
                        "reason": f"duplicate_sha256:{seen_hashes[digest]}",
                    }
                )
                continue
            name = path.stem
            if name in used_names:
                name = f"{name}__p{digest[:8]}"
            if name in used_names:
                raise RangeCandidateError(f"candidate name collision: {name}")
            seen_hashes[digest] = name
            used_names.add(name)
            rows.append(
                {
                    "name": name,
                    "base_name": base_name,
                    "role_id": str(target.get("role_id") or ""),
                    "path": str(path.resolve()),
                    "identity_reference": identity_reference,
                    "origin": _file_origin(path),
                }
            )
    covered = {row["base_name"] for row in rows}
    missing = sorted(bases - covered)
    if missing:
        raise RangeCandidateError(
            "candidate pool has no valid image for: " + ", ".join(missing)
        )
    result = {
        "schema_version": 1,
        "base_count": len(bases),
        "covered_base_count": len(covered),
        "candidate_count": len(rows),
        "candidates_by_base": {
            base: sum(row["base_name"] == base for row in rows)
            for base in sorted(bases)
        },
        "identity_optional_bases": list(plan.get("identity_optional_bases") or []),
        "pool_roots": [str(path.resolve()) for path in roots],
        "rows": rows,
        "rejected": rejected,
    }
    _atomic_csv(
        output_root / "manifests" / "candidate_pool.csv",
        rows,
        POOL_FIELDS,
    )
    _atomic_json(
        output_root / "reports" / "candidate_pool.json",
        {key: value for key, value in result.items() if key != "rows"},
    )
    return result


def finalize_range_selection(
    selection: Mapping[str, Any],
    measurements: Sequence[Mapping[str, Any]],
    plan: Mapping[str, Any],
    *,
    output_root: Path,
) -> dict[str, Any]:
    if selection.get("status") != "accepted":
        raise RangeCandidateError(
            f"selection is not accepted: {selection.get('status') or 'missing status'}"
        )
    targets = plan.get("targets")
    expected_bases = plan.get("expected_bases")
    identity_optional = plan.get("identity_optional_bases")
    if not isinstance(targets, Mapping) or not isinstance(expected_bases, list):
        raise RangeCandidateError("range plan has no targets or expected bases")
    if not isinstance(identity_optional, list):
        raise RangeCandidateError("range plan has no identity optional list")
    audit = finalize_selection(
        selection,
        measurements,
        output_root=output_root,
        expected_bases=tuple(str(value) for value in expected_bases),
        identity_optional_bases=tuple(str(value) for value in identity_optional),
    )
    contact_records: list[dict[str, Any]] = []
    for item in audit.get("selected", []):
        target = targets.get(str(item["base_name"]))
        if not isinstance(target, Mapping):
            raise RangeCandidateError(f"selected base is outside range plan: {item['base_name']}")
        contact_records.append(
            {
                **item,
                "display_name": str(target.get("display_name") or item["base_name"]),
                "stage_id": str(target.get("stage_id") or ""),
                "variant": str(item.get("origin") or item.get("variant") or "selected"),
                "style_status": "accepted",
            }
        )
    _write_contact_sheet(
        contact_records,
        destination=output_root / "review" / "final_selected.jpg",
        columns=8,
        title="621-700 accepted character head candidates",
    )
    readme = (
        "# 621-700 Character Head Candidates\n\n"
        "- Status: accepted for human review\n"
        "- Scope: 46 material stages across 43 roles\n"
        "- Unrelated-role gate: cosine <= 0.55\n"
        "- Same-role stage gate: cosine >= 0.50\n"
        "- Identity floor: 0.191077\n"
        "- Style envelope: flat_ratio >= 0.6125, "
        "edge_density <= 0.0833, palette_80 <= 20\n"
        "- Manual scope: every selected PNG is 1792x1024 and single-face\n\n"
        "## Review\n\n"
        "Open `review/final_selected.jpg` for contact review. The selected files "
        "are candidate assets only and do not modify canonical heads, approvals, "
        "or release manifests.\n\n"
        "## Evidence\n\n"
        "- `reports/selection.json`: fixed-gate joint selection\n"
        "- `reports/measurements.json`: face, identity and style measurements\n"
        "- `reports/final_audit.json`: hash and final gate evidence\n"
        "- `reports/selection_pairs.json`: every selected identity pair\n"
    )
    (output_root / "README.md").write_text(readme, encoding="utf-8", newline="\n")
    return audit


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Plan and package 621-700 character-head candidates."
    )
    parser.add_argument("command", choices=("plan", "pool", "finalize"))
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--source-plan", type=Path, default=SOURCE_PLAN)
    parser.add_argument("--source-qa", type=Path, default=SOURCE_QA)
    parser.add_argument("--selection", type=Path)
    parser.add_argument("--measurements", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            plan = build_range_plan(args.source_plan, args.source_qa)
            result = write_range_outputs(plan, args.output_root)
        elif args.command == "pool":
            plan = _load_json(args.output_root / "plan.json", "range plan")
            result = collect_candidate_pool(plan, args.output_root)
            result = {key: value for key, value in result.items() if key != "rows"}
        else:
            if args.selection is None or args.measurements is None:
                parser.error("--selection and --measurements are required")
            plan = _load_json(args.output_root / "plan.json", "range plan")
            selection = _load_json(args.selection, "selection report")
            raw_measurements = json.loads(
                args.measurements.read_text(encoding="utf-8-sig")
            )
            if not isinstance(raw_measurements, list):
                raise RangeCandidateError("measurements JSON must be a list")
            result = finalize_range_selection(
                selection,
                raw_measurements,
                plan,
                output_root=args.output_root,
            )
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
