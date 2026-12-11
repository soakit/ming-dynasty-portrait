from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any, Mapping, Sequence

try:
    from scripts import audit_review_candidate_quality, boost_621_882_quality
except ImportError:
    import audit_review_candidate_quality  # type: ignore[no-redef]
    import boost_621_882_quality  # type: ignore[no-redef]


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
    / "face_restore_candidates.json"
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


def build_restored_candidates(
    *,
    source_map_path: Path,
    profiles_path: Path,
    output_dir: Path = DEFAULT_OUTPUT,
    report_path: Path = DEFAULT_REPORT,
    root: Path = ROOT,
    detector: Any | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    source_map = _load_json(source_map_path)
    profiles = _load_json(profiles_path)
    raw_sources = source_map.get("sources")
    raw_profiles = profiles.get("profiles")
    if not isinstance(raw_sources, Mapping):
        raise ValueError("source map has no sources object")
    if not isinstance(raw_profiles, list) or not raw_profiles:
        raise ValueError("profiles file has no profiles list")
    detect = detector
    if detect is None:
        extractor = audit_review_candidate_quality._load_face_tools(
            root / "tmp" / "identity_models"
        )

        def detect(path: Path) -> tuple[int, int, int, int] | None:
            try:
                record = extractor(path)
                bbox = record["detection"]["bbox"]
            except Exception:
                return None
            return tuple(int(round(float(value))) for value in bbox)

    output_dir = output_dir.resolve()
    records: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for raw_base, raw_entries in sorted(raw_sources.items()):
        base_name = str(raw_base)
        if not isinstance(raw_entries, list):
            skipped.append({"base_name": base_name, "reason": "invalid_entries"})
            continue
        for source_index, raw_entry in enumerate(raw_entries, 1):
            if not isinstance(raw_entry, Mapping):
                skipped.append(
                    {"base_name": base_name, "reason": "invalid_entry"}
                )
                continue
            stylized_path = (root / str(raw_entry.get("stylized") or "")).resolve()
            restore_path = (root / str(raw_entry.get("restore") or "")).resolve()
            try:
                stylized_path.relative_to(root)
                restore_path.relative_to(root)
            except ValueError:
                skipped.append(
                    {"base_name": base_name, "reason": "outside_project"}
                )
                continue
            if not stylized_path.is_file() or not restore_path.is_file():
                skipped.append(
                    {"base_name": base_name, "reason": "missing_source"}
                )
                continue
            face_box = detect(stylized_path)
            if face_box is None:
                skipped.append(
                    {"base_name": base_name, "reason": "face_box_missing"}
                )
                continue
            for raw_profile in raw_profiles:
                if not isinstance(raw_profile, Mapping):
                    continue
                profile_name = str(raw_profile.get("name") or "")
                if not profile_name:
                    continue
                destination = output_dir / (
                    f"{base_name}__restore_s{source_index}_{profile_name}.png"
                )
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(stylized_path, destination)
                boost_621_882_quality.restore_face_region(
                    destination,
                    restore_path,
                    face_box=face_box,
                    source_weight=float(
                        raw_profile.get("source_weight") or 0.0
                    ),
                    face_mask_scale=float(
                        raw_profile.get("face_mask_scale") or 1.0
                    ),
                )
                records.append(
                    {
                        "base_name": base_name,
                        "source_index": source_index,
                        "profile": dict(raw_profile),
                        "stylized_path": stylized_path.relative_to(root).as_posix(),
                        "restore_path": restore_path.relative_to(root).as_posix(),
                        "relative_path": destination.relative_to(root).as_posix(),
                        "sha256": _sha256(destination),
                    }
                )
    result = {
        "schema_version": 1,
        "status": "generated",
        "base_count": len({record["base_name"] for record in records}),
        "candidate_count": len(records),
        "profile_count": len(raw_profiles),
        "skipped": skipped,
        "records": records,
    }
    _write_json_atomic(report_path, result)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Restore source facial detail into flattened head candidates."
    )
    parser.add_argument("--source-map", type=Path, required=True)
    parser.add_argument("--profiles-file", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args(argv)
    try:
        result = build_restored_candidates(
            source_map_path=args.source_map,
            profiles_path=args.profiles_file,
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
