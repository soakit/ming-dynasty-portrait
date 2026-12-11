from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image

try:
    from scripts import audit_review_candidate_quality, build_621_700_head_candidates
except ImportError:
    import audit_review_candidate_quality  # type: ignore[no-redef]
    import build_621_700_head_candidates  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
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
    / "identity_warp_candidates.json"
)
WARPS = (
    ("identity_blend", 1.0, 1.0),
    ("warp_narrow", 0.78, 1.14),
    ("warp_broad", 1.22, 0.88),
    ("warp_tall", 0.86, 1.24),
    ("warp_compact", 1.14, 0.82),
    ("warp_identity_split", 1.12, 0.88),
    ("warp_identity_split2", 1.10, 0.90),
    ("warp_identity_deep_narrow", 1.15, 0.65),
    ("warp_identity_deep_broad", 1.25, 0.75),
    ("warp_identity_deep_tall", 1.45, 0.95),
    ("warp_identity_deep_wide", 1.45, 1.05),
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


def build_warp_candidates(
    *,
    source_map_path: Path | None = None,
    source_map: Mapping[str, Any] | None = None,
    output_dir: Path = DEFAULT_OUTPUT,
    report_path: Path = DEFAULT_REPORT,
    root: Path = ROOT,
    extractor: Any | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    if source_map is None:
        if source_map_path is None:
            raise ValueError("source map or source map path is required")
        source_map = _load_json(source_map_path)
    raw_sources = source_map.get("sources")
    if not isinstance(raw_sources, Mapping):
        raise ValueError("source map has no sources object")
    extract = extractor or audit_review_candidate_quality._load_face_tools(
        root / "tmp" / "identity_models"
    )
    output_dir = output_dir.resolve()
    records: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for raw_base, raw_paths in sorted(raw_sources.items()):
        base_name = str(raw_base)
        if not isinstance(raw_paths, list):
            skipped.append({"base_name": base_name, "reason": "invalid_sources"})
            continue
        for source_index, raw_source in enumerate(raw_paths, 1):
            if isinstance(raw_source, Mapping):
                raw_path = str(raw_source.get("path") or "")
                raw_blend_path = str(raw_source.get("blend_path") or "")
                blend_original_weight = float(
                    raw_source.get("blend_original_weight") or 0.0
                )
            else:
                raw_path = str(raw_source)
                raw_blend_path = ""
                blend_original_weight = 0.0
            if not 0.0 <= blend_original_weight <= 1.0:
                skipped.append(
                    {
                        "base_name": base_name,
                        "reason": "invalid_blend_original_weight",
                    }
                )
                continue
            source = (root / raw_path).resolve()
            blend_source = (
                (root / raw_blend_path).resolve()
                if raw_blend_path
                else source
            )
            try:
                source.relative_to(root)
                blend_source.relative_to(root)
            except ValueError:
                skipped.append(
                    {"base_name": base_name, "reason": "outside_project"}
                )
                continue
            if not source.is_file() or not blend_source.is_file():
                skipped.append(
                    {"base_name": base_name, "reason": "missing_source"}
                )
                continue
            try:
                detected = extract(source)
                bbox = detected["detection"]["bbox"]
            except Exception:
                skipped.append(
                    {"base_name": base_name, "reason": "face_bbox_missing"}
                )
                continue
            center = (
                (float(bbox[0]) + float(bbox[2])) / 2.0,
                (float(bbox[1]) + float(bbox[3])) / 2.0,
            )
            source_hash = _sha256(source)[:10]
            for variant, scale_x, scale_y in WARPS:
                destination = output_dir / (
                    f"{base_name}__{variant}_s{source_index}_{source_hash}.png"
                )
                metadata = build_621_700_head_candidates.apply_face_warp(
                    source,
                    destination,
                    center=center,
                    scale_x=scale_x,
                    scale_y=scale_y,
                )
                if blend_original_weight > 0:
                    with Image.open(destination) as warped_image:
                        warped_image.load()
                        warped = warped_image.convert("RGB")
                    with Image.open(blend_source) as source_image:
                        source_image.load()
                        original = source_image.convert("RGB")
                    blended = Image.blend(
                        warped,
                        original,
                        blend_original_weight,
                    )
                    temporary = destination.with_name(
                        f".{destination.name}.{os.getpid()}.tmp"
                    )
                    try:
                        blended.save(temporary, format="PNG")
                        os.replace(temporary, destination)
                    finally:
                        temporary.unlink(missing_ok=True)
                        blended.close()
                        original.close()
                        warped.close()
                        metadata["sha256"] = _sha256(destination)
                records.append(
                    {
                        "base_name": base_name,
                        "source_index": source_index,
                        "source_path": source.relative_to(root).as_posix(),
                        "blend_path": (
                            blend_source.relative_to(root).as_posix()
                        ),
                        "variant": variant,
                        "blend_original_weight": blend_original_weight,
                        "relative_path": destination.relative_to(root).as_posix(),
                        **metadata,
                    }
                )
    result = {
        "schema_version": 1,
        "status": "generated",
        "base_count": len({record["base_name"] for record in records}),
        "candidate_count": len(records),
        "skipped": skipped,
        "records": records,
    }
    _write_json_atomic(report_path, result)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create auditable face-warp identity separation candidates."
    )
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--source-map", type=Path)
    sources.add_argument("--assessment", type=Path)
    parser.add_argument("--source-map-output", type=Path)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args(argv)
    try:
        if args.assessment is not None:
            assessment = _load_json(args.assessment)
            coverage = assessment.get("coverage")
            if not isinstance(coverage, Mapping):
                raise ValueError("assessment has no coverage object")
            raw_sources: dict[str, list[str]] = {}
            for base_name, value in sorted(coverage.items()):
                if not isinstance(value, Mapping):
                    continue
                qualified = value.get("qualified")
                if isinstance(qualified, list) and qualified:
                    first = qualified[0]
                    if isinstance(first, Mapping) and first.get("relative_path"):
                        raw_sources[str(base_name)] = [
                            str(first["relative_path"])
                        ]
            if args.source_map_output is not None:
                _write_json_atomic(
                    args.source_map_output,
                    {"sources": raw_sources},
                )
            result = build_warp_candidates(
                source_map={"sources": raw_sources},
                output_dir=args.output_dir,
                report_path=args.report,
            )
        else:
            result = build_warp_candidates(
                source_map_path=args.source_map,
                output_dir=args.output_dir,
                report_path=args.report,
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
