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
    from scripts import boost_621_882_quality
except ImportError:
    import boost_621_882_quality  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ASSESSMENT = ROOT / "review" / "head_review" / "quality_621_882_strict_unmet2.json"
DEFAULT_QUALITY_REPORT = ROOT / "review" / "head_review" / "candidate_quality_report.json"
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
    / "edge_smooth_candidates.json"
)

PROFILES = (
    {"name": "ds85", "scale": 0.85, "colors": 16, "blur": 0.15},
    {"name": "ds75", "scale": 0.75, "colors": 12, "blur": 0.25},
    {"name": "ds65", "scale": 0.65, "colors": 10, "blur": 0.35},
    {"name": "ds55", "scale": 0.55, "colors": 8, "blur": 0.45},
    {"name": "ds45", "scale": 0.45, "colors": 6, "blur": 0.55},
    {"name": "ds35", "scale": 0.35, "colors": 4, "blur": 0.65},
    {"name": "blur10", "scale": 1.0, "colors": 16, "blur": 1.0},
    {"name": "blur13", "scale": 1.0, "colors": 12, "blur": 1.3},
    {"name": "blur16", "scale": 1.0, "colors": 10, "blur": 1.6},
    {"name": "blur20", "scale": 1.0, "colors": 8, "blur": 2.0},
    {"name": "blur24", "scale": 1.0, "colors": 6, "blur": 2.4},
    {"name": "blur28", "scale": 1.0, "colors": 4, "blur": 2.8},
    {"name": "blur32", "scale": 1.0, "colors": 4, "blur": 3.2},
    {"name": "blur36", "scale": 1.0, "colors": 3, "blur": 3.6},
    {"name": "blur40", "scale": 1.0, "colors": 3, "blur": 4.0},
    {"name": "blur48", "scale": 0.8, "colors": 2, "blur": 4.8},
)
TARGET_SIZE = (1792, 1024)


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


def smooth_head(
    source: Path,
    destination: Path,
    *,
    scale: float,
    colors: int,
    blur: float,
    target_size: tuple[int, int] | None = None,
) -> None:
    if not 0.2 <= scale <= 1.0:
        raise ValueError("scale must be between 0.2 and 1.0")
    if not 2 <= colors <= 64:
        raise ValueError("colors must be between 2 and 64")
    if not 0.0 <= blur <= 6.0:
        raise ValueError("blur must be between 0 and 6")
    with Image.open(source) as input_image:
        input_image.load()
        original = input_image.convert("RGB")
    width, height = original.size
    reduced_size = (
        max(1, int(round(width * scale))),
        max(1, int(round(height * scale))),
    )
    reduced = original.resize(reduced_size, Image.Resampling.LANCZOS)
    smoothed = reduced.resize((width, height), Image.Resampling.BICUBIC)
    quantized = smoothed.quantize(
        colors=colors,
        method=Image.Quantize.MEDIANCUT,
        dither=Image.Dither.NONE,
    ).convert("RGB")
    if blur > 0:
        from PIL import ImageFilter

        result = quantized.filter(ImageFilter.GaussianBlur(blur))
    else:
        result = quantized
    if target_size is not None and result.size != target_size:
        standardized = result.resize(target_size, Image.Resampling.LANCZOS)
        result.close()
        result = standardized
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=destination.parent,
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        result.save(temporary, format="PNG")
        os.replace(temporary, destination)
    finally:
        original.close()
        reduced.close()
        smoothed.close()
        quantized.close()
        if result is not quantized:
            result.close()
        temporary.unlink(missing_ok=True)


def build_smoothed_candidates(
    *,
    assessment_path: Path = DEFAULT_ASSESSMENT,
    quality_report_path: Path = DEFAULT_QUALITY_REPORT,
    output_dir: Path = DEFAULT_OUTPUT,
    report_path: Path = DEFAULT_REPORT,
    root: Path = ROOT,
    source_limit: int = 2,
    profiles: Sequence[Mapping[str, Any]] = PROFILES,
    source_map: Mapping[str, Sequence[str]] | None = None,
    target_size: tuple[int, int] = TARGET_SIZE,
) -> dict[str, Any]:
    root = root.resolve()
    assessment = _load_json(assessment_path)
    report = _load_json(quality_report_path)
    rows = report.get("rows")
    if not isinstance(rows, list):
        raise ValueError("quality report has no rows list")
    unmet = assessment.get("unmet_bases")
    if not isinstance(unmet, list) or not unmet:
        return {
            "schema_version": 1,
            "status": "nothing_to_smooth",
            "base_count": 0,
            "candidate_count": 0,
            "records": [],
        }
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
            sources = boost_621_882_quality.select_boost_sources(
                rows,
                str(base_name),
                limit=source_limit,
            )
        if not sources:
            skipped.append({"base_name": base_name, "reason": "no_source"})
            continue
        for source_index, source in enumerate(sources, 1):
            source_path = (root / str(source["relative_path"])).resolve()
            try:
                source_path.relative_to(root)
            except ValueError:
                skipped.append(
                    {"base_name": base_name, "reason": "outside_project"}
                )
                continue
            if not source_path.is_file():
                skipped.append({"base_name": base_name, "reason": "missing"})
                continue
            for raw_profile in profiles:
                profile = dict(raw_profile)
                destination = output_dir / (
                    f"{base_name}__smooth_s{source_index}_{profile['name']}.png"
                )
                smooth_head(
                    source_path,
                    destination,
                    scale=float(profile["scale"]),
                    colors=int(profile["colors"]),
                    blur=float(profile["blur"]),
                    target_size=target_size,
                )
                records.append(
                    {
                        "base_name": base_name,
                        "source_index": source_index,
                        "source_path": source["relative_path"],
                        "source_sha256": source["sha256"],
                        "profile": profile,
                        "target_size": list(target_size),
                        "relative_path": destination.relative_to(root).as_posix(),
                        "sha256": _sha256(destination),
                    }
                )
    result = {
        "schema_version": 1,
        "status": "generated",
        "base_count": len({record["base_name"] for record in records}),
        "candidate_count": len(records),
        "source_limit": source_limit,
        "profile_count": len(profiles),
        "target_size": list(target_size),
        "skipped": skipped,
        "records": records,
    }
    _write_json_atomic(report_path, result)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create anti-aliased edge-settled head candidates."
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
                raise ValueError(
                    "profiles file must contain a non-empty profiles list"
                )
            profiles = raw_profiles
        source_map = None
        if args.source_map is not None:
            source_map_value = _load_json(args.source_map)
            raw_sources = source_map_value.get("sources")
            if not isinstance(raw_sources, dict):
                raise ValueError("source map must contain a sources object")
            source_map = raw_sources
        result = build_smoothed_candidates(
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
