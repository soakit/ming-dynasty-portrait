from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
from PIL import Image

try:
    from scripts import identity_qa
except ImportError:  # Direct CLI execution.
    import identity_qa  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL_DIR = ROOT / "tmp" / "identity_models"
DEFAULT_MAX_CROSS_SIMILARITY = 0.55
DEFAULT_ADJACENT_STAGE_SIMILARITY = 0.60
DEFAULT_DISTANT_STAGE_SIMILARITY = 0.50
DEFAULT_DETECTOR_SCORE = 0.35


@dataclass(frozen=True)
class StageEntry:
    role_id: str
    display_name: str
    first_episode: int
    stage_id: str
    head_name: str
    stage_index: int


@dataclass(frozen=True)
class HeadMeasurement:
    entry: StageEntry
    path: Path
    embedding: np.ndarray | None
    face_count: int
    detection_score: float
    face_area: int
    issues: tuple[str, ...]


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"cannot read JSON {path}: {error}") from error
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def build_stage_entries(bible: Mapping[str, Any]) -> tuple[StageEntry, ...]:
    roles = bible.get("roles")
    if not isinstance(roles, Mapping):
        raise ValueError("character bible has no roles object")
    entries: list[StageEntry] = []
    for role_id, role in roles.items():
        if not isinstance(role, Mapping):
            raise ValueError(f"character bible role is invalid: {role_id}")
        stages = role.get("stages")
        if not isinstance(stages, Mapping) or not stages:
            raise ValueError(f"character bible role has no stages: {role_id}")
        first_episode = int(role.get("first_episode") or 0)
        display_name = str(role.get("display_name") or role_id)
        for stage_index, stage_id in enumerate(stages):
            entries.append(
                StageEntry(
                    role_id=str(role_id),
                    display_name=display_name,
                    first_episode=first_episode,
                    stage_id=str(stage_id),
                    head_name=f"{role_id}_{stage_id}",
                    stage_index=stage_index,
                )
            )
    return tuple(entries)


def classify_cross_role_pairs(
    pair_similarities: Mapping[tuple[str, str], float],
    *,
    role_by_head: Mapping[str, str],
    max_similarity: float,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for (first, second), similarity in pair_similarities.items():
        first_role = role_by_head[first]
        second_role = role_by_head[second]
        if first_role == second_role:
            continue
        value = float(similarity)
        results.append(
            {
                "heads": [first, second],
                "roles": [first_role, second_role],
                "similarity": value,
                "threshold": max_similarity,
                "status": (
                    "accepted"
                    if value <= max_similarity + 1e-12
                    else "rejected"
                ),
            }
        )
    return sorted(
        results,
        key=lambda item: (-float(item["similarity"]), item["heads"]),
    )


def classify_stage_pairs(
    pair_similarities: Mapping[tuple[str, str], float],
    entries: Sequence[StageEntry],
    *,
    adjacent_min: float,
    distant_min: float,
) -> list[dict[str, Any]]:
    by_head = {entry.head_name: entry for entry in entries}
    results: list[dict[str, Any]] = []
    for (first, second), similarity in pair_similarities.items():
        first_entry = by_head[first]
        second_entry = by_head[second]
        if first_entry.role_id != second_entry.role_id:
            continue
        distance = abs(first_entry.stage_index - second_entry.stage_index)
        threshold = adjacent_min if distance == 1 else distant_min
        value = float(similarity)
        results.append(
            {
                "heads": [first, second],
                "role": first_entry.role_id,
                "display_name": first_entry.display_name,
                "stages": [first_entry.stage_id, second_entry.stage_id],
                "stage_distance": distance,
                "similarity": value,
                "threshold": threshold,
                "status": (
                    "accepted"
                    if value + 1e-12 >= threshold
                    else "review_required"
                ),
            }
        )
    return sorted(
        results,
        key=lambda item: (
            int(item["stage_distance"]) == 1,
            float(item["similarity"]),
            item["heads"],
        ),
    )


def evaluate_reference_ranking(
    role_id: str,
    similarities: Mapping[str, float],
) -> dict[str, Any]:
    if not similarities:
        raise ValueError("reference ranking requires at least one similarity")
    ranked = sorted(
        ((str(key), float(value)) for key, value in similarities.items()),
        key=lambda item: (-item[1], item[0]),
    )
    best_reference, best_similarity = ranked[0]
    target_similarity = similarities.get(role_id)
    if target_similarity is None:
        raise ValueError(f"reference ranking has no target role: {role_id}")
    second_similarity = next(
        (
            value
            for key, value in ranked
            if key != role_id
        ),
        None,
    )
    margin = (
        float(target_similarity) - float(second_similarity)
        if second_similarity is not None
        else math.inf
    )
    accepted = best_reference == role_id and margin >= 0
    return {
        "role": role_id,
        "status": "accepted" if accepted else "review_required",
        "target_similarity": float(target_similarity),
        "best_reference": best_reference,
        "best_similarity": best_similarity,
        "margin": margin,
        "ranking": [
            {"role": key, "similarity": value}
            for key, value in ranked
        ],
    }


def classify_audit_status(
    *,
    missing_heads: Sequence[str],
    detection_issues: Sequence[Mapping[str, Any]],
    cross_role_violations: Sequence[Mapping[str, Any]],
    stage_issues: Sequence[Mapping[str, Any]],
    reference_issues: Sequence[Mapping[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    issues: list[dict[str, Any]] = []
    for head_name in missing_heads:
        issues.append(
            {
                "code": "missing_head",
                "severity": "rejected",
                "head": head_name,
            }
        )
    for item in detection_issues:
        issues.append(
            {
                "code": "face_detection",
                "severity": "rejected",
                **dict(item),
            }
        )
    for item in cross_role_violations:
        if item.get("status") != "rejected":
            continue
        issues.append(
            {
                "code": "cross_role_similarity",
                "severity": "rejected",
                **dict(item),
            }
        )
    for item in stage_issues:
        if item.get("status") == "accepted":
            continue
        issues.append(
            {
                "code": "stage_continuity",
                "severity": "review_required",
                **dict(item),
            }
        )
    for item in reference_issues:
        if item.get("status") == "accepted":
            continue
        issues.append(
            {
                "code": "reference_ranking",
                "severity": "review_required",
                **dict(item),
            }
        )
    if any(issue["severity"] == "rejected" for issue in issues):
        return "rejected", issues
    if issues:
        return "review_required", issues
    return "accepted", []


def _reference_tier(
    role_id: str,
    role: Mapping[str, Any],
    preferred_roles: Mapping[str, Mapping[str, Any]],
) -> str:
    if role_id in preferred_roles:
        return "A"
    status = str(role.get("reference_status") or "")
    reference = str(role.get("reference_file") or "").strip()
    if status in {"confirmed portrait", "verified-public-source"} and reference:
        return "B"
    if (
        status in {
            "verified-name-matched-reference",
            "contextual-reference-needs-review",
        }
        and reference
    ):
        return "C"
    if status == "unverified-source-metadata":
        return "D"
    return "E"


def load_preferred_roles(
    manifest_path: Path,
    root: Path,
) -> dict[str, dict[str, Any]]:
    value = _load_json(manifest_path)
    roles = value.get("roles")
    if not isinstance(roles, list):
        raise ValueError(f"preferred-reference manifest has no roles list: {manifest_path}")
    result: dict[str, dict[str, Any]] = {}
    for item in roles:
        if not isinstance(item, Mapping):
            continue
        role_id = str(item.get("key") or "").strip()
        local_file = str(item.get("local_file") or "").strip()
        if not role_id or not local_file:
            continue
        path = Path(local_file)
        if not path.is_absolute():
            path = root / path
        result[role_id] = {
            **dict(item),
            "path": path.resolve(),
        }
    return result


def _face_area(detection: Mapping[str, Any]) -> int:
    bbox = detection.get("bbox")
    if not isinstance(bbox, list) or len(bbox) != 4:
        return 0
    return max(
        0,
        int(round((float(bbox[2]) - float(bbox[0])) * (float(bbox[3]) - float(bbox[1])))),
    )


def select_primary_detection(detections: Sequence[Any]) -> Any:
    if not detections:
        raise identity_qa.IdentityQaError("YuNet found no qualifying face")
    return max(
        detections,
        key=lambda detection: (
            identity_qa._detection_bbox_area(detection),
            float(detection.score),
        ),
    )


def _extract_measurement(
    image: Path | Image.Image,
    *,
    model_dir: Path,
    detector: Any,
    recognizer: Any,
    detector_score: float,
) -> tuple[np.ndarray, dict[str, Any]]:
    del model_dir  # Sessions are supplied by the caller.
    owns_image = not isinstance(image, Image.Image)
    source = Image.open(image) if owns_image else image
    aligned: Image.Image | None = None
    try:
        source.load()
        detections = identity_qa.detect_faces(
            source,
            detector,
            score_threshold=float(detector_score),
            min_face_pixels=48,
        )
        primary = select_primary_detection(detections)
        aligned = identity_qa.align_face(source, primary.landmarks)
        embedding = np.asarray(
            identity_qa._sface_embedding(aligned, recognizer),
            dtype=np.float32,
        )
        metadata = {
            "face_count": len(detections),
            "detection": {
                "score": float(primary.score),
                "bbox": list(primary.bbox),
            },
        }
        return embedding, metadata
    finally:
        if aligned is not None and aligned is not source:
            aligned.close()
        if owns_image:
            source.close()


def _load_face_sessions(
    model_dir: Path,
) -> tuple[Any, Any]:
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


def audit_heads(
    *,
    heads_dir: Path,
    bible_path: Path,
    preferred_manifest: Path,
    model_dir: Path,
    max_cross_similarity: float = DEFAULT_MAX_CROSS_SIMILARITY,
    adjacent_stage_similarity: float = DEFAULT_ADJACENT_STAGE_SIMILARITY,
    distant_stage_similarity: float = DEFAULT_DISTANT_STAGE_SIMILARITY,
    detector_score: float = DEFAULT_DETECTOR_SCORE,
) -> dict[str, Any]:
    bible = _load_json(bible_path)
    entries = build_stage_entries(bible)
    roles = bible["roles"]
    preferred = load_preferred_roles(preferred_manifest, ROOT)
    detector, recognizer = _load_face_sessions(model_dir)

    measurements: dict[str, HeadMeasurement] = {}
    missing_heads: list[str] = []
    detection_issues: list[dict[str, Any]] = []
    for entry in entries:
        path = heads_dir / f"{entry.head_name}.png"
        if not path.is_file():
            missing_heads.append(entry.head_name)
            continue
        try:
            embedding, extracted = _extract_measurement(
                path,
                model_dir=model_dir,
                detector=detector,
                recognizer=recognizer,
                detector_score=detector_score,
            )
            detection = extracted["detection"]
            issue_list = list(extracted.get("issues") or [])
            measurement = HeadMeasurement(
                entry=entry,
                path=path,
                embedding=np.asarray(embedding, dtype=np.float32),
                face_count=int(extracted["face_count"]),
                detection_score=float(detection["score"]),
                face_area=_face_area(detection),
                issues=tuple(str(issue) for issue in issue_list),
            )
        except (OSError, ValueError, identity_qa.IdentityQaError) as error:
            detection_issues.append(
                {
                    "head": entry.head_name,
                    "role": entry.role_id,
                    "path": str(path),
                    "error": str(error),
                }
            )
            continue
        measurements[entry.head_name] = measurement
        if measurement.face_count != 1 or measurement.issues:
            detection_issues.append(
                {
                    "head": entry.head_name,
                    "role": entry.role_id,
                    "path": str(path),
                    "face_count": measurement.face_count,
                    "issues": list(measurement.issues),
                }
            )

    pair_similarities: dict[tuple[str, str], float] = {}
    measured_names = sorted(measurements)
    for index, first in enumerate(measured_names):
        first_embedding = measurements[first].embedding
        if first_embedding is None:
            continue
        for second in measured_names[index + 1 :]:
            second_embedding = measurements[second].embedding
            if second_embedding is None:
                continue
            pair_similarities[(first, second)] = float(
                identity_qa.cosine_similarity(first_embedding, second_embedding)
            )

    role_by_head = {
        name: measurement.entry.role_id
        for name, measurement in measurements.items()
    }
    cross_role_pairs = classify_cross_role_pairs(
        pair_similarities,
        role_by_head=role_by_head,
        max_similarity=max_cross_similarity,
    )
    cross_role_violations = [
        item for item in cross_role_pairs if item["status"] == "rejected"
    ]
    stage_pairs = classify_stage_pairs(
        pair_similarities,
        entries,
        adjacent_min=adjacent_stage_similarity,
        distant_min=distant_stage_similarity,
    )
    stage_issues = [
        item for item in stage_pairs if item["status"] != "accepted"
    ]

    reference_embeddings: dict[str, np.ndarray] = {}
    reference_details: dict[str, dict[str, Any]] = {}
    for role_id, reference in preferred.items():
        path = Path(reference["path"])
        if not path.is_file():
            reference_details[role_id] = {
                "tier": "A",
                "path": str(path),
                "status": "missing",
            }
            continue
        try:
            embedding, extracted = _extract_measurement(
                path,
                model_dir=model_dir,
                detector=detector,
                recognizer=recognizer,
                detector_score=detector_score,
            )
            reference_embeddings[role_id] = np.asarray(embedding, dtype=np.float32)
            reference_details[role_id] = {
                "tier": "A",
                "path": str(path),
                "face_count": int(extracted["face_count"]),
                "detection": extracted["detection"],
                "issues": list(extracted.get("issues") or []),
            }
        except (OSError, ValueError, identity_qa.IdentityQaError) as error:
            reference_details[role_id] = {
                "tier": "A",
                "path": str(path),
                "status": "invalid",
                "error": str(error),
            }

    reference_rankings: dict[str, Any] = {}
    reference_issues: list[dict[str, Any]] = []
    for entry in entries:
        if entry.role_id not in reference_embeddings:
            continue
        measurement = measurements.get(entry.head_name)
        if measurement is None or measurement.embedding is None:
            continue
        scores = {
            reference_role: float(
                identity_qa.cosine_similarity(
                    measurement.embedding,
                    reference_embedding,
                )
            )
            for reference_role, reference_embedding in reference_embeddings.items()
        }
        ranking = evaluate_reference_ranking(entry.role_id, scores)
        reference_rankings[entry.head_name] = ranking
        if ranking["status"] != "accepted":
            reference_issues.append(
                {
                    **ranking,
                    "head": entry.head_name,
                    "display_name": entry.display_name,
                }
            )

    reference_tiers = {
        role_id: _reference_tier(role_id, role, preferred)
        for role_id, role in roles.items()
    }
    reference_counts = {
        tier: sum(1 for value in reference_tiers.values() if value == tier)
        for tier in "ABCDE"
    }
    status, issues = classify_audit_status(
        missing_heads=missing_heads,
        detection_issues=detection_issues,
        cross_role_violations=cross_role_violations,
        stage_issues=stage_issues,
        reference_issues=reference_issues,
    )
    top_cross = cross_role_pairs[:30]
    top_same = sorted(
        stage_pairs,
        key=lambda item: (int(item["stage_distance"]) != 1, float(item["similarity"])),
    )[:30]
    return {
        "schema_version": 1,
        "status": status,
        "scope": {
            "bible": str(bible_path),
            "heads_dir": str(heads_dir),
            "preferred_manifest": str(preferred_manifest),
            "role_count": len(roles),
            "expected_head_count": len(entries),
            "measured_head_count": len(measurements),
        },
        "thresholds": {
            "max_cross_role_similarity": max_cross_similarity,
            "adjacent_stage_similarity_min": adjacent_stage_similarity,
            "distant_stage_similarity_min": distant_stage_similarity,
            "detector_score_min": detector_score,
        },
        "reference_tiers": reference_tiers,
        "reference_counts": reference_counts,
        "reference_details": reference_details,
        "missing_heads": missing_heads,
        "detection_issues": detection_issues,
        "cross_role_violations": cross_role_violations,
        "stage_continuity_issues": stage_issues,
        "reference_ranking_issues": reference_issues,
        "top_cross_role_pairs": top_cross,
        "top_stage_pairs": top_same,
        "issues": issues,
        "measurements": {
            name: {
                "role_id": measurement.entry.role_id,
                "display_name": measurement.entry.display_name,
                "first_episode": measurement.entry.first_episode,
                "stage_id": measurement.entry.stage_id,
                "path": str(measurement.path),
                "face_count": measurement.face_count,
                "detection_score": measurement.detection_score,
                "face_area": measurement.face_area,
                "issues": list(measurement.issues),
            }
            for name, measurement in sorted(measurements.items())
        },
        "reference_rankings": reference_rankings,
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


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Audit character identity heads with unified reference, "
            "stage-continuity, detection, and cross-role gates."
        )
    )
    parser.add_argument("--heads-dir", type=Path, required=True)
    parser.add_argument("--bible", type=Path, required=True)
    parser.add_argument(
        "--preferred-manifest",
        type=Path,
        default=ROOT / "character_refs" / "preferred_refs" / "_manifest.json",
    )
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--max-cross-similarity",
        type=float,
        default=DEFAULT_MAX_CROSS_SIMILARITY,
    )
    parser.add_argument(
        "--adjacent-stage-similarity",
        type=float,
        default=DEFAULT_ADJACENT_STAGE_SIMILARITY,
    )
    parser.add_argument(
        "--distant-stage-similarity",
        type=float,
        default=DEFAULT_DISTANT_STAGE_SIMILARITY,
    )
    parser.add_argument(
        "--detector-score",
        type=float,
        default=DEFAULT_DETECTOR_SCORE,
    )
    args = parser.parse_args(argv)
    try:
        report = audit_heads(
            heads_dir=args.heads_dir,
            bible_path=args.bible,
            preferred_manifest=args.preferred_manifest,
            model_dir=args.model_dir,
            max_cross_similarity=args.max_cross_similarity,
            adjacent_stage_similarity=args.adjacent_stage_similarity,
            distant_stage_similarity=args.distant_stage_similarity,
            detector_score=args.detector_score,
        )
        _atomic_json(args.output, report)
    except (OSError, ValueError, identity_qa.IdentityQaError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "status": report["status"],
                "roles": report["scope"]["role_count"],
                "expected_heads": report["scope"]["expected_head_count"],
                "measured_heads": report["scope"]["measured_head_count"],
                "missing_heads": len(report["missing_heads"]),
                "detection_issues": len(report["detection_issues"]),
                "cross_role_violations": len(report["cross_role_violations"]),
                "stage_issues": len(report["stage_continuity_issues"]),
                "reference_issues": len(report["reference_ranking_issues"]),
                "output": str(args.output),
            },
            ensure_ascii=False,
        )
    )
    return 0 if report["status"] == "accepted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
