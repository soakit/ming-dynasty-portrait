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
    from scripts.select_identity_rebuild_candidates import (
        measure_manifest,
        read_measurement_manifest,
        select_measured_candidates_milp,
        _default_identity_extractor,
        _qualification_reasons,
        DEFAULT_MODEL_DIR,
    )
except ImportError:
    from audit_1_608_style_pilot import _write_contact_sheet  # type: ignore[no-redef]
    from build_1_608_identity_rebuild import (  # type: ignore[no-redef]
        _fit_provider_prompt,
        finalize_selection,
    )
    from build_609_882_head_candidate_pass import _compact_prompt  # type: ignore[no-redef]
    from generate_images import build_provider_prompt, validate_image_request  # type: ignore[no-redef]
    from select_identity_rebuild_candidates import (  # type: ignore[no-redef]
        measure_manifest,
        read_measurement_manifest,
        select_measured_candidates_milp,
        _default_identity_extractor,
        _qualification_reasons,
        DEFAULT_MODEL_DIR,
    )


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
REQUEST_SIZE = "1792*1024"
VARIANTS = (
    {
        "variant": "geometry",
        "provider": "new-api-image",
        "model": "gpt-image-2.6-flare",
        "instruction": (
            "Variant A, geometry-first: exaggerate the unique bone structure "
            "by one controlled caricature step. Make face length, jaw width, "
            "cheek mass, brow ridge, eye spacing, nose shape and beard silhouette "
            "read clearly at thumbnail size while preserving the same person."
        ),
    },
    {
        "variant": "balanced",
        "provider": "new-api-image",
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
        "provider": "new-api-image",
        "model": "gpt-image-2.6-flare",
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
POOL_FIELDS = (
    "name",
    "base_name",
    "role_id",
    "path",
    "identity_reference",
    "origin",
    "sha256",
)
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
    / "candidates",
    ROOT
    / "productions"
    / "non_609_head_rebuild"
    / "planned"
    / "heads_1792x1024",
    ROOT / "productions" / "609_882_head_candidates_20261206" / "candidates",
    ROOT
    / "productions"
    / "609_882_head_style_refinement_20261207"
    / "candidates",
    ROOT
    / "productions"
    / "609_882_head_style_refinement_20261207"
    / "heads_1792x1024",
    ROOT
    / "productions"
    / "609_882_head_style_postpass_20261207"
    / "heads_1792x1024",
    ROOT
    / "productions"
    / "609_882_head_style_postpass_20261207"
    / "heads_blur_balanced_1792x1024",
    ROOT
    / "productions"
    / "609_882_head_style_postpass_20261207"
    / "heads_style_balanced_1792x1024",
    ROOT
    / "productions"
    / "609_882_head_style_postpass_20261207"
    / "heads_style_balanced_compact4_1792x1024",
    ROOT
    / "productions"
    / "609_882_head_style_postpass_20261207"
    / "heads_style_balanced_compact_1792x1024",
    ROOT
    / "productions"
    / "609_882_head_style_postpass_20261207"
    / "heads_style_edge_soft_1792x1024",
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
                provider=str(variant["provider"]),
            )
            validate_image_request(
                prompt,
                negative,
                REQUEST_SIZE,
                provider=str(variant["provider"]),
                model=str(variant["model"]),
            )
            generation_rows.append(
                {
                    "name": f"{base_name}__{variant['variant']}",
                    "base_name": base_name,
                    "prompt": prompt,
                    "size": REQUEST_SIZE,
                    "negative_prompt": negative,
                    "ref_image": str(references[0]),
                    "ref_images_json": json.dumps(
                        [str(path) for path in references],
                        ensure_ascii=False,
                    ),
                    "provider": variant["provider"],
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
    geometry_rows = [row for row in rows if row.get("variant") == "geometry"]
    muse_rows = [row for row in rows if row.get("variant") in {"balanced", "stylized"}]
    _atomic_csv(
        output_root / "manifests" / "round1_geometry.csv",
        geometry_rows,
        GENERATION_FIELDS,
    )
    _atomic_csv(
        output_root / "manifests" / "round1_muse.csv",
        muse_rows,
        GENERATION_FIELDS,
    )
    newapi_rest_rows = [
        {
            **row,
            "provider": "new-api-image",
            "model": "gpt-image-2.6-flare",
        }
        for row in rows
        if row.get("variant") in {"balanced", "stylized"}
    ]
    _atomic_csv(
        output_root / "manifests" / "round1_newapi_rest.csv",
        newapi_rest_rows,
        GENERATION_FIELDS,
    )
    history_rows: list[dict[str, Any]] = []
    for base_name in sorted(str(value) for value in targets):
        target = targets[base_name]
        if bool(target.get("identity_optional")):
            continue
        reference = str(target.get("identity_reference") or "")
        identity_prompt = str(target.get("source_prompt") or "")
        negative = str(target.get("negative_prompt") or NEGATIVE_FALLBACK)
        for variant, instruction in (
            (
                "ref_geometry",
                (
                    "Preserve the source painting's exact face outline, eye "
                    "spacing, brow ridge, nose, mouth, chin and beard geometry. "
                    "Convert only the medium to flat 609 ink-cel gouache."
                ),
            ),
            (
                "ref_balanced",
                (
                    "Keep the historical face recognizable at a glance and make "
                    "the portrait read as the same person. Simplify surface detail "
                    "without redesigning the skull or feature spacing."
                ),
            ),
        ):
            prompt = (
                "Use [image1] as the exact historical identity portrait. Convert "
                "this one person into a centered frontal 609 animation bust with "
                "one unobscured face, flat opaque gouache, large clean color "
                "masses, tapered ink contours and a flat dark charcoal background. "
                + instruction
                + " Structured identity and stage contract: "
                + identity_prompt
            )
            prompt = _fit_provider_prompt(
                prompt,
                negative,
                provider="new-api-image",
            )
            validate_image_request(
                prompt,
                negative,
                "1792*1024",
                provider="new-api-image",
                model="gpt-image-2.6-flare",
            )
            history_rows.append(
                {
                    "name": f"{base_name}__{variant}",
                    "base_name": base_name,
                    "prompt": prompt,
                    "size": "1792*1024",
                    "negative_prompt": negative,
                    "ref_image": reference,
                    "ref_images_json": json.dumps([reference], ensure_ascii=False),
                    "provider": "new-api-image",
                    "model": "gpt-image-2.6-flare",
                    "role_id": str(target["role_id"]),
                    "display_name": str(target["display_name"]),
                    "first_episode": str(target["first_episode"]),
                    "stage_id": str(target["stage_id"]),
                    "stage_label": str(target["stage_label"]),
                    "variant": variant,
                    "source_reference": reference,
                    "conflict_roles": json.dumps(
                        target.get("conflict_roles") or [],
                        ensure_ascii=False,
                    ),
                    "conflict_text": str(target.get("conflict_text") or ""),
                }
            )
    _atomic_csv(
        output_root / "manifests" / "round2_single_ref_history.csv",
        history_rows,
        GENERATION_FIELDS,
    )
    summary = {
        "schema_version": 1,
        "status": "planned",
        "episode_range": list(EPISODE_RANGE),
        "base_count": len(targets),
        "role_count": int(plan.get("role_count") or 0),
        "generation_rows": len(rows),
        "single_ref_history_rows": len(history_rows),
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
            if "_generation_backups" in path.parts:
                continue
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
                    "sha256": digest,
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


def run_range_selection(
    plan: Mapping[str, Any],
    *,
    output_root: Path,
    time_limit: float = 300.0,
) -> dict[str, Any]:
    manifest = output_root / "manifests" / "candidate_pool.csv"
    if not manifest.is_file():
        raise RangeCandidateError(f"candidate pool manifest is missing: {manifest}")
    expected_bases = plan.get("expected_bases")
    planned_optional = plan.get("identity_optional_bases")
    if not isinstance(expected_bases, list) or not isinstance(planned_optional, list):
        raise RangeCandidateError("range plan has no expected or identity-optional bases")
    optional_evidence = resolve_identity_optional_bases(plan)
    identity_optional = optional_evidence["identity_optional_bases"]
    _atomic_json(
        output_root / "reports" / "identity_optional_report.json",
        optional_evidence,
    )
    measurement_path = output_root / "reports" / "measurements.json"
    with manifest.open(encoding="utf-8-sig", newline="") as handle:
        pool_rows = list(csv.DictReader(handle))
    pool_signature = hashlib.sha256(
        "\n".join(
            f"{row.get('name', '')}:{row.get('sha256', '')}"
            for row in pool_rows
        ).encode("utf-8")
    ).hexdigest()
    state_path = (
        output_root
        / "reports"
        / f"measurements_{pool_signature[:16]}.jsonl"
    )
    records = measure_manifest(
        manifest,
        output=measurement_path,
        state_file=state_path,
        seed_reports=(
            (measurement_path,)
            if measurement_path.is_file()
            else ()
        ),
        progress=lambda message: print(message, flush=True),
    )
    report = select_measured_candidates_milp(
        records,
        expected_bases=tuple(str(value) for value in expected_bases),
        identity_optional_bases=tuple(str(value) for value in identity_optional),
        identity_floor=0.191077,
        style_thresholds={
            "min_flat_ratio": 0.6125,
            "max_edge_density": 0.0833,
            "max_palette_80": 20,
        },
        cross_threshold=0.55,
        stage_threshold=0.50,
        min_face_area=4096,
        time_limit=time_limit,
    )
    _atomic_json(output_root / "reports" / "selection.json", report)
    summary = {
        "status": report.get("status"),
        "selected_count": int(report.get("selected_count") or 0),
        "expected_count": len(expected_bases),
        "unmet_bases": list(report.get("unmet_bases") or []),
        "cross_violations": int(report.get("cross_violations") or 0),
        "cross_max": report.get("cross_max"),
        "stage_min": report.get("stage_min"),
        "identity_optional_bases": identity_optional,
        "measurement_count": len(records),
        "measurement_path": str(measurement_path.resolve()),
        "selection_path": str((output_root / "reports" / "selection.json").resolve()),
    }
    _atomic_json(output_root / "reports" / "selection_summary.json", summary)
    return summary


def resolve_identity_optional_bases(
    plan: Mapping[str, Any],
    *,
    identity_extractor: Any | None = None,
) -> dict[str, Any]:
    targets = plan.get("targets")
    planned = plan.get("identity_optional_bases")
    if not isinstance(targets, Mapping) or not isinstance(planned, list):
        raise RangeCandidateError("range plan has no targets or identity-optional bases")
    extractor = identity_extractor or _default_identity_extractor(DEFAULT_MODEL_DIR)
    optional = set(str(value) for value in planned)
    evidence: dict[str, str] = {
        base: "description_mode_has_no_face_anchor" for base in optional
    }
    for base_name, target in sorted(targets.items()):
        if base_name in optional or not isinstance(target, Mapping):
            continue
        reference = Path(str(target.get("identity_reference") or ""))
        try:
            measured = extractor(reference)
            face_count = int(measured.get("face_count") or 0)
            embedding = measured.get("embedding")
            embedding_length = len(embedding) if embedding is not None else 0
        except Exception as error:
            face_count = 0
            embedding_length = 0
            detail = str(error)
        else:
            detail = "identity_anchor_not_single_face" if face_count != 1 else (
                "identity_anchor_has_no_embedding"
            )
        if face_count != 1 or embedding_length < 2:
            optional.add(base_name)
            evidence[base_name] = detail
    return {
        "schema_version": 1,
        "identity_optional_bases": sorted(optional),
        "evidence": evidence,
    }


def verify_generation(
    plan: Mapping[str, Any],
    *,
    output_root: Path,
) -> dict[str, Any]:
    rows = plan.get("rows")
    if not isinstance(rows, list) or len(rows) != EXPECTED_VARIANT_COUNT:
        raise RangeCandidateError("range plan does not have 138 generation rows")
    expected = {str(row["name"]) for row in rows}
    missing: list[str] = []
    invalid: list[dict[str, str]] = []
    hashes: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        name = str(row["name"])
        path = output_root / "candidates" / f"{name}.png"
        if not path.is_file():
            missing.append(name)
            continue
        if not _valid_png(path):
            try:
                with Image.open(path) as image:
                    detail = f"{image.format or 'unknown'} {image.width}x{image.height}"
            except Exception as error:
                detail = str(error)
            invalid.append({"name": name, "detail": detail})
            continue
        hashes[_sha256(path)].append(name)
    duplicates = [
        {"sha256": digest, "names": names}
        for digest, names in sorted(hashes.items())
        if len(names) > 1
    ]
    actual = {path.stem for path in (output_root / "candidates").glob("*.png")}
    bases = set(str(value) for value in plan.get("expected_bases") or ())
    unexpected = sorted(
        name
        for name in actual
        if not any(name == base or name.startswith(f"{base}__") for base in bases)
    )
    status = (
        "accepted"
        if not missing and not invalid and not duplicates and not unexpected
        else "rejected"
    )
    result = {
        "schema_version": 1,
        "status": status,
        "expected_count": len(expected),
        "valid_count": sum(len(names) for names in hashes.values()),
        "unique_hashes": len(hashes),
        "missing": missing,
        "invalid": invalid,
        "duplicate_hashes": duplicates,
        "unexpected": unexpected,
    }
    _atomic_json(output_root / "reports" / "generation_verification.json", result)
    return result


def write_conflict_round(
    plan: Mapping[str, Any],
    output_root: Path,
    *,
    bases: Sequence[str],
    count_per_base: int = 4,
) -> dict[str, Any]:
    targets = plan.get("targets")
    if not isinstance(targets, Mapping):
        raise RangeCandidateError("range plan has no targets")
    unique_bases = list(dict.fromkeys(str(value) for value in bases))
    unknown = sorted(base for base in unique_bases if base not in targets)
    if unknown:
        raise RangeCandidateError("unknown conflict bases: " + ", ".join(unknown))
    if not unique_bases or count_per_base < 1:
        raise RangeCandidateError("conflict round requires bases and a positive count")
    instructions = (
        (
            "sep_narrow",
            (
                "Make the face outline and jaw structurally narrower and longer "
                "by one controlled step, with clearly separated cheek planes. "
                "This is identity separation, not a new person."
            ),
        ),
        (
            "sep_broad",
            (
                "Make the jaw and cheek mass structurally broader and flatter by "
                "one controlled step while preserving eye spacing and age. This "
                "is identity separation, not a new person."
            ),
        ),
        (
            "sep_brow_nose",
            (
                "Emphasize the unique brow ridge, eye shape, nose bridge and chin "
                "structure without borrowing the listed conflict faces."
            ),
        ),
        (
            "sep_silhouette",
            (
                "Create the clearest thumbnail-readable identity silhouette from "
                "the structured card, using the fewest surface details possible."
            ),
        ),
    )[:count_per_base]
    rows: list[dict[str, Any]] = []
    for base_name in unique_bases:
        target = targets[base_name]
        if not isinstance(target, Mapping):
            raise RangeCandidateError(f"target must be an object: {base_name}")
        references = [str(value) for value in target.get("references") or []]
        if not references:
            raise RangeCandidateError(f"target has no references: {base_name}")
        for index, (variant, instruction) in enumerate(instructions, start=1):
            selected_references = list(references)
            if (
                index == 1
                and not bool(target.get("identity_optional"))
                and len(selected_references) > 1
            ):
                selected_references = selected_references[:1]
            prompt = (
                "Create one centered frontal 609 identity bust of the same person. "
                "Use one unobscured face, exactly one person, flat opaque gouache, "
                "large clean color masses, tapered ink contours and a flat dark "
                "charcoal background. "
                + (
                    "[image1] is the exact historical identity reference; preserve "
                    "its skull, feature spacing and grooming. "
                    if not bool(target.get("identity_optional"))
                    else (
                        "[image1] is the face-free 609 style board; use it only for "
                        "medium, never for facial identity. "
                    )
                )
                + "Identity separation lock: do not resemble "
                + str(target.get("conflict_text") or "another role")
                + ". "
                + instruction
                + " Structured identity and stage contract: "
                + str(target.get("source_prompt") or "")
            )
            negative = str(target.get("negative_prompt") or NEGATIVE_FALLBACK)
            prompt = _fit_provider_prompt(
                prompt,
                negative,
                provider="new-api-image",
            )
            validate_image_request(
                prompt,
                negative,
                "1792*1024",
                provider="new-api-image",
                model="gpt-image-2.6-flare",
            )
            rows.append(
                {
                    "name": f"{base_name}__{variant}",
                    "base_name": base_name,
                    "prompt": prompt,
                    "size": "1792*1024",
                    "negative_prompt": negative,
                    "ref_image": selected_references[0],
                    "ref_images_json": json.dumps(
                        selected_references,
                        ensure_ascii=False,
                    ),
                    "provider": "new-api-image",
                    "model": "gpt-image-2.6-flare",
                    "role_id": str(target["role_id"]),
                    "display_name": str(target["display_name"]),
                    "first_episode": str(target["first_episode"]),
                    "stage_id": str(target["stage_id"]),
                    "stage_label": str(target["stage_label"]),
                    "variant": variant,
                    "source_reference": selected_references[0],
                    "conflict_roles": json.dumps(
                        target.get("conflict_roles") or [],
                        ensure_ascii=False,
                    ),
                    "conflict_text": str(target.get("conflict_text") or ""),
                }
            )
    manifest = output_root / "manifests" / "round3_conflict.csv"
    _atomic_csv(manifest, rows, GENERATION_FIELDS)
    result = {
        "schema_version": 1,
        "base_count": len(unique_bases),
        "candidate_count": len(rows),
        "bases": unique_bases,
        "manifest": str(manifest.resolve()),
    }
    _atomic_json(output_root / "reports" / "conflict_round.json", result)
    return result


def apply_face_warp(
    source: Path,
    destination: Path,
    *,
    center: tuple[float, float],
    scale_x: float,
    scale_y: float,
) -> dict[str, Any]:
    if scale_x <= 0 or scale_y <= 0:
        raise RangeCandidateError("warp scale factors must be positive")
    center_x, center_y = center
    with Image.open(source) as image:
        image.load()
        if image.size != CANVAS:
            raise RangeCandidateError(
                f"warp source must be {CANVAS[0]}x{CANVAS[1]}: {source}"
            )
        transformed = image.convert("RGB").transform(
            CANVAS,
            Image.Transform.AFFINE,
            (
                1.0 / scale_x,
                0.0,
                center_x - center_x / scale_x,
                0.0,
                1.0 / scale_y,
                center_y - center_y / scale_y,
            ),
            resample=Image.Resampling.BICUBIC,
            fillcolor=(24, 24, 24),
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{os.getpid()}.tmp")
    try:
        transformed.save(temporary, format="PNG")
        transformed.close()
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return {
        "path": str(destination.resolve()),
        "sha256": _sha256(destination),
        "width": CANVAS[0],
        "height": CANVAS[1],
        "center": [round(center_x, 3), round(center_y, 3)],
        "scale_x": scale_x,
        "scale_y": scale_y,
    }


def write_warp_round(
    plan: Mapping[str, Any],
    output_root: Path,
    *,
    bases: Sequence[str],
    sources_per_base: int = 3,
    identity_extractor: Any | None = None,
) -> dict[str, Any]:
    targets = plan.get("targets")
    if not isinstance(targets, Mapping):
        raise RangeCandidateError("range plan has no targets")
    unique_bases = list(dict.fromkeys(str(value) for value in bases))
    unknown = sorted(base for base in unique_bases if base not in targets)
    if unknown:
        raise RangeCandidateError("unknown warp bases: " + ", ".join(unknown))
    selection = _load_json(output_root / "reports" / "selection.json", "selection")
    measurements = json.loads(
        (output_root / "reports" / "measurements.json").read_text(
            encoding="utf-8-sig"
        )
    )
    if not isinstance(measurements, list):
        raise RangeCandidateError("measurements must be a list")
    optional = set(str(value) for value in selection.get("identity_optional_bases") or ())
    by_base: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in measurements:
        if not isinstance(record, Mapping):
            continue
        base_name = str(record.get("base_name") or "")
        if base_name not in unique_bases:
            continue
        reasons = _qualification_reasons(
            record,
            identity_floor=0.191077,
            style_thresholds={
                "min_flat_ratio": 0.6125,
                "max_edge_density": 0.0833,
                "max_palette_80": 20,
            },
            identity_optional=base_name in optional,
            min_face_area=4096,
        )
        if not reasons:
            by_base[base_name].append(dict(record))
    extractor = identity_extractor or _default_identity_extractor(DEFAULT_MODEL_DIR)
    warps = (
        ("warp_narrow", 0.82, 1.10),
        ("warp_broad", 1.16, 0.92),
        ("warp_tall", 0.90, 1.18),
        ("warp_compact", 1.08, 0.88),
    )
    records: list[dict[str, Any]] = []
    for base_name in unique_bases:
        candidates = by_base.get(base_name, [])
        if not candidates:
            raise RangeCandidateError(f"warp base has no qualified sources: {base_name}")
        candidates.sort(
            key=lambda item: (
                -float(item.get("identity_similarity") or -1.0),
                -float(
                    (item.get("style_metrics") or {}).get("flat_ratio", 0.0)
                    - (item.get("style_metrics") or {}).get("edge_density", 1.0)
                ),
                str(item["name"]),
            )
        )
        selected = candidates[:sources_per_base]
        for source_record in selected:
            source = Path(str(source_record["path"])).resolve()
            detected = extractor(source)
            detection = detected.get("detection")
            bbox = detection.get("bbox") if isinstance(detection, Mapping) else None
            if not isinstance(bbox, Sequence) or len(bbox) != 4:
                raise RangeCandidateError(f"warp source has no face bbox: {source}")
            center = (
                (float(bbox[0]) + float(bbox[2])) / 2.0,
                (float(bbox[1]) + float(bbox[3])) / 2.0,
            )
            source_hash = str(source_record.get("sha256") or _sha256(source))[:8]
            for variant, scale_x, scale_y in warps:
                destination = (
                    output_root
                    / "candidates"
                    / f"{base_name}__{variant}_{source_hash}.png"
                )
                metadata = apply_face_warp(
                    source,
                    destination,
                    center=center,
                    scale_x=scale_x,
                    scale_y=scale_y,
                )
                records.append(
                    {
                        "base_name": base_name,
                        "source_name": str(source_record["name"]),
                        "source_path": str(source),
                        "variant": variant,
                        **metadata,
                    }
                )
    report = {
        "schema_version": 1,
        "base_count": len(unique_bases),
        "candidate_count": len(records),
        "bases": unique_bases,
        "records": records,
    }
    _atomic_json(output_root / "reports" / "warp_round.json", report)
    return {key: value for key, value in report.items() if key != "records"}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Plan and package 621-700 character-head candidates."
    )
    parser.add_argument(
        "command",
        choices=(
            "plan",
            "pool",
            "select",
            "verify",
            "conflict-plan",
            "warp-round",
            "finalize",
        ),
    )
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--source-plan", type=Path, default=SOURCE_PLAN)
    parser.add_argument("--source-qa", type=Path, default=SOURCE_QA)
    parser.add_argument("--selection", type=Path)
    parser.add_argument("--measurements", type=Path)
    parser.add_argument("--conflict-base", action="append", dest="conflict_bases")
    parser.add_argument("--warp-base", action="append", dest="warp_bases")
    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            plan = build_range_plan(args.source_plan, args.source_qa)
            result = write_range_outputs(plan, args.output_root)
        elif args.command == "pool":
            plan = _load_json(args.output_root / "plan.json", "range plan")
            result = collect_candidate_pool(plan, args.output_root)
            result = {key: value for key, value in result.items() if key != "rows"}
        elif args.command == "select":
            plan = _load_json(args.output_root / "plan.json", "range plan")
            result = run_range_selection(plan, output_root=args.output_root)
        elif args.command == "verify":
            plan = _load_json(args.output_root / "plan.json", "range plan")
            result = verify_generation(plan, output_root=args.output_root)
        elif args.command == "conflict-plan":
            if not args.conflict_bases:
                parser.error("--conflict-base is required")
            plan = _load_json(args.output_root / "plan.json", "range plan")
            result = write_conflict_round(
                plan,
                args.output_root,
                bases=args.conflict_bases,
            )
        elif args.command == "warp-round":
            if not args.warp_bases:
                parser.error("--warp-base is required")
            plan = _load_json(args.output_root / "plan.json", "range plan")
            result = write_warp_round(
                plan,
                args.output_root,
                bases=args.warp_bases,
            )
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
