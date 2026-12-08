from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import math
import os
import shutil
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image

try:
    from scripts.audit_1_608_style_pilot import _write_contact_sheet
    from scripts.audit_cross_identity import is_blood_related
    from scripts.generate_images import (
        AINC_IMAGE_MODEL,
        MUSE2API_MAX_PROMPT_CHARS,
        NEGATIVE_PROMPT_PREFIX,
        build_provider_prompt,
        validate_image_request,
    )
except ImportError:
    from audit_1_608_style_pilot import _write_contact_sheet  # type: ignore[no-redef]
    from audit_cross_identity import is_blood_related  # type: ignore[no-redef]
    from generate_images import (  # type: ignore[no-redef]
        AINC_IMAGE_MODEL,
        MUSE2API_MAX_PROMPT_CHARS,
        NEGATIVE_PROMPT_PREFIX,
        build_provider_prompt,
        validate_image_request,
    )


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PLAN = (
    ROOT
    / "productions"
    / "609_style_heads_1_608_pilot_20261207"
    / "manifests"
    / "full_ainc_143_plan.json"
)
DEFAULT_AUDIT = (
    ROOT
    / "productions"
    / "609_style_heads_1_608_pilot_20261207"
    / "reports"
    / "full_ainc_gate_manifest.json"
)
DEFAULT_SUPPLEMENTS = (
    ROOT
    / "productions"
    / "609_style_heads_1_608_retry_20261207"
    / "reports"
    / "gate_manifest_combined6.json",
)
DEFAULT_OUTPUT = ROOT / "productions" / "609_identity_global_rebuild_20261208"
CROSS_THRESHOLD = 0.55
STAGE_THRESHOLD = 0.50
IDENTITY_FLOOR = 0.191077
EXPECTED_IMAGE_SIZE = (1792, 1024)
STYLE_THRESHOLDS = {
    "min_flat_ratio": 0.6125,
    "max_edge_density": 0.0833,
    "max_palette_80": 20,
}
VARIANT_SPECS = (
    {
        "variant": "geometry",
        "model": "gpt-image-2.6-sunburst",
        "instruction": (
            "Exaggerate the unique bone structure by one controlled step. "
            "Separate face length, jaw width, cheek mass, brow ridge, nose shape "
            "and beard silhouette from the listed conflict roles while keeping "
            "the person recognizable."
        ),
        "use_bridge": False,
    },
    {
        "variant": "balanced",
        "model": "gpt-image-2.6-flare",
        "instruction": (
            "Preserve the canonical identity while enforcing a visibly distinct "
            "face outline and feature spacing. Use large clean shapes and one "
            "controlled caricature step."
        ),
        "use_bridge": True,
    },
    {
        "variant": "stylized",
        "model": "gpt-image-2.6",
        "instruction": (
            "Prioritize exact identity and simplify only the surface. The unique "
            "structure must remain visible at a glance and must not collapse to "
            "a shared official face."
        ),
        "use_bridge": True,
    },
)
NEGATIVE_PROMPT = (
    "generic shared handsome face, same template face, different person, copied "
    "style-board face, extra people, duplicate faces, collage, text, watermark, "
    "logo, 3D render, photorealistic, plastic skin, modern anime, chibi, "
    "gradients, airbrush, pores, individual hair strands, fabric weave, "
    "microtexture, glossy highlights, cinematic lighting, depth of field, "
    "scenery, props, cropped face"
)
NEGATIVE_PREFIX = NEGATIVE_PROMPT_PREFIX
SUPPORTED_REBUILD_PROVIDERS = {"new-api-image", "ainc-image"}
STYLE_CONTRACT = (
    "Create a corrected 609-style character bust, not a new person. [image1] "
    "is the canonical identity and stage geometry. Preserve face outline, eye "
    "spacing and shape, nose, mouth, chin, ears, age, grooming and beard pattern. "
    "When [image2] is the same person's other stage, use it only for same-person "
    "continuity. When [image2] is the current 609 treatment, use it only for "
    "medium. [image3], when present, supplies style without its masked face. "
    "Render one centered frontal bust with full face unobscured, flat opaque "
    "gouache, 6-9 large color masses, one hard shade per surface, bold tapered "
    "black-brown contours, sparse facial lines, subtle dry-brush grain and a "
    "flat dark charcoal background. "
)
REBUILD_FIELDS = (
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
BASELINE_FIELDS = (
    "name",
    "base_name",
    "role_id",
    "path",
    "variant",
    "candidate_origin",
)


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object expected: {path}")
    return value


def _write_json(path: Path, value: Mapping[str, Any]) -> None:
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


def _write_csv(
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
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for row in rows:
                writer.writerow({field: row.get(field, "") for field in fields})
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _cosine(first: Sequence[float], second: Sequence[float]) -> float:
    numerator = sum(float(a) * float(b) for a, b in zip(first, second))
    first_norm = math.sqrt(sum(float(value) ** 2 for value in first))
    second_norm = math.sqrt(sum(float(value) ** 2 for value in second))
    if first_norm == 0 or second_norm == 0:
        return 0.0
    return numerator / (first_norm * second_norm)


def build_baseline_pool(
    *,
    plan_path: Path,
    audit_path: Path,
    supplement_paths: Sequence[Path] = (),
    name_prefixes: Sequence[str] = (),
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    plan = _load_json(plan_path)
    rows = plan.get("rows")
    audit = _load_json(audit_path)
    measured = audit.get("candidates")
    if not isinstance(rows, list) or not rows:
        raise ValueError("full plan has no rows")
    if not isinstance(measured, list):
        raise ValueError("audit has no candidates")

    by_name = {
        str(item.get("name") or ""): item
        for item in measured
        if isinstance(item, Mapping)
    }
    pool: list[dict[str, Any]] = []
    source_by_base: dict[str, str] = {}
    for row in rows:
        base_name = str(row["base_name"])
        source_by_base[base_name] = str(row.get("source_reference") or "")
        raw_name = str(row["name"])
        item = by_name.get(raw_name)
        if item is None:
            matches = [
                candidate
                for candidate in measured
                if str(candidate.get("base_name") or "") == base_name
            ]
            if len(matches) != 1:
                continue
            item = matches[0]
        candidate = copy.deepcopy(item)
        candidate["base_name"] = base_name
        candidate["role_id"] = str(row["role_id"])
        candidate["variant"] = str(row.get("variant") or "ainc")
        candidate["candidate_origin"] = "ainc_full"
        pool.append(candidate)

    prefixes = list(name_prefixes)
    for index, path in enumerate(supplement_paths):
        manifest = _load_json(path)
        candidates = manifest.get("candidates")
        if not isinstance(candidates, list):
            raise ValueError(f"supplement has no candidates: {path}")
        prefix = prefixes[index] if index < len(prefixes) else f"supplement{index + 1}__"
        for item in candidates:
            candidate = copy.deepcopy(item)
            candidate["name"] = f"{prefix}{candidate['name']}"
            candidate["candidate_origin"] = path.stem
            pool.append(candidate)

    names = [str(item["name"]) for item in pool]
    if len(set(names)) != len(names):
        duplicates = sorted(name for name, count in Counter(names).items() if count > 1)
        raise ValueError(f"duplicate candidate names: {duplicates[:10]}")
    bases = {str(item["base_name"]) for item in pool}
    expected_bases = {str(row["base_name"]) for row in rows}
    missing = sorted(expected_bases - bases)
    report = {
        "schema_version": 1,
        "plan": str(plan_path.resolve()),
        "audit": str(audit_path.resolve()),
        "supplements": [str(path.resolve()) for path in supplement_paths],
        "base_count": len(bases),
        "candidate_count": len(pool),
        "missing_bases": missing,
        "candidates_per_origin": dict(
            Counter(str(item["candidate_origin"]) for item in pool)
        ),
        "source_by_base": source_by_base,
    }
    return pool, report


def _baseline_records(pool: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    by_base: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for item in pool:
        by_base[str(item["base_name"])].append(item)
    result: list[dict[str, Any]] = []
    for base, values in sorted(by_base.items()):
        ainc = [item for item in values if item.get("variant") == "ainc"]
        result.append(dict(ainc[0] if ainc else values[0]))
    return result


def _greedy_role_cover(adjacency: Mapping[str, set[str]]) -> list[str]:
    active = set(adjacency)
    cover: list[str] = []
    while active:
        degrees = {
            node: sum(neighbor in active for neighbor in adjacency.get(node, ()))
            for node in active
        }
        best = min(
            active,
            key=lambda node: (-degrees.get(node, 0), node),
        )
        if degrees.get(best, 0) <= 0:
            break
        cover.append(best)
        active.remove(best)
    return cover


def build_conflict_plan(
    pool: Sequence[Mapping[str, Any]],
    *,
    cross_threshold: float = CROSS_THRESHOLD,
    stage_threshold: float = STAGE_THRESHOLD,
) -> dict[str, Any]:
    records = [
        item
        for item in _baseline_records(pool)
        if item.get("embedding")
    ]
    if not records:
        raise ValueError("conflict plan has no measurable embeddings")
    role_bases: dict[str, set[str]] = defaultdict(set)
    for item in records:
        role_bases[str(item["role_id"])].add(str(item["base_name"]))

    cross_pairs: list[dict[str, Any]] = []
    blood_pairs: list[dict[str, Any]] = []
    for index, first in enumerate(records):
        for second in records[index + 1 :]:
            if first["role_id"] == second["role_id"]:
                continue
            similarity = _cosine(first["embedding"], second["embedding"])
            pair = {
                "first": first["base_name"],
                "second": second["base_name"],
                "first_role": first["role_id"],
                "second_role": second["role_id"],
                "similarity": round(similarity, 6),
            }
            if is_blood_related(str(first["role_id"]), str(second["role_id"])):
                if similarity > cross_threshold:
                    blood_pairs.append(pair)
            elif similarity > cross_threshold:
                cross_pairs.append(pair)

    adjacency: dict[str, set[str]] = defaultdict(set)
    for pair in cross_pairs:
        first = str(pair["first_role"])
        second = str(pair["second_role"])
        adjacency[first].add(second)
        adjacency[second].add(first)
    cover = _greedy_role_cover(adjacency)

    stage_pairs: list[dict[str, Any]] = []
    for role_id, names in sorted(role_bases.items()):
        ordered = sorted(names)
        for index, first in enumerate(ordered):
            first_record = next(
                item for item in records if item["base_name"] == first
            )
            for second in ordered[index + 1 :]:
                second_record = next(
                    item for item in records if item["base_name"] == second
                )
                similarity = _cosine(
                    first_record["embedding"],
                    second_record["embedding"],
                )
                if similarity < stage_threshold:
                    stage_pairs.append(
                        {
                            "role_id": role_id,
                            "first": first,
                            "second": second,
                            "similarity": round(similarity, 6),
                        }
                    )
    stage_roles = sorted({str(item["role_id"]) for item in stage_pairs})
    rebuild_roles = sorted(set(cover) | set(stage_roles))
    rebuild_bases = sorted(
        base
        for role in rebuild_roles
        for base in role_bases.get(role, ())
    )
    return {
        "schema_version": 1,
        "cross_threshold": cross_threshold,
        "stage_threshold": stage_threshold,
        "measured_stage_count": len(records),
        "role_count": len(role_bases),
        "cross_role_violation_count": len(cross_pairs),
        "blood_related_similar_pair_count": len(blood_pairs),
        "stage_violation_count": len(stage_pairs),
        "conflict_role_count": len(adjacency),
        "greedy_role_cover": cover,
        "stage_roles": stage_roles,
        "rebuild_roles": rebuild_roles,
        "rebuild_bases": rebuild_bases,
        "cross_pairs": sorted(
            cross_pairs,
            key=lambda item: (-float(item["similarity"]), item["first"], item["second"]),
        ),
        "blood_related_pairs": sorted(
            blood_pairs,
            key=lambda item: (-float(item["similarity"]), item["first"], item["second"]),
        ),
        "stage_pairs": sorted(
            stage_pairs,
            key=lambda item: (float(item["similarity"]), item["first"], item["second"]),
        ),
    }


def write_pool_outputs(
    pool: Sequence[Mapping[str, Any]],
    output_root: Path,
) -> dict[str, Any]:
    candidate_csv = output_root / "manifests" / "baseline_pool.csv"
    inventory = output_root / "reports" / "baseline_pool.json"
    _write_csv(candidate_csv, pool, BASELINE_FIELDS)
    _write_json(
        inventory,
        {
            "schema_version": 1,
            "base_count": len({item["base_name"] for item in pool}),
            "candidate_count": len(pool),
            "candidate_csv": str(candidate_csv.resolve()),
            "candidates": [
                {
                    key: value
                    for key, value in item.items()
                    if key != "embedding"
                }
                for item in pool
            ],
        },
    )
    return {
        "schema_version": 1,
        "candidate_csv": str(candidate_csv.resolve()),
        "inventory": str(inventory.resolve()),
        "base_count": len({item["base_name"] for item in pool}),
        "candidate_count": len(pool),
    }


def _conflict_summary(
    base_name: str,
    conflict_plan: Mapping[str, Any],
    subjects: Mapping[str, Mapping[str, Any]],
) -> tuple[list[str], str]:
    role_by_base = {
        base: str(subject["role_id"])
        for base, subject in subjects.items()
    }
    nearest: list[tuple[float, str]] = []
    for pair in conflict_plan.get("cross_pairs", ()):
        if pair.get("first") == base_name:
            other = str(pair["second"])
        elif pair.get("second") == base_name:
            other = str(pair["first"])
        else:
            continue
        subject = subjects.get(other)
        if subject is None:
            continue
        nearest.append((float(pair["similarity"]), other))
    nearest.sort(key=lambda item: (-item[0], item[1]))
    roles: list[str] = []
    details: list[str] = []
    for _, other in nearest:
        subject = subjects[other]
        role_id = str(subject["role_id"])
        if role_id in roles:
            continue
        roles.append(role_id)
        details.append(
            f"{subject['display_name']} / {role_id} "
            f"({subject.get('identity_dna') or 'distinct facial structure'})"
        )
        if len(roles) == 4:
            break
    if not details:
        return roles, "no unrelated face template"
    return roles, "; ".join(details)


def _fit_provider_prompt(
    prompt: str,
    negative_prompt: str,
    *,
    provider: str,
) -> str:
    fitted = prompt.strip()
    while (
        fitted
        and len(
            build_provider_prompt(
                fitted,
                negative_prompt,
                provider=provider,
            )
        )
        > MUSE2API_MAX_PROMPT_CHARS
    ):
        trimmed = fitted.rsplit(" ", 1)[0].rstrip()
        if trimmed == fitted:
            break
        fitted = trimmed
    if not fitted or (
        len(
            build_provider_prompt(
                fitted,
                negative_prompt,
                provider=provider,
            )
        )
        > MUSE2API_MAX_PROMPT_CHARS
    ):
        raise ValueError(f"prompt budget overflow for provider {provider}")
    return fitted


def build_rebuild_plan(
    plan: Mapping[str, Any],
    conflict_plan: Mapping[str, Any],
    *,
    candidate_dir: Path,
    style_board: Path,
    additional_bases: Sequence[str] = (),
    provider: str = "new-api-image",
) -> dict[str, Any]:
    if provider not in SUPPORTED_REBUILD_PROVIDERS:
        allowed = ", ".join(sorted(SUPPORTED_REBUILD_PROVIDERS))
        raise ValueError(f"unsupported rebuild provider {provider!r}; allowed: {allowed}")
    subjects_raw = plan.get("subjects")
    rows_raw = plan.get("rows")
    if not isinstance(subjects_raw, list) or not isinstance(rows_raw, list):
        raise ValueError("source plan has no subjects or rows")
    subjects = {
        str(item["base_name"]): item
        for item in subjects_raw
        if isinstance(item, Mapping)
    }
    rows = {
        str(item["base_name"]): item
        for item in rows_raw
        if isinstance(item, Mapping)
    }
    rebuild_bases = sorted(
        set(str(base) for base in conflict_plan.get("rebuild_bases", ()))
        | set(str(base) for base in additional_bases)
    )
    role_bases: dict[str, list[str]] = defaultdict(list)
    for base, subject in subjects.items():
        role_bases[str(subject["role_id"])].append(base)
    for values in role_bases.values():
        values.sort()

    output_rows: list[dict[str, str]] = []
    for base_name in rebuild_bases:
        subject = subjects.get(base_name)
        source_row = rows.get(base_name)
        if subject is None or source_row is None:
            raise ValueError(f"rebuild base is missing from source plan: {base_name}")
        role_id = str(subject["role_id"])
        role_stages = role_bases[role_id]
        anchor_base = next(
            (base for base in role_stages if base.endswith("_prime")),
            role_stages[0],
        )
        anchor_row = rows[anchor_base]
        bridge: Path | None = None
        if anchor_base != base_name and anchor_row.get("source_reference"):
            candidate = Path(str(anchor_row["source_reference"]))
            if candidate.is_file():
                bridge = candidate
        else:
            current = candidate_dir / f"{base_name}__ainc.png"
            if current.is_file():
                bridge = current
        conflict_roles, conflict_text = _conflict_summary(
            base_name,
            conflict_plan,
            subjects,
        )
        identity = str(subject.get("identity_dna") or "")
        stage = str(subject.get("stage_prompt") or "")
        costume = str(subject.get("costume") or "")
        for variant in VARIANT_SPECS:
            references: list[str] = [str(Path(str(source_row["source_reference"])))]
            if provider == "new-api-image":
                if variant["use_bridge"] and bridge is not None:
                    references.append(str(bridge.resolve()))
                references.append(str(style_board.resolve()))
            references = list(dict.fromkeys(references))
            if len(references) > 3:
                raise ValueError(f"too many references for {base_name}")
            selected_model = (
                str(variant["model"])
                if provider == "new-api-image"
                else AINC_IMAGE_MODEL
            )
            subject_text = (
                f"Subject: {subject['display_name']} / {role_id}, stage "
                f"{subject['stage_label']}. Identity: {identity}. "
                f"Costume: {costume}. Stage detail: {stage}. "
                f"Identity separation lock: do not resemble {conflict_text}. "
                f"Unique structure must remain visible at a glance. "
                f"{variant['instruction']}"
            )
            prompt = STYLE_CONTRACT + subject_text
            prompt = _fit_provider_prompt(
                prompt,
                NEGATIVE_PROMPT,
                provider=provider,
            )
            validate_image_request(
                prompt,
                NEGATIVE_PROMPT,
                "1792*1024",
                provider=provider,
                model=selected_model,
            )
            output_rows.append(
                {
                    "name": f"{base_name}__{variant['variant']}",
                    "base_name": base_name,
                    "prompt": prompt,
                    "size": "1792*1024",
                    "negative_prompt": NEGATIVE_PROMPT,
                    "ref_image": references[0],
                    "ref_images_json": json.dumps(references, ensure_ascii=False),
                    "provider": provider,
                    "model": selected_model,
                    "role_id": role_id,
                    "display_name": str(subject["display_name"]),
                    "first_episode": str(subject.get("first_episode") or ""),
                    "stage_id": str(subject["stage_id"]),
                    "stage_label": str(subject["stage_label"]),
                    "variant": str(variant["variant"]),
                    "source_reference": str(source_row["source_reference"]),
                    "conflict_roles": json.dumps(conflict_roles, ensure_ascii=False),
                    "conflict_text": conflict_text,
                }
            )
    return {
        "schema_version": 1,
        "row_count": len(output_rows),
        "base_count": len(rebuild_bases),
        "rebuild_bases": rebuild_bases,
        "variants": [dict(item) for item in VARIANT_SPECS],
        "style_board": str(style_board.resolve()),
        "candidate_dir": str(candidate_dir.resolve()),
        "rows": output_rows,
    }


def write_rebuild_outputs(
    rebuild: Mapping[str, Any],
    output_root: Path,
) -> dict[str, Any]:
    rows = rebuild.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("rebuild plan has no rows")
    manifest = output_root / "manifests" / "identity_rebuild_round1.csv"
    path = output_root / "plan.json"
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
            writer = csv.DictWriter(handle, fieldnames=REBUILD_FIELDS)
            writer.writeheader()
            for row in rows:
                writer.writerow({field: row.get(field, "") for field in REBUILD_FIELDS})
        os.replace(temporary, manifest)
    finally:
        temporary.unlink(missing_ok=True)
    for variant in ("geometry", "balanced", "stylized"):
        variant_rows = [row for row in rows if row.get("variant") == variant]
        _write_csv(
            output_root / "manifests" / f"identity_rebuild_{variant}.csv",
            [
                {
                    **row,
                    "candidate_origin": "identity_rebuild",
                }
                for row in variant_rows
            ],
            REBUILD_FIELDS,
        )
    _write_json(path, rebuild)
    return {
        "schema_version": 1,
        "row_count": len(rows),
        "base_count": int(rebuild.get("base_count") or 0),
        "manifest": str(manifest.resolve()),
        "plan": str(path.resolve()),
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _copy_atomic(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{os.getpid()}.tmp")
    try:
        shutil.copyfile(source, temporary)
        if _sha256(source) != _sha256(temporary):
            raise ValueError(f"copy verification failed: {source}")
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def _selection_violation_count(
    selection: Mapping[str, Any],
    *,
    singular: str,
    plural: str,
) -> int:
    for key in (plural, singular):
        value = selection.get(key)
        if value is not None:
            return int(value)
    return 0


def finalize_selection(
    selection: Mapping[str, Any],
    measurements: Sequence[Mapping[str, Any]],
    *,
    output_root: Path,
    expected_bases: Sequence[str],
    identity_optional_bases: Sequence[str] = (),
) -> dict[str, Any]:
    status = str(selection.get("status") or "").strip()
    if status != "accepted" or selection.get("accepted") is False:
        raise ValueError(f"selection is not accepted: {status or 'missing status'}")
    bases = sorted(str(base) for base in expected_bases)
    if len(bases) != len(set(bases)):
        raise ValueError("expected bases must be unique")
    if not bases:
        raise ValueError("expected bases are empty")
    identity_optional = sorted(
        set(str(base) for base in identity_optional_bases)
        | set(
            str(base)
            for base in selection.get("identity_optional_bases", ())
        )
    )
    unknown_optional = sorted(set(identity_optional) - set(bases))
    if unknown_optional:
        raise ValueError(
            "identity optional bases are outside the selected scope: "
            + ", ".join(unknown_optional)
        )
    selected = selection.get("selected")
    if not isinstance(selected, Mapping):
        raise ValueError("accepted selection has no selected object")
    selected_bases = sorted(str(base) for base in selected)
    if selected_bases != bases:
        missing = sorted(set(bases) - set(selected_bases))
        extra = sorted(set(selected_bases) - set(bases))
        raise ValueError(
            f"selected scope mismatch; missing={missing}, extra={extra}"
        )
    if int(selection.get("selected_count") or len(selected)) != len(bases):
        raise ValueError("selected_count does not match expected base count")

    measured_by_name: dict[str, dict[str, Any]] = {}
    for item in measurements:
        name = str(item.get("name") or "")
        if not name:
            raise ValueError("measurement is missing a name")
        if name in measured_by_name:
            raise ValueError(f"duplicate measurement name: {name}")
        measured_by_name[name] = dict(item)

    validated: dict[str, dict[str, Any]] = {}
    hashes: set[str] = set()
    embedding_size: int | None = None
    for base in bases:
        payload = selected[base]
        if not isinstance(payload, Mapping):
            raise ValueError(f"selected payload is not an object: {base}")
        name = str(payload.get("name") or "")
        measured = measured_by_name.get(name)
        if measured is None:
            raise ValueError(f"selected candidate has no measurement: {name}")
        if str(measured.get("base_name") or "") != base:
            raise ValueError(f"measurement base mismatch for {name}")
        path = Path(str(payload.get("path") or measured.get("path") or "")).resolve()
        measured_path = Path(str(measured.get("path") or "")).resolve()
        if payload.get("path") and measured_path != path:
            raise ValueError(f"selected path does not match measurement: {name}")
        if not path.is_file():
            raise ValueError(f"selected image is missing: {path}")
        with Image.open(path) as image:
            image_format = str(image.format or "").upper()
            image_size = image.size
        if image_format != "PNG":
            raise ValueError(f"selected image is not PNG: {path}")
        if image_size != EXPECTED_IMAGE_SIZE:
            raise ValueError(
                f"selected image {path.name} has size {image_size[0]}x{image_size[1]}; "
                f"expected 1792x1024"
            )
        sha256 = _sha256(path)
        recorded_hashes = {
            str(value)
            for value in (payload.get("sha256"), measured.get("sha256"))
            if value
        }
        if recorded_hashes and recorded_hashes != {sha256}:
            raise ValueError(f"selected image hash mismatch: {path}")
        if sha256 in hashes:
            raise ValueError(f"duplicate selected hash: {sha256}")
        hashes.add(sha256)
        if int(measured.get("face_count") or 0) != 1:
            raise ValueError(f"selected image is not single-face: {name}")
        identity = measured.get("identity_similarity")
        if (
            base not in identity_optional
            and (identity is None or float(identity) < IDENTITY_FLOOR)
        ):
            raise ValueError(f"selected image is below identity floor: {name}")
        style = measured.get("style_metrics")
        if not isinstance(style, Mapping):
            raise ValueError(f"selected image has no style metrics: {name}")
        if float(style.get("flat_ratio", 0.0)) < STYLE_THRESHOLDS["min_flat_ratio"]:
            raise ValueError(f"selected image is below flat-ratio floor: {name}")
        if (
            float(style.get("edge_density", math.inf))
            > STYLE_THRESHOLDS["max_edge_density"]
        ):
            raise ValueError(f"selected image is above edge-density ceiling: {name}")
        if int(style.get("palette_80", 10**9)) > STYLE_THRESHOLDS["max_palette_80"]:
            raise ValueError(f"selected image is above palette ceiling: {name}")
        embedding = measured.get("embedding")
        if not isinstance(embedding, list) or len(embedding) < 2:
            raise ValueError(f"selected image has no measurable embedding: {name}")
        if embedding_size is None:
            embedding_size = len(embedding)
        elif len(embedding) != embedding_size:
            raise ValueError(f"selected embedding dimension mismatch: {name}")
        validated[base] = {
            **measured,
            "path": str(path),
            "sha256": sha256,
            "role_id": str(measured.get("role_id") or payload.get("role_id") or ""),
            "embedding": [float(value) for value in embedding],
        }
        if (
            payload.get("role_id")
            and str(payload["role_id"]) != validated[base]["role_id"]
        ):
            raise ValueError(f"selected role does not match measurement: {name}")
        if not validated[base]["role_id"]:
            raise ValueError(f"selected candidate has no role: {name}")

    pair_rows: list[dict[str, Any]] = []
    ordered = [validated[base] for base in bases]
    cross_violations = 0
    stage_violations = 0
    for index, first in enumerate(ordered):
        for second in ordered[index + 1 :]:
            similarity = round(
                _cosine(first["embedding"], second["embedding"]),
                6,
            )
            if first["role_id"] == second["role_id"]:
                relation = "same_role"
                passed = similarity >= STAGE_THRESHOLD
                stage_violations += int(not passed)
            elif is_blood_related(first["role_id"], second["role_id"]):
                relation = "blood_related"
                passed = True
            else:
                relation = "different_roles"
                passed = similarity <= CROSS_THRESHOLD
                cross_violations += int(not passed)
            pair_rows.append(
                {
                    "first": first["base_name"],
                    "second": second["base_name"],
                    "first_role": first["role_id"],
                    "second_role": second["role_id"],
                    "relation": relation,
                    "similarity": similarity,
                    "passed": passed,
                }
            )
    pair_rows.sort(key=lambda row: (-float(row["similarity"]), row["first"], row["second"]))
    if cross_violations or stage_violations:
        raise ValueError(
            f"selected pairs violate gates: cross={cross_violations}, "
            f"stage={stage_violations}"
        )

    selected_dir = output_root / "selected"
    expected_files = {f"{base}.png" for base in bases}
    if selected_dir.is_dir():
        unexpected = sorted(
            path.name
            for path in selected_dir.iterdir()
            if path.is_file() and path.name not in expected_files
        )
        if unexpected:
            raise ValueError(
                "selected directory contains unexpected files: "
                + ", ".join(unexpected)
            )
    selected_dir.mkdir(parents=True, exist_ok=True)
    for base in bases:
        _copy_atomic(Path(validated[base]["path"]), selected_dir / f"{base}.png")

    pair_path = output_root / "reports" / "selection_pairs.json"
    _write_json(
        pair_path,
        {
            "schema_version": 1,
            "cross_threshold": CROSS_THRESHOLD,
            "stage_threshold": STAGE_THRESHOLD,
            "pair_count": len(pair_rows),
            "cross_violation_count": cross_violations,
            "stage_violation_count": stage_violations,
            "pairs": pair_rows,
        },
    )
    contact_records = []
    for base in bases:
        item = validated[base]
        contact_records.append(
            {
                **item,
                "display_name": str(item.get("display_name") or base),
                "stage_id": str(item.get("stage_id") or base),
                "variant": str(item.get("origin") or item.get("variant") or "selected"),
                "style_status": "accepted",
            }
        )
    _write_contact_sheet(
        contact_records,
        destination=output_root / "review" / "final_selected.jpg",
        columns=8,
        title="1-608 globally accepted identity rebuild",
    )
    audit = {
        "schema_version": 1,
        "status": "accepted",
        "selected_count": len(validated),
        "expected_count": len(bases),
        "cross_violation_count": cross_violations,
        "stage_violation_count": stage_violations,
        "identity_floor": IDENTITY_FLOOR,
        "identity_optional_bases": identity_optional,
        "style_thresholds": dict(STYLE_THRESHOLDS),
        "cross_threshold": CROSS_THRESHOLD,
        "stage_threshold": STAGE_THRESHOLD,
        "unique_sha256_count": len(hashes),
        "selected_dir": str(selected_dir.resolve()),
        "selection_pairs": str(pair_path.resolve()),
        "review_sheet": str(
            (output_root / "review" / "final_selected.jpg").resolve()
        ),
        "selected": [
            {
                key: validated[base].get(key)
                for key in (
                    "name",
                    "base_name",
                    "role_id",
                    "path",
                    "sha256",
                    "face_count",
                    "identity_similarity",
                    "style_metrics",
                )
            }
            for base in bases
        ],
    }
    _write_json(output_root / "reports" / "final_audit.json", audit)
    readme = (
        "# 1-608 global identity rebuild\n\n"
        f"- Status: accepted\n"
        f"- Selected: {len(bases)}\n"
        f"- Unrelated-role gate: cosine <= {CROSS_THRESHOLD}\n"
        f"- Same-role stage gate: cosine >= {STAGE_THRESHOLD}\n"
        f"- Identity floor: {IDENTITY_FLOOR}\n"
        f"- Flat ratio floor: {STYLE_THRESHOLDS['min_flat_ratio']}\n"
        f"- Edge density ceiling: {STYLE_THRESHOLDS['max_edge_density']}\n"
        f"- Palette ceiling: {STYLE_THRESHOLDS['max_palette_80']}\n\n"
        "## Artifacts\n\n"
        "- `selected/`: one accepted PNG per base\n"
        "- `review/final_selected.jpg`: all-selected review sheet\n"
        "- `reports/final_audit.json`: file and hard-gate evidence\n"
        "- `reports/selection_pairs.json`: every selected pair\n\n"
        "## Reproduction\n\n"
        "```powershell\n"
        "py -3 scripts/select_identity_rebuild_candidates.py "
        "--manifest productions/609_identity_global_rebuild_20261208/manifests/combined_pool.csv "
        "--output productions/609_identity_global_rebuild_20261208/reports/combined_measurements.json "
        "--selection-report productions/609_identity_global_rebuild_20261208/reports/selection.json\n"
        "py -3 scripts/build_1_608_identity_rebuild.py --finalize "
        "--selection productions/609_identity_global_rebuild_20261208/reports/selection.json "
        "--measurements productions/609_identity_global_rebuild_20261208/reports/combined_measurements.json\n"
        "```\n"
    )
    (output_root / "README.md").write_text(readme, encoding="utf-8", newline="\n")
    return audit


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the global 1-608 identity rebuild candidate pool."
    )
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    parser.add_argument("--audit", type=Path, default=DEFAULT_AUDIT)
    parser.add_argument(
        "--supplement",
        type=Path,
        action="append",
        dest="supplements",
    )
    parser.add_argument(
        "--name-prefix",
        action="append",
        dest="name_prefixes",
    )
    parser.add_argument(
        "--candidate-dir",
        type=Path,
        default=(
            ROOT
            / "productions"
            / "609_style_heads_1_608_pilot_20261207"
            / "candidates"
        ),
    )
    parser.add_argument(
        "--style-board",
        type=Path,
        default=ROOT / "assets" / "style" / "609_final_style_board_no_face.png",
    )
    parser.add_argument(
        "--additional-base",
        action="append",
        dest="additional_bases",
    )
    parser.add_argument(
        "--provider",
        choices=sorted(SUPPORTED_REBUILD_PROVIDERS),
        default="new-api-image",
    )
    parser.add_argument("--finalize", action="store_true")
    parser.add_argument("--selection", type=Path)
    parser.add_argument("--measurements", type=Path)
    parser.add_argument(
        "--expected-base",
        action="append",
        dest="expected_bases",
    )
    parser.add_argument(
        "--identity-optional-base",
        action="append",
        dest="identity_optional_bases",
    )
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    if args.finalize:
        if args.selection is None or args.measurements is None:
            parser.error("--selection and --measurements are required")
        try:
            selection = _load_json(args.selection)
            measurements_raw = json.loads(
                args.measurements.read_text(encoding="utf-8-sig")
            )
            if not isinstance(measurements_raw, list):
                raise ValueError("measurements JSON must be a list")
            expected_bases = args.expected_bases
            if not expected_bases:
                source_plan = _load_json(DEFAULT_PLAN)
                rows = source_plan.get("rows")
                if not isinstance(rows, list):
                    raise ValueError("default plan has no rows")
                expected_bases = sorted(
                    {str(row["base_name"]) for row in rows}
                )
            audit = finalize_selection(
                selection,
                measurements_raw,
                output_root=args.output_root,
                expected_bases=tuple(expected_bases),
                identity_optional_bases=tuple(args.identity_optional_bases or ()),
            )
        except Exception as error:
            print(f"error: {error}")
            return 2
        print(json.dumps(audit, ensure_ascii=False))
        return 0
    supplements = tuple(args.supplements or DEFAULT_SUPPLEMENTS)
    prefixes = tuple(args.name_prefixes or ("retry__",))
    try:
        pool, baseline = build_baseline_pool(
            plan_path=args.plan,
            audit_path=args.audit,
            supplement_paths=supplements,
            name_prefixes=prefixes,
        )
        conflict = build_conflict_plan(pool)
        outputs = write_pool_outputs(pool, args.output_root)
        _write_json(args.output_root / "reports" / "conflict_plan.json", conflict)
        _write_json(args.output_root / "reports" / "baseline_summary.json", baseline)
        source_plan = _load_json(args.plan)
        rebuild = build_rebuild_plan(
            source_plan,
            conflict,
            candidate_dir=args.candidate_dir,
            style_board=args.style_board,
            additional_bases=tuple(args.additional_bases or ()),
            provider=args.provider,
        )
        rebuild_outputs = write_rebuild_outputs(rebuild, args.output_root)
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(
        json.dumps(
            {
                **outputs,
                "rebuild": rebuild_outputs,
                "conflict_summary": {
                    "cross_role_violation_count": conflict[
                        "cross_role_violation_count"
                    ],
                    "blood_related_similar_pair_count": conflict[
                        "blood_related_similar_pair_count"
                    ],
                    "stage_violation_count": conflict["stage_violation_count"],
                    "rebuild_role_count": len(conflict["rebuild_roles"]),
                    "rebuild_base_count": len(rebuild["rebuild_bases"]),
                },
            },
            ensure_ascii=False,
        )
    )
    return 0 if not baseline["missing_bases"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
