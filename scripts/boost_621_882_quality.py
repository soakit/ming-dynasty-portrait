from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image

try:
    from scripts import flatten_pre609_style, manage_621_882_quality
except ImportError:
    import flatten_pre609_style  # type: ignore[no-redef]
    import manage_621_882_quality  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ASSESSMENT = ROOT / "review" / "head_review" / "quality_621_882.json"
DEFAULT_QUALITY_REPORT = (
    ROOT / "review" / "head_review" / "candidate_quality_report.json"
)
DEFAULT_OUTPUT = (
    ROOT
    / "productions"
    / "621_882_head_candidates_20261209"
    / "candidates"
)
DEFAULT_REPORT = (
    ROOT
    / "productions"
    / "621_882_head_candidates_20261209"
    / "reports"
    / "quality_boost.json"
)

PROFILES = (
    {
        "name": "p92",
        "face_original_weight": 0.92,
        "colors": 8,
        "edge_soften": 0.50,
        "mean_shift_spatial": 7.0,
        "mean_shift_color": 16.0,
    },
    {
        "name": "p84",
        "face_original_weight": 0.84,
        "colors": 6,
        "edge_soften": 0.65,
        "mean_shift_spatial": 8.0,
        "mean_shift_color": 18.0,
    },
    {
        "name": "p74",
        "face_original_weight": 0.74,
        "colors": 6,
        "edge_soften": 0.80,
        "mean_shift_spatial": 8.0,
        "mean_shift_color": 22.0,
    },
    {
        "name": "p64",
        "face_original_weight": 0.64,
        "colors": 8,
        "edge_soften": 0.95,
        "mean_shift_spatial": 9.0,
        "mean_shift_color": 22.0,
    },
)


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _write_json_atomic(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def select_boost_sources(
    quality_rows: Sequence[Mapping[str, Any]],
    base_name: str,
    *,
    limit: int = 2,
) -> list[dict[str, Any]]:
    if limit < 1:
        raise ValueError("limit must be positive")
    ranked: list[tuple[tuple[float, float, str], dict[str, Any]]] = []
    seen_hashes: set[str] = set()
    has_identity_measurement = False
    candidates: list[dict[str, Any]] = []
    for row in quality_rows:
        if row.get("kind") != "head" or row.get("base_name") != base_name:
            continue
        quality = row.get("quality")
        if not isinstance(quality, Mapping):
            continue
        measurements = quality.get("measurements")
        if not isinstance(measurements, Mapping):
            continue
        if int(measurements.get("face_count") or 0) != 1:
            continue
        sha256 = str(row.get("sha256") or "")
        relative_path = str(row.get("relative_path") or "")
        if not sha256 or not relative_path or sha256 in seen_hashes:
            continue
        seen_hashes.add(sha256)
        score = float(quality.get("score") or 0.0)
        raw_identity = measurements.get("identity_similarity")
        identity = (
            float(raw_identity)
            if isinstance(raw_identity, (int, float))
            else None
        )
        if identity is not None:
            has_identity_measurement = True
        item = {
            "base_name": base_name,
            "relative_path": relative_path,
            "sha256": sha256,
            "score": score,
            "identity_similarity": identity,
            "protected": bool(row.get("protected")),
        }
        candidates.append(item)
    for item in candidates:
        identity = item["identity_similarity"]
        if has_identity_measurement:
            primary = float(identity) if isinstance(identity, float) else -1.0
        else:
            primary = float(item["score"])
        ranked.append(
            (
                (
                    primary,
                    float(item["score"]),
                    str(item["relative_path"]),
                ),
                item,
            )
        )
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in ranked[:limit]]


def restore_face_region(
    stylized_path: Path,
    source_path: Path,
    *,
    face_box: tuple[int, int, int, int],
    source_weight: float,
    face_mask_scale: float = 1.0,
) -> None:
    if not 0.0 <= source_weight <= 1.0:
        raise ValueError("source_weight must be between 0 and 1")
    if not 0.05 <= face_mask_scale <= 2.0:
        raise ValueError("face_mask_scale must be between 0.05 and 2")
    import numpy as np

    with Image.open(stylized_path) as styled_image:
        styled_image.load()
        stylized = styled_image.convert("RGB")
    with Image.open(source_path) as source_image:
        source_image.load()
        source = source_image.convert("RGB")
    if source.size != stylized.size:
        source = source.resize(stylized.size, Image.Resampling.LANCZOS)
    stylized_array = np.asarray(stylized, dtype=np.float32)
    source_array = np.asarray(source, dtype=np.float32)
    mask = flatten_pre609_style.build_face_mask(
        stylized.size,
        face_box,
        feather=0.35,
        original_weight=source_weight,
        mask_scale=face_mask_scale,
    )
    restored = (
        stylized_array * (1.0 - mask[:, :, None])
        + source_array * mask[:, :, None]
    )
    output = Image.fromarray(
        np.clip(restored, 0, 255).astype(np.uint8),
        mode="RGB",
    )
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{stylized_path.name}.",
        suffix=".tmp",
        dir=stylized_path.parent,
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        output.save(temporary, format="PNG")
        os.replace(temporary, stylized_path)
    finally:
        stylized.close()
        source.close()
        output.close()
        temporary.unlink(missing_ok=True)


def build_quality_boost(
    *,
    assessment_path: Path = DEFAULT_ASSESSMENT,
    quality_report_path: Path = DEFAULT_QUALITY_REPORT,
    output_dir: Path = DEFAULT_OUTPUT,
    report_path: Path = DEFAULT_REPORT,
    root: Path = ROOT,
    detector: Any | None = None,
    source_limit: int = 2,
    profiles: Sequence[Mapping[str, Any]] = PROFILES,
    source_map: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    assessment = _load_json(assessment_path)
    report = _load_json(quality_report_path)
    rows = report.get("rows")
    if not isinstance(rows, list):
        raise ValueError("candidate quality report has no rows list")
    unmet = assessment.get("unmet_bases")
    if not isinstance(unmet, list) or not unmet:
        return {
            "schema_version": 1,
            "status": "nothing_to_boost",
            "base_count": 0,
            "candidate_count": 0,
            "records": [],
        }
    detect = detector or flatten_pre609_style.yunet_detector(root)
    fallback_detect = None
    if detector is None:
        extract_identity = manage_621_882_quality.audit_review_candidate_quality._load_face_tools(
            root / "tmp" / "identity_models"
        )

        def fallback_detect(path: Path) -> tuple[int, int, int, int] | None:
            try:
                record = extract_identity(path)
                bbox = record["detection"]["bbox"]
            except Exception:
                return None
            return tuple(int(round(float(value))) for value in bbox)
    output_dir = output_dir.resolve()
    records: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for base_name in unmet:
        mapped = (source_map or {}).get(str(base_name))
        if mapped:
            by_path = {
                str(row.get("relative_path") or ""): row
                for row in rows
                if row.get("kind") == "head"
                and row.get("base_name") == base_name
            }
            sources = []
            for relative_path in mapped:
                row = by_path.get(relative_path, {})
                quality = row.get("quality")
                measurements = (
                    quality.get("measurements")
                    if isinstance(quality, Mapping)
                    else {}
                )
                sources.append(
                    {
                        "base_name": base_name,
                        "relative_path": relative_path,
                        "sha256": str(row.get("sha256") or ""),
                        "score": float(quality.get("score") or 0.0)
                        if isinstance(quality, Mapping)
                        else 0.0,
                        "identity_similarity": (
                            float(measurements.get("identity_similarity"))
                            if isinstance(measurements, Mapping)
                            and isinstance(
                                measurements.get("identity_similarity"),
                                (int, float),
                            )
                            else None
                        ),
                        "protected": bool(row.get("protected")),
                    }
                )
        else:
            sources = select_boost_sources(
                rows,
                str(base_name),
                limit=source_limit,
            )
        if not sources:
            skipped.append({"base_name": base_name, "reason": "no_measured_source"})
            continue
        for source_index, source in enumerate(sources, 1):
            source_path = (root / source["relative_path"]).resolve()
            try:
                source_path.relative_to(root)
            except ValueError:
                skipped.append(
                    {
                        "base_name": base_name,
                        "relative_path": source["relative_path"],
                        "reason": "outside_project",
                    }
                )
                continue
            if not source_path.is_file():
                skipped.append(
                    {
                        "base_name": base_name,
                        "relative_path": source["relative_path"],
                        "reason": "missing",
                    }
                )
                continue
            face_box = detect(source_path)
            if face_box is None and fallback_detect is not None:
                face_box = fallback_detect(source_path)
            for profile_index, profile in enumerate(profiles, 1):
                profile_name = str(profile["name"])
                destination = output_dir / (
                    f"{base_name}__boost_s{source_index}_{profile_name}.png"
                )
                result = flatten_pre609_style.flatten_head(
                    source_path,
                    destination,
                    face_box=face_box,
                    face_original_weight=float(
                        profile["face_original_weight"]
                    ),
                    colors=int(profile["colors"]),
                    face_mask_scale=float(profile.get("face_mask_scale", 1.0)),
                    median_kernel=int(profile.get("median_kernel", 3)),
                    edge_soften=float(profile["edge_soften"]),
                    mean_shift_spatial=float(
                        profile["mean_shift_spatial"]
                    ),
                    mean_shift_color=float(profile["mean_shift_color"]),
                )
                restore_weight = float(
                    profile.get("restore_source_weight", 0.0)
                )
                if restore_weight > 0:
                    if face_box is None:
                        destination.unlink(missing_ok=True)
                        skipped.append(
                            {
                                "base_name": base_name,
                                "relative_path": source["relative_path"],
                                "reason": "restore_face_box_missing",
                            }
                        )
                        continue
                    restore_face_region(
                        destination,
                        source_path,
                        face_box=face_box,
                        source_weight=restore_weight,
                        face_mask_scale=float(
                            profile.get("restore_face_mask_scale", 1.0)
                        ),
                    )
                records.append(
                    {
                        "base_name": base_name,
                        "source_index": source_index,
                        "profile_index": profile_index,
                        "profile": dict(profile),
                        "source_path": source["relative_path"],
                        "source_sha256": source["sha256"],
                        "source_score": source["score"],
                        "source_identity_similarity": source[
                            "identity_similarity"
                        ],
                        "relative_path": destination.relative_to(root).as_posix(),
                        "sha256": _sha256(destination),
                        "face_box": result["face_box"],
                    }
                )
    result = {
        "schema_version": 1,
        "status": "generated",
        "base_count": len({record["base_name"] for record in records}),
        "candidate_count": len(records),
        "source_limit": source_limit,
        "profile_count": len(profiles),
        "skipped": skipped,
        "records": records,
    }
    _write_json_atomic(report_path, result)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create auditable local quality-boost variants for unmet heads."
    )
    parser.add_argument("--assessment", type=Path, default=DEFAULT_ASSESSMENT)
    parser.add_argument(
        "--quality-report",
        type=Path,
        default=DEFAULT_QUALITY_REPORT,
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--source-limit", type=int, default=2)
    parser.add_argument("--profiles-file", type=Path)
    parser.add_argument("--source-map", type=Path)
    args = parser.parse_args(argv)
    try:
        profiles: Sequence[Mapping[str, Any]] = PROFILES
        if args.profiles_file is not None:
            profiles_value = _load_json(args.profiles_file)
            raw_profiles = profiles_value.get("profiles")
            if not isinstance(raw_profiles, list) or not raw_profiles:
                raise ValueError("profiles file must contain a non-empty profiles list")
            profiles = raw_profiles
        source_map = None
        if args.source_map is not None:
            source_map_value = _load_json(args.source_map)
            raw_sources = source_map_value.get("sources")
            if not isinstance(raw_sources, dict):
                raise ValueError("source map must contain a sources object")
            source_map = raw_sources
        result = build_quality_boost(
            assessment_path=args.assessment,
            quality_report_path=args.quality_report,
            output_dir=args.output_dir,
            report_path=args.report,
            source_limit=args.source_limit,
            profiles=profiles,
            source_map=source_map,
        )
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(
        json.dumps(
            {
                "status": result["status"],
                "base_count": result["base_count"],
                "candidate_count": result["candidate_count"],
                "report": str(args.report.resolve()),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
