from __future__ import annotations

import argparse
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
REQUIRED_ROLES = tuple(identity_qa.CANONICAL_HEAD_SPECS)
DEFAULT_MODEL_DIR = ROOT / "tmp" / "identity_models"
DEFAULT_MAX_PAIR_SIMILARITY = 0.55


def load_heads(
    heads_dir: Path,
    roles: Sequence[str] = REQUIRED_ROLES,
) -> dict[str, Path]:
    result: dict[str, Path] = {}
    missing: list[str] = []
    for role_id in roles:
        path = heads_dir / f"{role_id}.png"
        if not path.is_file():
            missing.append(str(path))
            continue
        result[role_id] = path
    if missing:
        raise ValueError("missing identity heads: " + ", ".join(missing))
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
        description="Reject identity heads whose pairwise SFace similarity is too high."
    )
    parser.add_argument("--heads-dir", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    parser.add_argument("--role", action="append")
    parser.add_argument("--max-similarity", type=float, default=DEFAULT_MAX_PAIR_SIMILARITY)
    parser.add_argument("--threshold-report", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)

    try:
        roles = tuple(args.role) if args.role else REQUIRED_ROLES
        heads = load_heads(args.heads_dir, roles)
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
        _atomic_json(args.output, report)
    except (OSError, ValueError, identity_qa.IdentityQaError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    max_pair = report.get("max_pair") or {}
    print(
        json.dumps(
            {
                "status": report["status"],
                "max_pair": max_pair,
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
