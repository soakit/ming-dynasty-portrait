from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import numpy as np

try:
    from scripts import audit_cross_identity, identity_qa, select_stage_asset_candidates
except ImportError:
    import identity_qa  # type: ignore[no-redef]
    import audit_cross_identity  # type: ignore[no-redef]
    import select_stage_asset_candidates  # type: ignore[no-redef]


DEFAULT_IDENTITY_FLOOR = 0.191077
DEFAULT_DETECTOR_SCORE = float(
    identity_qa.IDENTITY_THRESHOLD_FLOOR["detector_score"]
)
DEFAULT_MODEL_DIR = Path(__file__).resolve().parents[1] / "tmp" / "identity_models"
DEFAULT_STYLE_THRESHOLDS = {
    "min_flat_ratio": 0.6125,
    "max_edge_density": 0.0833,
    "max_palette_80": 20,
}
GEOMETRIC_WARP_TOKEN = "__warp_"


def _write_json(path: Path, value: Any) -> None:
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
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _cosine(first: Sequence[float], second: Sequence[float]) -> float:
    if len(first) != len(second) or not first:
        raise ValueError("embeddings must have the same nonzero length")
    numerator = sum(float(a) * float(b) for a, b in zip(first, second))
    first_norm = math.sqrt(sum(float(value) ** 2 for value in first))
    second_norm = math.sqrt(sum(float(value) ** 2 for value in second))
    if first_norm == 0.0 or second_norm == 0.0:
        return 0.0
    return numerator / (first_norm * second_norm)


def measure_candidate(
    *,
    path: Path,
    base_name: str,
    role_id: str,
    identity_reference: Path,
    identity_extractor: Callable[[Path], Mapping[str, Any]],
    style_reader: Callable[[Path], Mapping[str, Any]],
) -> dict[str, Any]:
    candidate = identity_extractor(path)
    candidate_embedding = [
        float(value) for value in candidate.get("embedding", [])
    ]
    identity_error: str | None = None
    try:
        reference = identity_extractor(identity_reference)
        reference_embedding = [
            float(value) for value in reference.get("embedding", [])
        ]
    except Exception as error:
        identity_error = str(error)
        reference_embedding = []
    identity_similarity = (
        round(_cosine(reference_embedding, candidate_embedding), 6)
        if reference_embedding and candidate_embedding
        else None
    )
    style_metrics = dict(style_reader(path))
    detection = candidate.get("detection")
    detection_mapping = detection if isinstance(detection, Mapping) else {}
    bbox = detection_mapping.get("bbox")
    face_area = 0
    if isinstance(bbox, Sequence) and len(bbox) == 4:
        face_area = max(
            0,
            int(round((float(bbox[2]) - float(bbox[0])) * (float(bbox[3]) - float(bbox[1])))),
        )
    return {
        "name": path.stem,
        "base_name": base_name,
        "role_id": role_id,
        "path": str(path.resolve()),
        "identity_reference": str(identity_reference.resolve()),
        "sha256": _sha256(path),
        "face_count": int(candidate.get("face_count") or 0),
        "detection_score": float(detection_mapping.get("score") or 0.0),
        "face_area": face_area,
        "identity_similarity": identity_similarity,
        "identity_error": identity_error,
        "embedding": candidate_embedding,
        "style_metrics": style_metrics,
    }


def read_measurement_manifest(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = set(reader.fieldnames or ())
        required = {"name", "base_name", "role_id", "path", "identity_reference"}
        missing = sorted(required - fields)
        if missing:
            raise ValueError(
                f"measurement manifest missing columns: {', '.join(missing)}"
            )
        rows: list[dict[str, str]] = []
        for index, row in enumerate(reader, 1):
            normalized = {
                key: str(value or "").strip()
                for key, value in row.items()
                if key is not None
            }
            empty = [
                field
                for field in required
                if not normalized.get(field)
            ]
            if empty:
                raise ValueError(
                    f"measurement manifest row {index} has empty "
                    + ", ".join(sorted(empty))
                )
            rows.append(normalized)
    if not rows:
        raise ValueError(f"measurement manifest has no rows: {path}")
    names = [row["name"] for row in rows]
    if len(set(names)) != len(names):
        raise ValueError("measurement manifest candidate names must be unique")
    return rows


def merge_candidate_manifests(
    manifests: Sequence[Path],
    *,
    output: Path,
) -> dict[str, Any]:
    if not manifests:
        raise ValueError("at least one candidate manifest is required")
    merged: list[dict[str, str]] = []
    seen_names: dict[str, tuple[str, ...]] = {}
    roles_by_base: dict[str, str] = {}
    for manifest in manifests:
        for row in read_measurement_manifest(manifest):
            name = row["name"]
            base_name = row["base_name"]
            role_id = row["role_id"]
            normalized = (
                base_name,
                role_id,
                row["path"],
                row["identity_reference"],
                row.get("origin", ""),
            )
            if name in seen_names:
                if seen_names[name] == normalized:
                    continue
                raise ValueError(f"duplicate candidate name: {name}")
            seen_names[name] = normalized
            previous_role = roles_by_base.setdefault(base_name, role_id)
            if previous_role != role_id:
                raise ValueError(
                    f"inconsistent role for {base_name}: "
                    f"{previous_role} != {role_id}"
                )
            merged.append(
                {
                    "name": name,
                    "base_name": base_name,
                    "role_id": role_id,
                    "path": row["path"],
                    "identity_reference": row["identity_reference"],
                    "origin": row.get("origin", ""),
                }
            )
    merged.sort(key=lambda row: (row["base_name"], row["name"]))
    _write_csv(
        output,
        merged,
        (
            "name",
            "base_name",
            "role_id",
            "path",
            "identity_reference",
            "origin",
        ),
    )
    return {
        "schema_version": 1,
        "row_count": len(merged),
        "base_count": len(roles_by_base),
        "manifest_count": len(manifests),
        "output": str(output.resolve()),
    }


def _default_identity_extractor(
    model_dir: Path,
    *,
    detector_score: float = DEFAULT_DETECTOR_SCORE,
) -> Callable[[Path], Mapping[str, Any]]:
    thresholds = identity_qa.IdentityThresholds(
        min_face_pixels=64,
        detector_score=detector_score,
    )
    detector = identity_qa._onnx_session(model_dir / str(identity_qa.YUNET["name"]))
    recognizer = identity_qa._onnx_session(model_dir / str(identity_qa.SFACE["name"]))

    def extract(path: Path) -> Mapping[str, Any]:
        return identity_qa.extract_identity_embedding(
            path,
            model_dir,
            thresholds,
            detector=detector,
            recognizer=recognizer,
        )

    return extract


def _default_style_reader() -> Callable[[Path], Mapping[str, Any]]:
    try:
        from scripts.audit_609_style_head_refinement import compute_style_metrics
    except ImportError:
        from audit_609_style_head_refinement import compute_style_metrics  # type: ignore[no-redef]

    return compute_style_metrics


def seed_measurement_state(
    manifest: Path,
    *,
    report_paths: Sequence[Path],
    state_file: Path,
    model_dir: Path = DEFAULT_MODEL_DIR,
    identity_extractor: Callable[[Path], Mapping[str, Any]] | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    rows = read_measurement_manifest(manifest)
    identity_extractor = identity_extractor or _default_identity_extractor(model_dir)
    latest: dict[str, Mapping[str, Any]] = {}
    latest_by_sha256: dict[str, Mapping[str, Any]] = {}
    latest_by_path: dict[str, Mapping[str, Any]] = {}
    ordered_reports = sorted(
        report_paths,
        key=lambda path: (
            path.stat().st_mtime if path.is_file() else float("-inf"),
            str(path),
        ),
    )
    for report_path in ordered_reports:
        value = json.loads(report_path.read_text(encoding="utf-8-sig"))
        if not isinstance(value, list):
            continue
        for item in value:
            if isinstance(item, Mapping) and item.get("name"):
                latest[str(item["name"])] = item
                sha256 = str(item.get("sha256") or "")
                if sha256:
                    latest_by_sha256[sha256] = item
                path = str(item.get("path") or "")
                if path:
                    latest_by_path[path] = item

    anchor_cache: dict[str, list[float]] = {}
    seeded: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    for index, row in enumerate(rows, 1):
        name = row["name"]
        candidate_path = Path(row["path"]).resolve()
        anchor_path = Path(row["identity_reference"]).resolve()
        candidate_sha256 = (
            _sha256(candidate_path) if candidate_path.is_file() else ""
        )
        previous = (
            latest.get(name)
            or latest_by_sha256.get(candidate_sha256)
            or latest_by_path.get(str(candidate_path))
        )
        reason = ""
        if previous is None:
            reason = "no prior measurement"
        elif not candidate_path.is_file():
            reason = "candidate is missing"
        elif str(previous.get("base_name") or "") != row["base_name"]:
            reason = "base changed"
        elif str(previous.get("role_id") or "") != row["role_id"]:
            reason = "role changed"
        elif int(previous.get("face_count") or 0) != 1:
            reason = "prior measurement is not single-face"
        elif not previous.get("embedding"):
            reason = "prior embedding is missing"
        elif not isinstance(previous.get("style_metrics"), Mapping):
            reason = "prior style metrics are missing"
        elif str(previous.get("sha256") or "") != candidate_sha256:
            reason = "candidate hash changed"
        if reason:
            skipped.append({"name": name, "reason": reason})
            continue
        anchor_key = str(anchor_path)
        identity_error: str | None = None
        try:
            if anchor_key not in anchor_cache:
                anchor = identity_extractor(anchor_path)
                anchor_cache[anchor_key] = [
                    float(value) for value in anchor.get("embedding", [])
                ]
            candidate_embedding = [
                float(value) for value in previous.get("embedding", [])
            ]
            identity_similarity = (
                round(_cosine(anchor_cache[anchor_key], candidate_embedding), 6)
                if anchor_cache[anchor_key] and candidate_embedding
                else None
            )
        except Exception as error:
            identity_error = str(error)
            identity_similarity = None
            candidate_embedding = [
                float(value) for value in previous.get("embedding", [])
            ]
        record = {
            "name": name,
            "base_name": row["base_name"],
            "role_id": row["role_id"],
            "path": str(candidate_path),
            "identity_reference": str(anchor_path),
            "origin": row.get("origin", ""),
            "sha256": str(previous["sha256"]),
            "face_count": 1,
            "detection_score": float(previous.get("detection_score") or 0.0),
            "face_area": int(previous.get("face_area") or 0),
            "identity_similarity": identity_similarity,
            "identity_error": identity_error,
            "embedding": candidate_embedding,
            "style_metrics": dict(previous["style_metrics"]),
        }
        seeded.append(record)
        if progress is not None and (
            len(seeded) % 100 == 0 or len(seeded) == len(rows)
        ):
            progress(f"{len(seeded)}/{len(rows)} seedable measurements prepared")

    state_file.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{state_file.name}.",
        suffix=".tmp",
        dir=state_file.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            for record in seeded:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, state_file)
    finally:
        temporary.unlink(missing_ok=True)
    return {
        "schema_version": 1,
        "row_count": len(rows),
        "seeded_count": len(seeded),
        "needs_measurement_count": len(skipped),
        "state_file": str(state_file.resolve()),
        "skipped": skipped,
    }


def measure_manifest(
    manifest: Path,
    *,
    output: Path,
    state_file: Path,
    model_dir: Path = DEFAULT_MODEL_DIR,
    identity_extractor: Callable[[Path], Mapping[str, Any]] | None = None,
    style_reader: Callable[[Path], Mapping[str, Any]] | None = None,
    detector_score: float = DEFAULT_DETECTOR_SCORE,
    seed_reports: Sequence[Path] = (),
    progress: Callable[[str], None] | None = None,
) -> list[dict[str, Any]]:
    rows = read_measurement_manifest(manifest)
    identity_extractor = identity_extractor or _default_identity_extractor(
        model_dir,
        detector_score=detector_score,
    )
    style_reader = style_reader or _default_style_reader()
    if seed_reports:
        seed_report = seed_measurement_state(
            manifest,
            report_paths=seed_reports,
            state_file=state_file,
            model_dir=model_dir,
            identity_extractor=identity_extractor,
            progress=progress,
        )
        if progress is not None:
            progress(
                f"seeded {seed_report['seeded_count']} records; "
                f"{seed_report['needs_measurement_count']} need measurement"
            )
    cached_extractor: dict[str, Mapping[str, Any]] = {}

    def extract(path: Path) -> Mapping[str, Any]:
        key = str(path.resolve())
        if key not in cached_extractor:
            cached_extractor[key] = identity_extractor(path)
        return cached_extractor[key]

    records: list[dict[str, Any]] = []
    done: set[str] = set()
    if state_file.is_file():
        for line in state_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            records.append(record)
            done.add(str(record["name"]))
    state_file.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with state_file.open("a", encoding="utf-8") as handle:
        for index, row in enumerate(rows, 1):
            if row["name"] in done:
                continue
            path = Path(row["path"])
            identity_reference = Path(row["identity_reference"])
            try:
                if not path.is_file():
                    raise FileNotFoundError(f"candidate is missing: {path}")
                if not identity_reference.is_file():
                    raise FileNotFoundError(
                        f"identity reference is missing: {identity_reference}"
                    )
                record = measure_candidate(
                    path=path,
                    base_name=row["base_name"],
                    role_id=row["role_id"],
                    identity_reference=identity_reference,
                    identity_extractor=extract,
                    style_reader=style_reader,
                )
                record["name"] = row["name"]
                record["origin"] = row.get("origin", "")
            except Exception as error:
                record = {
                    "name": row["name"],
                    "base_name": row["base_name"],
                    "role_id": row["role_id"],
                    "path": str(path.resolve()),
                    "identity_reference": str(identity_reference.resolve()),
                    "origin": row.get("origin", ""),
                    "sha256": "",
                    "face_count": 0,
                    "detection_score": 0.0,
                    "face_area": 0,
                    "identity_similarity": None,
                    "embedding": [],
                    "style_metrics": {},
                    "measurement_error": str(error),
                }
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            handle.flush()
            records.append(record)
            done.add(row["name"])
            if progress is not None and (
                len(records) % 10 == 0 or len(records) == len(rows)
            ):
                elapsed = time.monotonic() - started
                progress(
                    f"{len(records)}/{len(rows)} measured; row {index}; "
                    f"elapsed {elapsed:.1f}s"
                )
    _write_json(output, records)
    return records


def _qualification_reasons(
    record: Mapping[str, Any],
    *,
    identity_floor: float,
    style_thresholds: Mapping[str, float],
    identity_optional: bool = False,
    min_face_area: int = 4096,
) -> list[str]:
    reasons: list[str] = []
    if GEOMETRIC_WARP_TOKEN in (
        f"{record.get('path') or ''}:{record.get('name') or ''}"
    ):
        reasons.append("geometric_warp_not_allowed")
    if int(record.get("face_count") or 0) != 1:
        reasons.append("face_count_not_one")
    if int(record.get("face_area") or 0) < int(min_face_area):
        reasons.append("face_area_below_floor")
    identity = record.get("identity_similarity")
    if not identity_optional:
        if identity is None:
            reasons.append("identity_unmeasurable")
        elif float(identity) < identity_floor:
            reasons.append("identity_below_floor")
    style = record.get("style_metrics")
    if not isinstance(style, Mapping):
        reasons.append("style_unmeasurable")
        return reasons
    if (
        int(style.get("width") or 0) != 1792
        or int(style.get("height") or 0) != 1024
    ):
        reasons.append("image_size_not_1792x1024")
    if float(style.get("flat_ratio", 0.0)) < float(
        style_thresholds["min_flat_ratio"]
    ):
        reasons.append("flat_ratio_below_floor")
    if float(style.get("edge_density", float("inf"))) > float(
        style_thresholds["max_edge_density"]
    ):
        reasons.append("edge_density_above_ceiling")
    if int(style.get("palette_80", 10**9)) > int(
        style_thresholds["max_palette_80"]
    ):
        reasons.append("palette_80_above_ceiling")
    return reasons


def select_measured_candidates(
    measurements: Sequence[Mapping[str, Any]],
    *,
    expected_bases: Sequence[str] = (),
    identity_optional_bases: Sequence[str] = (),
    identity_floor: float = DEFAULT_IDENTITY_FLOOR,
    style_thresholds: Mapping[str, float] = DEFAULT_STYLE_THRESHOLDS,
    cross_threshold: float = 0.55,
    stage_threshold: float = 0.50,
    beam_width: int = 4096,
    min_face_area: int = 4096,
) -> dict[str, Any]:
    identity_optional = set(identity_optional_bases)
    names = [str(item.get("name") or "") for item in measurements]
    if any(not name for name in names) or len(set(names)) != len(names):
        raise ValueError("measurement names must be present and unique")
    selected_by_name = {
        str(item["name"]): dict(item)
        for item in measurements
    }
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    rejected: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in measurements:
        base_name = str(item.get("base_name") or "")
        role_id = str(item.get("role_id") or "")
        if not base_name or not role_id:
            raise ValueError(
                f"measurement requires base_name and role_id: {item.get('name')}"
            )
        reasons = _qualification_reasons(
            item,
            identity_floor=identity_floor,
            style_thresholds=style_thresholds,
            identity_optional=base_name in identity_optional,
            min_face_area=min_face_area,
        )
        if reasons:
            rejected[base_name].append(
                {
                    "name": str(item["name"]),
                    "reasons": reasons,
                }
            )
        else:
            grouped[base_name].append(dict(item))

    bases = sorted(set(expected_bases) | set(grouped) | set(rejected))
    unmet_bases = [base for base in bases if not grouped[base]]
    common = {
        "identity_floor": identity_floor,
        "style_thresholds": dict(style_thresholds),
        "cross_threshold": cross_threshold,
        "stage_threshold": stage_threshold,
        "qualified_counts": {
            base: len(grouped[base])
            for base in bases
        },
        "rejected": {
            base: rejected[base]
            for base in bases
            if rejected[base]
        },
        "unmet_bases": unmet_bases,
        "measurement_count": len(measurements),
        "expected_bases": bases,
        "identity_optional_bases": sorted(identity_optional),
    }
    if unmet_bases:
        return {
            **common,
            "schema_version": 1,
            "status": "blocked_no_qualified_candidate",
            "accepted": False,
            "selected_count": 0,
            "selected": {},
            "selected_pairs": [],
            "group_issues": [
                {
                    "base_name": base,
                    "issue": "all candidates failed identity/style/face gates",
                    "rejected": rejected[base],
                }
                for base in unmet_bases
            ],
            "cross_max": None,
            "cross_violations": 0,
            "stage_min": None,
        }

    candidate_groups: dict[str, list[Any]] = {}
    for base, values in grouped.items():
        candidate_groups[base] = []
        for item in values:
            candidate_groups[base].append(
                select_stage_asset_candidates.CandidateMeasurement(
                    role_id=str(item["role_id"]),
                    base_name=base,
                    name=str(item["name"]),
                    path=Path(str(item["path"])),
                    embedding=np.asarray(item["embedding"], dtype=np.float32),
                    face_count=int(item.get("face_count") or 0),
                    face_area=int(item.get("face_area") or min_face_area),
                    detection_score=float(item.get("detection_score") or 0.95),
                    issues=(),
                    sha256=str(item.get("sha256") or ""),
                )
            )
    report = select_stage_asset_candidates.select_beam(
        candidate_groups,
        [],
        cross_threshold=cross_threshold,
        stage_threshold=stage_threshold,
        beam_width=beam_width,
    )
    for base, payload in report.get("selected", {}).items():
        measured = selected_by_name[str(payload["name"])]
        payload.update(
            {
                "identity_similarity": measured.get("identity_similarity"),
                "style_metrics": measured.get("style_metrics"),
                "face_area": measured.get("face_area"),
                "detection_score": measured.get("detection_score"),
            }
        )
    report.update(common)
    report["schema_version"] = 1
    report["selected_count"] = len(report.get("selected", {}))
    report["eligible_candidate_count"] = sum(
        len(values) for values in grouped.values()
    )
    return report


def select_measured_candidates_milp(
    measurements: Sequence[Mapping[str, Any]],
    *,
    expected_bases: Sequence[str] = (),
    identity_optional_bases: Sequence[str] = (),
    identity_floor: float = DEFAULT_IDENTITY_FLOOR,
    style_thresholds: Mapping[str, float] = DEFAULT_STYLE_THRESHOLDS,
    cross_threshold: float = 0.55,
    stage_threshold: float = 0.50,
    min_face_area: int = 4096,
    time_limit: float = 120.0,
) -> dict[str, Any]:
    try:
        import numpy as np
        from scipy.optimize import Bounds, LinearConstraint, milp
        from scipy.sparse import coo_matrix
    except ImportError as error:
        raise RuntimeError("MILP selection requires numpy and scipy") from error

    identity_optional = set(identity_optional_bases)
    names = [str(item.get("name") or "") for item in measurements]
    if any(not name for name in names) or len(set(names)) != len(names):
        raise ValueError("measurement names must be present and unique")
    selected_by_name = {str(item["name"]): dict(item) for item in measurements}
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    rejected: dict[str, list[dict[str, Any]]] = defaultdict(list)
    roles_by_base: dict[str, str] = {}
    for item in measurements:
        base_name = str(item.get("base_name") or "")
        role_id = str(item.get("role_id") or "")
        if not base_name or not role_id:
            raise ValueError(
                f"measurement requires base_name and role_id: {item.get('name')}"
            )
        previous_role = roles_by_base.setdefault(base_name, role_id)
        if previous_role != role_id:
            raise ValueError(f"inconsistent role for {base_name}")
        reasons = _qualification_reasons(
            item,
            identity_floor=identity_floor,
            style_thresholds=style_thresholds,
            identity_optional=base_name in identity_optional,
            min_face_area=min_face_area,
        )
        if reasons:
            rejected[base_name].append(
                {"name": str(item["name"]), "reasons": reasons}
            )
        else:
            grouped[base_name].append(dict(item))

    bases = sorted(set(expected_bases) | set(grouped) | set(rejected))
    unmet_bases = [base for base in bases if not grouped[base]]
    common = {
        "identity_floor": identity_floor,
        "style_thresholds": dict(style_thresholds),
        "cross_threshold": cross_threshold,
        "stage_threshold": stage_threshold,
        "qualified_counts": {base: len(grouped[base]) for base in bases},
        "rejected": {
            base: rejected[base]
            for base in bases
            if rejected[base]
        },
        "unmet_bases": unmet_bases,
        "measurement_count": len(measurements),
        "expected_bases": bases,
        "identity_optional_bases": sorted(identity_optional),
    }
    if unmet_bases:
        return {
            **common,
            "schema_version": 1,
            "status": "blocked_no_qualified_candidate",
            "accepted": False,
            "selected_count": 0,
            "selected": {},
            "selected_pairs": [],
            "group_issues": [
                {
                    "base_name": base,
                    "issue": "all candidates failed identity/style/face gates",
                    "rejected": rejected[base],
                }
                for base in unmet_bases
            ],
            "cross_max": None,
            "cross_violations": 0,
            "stage_min": None,
            "solver_status": None,
            "solver_message": "blocked before optimization",
            "search_complete": True,
        }

    embedding_size: int | None = None
    flattened: list[dict[str, Any]] = []
    base_indices: dict[str, list[int]] = {}
    for base in bases:
        base_indices[base] = []
        for item in grouped[base]:
            embedding = item.get("embedding")
            if not isinstance(embedding, list) or len(embedding) < 2:
                raise ValueError(f"qualified candidate has no embedding: {item['name']}")
            if embedding_size is None:
                embedding_size = len(embedding)
            elif len(embedding) != embedding_size:
                raise ValueError(f"embedding dimension mismatch: {item['name']}")
            base_indices[base].append(len(flattened))
            flattened.append(item)

    vector_count = len(flattened)
    constraint_rows: list[int] = []
    constraint_columns: list[int] = []
    constraint_values: list[float] = []
    lower: list[float] = []
    upper: list[float] = []
    for base in bases:
        row = len(lower)
        for index in base_indices[base]:
            constraint_rows.append(row)
            constraint_columns.append(index)
            constraint_values.append(1.0)
        lower.append(1.0)
        upper.append(1.0)

    matrix = np.asarray(
        [[float(value) for value in item["embedding"]] for item in flattened],
        dtype=np.float64,
    )
    norms = np.linalg.norm(matrix, axis=1)
    if np.any(norms == 0):
        raise ValueError("qualified candidate embedding has zero norm")
    matrix = matrix / norms[:, None]
    blood_cache: dict[tuple[str, str], bool] = {}
    for first_index, first_base in enumerate(bases):
        first = np.asarray(base_indices[first_base], dtype=np.int64)
        first_role = roles_by_base[first_base]
        for second_base in bases[first_index + 1 :]:
            second = np.asarray(base_indices[second_base], dtype=np.int64)
            second_role = roles_by_base[second_base]
            similarity = np.clip(matrix[first] @ matrix[second].T, -1.0, 1.0)
            if first_role == second_role:
                incompatible = similarity < stage_threshold
            else:
                key = tuple(sorted((first_role, second_role)))
                if key not in blood_cache:
                    blood_cache[key] = audit_cross_identity.is_blood_related(
                        first_role,
                        second_role,
                    )
                if blood_cache[key]:
                    continue
                incompatible = similarity > cross_threshold
            positions = np.argwhere(incompatible)
            for first_position, second_position in positions:
                row = len(lower)
                constraint_rows.extend((row, row))
                constraint_columns.extend(
                    (
                        int(first[int(first_position)]),
                        int(second[int(second_position)]),
                    )
                )
                constraint_values.extend((1.0, 1.0))
                lower.append(float("-inf"))
                upper.append(1.0)

    sparse_matrix = coo_matrix(
        (
            np.asarray(constraint_values, dtype=np.float64),
            (
                np.asarray(constraint_rows, dtype=np.int32),
                np.asarray(constraint_columns, dtype=np.int32),
            ),
        ),
        shape=(len(lower), vector_count),
    ).tocsr()
    identity_scores = np.asarray(
        [
            float(item.get("identity_similarity") or 0.0)
            for item in flattened
        ],
        dtype=np.float64,
    )
    result = milp(
        c=-identity_scores,
        integrality=np.ones(vector_count, dtype=np.uint8),
        bounds=Bounds(np.zeros(vector_count), np.ones(vector_count)),
        constraints=LinearConstraint(
            sparse_matrix,
            np.asarray(lower),
            np.asarray(upper),
        ),
        options={"time_limit": float(time_limit), "mip_rel_gap": 1.0},
    )
    solver_status = int(result.status)
    solver_message = str(result.message or "")
    if result.x is None:
        status = (
            "blocked_no_feasible_combination"
            if solver_status == 2
            else "blocked_search_incomplete"
        )
        return {
            **common,
            "schema_version": 1,
            "status": status,
            "accepted": False,
            "selected_count": 0,
            "selected": {},
            "selected_pairs": [],
            "group_issues": [],
            "cross_max": None,
            "cross_violations": 0,
            "stage_min": None,
            "eligible_candidate_count": vector_count,
            "solver_status": solver_status,
            "solver_message": solver_message,
            "constraint_count": len(lower),
            "search_complete": solver_status == 2,
        }

    selected_groups: dict[str, list[Any]] = {}
    for base in bases:
        chosen = [
            index
            for index in base_indices[base]
            if float(result.x[index]) > 0.5
        ]
        if len(chosen) != 1:
            raise ValueError(f"MILP returned {len(chosen)} selections for {base}")
        item = flattened[chosen[0]]
        selected_groups[base] = [
            select_stage_asset_candidates.CandidateMeasurement(
                role_id=str(item["role_id"]),
                base_name=base,
                name=str(item["name"]),
                path=Path(str(item["path"])),
                embedding=np.asarray(item["embedding"], dtype=np.float32),
                face_count=int(item.get("face_count") or 0),
                face_area=int(item.get("face_area") or min_face_area),
                detection_score=float(item.get("detection_score") or 0.95),
                issues=(),
                sha256=str(item.get("sha256") or ""),
            )
        ]
    report = select_stage_asset_candidates.select_beam(
        selected_groups,
        [],
        cross_threshold=cross_threshold,
        stage_threshold=stage_threshold,
        beam_width=1,
    )
    for base, payload in report.get("selected", {}).items():
        measured = selected_by_name[str(payload["name"])]
        payload.update(
            {
                "identity_similarity": measured.get("identity_similarity"),
                "style_metrics": measured.get("style_metrics"),
                "face_area": measured.get("face_area"),
                "detection_score": measured.get("detection_score"),
            }
        )
    report.update(common)
    report.update(
        {
            "schema_version": 1,
            "selected_count": len(report.get("selected", {})),
            "eligible_candidate_count": vector_count,
            "solver_status": solver_status,
            "solver_message": solver_message,
            "constraint_count": len(lower),
            "search_complete": solver_status == 0,
        }
    )
    return report


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Measure identity rebuild candidates, enforce single-face, identity, "
            "style, cross-role, and stage-continuity gates, then select jointly."
        )
    )
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--merge-manifest",
        type=Path,
        action="append",
        dest="merge_manifests",
    )
    parser.add_argument("--merge-output", type=Path)
    parser.add_argument("--state-file", type=Path)
    parser.add_argument("--selection-report", type=Path)
    parser.add_argument(
        "--seed-report",
        type=Path,
        action="append",
        dest="seed_reports",
    )
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    parser.add_argument(
        "--detector-score",
        type=float,
        default=DEFAULT_DETECTOR_SCORE,
    )
    parser.add_argument("--identity-floor", type=float, default=DEFAULT_IDENTITY_FLOOR)
    parser.add_argument(
        "--identity-optional-base",
        action="append",
        dest="identity_optional_bases",
    )
    parser.add_argument("--cross-threshold", type=float, default=0.55)
    parser.add_argument("--stage-threshold", type=float, default=0.50)
    parser.add_argument("--solver", choices=("beam", "milp"), default="beam")
    parser.add_argument("--time-limit", type=float, default=120.0)
    parser.add_argument("--beam-width", type=int, default=4096)
    parser.add_argument("--min-face-area", type=int, default=4096)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.merge_manifests:
        if args.merge_output is None:
            parser.error("--merge-output is required with --merge-manifest")
        report = merge_candidate_manifests(
            tuple(args.merge_manifests),
            output=args.merge_output,
        )
        print(json.dumps(report, ensure_ascii=False), flush=True)
        return 0
    if args.manifest is None or args.output is None:
        parser.error("--manifest and --output are required")
    state_file = args.state_file or args.output.with_suffix(".jsonl")
    records = measure_manifest(
        args.manifest,
        output=args.output,
        state_file=state_file,
        model_dir=args.model_dir,
        seed_reports=tuple(args.seed_reports or ()),
        detector_score=args.detector_score,
        progress=lambda message: print(message, flush=True),
    )
    expected_bases = sorted(
        {
            row["base_name"]
            for row in read_measurement_manifest(args.manifest)
        }
    )
    selector = (
        select_measured_candidates_milp
        if args.solver == "milp"
        else select_measured_candidates
    )
    selector_options: dict[str, Any] = {
        "expected_bases": expected_bases,
        "identity_optional_bases": tuple(args.identity_optional_bases or ()),
        "identity_floor": args.identity_floor,
        "style_thresholds": DEFAULT_STYLE_THRESHOLDS,
        "cross_threshold": args.cross_threshold,
        "stage_threshold": args.stage_threshold,
        "min_face_area": args.min_face_area,
    }
    if args.solver == "milp":
        selector_options["time_limit"] = args.time_limit
    else:
        selector_options["beam_width"] = args.beam_width
    report = selector(records, **selector_options)
    if args.selection_report is not None:
        _write_json(args.selection_report, report)
    print(
        json.dumps(
            {
                "status": report["status"],
                "selected_count": report["selected_count"],
                "unmet_bases": report["unmet_bases"],
                "cross_violations": report["cross_violations"],
                "cross_max": report["cross_max"],
                "stage_min": report["stage_min"],
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0 if report["status"] == "accepted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
