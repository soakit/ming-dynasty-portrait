from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Sequence


ROOT = Path(__file__).resolve().parents[1]


def _portable_path(path: Path, root: Path) -> str:
    resolved_root = root.resolve()
    resolved = path.resolve() if path.is_absolute() else (root / path).resolve()
    try:
        relative = resolved.relative_to(resolved_root)
    except ValueError as error:
        raise ValueError(f"image path is outside repository: {path}") from error
    return relative.as_posix()


def canonicalize_document(document: dict[str, Any], root: Path) -> int:
    images = document.get("images")
    if not isinstance(images, list):
        raise ValueError("metadata document must contain an images list")
    changed = 0
    for image in images:
        if not isinstance(image, dict):
            raise ValueError("each metadata image must be an object")
        raw_path = str(image.get("path") or "").strip()
        if not raw_path:
            raise ValueError("metadata image path cannot be empty")
        portable = _portable_path(Path(raw_path), root)
        if image.get("path") != portable:
            image["path"] = portable
            changed += 1
    document["image_count"] = len(images)
    return changed


def _write_atomic(path: Path, document: dict[str, Any]) -> None:
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".part",
        dir=path.parent,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(document, handle, ensure_ascii=False, indent=2)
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
        description="Rewrite image metadata paths as repository-relative POSIX paths."
    )
    parser.add_argument("paths", type=Path, nargs="+")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)

    total_changed = 0
    try:
        for path in args.paths:
            document = json.loads(path.read_text(encoding="utf-8-sig"))
            if not isinstance(document, dict):
                raise ValueError(f"metadata must be a JSON object: {path}")
            changed = canonicalize_document(document, args.root.resolve())
            _write_atomic(path, document)
            total_changed += changed
            print(f"{path}: {changed} path(s) normalized")
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(f"normalized={total_changed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
