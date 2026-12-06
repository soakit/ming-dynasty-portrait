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
    from scripts import identity_cards
except ImportError:  # Direct CLI execution.
    import identity_cards  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BIBLE = ROOT / "character_refs" / "_character_bible.json"
DEFAULT_CARDS = ROOT / "character_refs" / "_identity_cards.json"
DEFAULT_MANIFESTS = ROOT / "productions" / "non_609_head_rebuild" / "planned" / "manifests"
DEFAULT_OUTPUT = ROOT / "character_refs" / "_identity_cards_audit.json"


def description_roles_from_manifests(manifest_dir: Path) -> set[str]:
    roles: set[str] = set()
    for path in sorted(manifest_dir.glob("*.csv")):
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("reference_mode") == "description" and row.get("role_id"):
                    roles.add(str(row["role_id"]))
    return roles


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
            "Audit structured identity cards for every description-mode "
            "character-head task."
        )
    )
    parser.add_argument("--bible", type=Path, default=DEFAULT_BIBLE)
    parser.add_argument("--extra-bible", type=Path, action="append", default=[])
    parser.add_argument("--include-no-reference", action="store_true")
    parser.add_argument("--cards", type=Path, default=DEFAULT_CARDS)
    parser.add_argument("--manifests-dir", type=Path, default=DEFAULT_MANIFESTS)
    parser.add_argument("--required-role", action="append")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)

    try:
        bible = json.loads(args.bible.read_text(encoding="utf-8"))
        merged_roles = bible.setdefault("roles", {})
        for extra_path in args.extra_bible:
            extra = json.loads(extra_path.read_text(encoding="utf-8"))
            extra_roles = extra.get("roles")
            if not isinstance(extra_roles, dict):
                raise ValueError(f"extra bible has no roles object: {extra_path}")
            merged_roles.update(extra_roles)
        cards = identity_cards.load_document(args.cards)
        required_roles = description_roles_from_manifests(args.manifests_dir)
        if args.include_no_reference:
            required_roles.update(
                role_id
                for role_id, role in merged_roles.items()
                if isinstance(role, dict)
                and role.get("reference_status")
                in {"no-reliable-portrait", "rejected-reference"}
            )
        required_roles.update(args.required_role or ())
        if not required_roles:
            raise ValueError(
                "no description-mode roles found; pass --required-role or "
                "--manifests-dir"
            )
        report = identity_cards.audit_cards(
            cards,
            bible,
            required_roles=required_roles,
        )
        report.update(
            {
                "bible": str(args.bible.resolve()),
                "extra_bibles": [
                    str(path.resolve()) for path in args.extra_bible
                ],
                "cards": str(args.cards.resolve()),
                "manifests_dir": str(args.manifests_dir.resolve()),
                "required_roles": sorted(required_roles),
            }
        )
        _atomic_json(args.output, report)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "status": report["status"],
                "checked": report["checked"],
                "required": report["required"],
                "issues": len(report["issues"]),
                "output": str(args.output),
            },
            ensure_ascii=False,
        )
    )
    return 0 if report["status"] == "accepted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
