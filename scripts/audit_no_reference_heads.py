from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Sequence

try:
    from scripts import identity_qa
except ImportError:  # Direct CLI execution.
    import identity_qa  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL_DIR = ROOT / "tmp" / "identity_models"


def _description_rows(manifest: Path) -> list[dict[str, str]]:
    with manifest.open("r", encoding="utf-8-sig", newline="") as handle:
        return [
            row
            for row in csv.DictReader(handle)
            if row.get("reference_mode") == "description"
        ]


def load_description_heads(
    manifest: Path,
    candidates_dir: Path,
) -> dict[str, Path]:
    expected = [
        str(row.get("name") or "").strip()
        for row in _description_rows(manifest)
        if str(row.get("name") or "").strip()
    ]
    if not expected:
        raise ValueError("manifest has no description-mode rows")
    heads: dict[str, Path] = {}
    missing: list[str] = []
    for name in expected:
        path = candidates_dir / f"{name}.png"
        if not path.is_file():
            missing.append(str(path))
            continue
        heads[name] = path
    if missing:
        raise ValueError("missing generated heads: " + ", ".join(missing))
    return heads


def filter_same_person_pairs(
    report: dict[str, object],
    role_by_head: dict[str, str],
) -> dict[str, object]:
    violations = [
        dict(pair)
        for pair in report.get("violations", [])
        if len(pair.get("roles", [])) == 2
        and role_by_head.get(str(pair["roles"][0]))
        != role_by_head.get(str(pair["roles"][1]))
    ]
    result = dict(report)
    result["violations"] = violations
    result["max_pair"] = (
        max(violations, key=lambda pair: float(pair["similarity"]))
        if violations
        else None
    )
    result["status"] = (
        "accepted"
        if not result.get("issues") and not violations
        else "rejected"
    )
    result["same_person_pairs_ignored"] = (
        len(report.get("violations", [])) - len(violations)
    )
    return result


def _atomic_json(path: Path, value: dict[str, object]) -> None:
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
            "Audit generated no-reference heads for one-face quality and "
            "cross-character distinctness."
        )
    )
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--candidates-dir", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    parser.add_argument("--threshold-report", type=Path)
    parser.add_argument("--max-similarity", type=float, default=0.55)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)

    try:
        heads = load_description_heads(args.manifest, args.candidates_dir)
        role_by_head = {
            str(row["name"]): str(
                row.get("role_id") or str(row["name"]).rsplit("_", 1)[0]
            )
            for row in _description_rows(args.manifest)
        }
        thresholds = (
            identity_qa.thresholds_from_report(args.threshold_report)
            if args.threshold_report is not None
            else identity_qa.IdentityThresholds()
        )
        report = identity_qa.audit_identity_distinctness(
            heads,
            args.model_dir,
            thresholds,
            max_pair_similarity=args.max_similarity,
        )
        report = filter_same_person_pairs(report, role_by_head)
        report.update(
            {
                "manifest": str(args.manifest.resolve()),
                "candidates_dir": str(args.candidates_dir.resolve()),
                "expected": len(heads),
                "found": len(report.get("heads", {})),
            }
        )
        _atomic_json(args.output, report)
    except (OSError, ValueError, identity_qa.IdentityQaError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "status": report["status"],
                "found": report["found"],
                "expected": report["expected"],
                "max_pair": report.get("max_pair"),
                "violations": len(report.get("violations", [])),
                "issues": len(report.get("issues", [])),
                "output": str(args.output),
            },
            ensure_ascii=False,
        )
    )
    return 0 if report["status"] == "accepted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
