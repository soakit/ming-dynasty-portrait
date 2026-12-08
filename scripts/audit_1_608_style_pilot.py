from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import shutil
import statistics
from pathlib import Path
from typing import Any, Callable, Mapping

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PILOT_ROOT = (
    ROOT / "productions" / "609_style_heads_1_608_pilot_20261207"
)
VARIANTS = ("identity", "standard", "graphic")
RELEASE_CROSS_ROLE_MAX_SIMILARITY = 0.55
RELEASE_STAGE_MIN_SIMILARITY = 0.50


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object expected: {path}")
    return value


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _gate_manifest_record(record: Mapping[str, Any]) -> dict[str, Any]:
    fields = (
        "name",
        "base_name",
        "role_id",
        "path",
        "face_count",
        "identity_similarity",
        "embedding",
        "style_metrics",
    )
    result = {field: _json_value(record[field]) for field in fields}
    result["sha256"] = _json_value(record.get("sha256"))
    return result


def _json_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if hasattr(value, "item"):
        return _json_value(value.item())
    return value


def _cosine(first: list[float], second: list[float]) -> float:
    numerator = sum(float(a) * float(b) for a, b in zip(first, second))
    first_norm = math.sqrt(sum(float(value) ** 2 for value in first))
    second_norm = math.sqrt(sum(float(value) ** 2 for value in second))
    if first_norm == 0 or second_norm == 0:
        return 0.0
    return numerator / (first_norm * second_norm)


def _summary(values: list[float]) -> dict[str, Any]:
    if not values:
        return {
            "count": 0,
            "min": None,
            "median": None,
            "max": None,
        }
    return {
        "count": len(values),
        "min": round(min(values), 6),
        "median": round(statistics.median(values), 6),
        "max": round(max(values), 6),
    }


def classify_style_with_thresholds(
    metrics: Mapping[str, Any],
    thresholds: Mapping[str, Any],
) -> dict[str, Any]:
    reasons: list[str] = []
    if float(metrics.get("flat_ratio", 0.0)) < float(
        thresholds["min_flat_ratio"]
    ):
        reasons.append("flat_ratio_below_pilot_positive_floor")
    if int(metrics.get("palette_80", 0)) > int(
        thresholds["max_palette_80"]
    ):
        reasons.append("palette_80_above_pilot_positive_ceiling")
    if float(metrics.get("edge_density", 0.0)) > float(
        thresholds["max_edge_density"]
    ):
        reasons.append("edge_density_above_pilot_positive_ceiling")
    return {
        "status": "review_required" if reasons else "accepted_for_review",
        "reasons": reasons,
        "thresholds": dict(thresholds),
    }


def calibrate_positive_sample(
    records: list[Mapping[str, Any]],
) -> dict[str, Any]:
    if len(records) < 2:
        raise ValueError("positive calibration requires at least two records")
    names = [str(item.get("name") or "") for item in records]
    if any(not name for name in names) or len(set(names)) != len(names):
        raise ValueError("positive calibration records require unique names")

    identity_values: list[float] = []
    flat_values: list[float] = []
    edge_values: list[float] = []
    palette_values: list[float] = []
    for item in records:
        identity = item.get("identity_similarity")
        metrics = item.get("style_metrics")
        embedding = item.get("embedding")
        if identity is None:
            raise ValueError(f"positive record has no identity score: {item['name']}")
        if not isinstance(metrics, Mapping):
            raise ValueError(f"positive record has no style metrics: {item['name']}")
        if not isinstance(embedding, list) or len(embedding) < 2:
            raise ValueError(f"positive record has no embedding: {item['name']}")
        identity_values.append(float(identity))
        flat_values.append(float(metrics["flat_ratio"]))
        edge_values.append(float(metrics["edge_density"]))
        palette_values.append(float(metrics["palette_80"]))

    cross_pairs: list[dict[str, Any]] = []
    same_role_pairs: list[dict[str, Any]] = []
    for index, first in enumerate(records):
        for second in records[index + 1 :]:
            similarity = round(
                _cosine(
                    list(first["embedding"]),
                    list(second["embedding"]),
                ),
                6,
            )
            pair = {
                "first": str(first["name"]),
                "second": str(second["name"]),
                "similarity": similarity,
            }
            if str(first.get("role_id")) == str(second.get("role_id")):
                same_role_pairs.append(pair)
            else:
                cross_pairs.append(pair)

    pilot_style_thresholds = {
        "min_flat_ratio": round(min(flat_values), 6),
        "max_edge_density": round(max(edge_values), 6),
        "max_palette_80": int(max(palette_values)),
    }
    return {
        "schema_version": 1,
        "sample_count": len(records),
        "sample_names": names,
        "sample_bases": [str(item.get("base_name") or item["name"]) for item in records],
        "samples": [
            {
                "name": str(item["name"]),
                "base_name": str(item.get("base_name") or item["name"]),
                "role_id": str(item.get("role_id") or ""),
                "path": item.get("path"),
                "sha256": item.get("sha256"),
            }
            for item in records
        ],
        "pilot_thresholds": {
            "min_identity_similarity": round(min(identity_values), 6),
            "style": pilot_style_thresholds,
            "derivation": (
                "identity floor equals the weakest approved positive sample; "
                "style thresholds equal the inclusive observed positive range"
            ),
        },
        "release_thresholds": {
            "max_cross_role_similarity": RELEASE_CROSS_ROLE_MAX_SIMILARITY,
            "min_stage_similarity": RELEASE_STAGE_MIN_SIMILARITY,
            "mutable_by_pilot_calibration": False,
        },
        "metric_stats": {
            "identity_similarity": _summary(identity_values),
            "flat_ratio": _summary(flat_values),
            "edge_density": _summary(edge_values),
            "palette_80": _summary(palette_values),
        },
        "pairwise": {
            "cross_role": {
                **_summary([item["similarity"] for item in cross_pairs]),
                "pairs": cross_pairs,
            },
            "same_role": {
                **_summary([item["similarity"] for item in same_role_pairs]),
                "pairs": same_role_pairs,
            },
        },
    }


def select_pilot_combination(
    candidates: Mapping[str, list[Mapping[str, Any]]],
    *,
    min_identity: float | None = 0.65,
    identity_margin: float = 0.10,
    cross_threshold: float = 0.55,
    stage_threshold: float = 0.50,
) -> dict[str, Any]:
    bases = list(candidates)
    if not bases:
        raise ValueError("pilot selection has no candidates")
    pools: list[list[Mapping[str, Any]]] = []
    selected_bases: list[str] = []
    unmet_bases: list[str] = []
    for base in bases:
        values = list(candidates[base])
        single_face = [
            item
            for item in values
            if int(item.get("face_count") or 0) == 1
        ]
        measured_identity = [
            item
            for item in single_face
            if item.get("identity_similarity") is not None
        ]
        if min_identity is None and measured_identity:
            best_identity = max(
                float(item["identity_similarity"])
                for item in measured_identity
            )
            safe = [
                item
                for item in measured_identity
                if float(item["identity_similarity"])
                >= best_identity - identity_margin
            ]
        elif min_identity is None:
            safe = single_face
        else:
            safe = [
                item
                for item in measured_identity
                if float(item["identity_similarity"]) >= min_identity
            ]
        if not safe:
            unmet_bases.append(base)
            continue
        if not safe:
            raise ValueError(f"no single-face candidate for {base}")
        pools.append(safe)
        selected_bases.append(base)
    if not pools:
        raise ValueError("pilot selection has no identity-safe combinations")
    best: tuple[tuple[float, ...], tuple[Mapping[str, Any], ...]] | None = None
    for combination in itertools.product(*pools):
        cross_violations = 0
        stage_violations = 0
        cross_details: list[dict[str, Any]] = []
        stage_details: list[dict[str, Any]] = []
        for index, first in enumerate(combination):
            for second in combination[index + 1 :]:
                similarity = _cosine(
                    list(first["embedding"]),
                    list(second["embedding"]),
                )
                if first["role_id"] == second["role_id"]:
                    if similarity < stage_threshold:
                        stage_violations += 1
                        stage_details.append(
                            {
                                "first": first["name"],
                                "second": second["name"],
                                "similarity": round(similarity, 6),
                            }
                        )
                elif similarity > cross_threshold:
                    cross_violations += 1
                    cross_details.append(
                        {
                            "first": first["name"],
                            "second": second["name"],
                            "similarity": round(similarity, 6),
                        }
                    )
        style_reviews = sum(
            item.get("style_status") != "accepted_for_review"
            for item in combination
        )
        minimum_identity = min(
            float(item.get("identity_similarity") or 0.0)
            for item in combination
        )
        score = (
            float(cross_violations),
            float(stage_violations),
            float(style_reviews),
            -minimum_identity,
        )
        if best is None or score < best[0]:
            best = (score, combination)
            best_cross_details = cross_details
            best_stage_details = stage_details
    if best is None:
        raise ValueError("pilot selection has no valid combination")
    score, combination = best
    return {
        "names": [str(item["name"]) for item in combination],
        "bases": selected_bases,
        "unmet_bases": unmet_bases,
        "cross_violations": int(score[0]),
        "stage_violations": int(score[1]),
        "cross_pairs": best_cross_details,
        "stage_pairs": best_stage_details,
        "style_reviews": int(score[2]),
        "minimum_identity": -score[3],
        "selection_mode": (
            "relative_identity_margin"
            if min_identity is None
            else "absolute_identity_floor"
        ),
        "candidates": [dict(item) for item in combination],
    }


def select_feasible_combination(
    candidates: Mapping[str, list[Mapping[str, Any]]],
    *,
    min_identity: float,
    cross_threshold: float,
    stage_threshold: float,
) -> dict[str, Any]:
    pools: dict[str, list[Mapping[str, Any]]] = {}
    rejected: dict[str, list[dict[str, Any]]] = {}
    for base, values in candidates.items():
        safe: list[Mapping[str, Any]] = []
        role_rejections: list[dict[str, Any]] = []
        for item in values:
            reasons: list[str] = []
            if int(item.get("face_count") or 0) != 1:
                reasons.append("face_count_not_one")
            identity = item.get("identity_similarity")
            if identity is None:
                reasons.append("identity_unmeasurable")
            elif float(identity) < min_identity:
                reasons.append("identity_below_pilot_floor")
            if item.get("style_status") != "accepted_for_review":
                reasons.append("style_not_accepted")
            if reasons:
                role_rejections.append(
                    {
                        "name": str(item.get("name") or ""),
                        "reasons": reasons,
                    }
                )
            else:
                safe.append(item)
        pools[base] = safe
        rejected[base] = role_rejections
    unmet_bases = [base for base, pool in pools.items() if not pool]
    if unmet_bases:
        return {
            "status": "blocked_no_qualified_candidate",
            "selected": None,
            "unmet_bases": unmet_bases,
            "qualified_counts": {
                base: len(pool) for base, pool in pools.items()
            },
            "rejected": rejected,
            "evaluated_combinations": 0,
            "best_infeasible": None,
        }

    bases = list(pools)
    feasible: list[tuple[tuple[float, ...], tuple[Mapping[str, Any], ...]]] = []
    cross_details: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    stage_details: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    best_infeasible: dict[str, Any] | None = None
    best_infeasible_score: tuple[float, ...] | None = None
    for combination in itertools.product(*(pools[base] for base in bases)):
        cross_violations: list[dict[str, Any]] = []
        stage_violations: list[dict[str, Any]] = []
        for index, first in enumerate(combination):
            for second in combination[index + 1 :]:
                similarity = _cosine(
                    list(first["embedding"]),
                    list(second["embedding"]),
                )
                detail = {
                    "first": str(first["name"]),
                    "second": str(second["name"]),
                    "similarity": round(similarity, 6),
                }
                if first["role_id"] == second["role_id"]:
                    if similarity < stage_threshold:
                        stage_violations.append(detail)
                elif similarity > cross_threshold:
                    cross_violations.append(detail)
        names = tuple(str(item["name"]) for item in combination)
        identities = [
            float(item["identity_similarity"])
            for item in combination
        ]
        if cross_violations or stage_violations:
            score = (
                float(len(cross_violations)),
                float(len(stage_violations)),
                -min(identities),
                tuple(names),
            )
            if best_infeasible_score is None or score < best_infeasible_score:
                best_infeasible_score = score
                best_infeasible = {
                    "names": list(names),
                    "minimum_identity": round(min(identities), 6),
                    "cross_violations": len(cross_violations),
                    "stage_violations": len(stage_violations),
                    "cross_pairs": cross_violations,
                    "stage_pairs": stage_violations,
                }
            continue
        cross_details[names] = cross_violations
        stage_details[names] = stage_violations
        score = (
            -min(identities),
            -sum(identities) / len(identities),
            tuple(names),
        )
        feasible.append((score, combination))

    if not feasible:
        return {
            "status": "blocked_no_feasible_combination",
            "selected": None,
            "unmet_bases": [],
            "qualified_counts": {
                base: len(pool) for base, pool in pools.items()
            },
            "rejected": rejected,
            "evaluated_combinations": math.prod(
                len(pool) for pool in pools.values()
            ),
            "best_infeasible": best_infeasible,
        }

    _, combination = min(feasible, key=lambda item: item[0])
    names = tuple(str(item["name"]) for item in combination)
    identities = [float(item["identity_similarity"]) for item in combination]
    return {
        "status": "accepted",
        "selected": {
            "names": list(names),
            "bases": bases,
            "minimum_identity": round(min(identities), 6),
            "mean_identity": round(sum(identities) / len(identities), 6),
            "cross_pairs": cross_details[names],
            "stage_pairs": stage_details[names],
            "candidates": [dict(item) for item in combination],
        },
        "unmet_bases": [],
        "qualified_counts": {
            base: len(pool) for base, pool in pools.items()
        },
        "rejected": rejected,
        "evaluated_combinations": math.prod(
            len(pool) for pool in pools.values()
        ),
        "best_infeasible": None,
    }


def _font(size: int) -> ImageFont.ImageFont:
    path = Path("C:/Windows/Fonts/msyh.ttc")
    if path.is_file():
        return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def summarize_variants(
    records: list[Mapping[str, Any]],
    *,
    variants: tuple[str, ...] = VARIANTS,
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for variant in variants:
        values = [item for item in records if item.get("variant") == variant]
        identities = [
            float(item["identity_similarity"])
            for item in values
            if item.get("identity_similarity") is not None
        ]
        result[variant] = {
            "count": len(values),
            "single_face": sum(int(item.get("face_count") or 0) == 1 for item in values),
            "style_accepted": sum(
                item.get("style_status") == "accepted_for_review"
                for item in values
            ),
            "identity_measured": len(identities),
            "identity_median": (
                round(statistics.median(identities), 6) if identities else None
            ),
            "identity_max": round(max(identities), 6) if identities else None,
        }
    return result


def _write_contact_sheet(
    records: list[Mapping[str, Any]],
    *,
    destination: Path,
    columns: int,
    title: str,
) -> None:
    tile_width = 340
    tile_height = 238
    image_height = 165
    rows = math.ceil(len(records) / columns)
    sheet = Image.new(
        "RGB",
        (columns * tile_width, rows * tile_height + 48),
        (28, 31, 35),
    )
    draw = ImageDraw.Draw(sheet)
    draw.text((16, 12), title, fill=(236, 229, 211), font=_font(16))
    for index, record in enumerate(records):
        path = Path(str(record["path"]))
        with Image.open(path) as source:
            tile = ImageOps.fit(
                source.convert("RGB"),
                (tile_width - 12, image_height),
                method=Image.Resampling.LANCZOS,
            )
        x = (index % columns) * tile_width
        y = 48 + (index // columns) * tile_height
        sheet.paste(tile, (x + 6, y))
        tile.close()
        label = (
            f"{record['display_name']} / {record['stage_id']} / {record['variant']}\n"
            f"face={record.get('face_count')} identity={record.get('identity_similarity')}\n"
            f"style={record.get('style_status')}"
        )
        draw.multiline_text(
            (x + 8, y + image_height + 8),
            label,
            fill=(228, 222, 207),
            font=_font(12),
            spacing=3,
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination, format="JPEG", quality=92)
    sheet.close()


def audit_pilot(
    root: Path = DEFAULT_PILOT_ROOT,
    *,
    positive_dir: Path | None = None,
    selection_dir: Path | None = None,
    identity_extractor: Callable[[Path], Mapping[str, Any]] | None = None,
    style_metrics_reader: Callable[[Path], Mapping[str, Any]] | None = None,
    write_contact_sheets: bool = True,
) -> dict[str, Any]:
    root = root.resolve()
    positive_dir = (positive_dir or root / "selected").resolve()
    selection_dir = (selection_dir or root / "feasible_selected").resolve()
    plan = _load_json(root / "plan.json")
    rows = plan.get("rows")
    if not isinstance(rows, list):
        raise ValueError("pilot plan has no rows")
    variant_order = tuple(
        dict.fromkeys(
            str(row["variant"])
            for row in rows
            if row.get("variant")
        )
    ) or VARIANTS
    variant_index = {
        variant: index for index, variant in enumerate(variant_order)
    }

    if style_metrics_reader is None:
        try:
            from scripts.audit_609_style_head_refinement import (
                compute_style_metrics,
            )
        except ImportError:
            from audit_609_style_head_refinement import (  # type: ignore[no-redef]
                compute_style_metrics,
            )
        style_metrics_reader = compute_style_metrics

    if identity_extractor is None:
        try:
            from scripts import identity_qa
        except ImportError:
            import identity_qa  # type: ignore[no-redef]
        models = ROOT / "tmp" / "identity_models"
        thresholds = identity_qa.IdentityThresholds(min_face_pixels=64)
        detector = identity_qa._onnx_session(models / str(identity_qa.YUNET["name"]))
        recognizer = identity_qa._onnx_session(models / str(identity_qa.SFACE["name"]))

        def extract(path: Path) -> Mapping[str, Any]:
            return identity_qa.extract_identity_embedding(
                path,
                models,
                thresholds,
                detector=detector,
                recognizer=recognizer,
            )

        identity_extractor = extract

    source_cache: dict[str, list[float]] = {}

    def measure_identity(path: Path, row: Mapping[str, Any]) -> tuple[int, list[float], float]:
        trial = identity_extractor(path)
        embedding = list(trial["embedding"])
        source_key = str(row["source_reference"])
        if source_key not in source_cache:
            baseline = identity_extractor(Path(source_key))
            source_cache[source_key] = list(baseline["embedding"])
        return (
            int(trial["face_count"]),
            embedding,
            round(_cosine(source_cache[source_key], embedding), 6),
        )

    base_rows: dict[str, Mapping[str, Any]] = {}
    for row in rows:
        base = str(row["base_name"])
        base_rows.setdefault(base, row)

    positive_paths = sorted(positive_dir.glob("*.png"))
    positive_bases = [path.stem for path in positive_paths]
    if set(positive_bases) != set(base_rows):
        missing = sorted(set(base_rows) - set(positive_bases))
        extra = sorted(set(positive_bases) - set(base_rows))
        raise ValueError(
            "positive sample must contain exactly one PNG per pilot base; "
            f"missing={missing}, extra={extra}"
        )

    positive_records: list[dict[str, Any]] = []
    for path in positive_paths:
        row = base_rows[path.stem]
        face_count, embedding, identity = measure_identity(path, row)
        if face_count != 1:
            raise ValueError(
                f"positive sample must contain exactly one face: {path.name}"
            )
        positive_records.append(
            {
                **row,
                "name": path.stem,
                "base_name": path.stem,
                "path": str(path),
                "sha256": _file_sha256(path),
                "face_count": face_count,
                "embedding": embedding,
                "identity_similarity": identity,
                "style_metrics": dict(style_metrics_reader(path)),
            }
        )
    calibration = calibrate_positive_sample(positive_records)
    pilot_thresholds = calibration["pilot_thresholds"]
    style_thresholds = pilot_thresholds["style"]

    grouped: dict[str, list[dict[str, Any]]] = {}
    flat_records: list[dict[str, Any]] = []
    for row in rows:
        candidate_path = root / "candidates" / f"{row['name']}.png"
        record = {
            **row,
            "path": str(candidate_path),
            "status": "unavailable",
            "face_count": 0,
            "identity_similarity": None,
            "style_status": "review_required",
        }
        if not candidate_path.is_file():
            grouped.setdefault(str(row["base_name"]), []).append(record)
            flat_records.append(record)
            continue
        try:
            face_count, embedding, identity = measure_identity(candidate_path, row)
            record["face_count"] = face_count
            record["embedding"] = embedding
            record["identity_similarity"] = identity
            metrics = dict(style_metrics_reader(candidate_path))
            assessment = classify_style_with_thresholds(metrics, style_thresholds)
            record["style_metrics"] = metrics
            record["style_status"] = assessment["status"]
            record["style_reasons"] = assessment["reasons"]
            record["sha256"] = _file_sha256(candidate_path)
            record["status"] = "measured"
        except Exception as error:
            record["error"] = str(error)
        grouped.setdefault(str(row["base_name"]), []).append(record)
        flat_records.append(record)
    selection = select_feasible_combination(
        grouped,
        min_identity=float(pilot_thresholds["min_identity_similarity"]),
        cross_threshold=RELEASE_CROSS_ROLE_MAX_SIMILARITY,
        stage_threshold=RELEASE_STAGE_MIN_SIMILARITY,
    )
    selected_records: list[dict[str, Any]] = []
    if selection["status"] == "accepted":
        selection_dir.mkdir(parents=True, exist_ok=True)
        for stale in selection_dir.glob("*.png"):
            stale.unlink()
        for item in selection["selected"]["candidates"]:
            source = Path(item["path"])
            destination = selection_dir / f"{item['base_name']}.png"
            shutil.copy2(source, destination)
            selected_records.append({**item, "selected_path": str(destination)})
    elif selection_dir.exists():
        for stale in selection_dir.glob("*.png"):
            stale.unlink()

    public_selection = {
        key: value
        for key, value in selection.items()
        if key not in {"selected"}
    }
    if selection.get("selected") is not None:
        public_selection["selected"] = {
            key: value
            for key, value in selection["selected"].items()
            if key != "candidates"
        }
        public_selection["selected"]["candidates"] = [
            {key: value for key, value in item.items() if key != "embedding"}
            for item in selected_records
        ]
    public_records = [
        {key: value for key, value in item.items() if key != "embedding"}
        for item in flat_records
    ]
    calibration_path = root / "reports" / "calibration.json"
    _write_json(calibration_path, calibration)
    gate_manifest_path = root / "reports" / "gate_manifest.json"
    _write_json(
        gate_manifest_path,
        {
            "schema_version": 1,
            "positive_samples": [
                _gate_manifest_record(item) for item in positive_records
            ],
            "candidates": [
                _gate_manifest_record(item)
                for item in flat_records
                if item["status"] == "measured"
            ],
        },
    )
    report = {
        "schema_version": 2,
        "status": selection["status"],
        "candidate_count": len(public_records),
        "available_count": sum(item["status"] == "measured" for item in public_records),
        "calibration": {
            "path": str(calibration_path),
            "gate_manifest": str(gate_manifest_path),
            "sample_count": calibration["sample_count"],
            "pilot_thresholds": calibration["pilot_thresholds"],
            "release_thresholds": calibration["release_thresholds"],
            "metric_stats": calibration["metric_stats"],
            "pairwise": calibration["pairwise"],
        },
        "selection": public_selection,
        "variant_summary": summarize_variants(
            public_records,
            variants=variant_order,
        ),
        "candidates": public_records,
    }
    report_path = root / "reports" / "pilot_audit.json"
    _write_json(report_path, report)
    ordered_records = sorted(
        [item for item in public_records if item["status"] == "measured"],
        key=lambda item: (
            int(item["first_episode"]),
            str(item["base_name"]),
            variant_index.get(str(item["variant"]), len(variant_index)),
        ),
    )
    if write_contact_sheets and ordered_records:
        _write_contact_sheet(
            ordered_records,
            destination=root / "review" / "all_candidates.jpg",
            columns=3,
            title="1-608 STYLE PILOT - ALL CANDIDATES",
        )
    if write_contact_sheets and selected_records:
        _write_contact_sheet(
            [
                {key: value for key, value in item.items() if key != "embedding"}
                for item in selected_records
            ],
            destination=root / "review" / "selected.jpg",
            columns=5,
            title="1-608 STYLE PILOT - FEASIBLE JOINT SELECTION",
        )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit and jointly select the 1-608 style pilot."
    )
    parser.add_argument("--root", type=Path, default=DEFAULT_PILOT_ROOT)
    parser.add_argument("--positive-dir", type=Path)
    parser.add_argument("--selection-dir", type=Path)
    parser.add_argument("--skip-contact-sheets", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = audit_pilot(
            args.root,
            positive_dir=args.positive_dir,
            selection_dir=args.selection_dir,
            write_contact_sheets=not args.skip_contact_sheets,
        )
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(
        json.dumps(
            {
                "status": report["status"],
                "candidate_count": report["candidate_count"],
                "available_count": report["available_count"],
                "calibration_samples": report["calibration"]["sample_count"],
                "identity_floor": report["calibration"]["pilot_thresholds"][
                    "min_identity_similarity"
                ],
                "unmet_bases": report["selection"].get("unmet_bases", []),
                "evaluated_combinations": report["selection"].get(
                    "evaluated_combinations",
                    0,
                ),
            },
            ensure_ascii=False,
        )
    )
    return 0 if report["status"] == "accepted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
