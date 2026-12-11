from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from PIL import Image

try:
    from scripts import head_review_app, identity_qa
except ImportError:
    import head_review_app  # type: ignore[no-redef]
    import identity_qa  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path("review/head_review/candidate_quality.json")
DEFAULT_REPORT = Path("review/head_review/candidate_quality_report.json")
DEFAULT_QUARANTINE = Path("review/head_review/rejected_candidates")
DEFAULT_MODEL_DIR = ROOT / "tmp" / "identity_models"

IDENTITY_FLOOR = 0.191077
TRUSTED_IDENTITY_REFERENCE_STATUSES = {
    "confirmed portrait",
    "verified-name-matched-reference",
}
STYLE_THRESHOLDS = {
    "min_flat_ratio": 0.6125,
    "max_edge_density": 0.0833,
    "max_palette_80": 20,
}
MIN_FACE_AREA = 4096
MIN_FACE_PIXELS = 64
EXPECTED_SIZE = (1792, 1024)
FORMAT_PROFILES = {
    "head": {
        "expected_size": EXPECTED_SIZE,
        "min_face_area": MIN_FACE_AREA,
        "style_thresholds": dict(STYLE_THRESHOLDS),
    },
    "figure": {
        "expected_size": (736, 1312),
        "min_face_area": 0,
        "style_thresholds": {
            "min_flat_ratio": 0.52,
            "max_edge_density": 0.09,
            "max_palette_80": 20,
        },
    },
}

SCORE_WEIGHTS = {
    "identity": 0.45,
    "style": 0.40,
    "face": 0.15,
}
STYLE_ONLY_WEIGHTS = {
    "style": 0.60,
    "face": 0.40,
}
QUALITY_VERSION = 5
GEOMETRIC_WARP_TOKEN = "__warp_"
STYLE_ALIGNMENT_SCALES = {
    "flat_ratio": 0.18,
    "edge_density": 0.035,
    "palette_80": 10.0,
}


def _read_json(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _write_json_atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        newline="\n",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        temporary = Path(handle.name)
    os.replace(temporary, path)


def _normalized_path(value: object) -> str:
    text = str(value or "").replace("\\", "/").strip()
    return text.casefold()


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return min(high, max(low, value))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _iter_measurement_records(value: Any) -> Iterable[Mapping[str, Any]]:
    if isinstance(value, list):
        for item in value:
            yield from _iter_measurement_records(item)
        return
    if not isinstance(value, Mapping):
        return
    if (
        isinstance(value.get("path"), str)
        and (
            isinstance(value.get("style_metrics"), Mapping)
            or "identity_similarity" in value
            or "face_count" in value
        )
    ):
        yield value
    for key in (
        "candidates",
        "style_candidates",
        "identity",
        "results",
        "records",
        "measurements",
        "selected",
        "rejected",
    ):
        nested = value.get(key)
        if isinstance(nested, (Mapping, list)):
            yield from _iter_measurement_records(nested)


def load_measurement_index(root: Path = ROOT) -> dict[str, Mapping[str, Any]]:
    root = root.resolve()
    index: dict[str, Mapping[str, Any]] = {}
    files = sorted(
        path
        for path in (root / "productions").rglob("*")
        if path.is_file()
        and path.suffix.lower() in {".json", ".jsonl"}
        and "measurement" in path.name.lower()
        and path.stat().st_size <= 20_000_000
    )
    for path in files:
        try:
            if path.suffix.lower() == ".jsonl":
                values = []
                with path.open(encoding="utf-8-sig") as handle:
                    for line in handle:
                        if not line.strip():
                            continue
                        try:
                            values.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue
                payload: Any = values
            else:
                payload = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        for record in _iter_measurement_records(payload):
            sha256 = str(record.get("sha256") or "")
            if sha256:
                index.setdefault(sha256, record)
            normalized = _normalized_path(record.get("path"))
            if normalized:
                index.setdefault(normalized, record)
    return index


def _reference_candidates(
    root: Path,
    *,
    role: Mapping[str, Any],
    stage: Mapping[str, Any],
    existing: Mapping[str, Any] | None,
) -> list[Path]:
    values: list[str] = []
    if existing is not None:
        values.extend(
            [
                str(existing.get("identity_reference") or ""),
                str(existing.get("finalized_path") or ""),
                str(existing.get("source_path") or ""),
            ]
        )
    base_name = str(stage.get("base_name") or "")
    values.extend(
        [
            f"productions/609_style_heads_1_608_20261207/masters_1344x768/{base_name}.png",
            f"assets/character_heads/{base_name}.png",
        ]
    )
    reference = role.get("reference")
    if (
        isinstance(reference, Mapping)
        and reference.get("kind") == "image"
        and str(reference.get("status") or "")
        in TRUSTED_IDENTITY_REFERENCE_STATUSES
    ):
        values.append(str(reference.get("relative_path") or ""))
    result: list[Path] = []
    seen: set[str] = set()
    for value in values:
        if not value:
            continue
        path = Path(value)
        if not path.is_absolute():
            path = root / path
        path = path.resolve()
        key = _normalized_path(path)
        if key in seen or not path.is_file():
            continue
        seen.add(key)
        result.append(path)
    return result


def _collect_review_jobs(root: Path) -> list[dict[str, Any]]:
    try:
        from scripts.audit_609_style_head_refinement import compute_style_metrics
    except ImportError:
        from audit_609_style_head_refinement import compute_style_metrics  # type: ignore[no-redef]

    data = head_review_app.build_review_data(root, strict_delivery=False)
    jobs: list[dict[str, Any]] = []
    seen: set[str] = set()
    style_reference_cache: dict[str, dict[str, Any] | None] = {}
    for role in data.get("roles", []):
        for stage in role.get("stages", []):
            for kind, asset in stage.get("assets", {}).items():
                if kind not in FORMAT_PROFILES or not isinstance(asset, Mapping):
                    continue
                for candidate in asset.get("candidates", []):
                    relative_path = _normalized_path(candidate.get("relative_path"))
                    key = f"{kind}:{relative_path}:{candidate.get('sha256')}"
                    if key in seen:
                        continue
                    seen.add(key)
                    reference_paths = [
                        str(path)
                        for path in _reference_candidates(
                            root,
                            role=role,
                            stage=stage,
                            existing=(
                                asset.get("finalization")
                                if isinstance(asset.get("finalization"), Mapping)
                                else None
                            ),
                        )
                    ]
                    style_reference_metrics = None
                    if kind == "head" and reference_paths:
                        finalization = asset.get("finalization")
                        finalized_path = (
                            str(finalization.get("finalized_path") or "")
                            if isinstance(finalization, Mapping)
                            else ""
                        )
                        reference_text = _style_reference_path(
                            root,
                            base_name=str(stage.get("base_name") or ""),
                            finalized_path=finalized_path,
                        )
                        if reference_text:
                            reference_key = _normalized_path(reference_text)
                            if reference_key not in style_reference_cache:
                                try:
                                    style_reference_cache[reference_key] = (
                                        compute_style_metrics(Path(reference_text))
                                    )
                                except Exception:
                                    style_reference_cache[reference_key] = None
                            style_reference_metrics = style_reference_cache[reference_key]
                    jobs.append(
                        {
                            "candidate_id": candidate.get("id"),
                            "sha256": candidate.get("sha256"),
                            "relative_path": candidate.get("relative_path"),
                            "kind": kind,
                            "role_id": role.get("role_id"),
                            "base_name": stage.get("base_name"),
                            "stage_id": stage.get("stage_id"),
                            "library_id": role.get("library_id"),
                            "stage_finalization": asset.get("finalization"),
                            "reference_paths": reference_paths,
                            "style_reference_metrics": style_reference_metrics,
                        }
                    )
    return jobs


def _style_reference_path(
    root: Path,
    *,
    base_name: str,
    finalized_path: str = "",
) -> str:
    candidates = [
        finalized_path,
        (
            f"productions/609_882_head_style_postpass_20261207/"
            f"heads_style_balanced_final_1792x1024/{base_name}.png"
        ),
        (
            f"productions/609_style_heads_1_608_20261207/"
            f"heads_final_1792x1024/{base_name}.png"
        ),
        "assets/style/609_final_style_board_no_face.png",
    ]
    for value in candidates:
        if not value:
            continue
        path = Path(value)
        if not path.is_absolute():
            path = root / path
        if path.is_file():
            return str(path.resolve())
    return ""


def _style_alignment(
    metrics: Mapping[str, Any],
    reference: Mapping[str, Any],
) -> float:
    deltas = []
    for key, scale in STYLE_ALIGNMENT_SCALES.items():
        candidate_value = float(metrics.get(key) or 0.0)
        reference_value = float(reference.get(key) or 0.0)
        deltas.append(abs(candidate_value - reference_value) / scale)
    distance = math.sqrt(sum(value * value for value in deltas) / len(deltas))
    return round(_clamp(1.0 - distance / 1.5), 6)


def _quality_payload(
    *,
    kind: str,
    face_count: int,
    detection_score: float,
    face_area: int,
    identity_similarity: float | None,
    identity_reference: str,
    style_metrics: Mapping[str, Any],
    face_measured: bool = True,
    identity_required: bool = False,
    style_reference_metrics: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    profile = FORMAT_PROFILES.get(kind)
    if profile is None:
        raise ValueError(f"unsupported candidate kind: {kind}")
    expected_size = profile["expected_size"]
    style_thresholds = profile["style_thresholds"]
    width = int(style_metrics.get("width") or 0)
    height = int(style_metrics.get("height") or 0)
    flat_ratio = float(style_metrics.get("flat_ratio") or 0.0)
    edge_density = float(style_metrics.get("edge_density") or 1.0)
    palette_80 = int(style_metrics.get("palette_80") or 10**9)

    flat_score = _clamp((flat_ratio - 0.45) / 0.35)
    edge_score = _clamp((0.12 - edge_density) / 0.10)
    palette_score = _clamp((24 - palette_80) / 20)
    style_score = 100 * (
        flat_score * 0.40 + edge_score * 0.35 + palette_score * 0.25
    )
    style_alignment: float | None = None
    if style_reference_metrics is not None:
        style_alignment = _style_alignment(style_metrics, style_reference_metrics)
        style_score = style_score * 0.70 + style_alignment * 100 * 0.30

    if face_measured:
        detection_score = _clamp(float(detection_score))
        area_score = _clamp(float(face_area) / 16_000)
        face_score: float | None = 100 * (
            detection_score * 0.75 + area_score * 0.25
        )
    else:
        face_score = None

    identity_score = (
        None
        if identity_similarity is None
        else 100 * _clamp(float(identity_similarity) / 0.80)
    )
    if identity_score is None and face_score is None:
        total = style_score
        score_basis = "style_only"
    elif face_score is None:
        total = style_score
        score_basis = "measurement_incomplete"
    elif identity_score is None:
        total = (
            style_score * STYLE_ONLY_WEIGHTS["style"]
            + face_score * STYLE_ONLY_WEIGHTS["face"]
        )
        score_basis = "style_face"
    else:
        total = (
            identity_score * SCORE_WEIGHTS["identity"]
            + style_score * SCORE_WEIGHTS["style"]
            + face_score * SCORE_WEIGHTS["face"]
        )
        score_basis = "identity_style_face"

    hard_failures: list[str] = []
    warnings: list[str] = []
    if face_measured and face_count != 1:
        hard_failures.append("face_count_not_one")
    if face_measured and face_area < int(profile["min_face_area"]):
        hard_failures.append("face_area_below_floor")
    if identity_required and not face_measured:
        hard_failures.append("face_unmeasurable")
    if identity_required and identity_similarity is None:
        hard_failures.append("identity_unmeasurable")
    if (width, height) != expected_size:
        expected_label = "x".join(str(value) for value in expected_size)
        warnings.append(f"image_size_not_{expected_label}")
    style_failures: list[str] = []
    if identity_similarity is not None and identity_similarity < IDENTITY_FLOOR:
        hard_failures.append("identity_below_positive_floor")
    if flat_ratio < style_thresholds["min_flat_ratio"]:
        style_failures.append("flat_ratio_below_positive_floor")
    if edge_density > style_thresholds["max_edge_density"]:
        style_failures.append("edge_density_above_positive_ceiling")
    if palette_80 > style_thresholds["max_palette_80"]:
        style_failures.append("palette_80_above_positive_ceiling")
    style_outside_envelope = (
        style_alignment is not None and style_alignment < 0.25
    )
    if style_outside_envelope:
        style_failures.append("style_outside_positive_envelope")
    hard_failures.extend(style_failures)
    severe_style_failure = (
        flat_ratio < style_thresholds["min_flat_ratio"] * 0.85
        or edge_density > style_thresholds["max_edge_density"] * 1.45
        or palette_80 > style_thresholds["max_palette_80"] * 1.6
    )
    disqualifying_failures = [
        reason
        for reason in hard_failures
        if reason
        in {
            "face_count_not_one",
            "face_area_below_floor",
            "identity_below_positive_floor",
        }
    ]
    for reason in ("face_unmeasurable", "identity_unmeasurable"):
        if reason in hard_failures:
            disqualifying_failures.append(reason)
    if severe_style_failure or len(style_failures) >= 2:
        disqualifying_failures.extend(style_failures)
    if (
        style_outside_envelope
        and "style_outside_positive_envelope" not in disqualifying_failures
    ):
        disqualifying_failures.append("style_outside_positive_envelope")

    if "face_unmeasurable" in disqualifying_failures or (
        "identity_unmeasurable" in disqualifying_failures
    ):
        total = 0.0
        score_basis = "measurement_incomplete"
    elif style_outside_envelope:
        total = min(float(total), 44.9)

    score = round(float(total), 1)
    if disqualifying_failures:
        grade = "reject"
    elif score >= 75:
        grade = "excellent"
    elif score >= 60:
        grade = "good"
    elif score >= 45:
        grade = "review"
    else:
        grade = "weak"
    return {
        "score": score,
        "grade": grade,
        "score_basis": score_basis,
        "kind": kind,
        "components": {
            "identity": None if identity_score is None else round(identity_score, 1),
            "style": round(style_score, 1),
            "face": None if face_score is None else round(face_score, 1),
        },
        "measurements": {
            "face_count": face_count,
            "detection_score": (
                round(float(detection_score), 4) if face_measured else None
            ),
            "face_area": face_area if face_measured else None,
            "face_measured": face_measured,
            "identity_similarity": (
                None
                if identity_similarity is None
                else round(float(identity_similarity), 6)
            ),
            "identity_reference": identity_reference,
            "width": width,
            "height": height,
            "flat_ratio": flat_ratio,
            "edge_density": edge_density,
            "palette_80": palette_80,
            "style_alignment": style_alignment,
        },
        "hard_failures": hard_failures,
        "warnings": warnings,
        "disqualifying_failures": disqualifying_failures,
        "quality_version": QUALITY_VERSION,
    }


def _apply_geometric_warp_gate(
    quality: Mapping[str, Any],
    relative_path: str,
) -> dict[str, Any]:
    result = dict(quality)
    if GEOMETRIC_WARP_TOKEN not in _normalized_path(relative_path):
        return result
    hard_failures = list(result.get("hard_failures") or [])
    disqualifying_failures = list(result.get("disqualifying_failures") or [])
    if "geometric_warp_not_allowed" not in hard_failures:
        hard_failures.append("geometric_warp_not_allowed")
    if "geometric_warp_not_allowed" not in disqualifying_failures:
        disqualifying_failures.append("geometric_warp_not_allowed")
    result.update(
        {
            "score": 0.0,
            "grade": "reject",
            "hard_failures": hard_failures,
            "disqualifying_failures": disqualifying_failures,
        }
    )
    return result


def _load_face_tools(model_dir: Path):
    import cv2

    cv2.setNumThreads(1)
    for spec in (identity_qa.YUNET, identity_qa.SFACE):
        identity_qa.ensure_model(
            model_dir / str(spec["name"]),
            url=str(spec["url"]),
            expected_bytes=int(spec["bytes"]),
            expected_sha256=str(spec["sha256"]),
        )
    detector = identity_qa._onnx_session(
        model_dir / str(identity_qa.YUNET["name"])
    )
    recognizer = identity_qa._onnx_session(
        model_dir / str(identity_qa.SFACE["name"])
    )

    def extract(path: Path) -> dict[str, Any]:
        return _extract_candidate_identity(
            path,
            detector=detector,
            recognizer=recognizer,
        )

    return extract


def _extract_candidate_identity(
    path: Path,
    *,
    detector: Any,
    recognizer: Any,
) -> dict[str, Any]:
    with Image.open(path) as source:
        source.load()
        detections = identity_qa.detect_faces(
            source,
            detector,
            score_threshold=identity_qa.IDENTITY_REVIEW_FLOOR["detector_score"],
            min_face_pixels=MIN_FACE_PIXELS,
        )
        if not detections:
            raise identity_qa.IdentityQaError(
                f"YuNet found no qualifying face in {path}"
            )
        primary = max(detections, key=identity_qa._detection_bbox_area)
        aligned = identity_qa.align_face(source, primary.landmarks)
        try:
            embedding = identity_qa._sface_embedding(aligned, recognizer)
        finally:
            aligned.close()
        return {
            "embedding": [
                float(value) for value in embedding
            ],
            "face_count": len(detections),
            "detection": {
                "score": float(primary.score),
                "bbox": list(primary.bbox),
            },
        }


def _cosine(first: Sequence[float], second: Sequence[float]) -> float:
    if len(first) != len(second) or not first:
        return 0.0
    dot = sum(float(a) * float(b) for a, b in zip(first, second))
    a_norm = math.sqrt(sum(float(value) ** 2 for value in first))
    b_norm = math.sqrt(sum(float(value) ** 2 for value in second))
    if a_norm == 0 or b_norm == 0:
        return 0.0
    return dot / (a_norm * b_norm)


def _measure_batch(
    jobs: Sequence[Mapping[str, Any]],
    root_text: str,
    model_dir_text: str,
    parallelism: int = 1,
    *,
    extractor: Callable[[Path], dict[str, Any]] | None = None,
    style_reader: Callable[[Path], dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    root = Path(root_text)
    extract = extractor or _load_face_tools(Path(model_dir_text))
    if style_reader is None:
        try:
            from scripts.audit_609_style_head_refinement import compute_style_metrics
        except ImportError:
            from audit_609_style_head_refinement import compute_style_metrics  # type: ignore[no-redef]

        style_reader = compute_style_metrics

    reference_cache: dict[str, tuple[dict[str, Any] | None, str]] = {}
    reference_style_cache: dict[str, dict[str, Any] | None] = {}

    def extract_cached(path_text: str) -> tuple[dict[str, Any] | None, str]:
        key = _normalized_path(path_text)
        cached = reference_cache.get(key)
        if cached is not None:
            return cached
        try:
            value = extract(Path(path_text))
        except Exception as error:
            value = None
            error_text = str(error)
        else:
            error_text = ""
        reference_cache[key] = (value, error_text)
        return value, error_text

    for job in jobs:
        for reference_text in job.get("reference_paths", []):
            extract_cached(str(reference_text))
        if str(job.get("kind")) == "head":
            for reference_text in job.get("reference_paths", []):
                key = _normalized_path(reference_text)
                if key in reference_style_cache:
                    continue
                path = Path(str(reference_text))
                try:
                    reference_style_cache[key] = style_reader(path)
                except Exception:
                    reference_style_cache[key] = None

    def measure_job(job: Mapping[str, Any]) -> dict[str, Any]:
        path = root / str(job["relative_path"])
        record = {**dict(job), "path": str(path.resolve())}
        try:
            candidate = extract(path)
            style_metrics = style_reader(path)
        except Exception as error:
            record.update(
                {
                    "measurement_error": str(error),
                    "quality": {
                        "score": 0.0,
                        "grade": "reject",
                        "score_basis": "unmeasurable",
                        "kind": str(job["kind"]),
                        "components": {
                            "identity": None,
                            "style": 0.0,
                            "face": 0.0,
                        },
                        "measurements": {},
                        "hard_failures": ["image_unmeasurable"],
                        "warnings": [],
                        "disqualifying_failures": ["image_unmeasurable"],
                    },
                }
            )
            return record

        kind = str(job["kind"])
        detection = candidate.get("detection")
        detection_mapping = detection if isinstance(detection, Mapping) else {}
        bbox = detection_mapping.get("bbox")
        face_area = 0
        if isinstance(bbox, Sequence) and len(bbox) == 4:
            face_area = max(
                0,
                int(
                    round(
                        (float(bbox[2]) - float(bbox[0]))
                        * (float(bbox[3]) - float(bbox[1]))
                    )
                ),
            )

        candidate_values = candidate.get("embedding")
        candidate_embedding = (
            []
            if candidate_values is None
            else [float(value) for value in candidate_values]
        )
        identity_similarity: float | None = None
        identity_reference = ""
        reference_metrics: list[dict[str, Any]] = []
        for reference_text in job.get("reference_paths", []):
            reference, error_text = extract_cached(str(reference_text))
            reference_values = (
                reference.get("embedding") if reference is not None else None
            )
            if reference_values is None or len(reference_values) == 0:
                record.setdefault("reference_errors", []).append(
                    {
                        "path": str(reference_text),
                        "error": error_text or "no_face_embedding",
                    }
                )
                continue
            similarity = round(
                _cosine(
                    candidate_embedding,
                    [float(value) for value in reference_values],
                ),
                6,
            )
            reference_metrics.append(
                {
                    "path": str(reference_text),
                    "similarity": similarity,
                }
            )
            if identity_similarity is None or similarity > identity_similarity:
                identity_similarity = similarity
                identity_reference = str(reference_text)
        if reference_metrics:
            record["identity_references"] = reference_metrics
        style_reference_metrics = job.get("style_reference_metrics")
        if kind == "head" and not isinstance(style_reference_metrics, Mapping):
            style_reference_metrics = None
            for reference_text in job.get("reference_paths", []):
                value = reference_style_cache.get(_normalized_path(reference_text))
                if value is not None:
                    style_reference_metrics = value
                    break

        record["quality"] = _quality_payload(
            kind=kind,
            face_count=int(candidate.get("face_count") or 0),
            detection_score=float(detection_mapping.get("score") or 0.0),
            face_area=face_area,
            identity_similarity=identity_similarity,
            identity_reference=identity_reference,
            style_metrics=style_metrics,
            face_measured=True,
            identity_required=bool(reference_metrics),
            style_reference_metrics=style_reference_metrics,
        )
        return record

    if parallelism <= 1 or len(jobs) <= 1:
        records: list[dict[str, Any]] = []
        for index, job in enumerate(jobs, 1):
            print(
                f"[candidate-quality] {index}/{len(jobs)} "
                f"{job.get('kind')} {job.get('relative_path')}",
                flush=True,
            )
            records.append(measure_job(job))
        return records
    with ThreadPoolExecutor(max_workers=min(parallelism, len(jobs))) as executor:
        return list(executor.map(measure_job, jobs))


def _measurement_value(
    existing: Mapping[str, Any] | None,
    key: str,
) -> Any:
    if existing is None:
        return None
    return existing.get(key)


def _quality_from_existing(
    job: Mapping[str, Any],
    existing: Mapping[str, Any],
) -> dict[str, Any] | None:
    style = existing.get("style_metrics")
    face_count = existing.get("face_count")
    if not isinstance(style, Mapping) or face_count is None:
        return None
    identity = existing.get("identity_similarity")
    identity_value = (
        float(identity)
        if isinstance(identity, (int, float)) and math.isfinite(float(identity))
        else None
    )
    if identity_value is None and job.get("reference_paths"):
        return None
    return _quality_payload(
        kind=str(job["kind"]),
        face_count=int(face_count),
        detection_score=float(existing.get("detection_score") or 0.0),
        face_area=int(existing.get("face_area") or 0),
        identity_similarity=identity_value,
        identity_reference=str(existing.get("identity_reference") or ""),
        style_metrics=style,
        face_measured=bool(existing.get("face_measured", True)),
        identity_required=bool(job.get("reference_paths")),
        style_reference_metrics=(
            job.get("style_reference_metrics")
            if isinstance(job.get("style_reference_metrics"), Mapping)
            else None
        ),
    )


def _protected_assets(root: Path) -> tuple[set[str], set[str]]:
    paths: set[str] = set()
    hashes: set[str] = set()
    finalization = _read_json(
        root / "review/head_review/state/finalizations.json",
        {"assets": {}},
    )
    for value in finalization.get("assets", {}).values():
        if not isinstance(value, Mapping):
            continue
        for key in ("source_path", "finalized_path"):
            if value.get(key):
                paths.add(_normalized_path(value[key]))
        if value.get("sha256"):
            hashes.add(str(value["sha256"]))
    approvals = _read_json(
        root / "character_refs/_release_approvals.json",
        {"approvals": []},
    )
    for value in approvals.get("approvals", []):
        if not isinstance(value, Mapping):
            continue
        if value.get("path"):
            paths.add(_normalized_path(value["path"]))
        if value.get("sha256"):
            hashes.add(str(value["sha256"]))
    return paths, hashes


def _previous_quality_index(path: Path) -> dict[str, Mapping[str, Any]]:
    value = _read_json(path, {"candidates": []})
    candidates = value.get("candidates", [])
    if not isinstance(candidates, list):
        return {}
    result: dict[str, Mapping[str, Any]] = {}
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            continue
        if candidate.get("quality_version") != QUALITY_VERSION:
            continue
        kind = str(candidate.get("kind") or "head")
        relative_path = _normalized_path(candidate.get("relative_path"))
        sha256 = str(candidate.get("sha256") or "")
        if relative_path and sha256 and isinstance(candidate.get("score"), (int, float)):
            result[f"{kind}:{relative_path}:{sha256}"] = candidate
    return result


def _is_protected(
    job: Mapping[str, Any],
    *,
    protected_paths: set[str],
    protected_hashes: set[str],
) -> bool:
    relative = _normalized_path(job.get("relative_path"))
    sha256 = str(job.get("sha256") or "")
    finalization = job.get("stage_finalization")
    if isinstance(finalization, Mapping) and finalization.get("sha256") == sha256:
        return True
    if relative in protected_paths or sha256 in protected_hashes:
        return True
    protected_markers = (
        "/assets/",
        "/finalized_heads/",
        "/finalized_figures/",
        "/selected/",
        "/heads_final_",
        "/heads_style_balanced_final_",
    )
    padded = f"/{relative}"
    return any(marker in padded for marker in protected_markers)


def _quarantine(root: Path, relative_path: str, quarantine_root: Path) -> str:
    source = (root / relative_path).resolve()
    source.relative_to(root.resolve())
    destination = (quarantine_root / relative_path).resolve()
    destination.relative_to(quarantine_root.resolve())
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        stem = destination.stem
        suffix = destination.suffix
        destination = destination.with_name(
            f"{stem}__{_sha256(source)[:12]}{suffix}"
        )
    shutil.move(str(source), str(destination))
    return destination.relative_to(root.resolve()).as_posix()


def apply_quality_report(
    root: Path = ROOT,
    *,
    report_path: Path | None = None,
    output: Path | None = None,
    quarantine_root: Path | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    report_file = (root / (report_path or DEFAULT_REPORT)).resolve()
    output_file = (root / (output or DEFAULT_OUTPUT)).resolve()
    quarantine = (root / (quarantine_root or DEFAULT_QUARANTINE)).resolve()
    report = _read_json(report_file, {})
    rows = report.get("rows")
    manifest = _read_json(output_file, {"candidates": []})
    candidates = manifest.get("candidates")
    if not isinstance(rows, list) or not isinstance(candidates, list):
        raise ValueError("quality report and manifest are required")
    removed_keys: set[str] = set()
    moved = 0
    already_quarantined = 0
    missing = 0
    for row in rows:
        if not isinstance(row, dict) or row.get("action") != "quarantine_pending":
            continue
        relative_path = str(row.get("relative_path") or "")
        source = (root / relative_path).resolve()
        source.relative_to(root)
        key = (
            f"{row.get('kind')}:"
            f"{_normalized_path(relative_path)}:"
            f"{row.get('sha256')}"
        )
        removed_keys.add(key)
        if not source.is_file():
            expected = (quarantine / relative_path).resolve()
            matches = []
            if expected.is_file():
                matches = [expected]
            elif expected.parent.is_dir():
                matches = sorted(
                    expected.parent.glob(f"{expected.stem}__*{expected.suffix}")
                )
            if matches:
                row["quarantine_path"] = matches[0].relative_to(root).as_posix()
                row["action"] = "quarantined"
                already_quarantined += 1
            else:
                row["action"] = "missing"
                row["quarantine_path"] = ""
                missing += 1
            continue
        row["quarantine_path"] = _quarantine(root, relative_path, quarantine)
        row["action"] = "quarantined"
        moved += 1
    manifest["candidates"] = [
        candidate
        for candidate in candidates
        if (
            f"{candidate.get('kind') or 'head'}:"
            f"{_normalized_path(candidate.get('relative_path'))}:"
            f"{candidate.get('sha256')}"
        )
        not in removed_keys
    ]
    report["status"] = "applied"
    report["quarantined_count"] = moved + already_quarantined
    report["quarantine_pending_count"] = 0
    report["already_quarantined_count"] = already_quarantined
    report["missing_during_apply_count"] = missing
    report["applied_at"] = datetime.now(timezone.utc).isoformat()
    report["quarantine_root"] = quarantine.relative_to(root).as_posix()
    _write_json_atomic(report_file, report)
    _write_json_atomic(output_file, manifest)
    return report


def audit_candidate_quality(
    root: Path = ROOT,
    *,
    output: Path | None = None,
    report_path: Path | None = None,
    quarantine_root: Path | None = None,
    apply: bool = False,
    workers: int = 4,
    max_candidates: int | None = None,
    job_offset: int = 0,
) -> dict[str, Any]:
    root = root.resolve()
    output_path = (root / (output or DEFAULT_OUTPUT)).resolve()
    report_output = (root / (report_path or DEFAULT_REPORT)).resolve()
    quarantine = (root / (quarantine_root or DEFAULT_QUARANTINE)).resolve()
    print("[candidate-quality] collecting current review inventory", flush=True)
    jobs = _collect_review_jobs(root)
    if job_offset > 0:
        jobs = jobs[job_offset:]
    if max_candidates is not None:
        jobs = jobs[:max_candidates]
    print(f"[candidate-quality] inventory={len(jobs)}", flush=True)
    previous_quality = _previous_quality_index(output_path)
    previous_manifest = _read_json(output_path, {"candidates": []})
    previous_candidates = previous_manifest.get("candidates", [])
    if not isinstance(previous_candidates, list):
        previous_candidates = []
    print("[candidate-quality] loading prior measurements", flush=True)
    measurement_index = load_measurement_index(root)
    unresolved: list[dict[str, Any]] = []
    evaluated: dict[str, dict[str, Any]] = {}
    reused_previous = 0
    for job in jobs:
        key = (
            f"{job.get('kind')}:"
            f"{_normalized_path(job.get('relative_path'))}:"
            f"{job.get('sha256')}"
        )
        previous = previous_quality.get(key)
        if previous is not None:
            evaluated[key] = {**job, "quality": dict(previous)}
            reused_previous += 1
            continue
        existing = measurement_index.get(str(job.get("sha256") or ""))
        if existing is None:
            existing = measurement_index.get(_normalized_path(job.get("relative_path")))
        quality = (
            _quality_from_existing(job, existing)
            if isinstance(existing, Mapping)
            else None
        )
        if quality is None:
            unresolved.append({**job, "existing": existing})
        else:
            evaluated[key] = {**job, "quality": quality}

    if unresolved:
        print(
            f"[candidate-quality] measuring {len(unresolved)} candidates",
            flush=True,
        )
        records = _measure_batch(
            [
                {key: value for key, value in job.items() if key != "existing"}
                for job in unresolved
            ],
            str(root),
            str(DEFAULT_MODEL_DIR.resolve()),
            parallelism=max(1, int(workers)),
        )
        for record in records:
            key = (
                f"{record.get('kind')}:"
                f"{_normalized_path(record.get('relative_path'))}:"
                f"{record.get('sha256')}"
            )
            evaluated[key] = record
        print("[candidate-quality] measurement complete", flush=True)

    protected_paths, protected_hashes = _protected_assets(root)
    rows: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for job in jobs:
        key = (
            f"{job.get('kind')}:"
            f"{_normalized_path(job.get('relative_path'))}:"
            f"{job.get('sha256')}"
        )
        record = evaluated[key]
        quality = _apply_geometric_warp_gate(
            record["quality"],
            str(job.get("relative_path") or ""),
        )
        protected = _is_protected(
            job,
            protected_paths=protected_paths,
            protected_hashes=protected_hashes,
        )
        disqualifying_failures = quality.get("disqualifying_failures", [])
        action = "keep"
        quarantine_path = ""
        if disqualifying_failures and not protected:
            action = "quarantine_pending" if not apply else "quarantined"
            if apply:
                source = root / str(job["relative_path"])
                if source.is_file():
                    quarantine_path = _quarantine(
                        root,
                        str(job["relative_path"]),
                        quarantine,
                    )
                    action = "quarantined"
                else:
                    action = "missing"
        elif disqualifying_failures and protected:
            action = "protected"
        row = {
            "candidate_id": job.get("candidate_id"),
            "role_id": job.get("role_id"),
            "base_name": job.get("base_name"),
            "stage_id": job.get("stage_id"),
            "library_id": job.get("library_id"),
            "kind": job.get("kind"),
            "relative_path": job.get("relative_path"),
            "sha256": job.get("sha256"),
            "protected": protected,
            "action": action,
            "quarantine_path": quarantine_path,
            "quality": quality,
        }
        rows.append(row)
        if action.startswith("quarantine"):
            rejected.append(row)

    rows.sort(
        key=lambda row: (
            str(row.get("base_name") or ""),
            str(row.get("kind") or ""),
            -float(row["quality"].get("score") or 0),
            str(row.get("relative_path") or ""),
        )
    )
    grades: dict[str, int] = {}
    reasons: dict[str, int] = {}
    for row in rows:
        quality = row["quality"]
        grades[str(quality["grade"])] = grades.get(str(quality["grade"]), 0) + 1
        for reason in quality.get("hard_failures", []):
            reasons[str(reason)] = reasons.get(str(reason), 0) + 1
    report = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "applied" if apply else "dry_run",
        "candidate_count": len(rows),
        "measured_from_existing": len(rows) - len(unresolved),
        "reused_previous_count": reused_previous,
        "measured_now": len(unresolved),
        "protected_count": sum(1 for row in rows if row["protected"]),
        "hard_rejected_count": sum(
            1 for row in rows if row["quality"].get("disqualifying_failures")
        ),
        "warning_count": sum(
            1 for row in rows if row["quality"].get("warnings")
        ),
        "quarantined_count": (
            sum(1 for row in rows if row["action"] == "quarantined")
            if apply
            else 0
        ),
        "quarantine_pending_count": (
            0
            if apply
            else sum(1 for row in rows if row["action"] == "quarantine_pending")
        ),
        "grade_counts": grades,
        "reason_counts": reasons,
        "identity_floor": IDENTITY_FLOOR,
        "format_profiles": {
            kind: {
                "expected_size": list(profile["expected_size"]),
                "min_face_area": profile["min_face_area"],
                "style_thresholds": dict(profile["style_thresholds"]),
            }
            for kind, profile in FORMAT_PROFILES.items()
        },
        "score_weights": dict(SCORE_WEIGHTS),
        "style_only_weights": dict(STYLE_ONLY_WEIGHTS),
        "quarantine_root": quarantine.relative_to(root).as_posix(),
        "rows": rows,
    }
    merged_candidates: dict[str, dict[str, Any]] = {}
    for candidate in previous_candidates:
        if not isinstance(candidate, Mapping):
            continue
        if candidate.get("quality_version") != QUALITY_VERSION:
            continue
        relative_path = _normalized_path(candidate.get("relative_path"))
        if not relative_path or not (root / relative_path).is_file():
            continue
        key = (
            f"{candidate.get('kind') or 'head'}:"
            f"{relative_path}:"
            f"{candidate.get('sha256')}"
        )
        merged_candidates[key] = dict(candidate)
    for row in rows:
        key = (
            f"{row.get('kind')}:"
            f"{_normalized_path(row.get('relative_path'))}:"
            f"{row.get('sha256')}"
        )
        if row["action"] == "quarantined":
            merged_candidates.pop(key, None)
        else:
            merged_candidates[key] = {
                "sha256": row["sha256"],
                "relative_path": row["relative_path"],
                "protected": row["protected"],
                **row["quality"],
            }
    manifest = {
        "schema_version": 1,
        "quality_version": QUALITY_VERSION,
        "generated_at": report["generated_at"],
        "identity_floor": IDENTITY_FLOOR,
        "format_profiles": {
            kind: {
                "expected_size": list(profile["expected_size"]),
                "min_face_area": profile["min_face_area"],
                "style_thresholds": dict(profile["style_thresholds"]),
            }
            for kind, profile in FORMAT_PROFILES.items()
        },
        "score_weights": dict(SCORE_WEIGHTS),
        "style_only_weights": dict(STYLE_ONLY_WEIGHTS),
        "candidates": list(merged_candidates.values()),
    }
    _write_json_atomic(report_output, report)
    _write_json_atomic(output_path, manifest)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Score and prune review candidates with auditable hard gates."
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--quarantine-root", type=Path, default=DEFAULT_QUARANTINE)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--apply-report", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--max-candidates", type=int)
    parser.add_argument("--job-offset", type=int, default=0)
    args = parser.parse_args(argv)
    if args.apply_report:
        report = apply_quality_report(
            args.root,
            output=args.output,
            report_path=args.report,
            quarantine_root=args.quarantine_root,
        )
    else:
        report = audit_candidate_quality(
            args.root,
            output=args.output,
            report_path=args.report,
            quarantine_root=args.quarantine_root,
            apply=args.apply,
            workers=args.workers,
            max_candidates=args.max_candidates,
            job_offset=args.job_offset,
        )
    print(
        json.dumps(
            {
                key: report[key]
                for key in (
                    "status",
                    "candidate_count",
                    "protected_count",
                    "hard_rejected_count",
                    "quarantined_count",
                    "quarantine_pending_count",
                    "grade_counts",
                    "reason_counts",
                )
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
