from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from PIL import Image

try:
    from scripts.audit_1_608_style_pilot import (
        _cosine,
        _file_sha256,
        _load_json,
        _summary,
        _write_contact_sheet,
        _write_json,
        classify_style_with_thresholds,
    )
except ImportError:
    from audit_1_608_style_pilot import (  # type: ignore[no-redef]
        _cosine,
        _file_sha256,
        _load_json,
        _summary,
        _write_contact_sheet,
        _write_json,
        classify_style_with_thresholds,
    )

try:
    from scripts.audit_cross_identity import is_blood_related
except ImportError:
    from audit_cross_identity import is_blood_related  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROOT = (
    ROOT / "productions" / "609_style_heads_1_608_pilot_20261207"
)
EXPECTED_SIZE = (1792, 1024)
EPISODE_RANGES = (
    ("001_074", 1, 74),
    ("075_190", 75, 190),
    ("191_338", 191, 338),
    ("339_518", 339, 518),
    ("519_608", 519, 608),
)


def _state_by_name(path: Path) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    if not path.is_file():
        return result
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        name = str(entry.get("name") or "")
        if name:
            result[name] = entry
    return result


def _default_identity_extractor() -> Callable[[Path], Mapping[str, Any]]:
    try:
        from scripts import identity_qa
    except ImportError:
        import identity_qa  # type: ignore[no-redef]

    models = ROOT / "tmp" / "identity_models"
    thresholds = identity_qa.IdentityThresholds(min_face_pixels=64)
    detector = identity_qa._onnx_session(
        models / str(identity_qa.YUNET["name"])
    )
    recognizer = identity_qa._onnx_session(
        models / str(identity_qa.SFACE["name"])
    )

    def extract(path: Path) -> Mapping[str, Any]:
        return identity_qa.extract_identity_embedding(
            path,
            models,
            thresholds,
            detector=detector,
            recognizer=recognizer,
        )

    return extract


def _default_style_reader() -> Callable[[Path], Mapping[str, Any]]:
    try:
        from scripts.audit_609_style_head_refinement import compute_style_metrics
    except ImportError:
        from audit_609_style_head_refinement import (  # type: ignore[no-redef]
            compute_style_metrics,
        )

    return compute_style_metrics


def _identity_record(
    path: Path,
    source: Path,
    *,
    identity_extractor: Callable[[Path], Mapping[str, Any]],
    source_cache: dict[str, list[float]],
) -> dict[str, Any]:
    try:
        trial = identity_extractor(path)
        embedding = [float(value) for value in trial.get("embedding", [])]
        face_count = int(trial.get("face_count") or 0)
        if not embedding:
            return {
                "face_count": face_count,
                "embedding": [],
                "identity_similarity": None,
                "identity_error": "candidate embedding is empty",
            }
        source_key = str(source)
        if source_key not in source_cache:
            baseline = identity_extractor(source)
            source_cache[source_key] = [
                float(value) for value in baseline.get("embedding", [])
            ]
        if not source_cache[source_key]:
            return {
                "face_count": face_count,
                "embedding": embedding,
                "identity_similarity": None,
                "identity_error": "source embedding is empty",
            }
        return {
            "face_count": face_count,
            "embedding": embedding,
            "identity_similarity": round(
                _cosine(source_cache[source_key], embedding),
                6,
            ),
        }
    except Exception as error:
        return {
            "face_count": 0,
            "embedding": [],
            "identity_similarity": None,
            "identity_error": str(error),
        }


def _pairwise(
    records: Sequence[Mapping[str, Any]],
    *,
    cross_threshold: float,
    stage_threshold: float,
) -> dict[str, Any]:
    embedded = [record for record in records if record.get("embedding")]
    cross_pairs: list[dict[str, Any]] = []
    blood_pairs: list[dict[str, Any]] = []
    stage_pairs: list[dict[str, Any]] = []
    for index, first in enumerate(embedded):
        for second in embedded[index + 1 :]:
            similarity = round(
                _cosine(list(first["embedding"]), list(second["embedding"])),
                6,
            )
            pair = {
                "first": first["name"],
                "second": second["name"],
                "similarity": similarity,
            }
            if first["role_id"] == second["role_id"]:
                if similarity < stage_threshold:
                    stage_pairs.append(pair)
            elif is_blood_related(str(first["role_id"]), str(second["role_id"])):
                blood_pairs.append(pair)
            elif similarity > cross_threshold:
                cross_pairs.append(pair)
    return {
        "cross_role_violation_count": len(cross_pairs),
        "cross_role_violations": cross_pairs,
        "blood_related_similar_pair_count": len(blood_pairs),
        "blood_related_similar_pairs": blood_pairs,
        "same_role_violation_count": len(stage_pairs),
        "same_role_violations": stage_pairs,
    }


def audit_full(
    root: Path = DEFAULT_ROOT,
    *,
    expected_size: tuple[int, int] = EXPECTED_SIZE,
    expected_count: int = 143,
    identity_extractor: Callable[[Path], Mapping[str, Any]] | None = None,
    style_metrics_reader: Callable[[Path], Mapping[str, Any]] | None = None,
    write_contact_sheets: bool = True,
) -> dict[str, Any]:
    root = root.resolve()
    plan = _load_json(root / "manifests" / "full_ainc_143_plan.json")
    rows = plan.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("full AINC plan has no rows")
    calibration = _load_json(root / "reports" / "calibration.json")
    style_thresholds = calibration["pilot_thresholds"]["style"]
    identity_floor = float(
        calibration["pilot_thresholds"]["min_identity_similarity"]
    )
    cross_threshold = float(
        calibration["release_thresholds"]["max_cross_role_similarity"]
    )
    stage_threshold = float(
        calibration["release_thresholds"]["min_stage_similarity"]
    )
    state = _state_by_name(root / "generation" / "full_ainc_state.jsonl")
    identity_extractor = identity_extractor or _default_identity_extractor()
    style_metrics_reader = style_metrics_reader or _default_style_reader()
    source_cache: dict[str, list[float]] = {}

    records: list[dict[str, Any]] = []
    for row in rows:
        name = str(row["name"])
        path = root / "candidates" / f"{name}.png"
        record: dict[str, Any] = {
            **row,
            "path": str(path),
            "present": path.is_file(),
            "status": "missing",
        }
        state_entry = state.get(name, {})
        record["state_status"] = state_entry.get("status")
        record["state_provider"] = state_entry.get("provider")
        record["state_model"] = state_entry.get("model")
        if not path.is_file():
            records.append(record)
            continue
        record["sha256"] = _file_sha256(path)
        record["bytes"] = path.stat().st_size
        try:
            with Image.open(path) as image:
                record["image_format"] = image.format
                record["width"], record["height"] = image.size
        except Exception as error:
            record["image_error"] = str(error)
            records.append(record)
            continue
        record["dimensions_valid"] = (
            record["width"],
            record["height"],
        ) == expected_size
        record["status"] = (
            "inventory_verified"
            if record["image_format"] == "PNG"
            and record["dimensions_valid"]
            and record.get("state_status") in {"success", "replaced", "skipped"}
            and record.get("state_provider") == "ainc-image"
            else "review_required"
        )
        try:
            metrics = dict(style_metrics_reader(path))
            assessment = classify_style_with_thresholds(metrics, style_thresholds)
            record["style_metrics"] = metrics
            record["style_status"] = assessment["status"]
            record["style_reasons"] = assessment["reasons"]
        except Exception as error:
            record["style_status"] = "review_required"
            record["style_error"] = str(error)
        identity = _identity_record(
            path,
            Path(str(row["source_reference"])),
            identity_extractor=identity_extractor,
            source_cache=source_cache,
        )
        record.update(identity)
        records.append(record)

    hashes = [
        str(record["sha256"])
        for record in records
        if record.get("sha256")
    ]
    hash_counts = Counter(hashes)
    duplicate_hashes = {
        digest: count for digest, count in hash_counts.items() if count > 1
    }
    face_counts = Counter(
        int(record.get("face_count") or 0)
        for record in records
    )
    identities = [
        float(record["identity_similarity"])
        for record in records
        if record.get("identity_similarity") is not None
    ]
    style_counts = Counter(
        str(record.get("style_status") or "not_measured")
        for record in records
    )
    inventory_complete = (
        len(records) == expected_count
        and all(record.get("status") == "inventory_verified" for record in records)
        and len(hashes) == len(records)
        and not duplicate_hashes
    )
    single_face_count = face_counts.get(1, 0)
    style_accepted = style_counts.get("accepted_for_review", 0)
    identity_below_floor = sum(value < identity_floor for value in identities)
    pairwise = _pairwise(
        records,
        cross_threshold=cross_threshold,
        stage_threshold=stage_threshold,
    )
    report = {
        "schema_version": 1,
        "status": (
            "inventory_complete_review_passed"
            if inventory_complete
            and single_face_count == expected_count
            and identity_below_floor == 0
            and pairwise["cross_role_violation_count"] == 0
            and pairwise["same_role_violation_count"] == 0
            and style_accepted == expected_count
            else "inventory_complete_review_required"
            if inventory_complete
            else "inventory_incomplete"
        ),
        "expected_count": expected_count,
        "present_count": sum(record.get("present") for record in records),
        "inventory_verified_count": sum(
            record.get("status") == "inventory_verified" for record in records
        ),
        "unique_sha256_count": len(hash_counts),
        "duplicate_hashes": duplicate_hashes,
        "provider_counts": Counter(
            str(record.get("state_provider") or "missing")
            for record in records
        ),
        "model_counts": Counter(
            str(record.get("state_model") or "missing")
            for record in records
        ),
        "face_count_distribution": face_counts,
        "single_face_count": single_face_count,
        "style_counts": style_counts,
        "identity_similarity": _summary(identities),
        "identity_floor": identity_floor,
        "identity_below_floor_count": identity_below_floor,
        "cross_threshold": cross_threshold,
        "stage_threshold": stage_threshold,
        **pairwise,
        "candidates": [
            {
                key: value
                for key, value in record.items()
                if key != "embedding"
            }
            for record in records
        ],
    }
    report_path = root / "reports" / "full_ainc_audit.json"
    _write_json(report_path, report)
    _write_json(
        root / "reports" / "full_ainc_gate_manifest.json",
        {
            "schema_version": 1,
            "candidates": [
                {
                    "name": record["name"],
                    "base_name": record["base_name"],
                    "role_id": record["role_id"],
                    "path": record["path"],
                    "sha256": record.get("sha256"),
                    "face_count": record.get("face_count", 0),
                    "identity_similarity": record.get("identity_similarity"),
                    "embedding": record.get("embedding", []),
                    "style_metrics": record.get("style_metrics", {}),
                }
                for record in records
            ],
        },
    )
    if write_contact_sheets:
        for label, start, end in EPISODE_RANGES:
            selected = sorted(
                [
                    record
                    for record in records
                    if start <= int(record["first_episode"]) <= end
                ],
                key=lambda item: (
                    int(item["first_episode"]),
                    str(item["base_name"]),
                ),
            )
            if selected:
                _write_contact_sheet(
                    selected,
                    destination=root / "review" / f"full_ainc_{label}.jpg",
                    columns=5,
                    title=f"1-608 AINC CANDIDATES - EPISODES {label.replace('_', '-')}",
                )
    return report


def _json_default(value: Any) -> Any:
    if isinstance(value, Counter):
        return dict(value)
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit the complete 143-stage AINC candidate pass."
    )
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--skip-contact-sheets", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = audit_full(
            args.root,
            write_contact_sheets=not args.skip_contact_sheets,
        )
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(
        json.dumps(
            {
                key: value
                for key, value in report.items()
                if key != "candidates"
            },
            ensure_ascii=False,
            default=_json_default,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
