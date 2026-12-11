from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

try:
    from scripts import audit_review_candidate_quality
except ImportError:
    import audit_review_candidate_quality  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_QUARANTINE = (
    ROOT
    / "review"
    / "head_review"
    / "rejected_candidates"
    / "unused_global_identity_warps_621_882"
)
DEFAULT_ALLOWED = ()
DEFAULT_ACTIVE_CANDIDATE_ROOTS = (
    ROOT / "productions/621_700_head_candidates_20261209/candidates",
    ROOT / "productions/621_882_head_candidates_20261209/candidates",
)
GEOMETRIC_WARP_TOKEN = "__warp_"


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _write_json(path: Path, value: Mapping[str, Any]) -> None:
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


def prune_warp_variants(
    *,
    warp_report_path: Path,
    assessment_path: Path,
    quarantine_root: Path = DEFAULT_QUARANTINE,
    report_path: Path | None = None,
    allowed_variants: Sequence[str] = DEFAULT_ALLOWED,
    root: Path = ROOT,
    apply: bool = False,
) -> dict[str, Any]:
    root = root.resolve()
    quarantine_root = quarantine_root.resolve()
    warp_report = _load_json(warp_report_path)
    assessment = _load_json(assessment_path)
    records = warp_report.get("records")
    if not isinstance(records, list):
        raise ValueError("warp report has no records list")
    if not isinstance(assessment.get("coverage"), Mapping):
        raise ValueError("assessment has no coverage object")
    allowed = set(str(value) for value in allowed_variants)
    moved: list[dict[str, Any]] = []
    kept: list[dict[str, Any]] = []
    for raw in records:
        if not isinstance(raw, Mapping):
            continue
        relative_path = str(raw.get("relative_path") or "")
        variant = str(raw.get("variant") or "")
        if variant in allowed:
            kept.append({"relative_path": relative_path, "variant": variant})
            continue
        source = (root / relative_path).resolve()
        try:
            source.relative_to(root)
            destination = (quarantine_root / relative_path).resolve()
            destination.relative_to(quarantine_root)
        except ValueError:
            continue
        item = {
            "relative_path": relative_path,
            "variant": variant,
            "quarantine_path": destination.relative_to(root).as_posix(),
        }
        if apply and source.is_file():
            audit_review_candidate_quality._quarantine(
                root,
                relative_path,
                quarantine_root,
            )
            item["action"] = "quarantined"
        elif source.is_file():
            item["action"] = "would_quarantine"
        else:
            item["action"] = "missing"
        moved.append(item)
    result = {
        "schema_version": 1,
        "status": "applied" if apply else "dry_run",
        "allowed_variants": sorted(allowed),
        "quarantine_root": str(quarantine_root),
        "kept_count": len(kept),
        "pruned_count": len(moved),
        "pruned": moved,
        "kept": kept,
    }
    if report_path is not None:
        _write_json(report_path, result)
    return result


def prune_geometric_warp_candidates(
    *,
    candidate_roots: Sequence[Path],
    quarantine_root: Path = DEFAULT_QUARANTINE,
    report_path: Path | None = None,
    root: Path = ROOT,
    apply: bool = False,
) -> dict[str, Any]:
    root = root.resolve()
    quarantine_root = quarantine_root.resolve()
    pruned: list[dict[str, Any]] = []
    for raw_root in candidate_roots:
        candidate_root = (root / raw_root).resolve()
        try:
            candidate_root.relative_to(root)
        except ValueError:
            continue
        if not candidate_root.is_dir():
            continue
        for source in sorted(candidate_root.glob("*.png")):
            if GEOMETRIC_WARP_TOKEN not in source.name:
                continue
            relative_path = source.relative_to(root).as_posix()
            destination = (quarantine_root / relative_path).resolve()
            destination.relative_to(quarantine_root)
            item = {
                "relative_path": relative_path,
                "quarantine_path": destination.relative_to(root).as_posix(),
            }
            if apply and source.is_file():
                audit_review_candidate_quality._quarantine(
                    root,
                    relative_path,
                    quarantine_root,
                )
                item["action"] = "quarantined"
            elif source.is_file():
                item["action"] = "would_quarantine"
            else:
                item["action"] = "missing"
            pruned.append(item)
    result = {
        "schema_version": 1,
        "status": "applied" if apply else "dry_run",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "quarantine_root": str(quarantine_root),
        "candidate_roots": [
            str((root / path).resolve().relative_to(root))
            for path in candidate_roots
        ],
        "pruned_count": len(pruned),
        "pruned": pruned,
    }
    if report_path is not None:
        _write_json(report_path, result)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Quarantine non-selected variants from a global warp round."
    )
    parser.add_argument("--warp-report", type=Path)
    parser.add_argument("--assessment", type=Path)
    parser.add_argument(
        "--candidate-root",
        type=Path,
        action="append",
        dest="candidate_roots",
        help="Scan a current candidate directory for stretched __warp_ images.",
    )
    parser.add_argument("--quarantine-root", type=Path, default=DEFAULT_QUARANTINE)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--keep-variant", action="append", dest="keep_variants")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.candidate_roots:
            result = prune_geometric_warp_candidates(
                candidate_roots=tuple(
                    args.candidate_roots or DEFAULT_ACTIVE_CANDIDATE_ROOTS
                ),
                quarantine_root=args.quarantine_root,
                report_path=args.report,
                apply=args.apply,
            )
        else:
            if args.warp_report is None or args.assessment is None:
                parser.error(
                    "--warp-report and --assessment are required unless "
                    "--candidate-root is supplied"
                )
            result = prune_warp_variants(
                warp_report_path=args.warp_report,
                assessment_path=args.assessment,
                quarantine_root=args.quarantine_root,
                report_path=args.report,
                allowed_variants=tuple(args.keep_variants or DEFAULT_ALLOWED),
                apply=args.apply,
            )
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(
        json.dumps(
            {
                "status": result["status"],
                "kept_count": result.get("kept_count", 0),
                "pruned_count": result["pruned_count"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
