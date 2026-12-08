from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

try:
    from scripts.audit_1_608_style_pilot import _cosine
except ImportError:
    from audit_1_608_style_pilot import _cosine  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]


def _sinteger_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _sinteger_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sinteger_json(item) for item in value]
    if hasattr(value, "item"):
        return _sinteger_json(value.item())
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _default_identity_extractor() -> Callable[[Path], Mapping[str, Any]]:
    try:
        from scripts.identity_qa import (
            IdentityThresholds,
            SFACE,
            YUNET,
            _onnx_session,
            extract_identity_embedding,
        )
    except ImportError:
        from identity_qa import (  # type: ignore[no-redef]
            IdentityThresholds,
            SFACE,
            YUNET,
            _onnx_session,
            extract_identity_embedding,
        )

    models = ROOT / "tmp" / "identity_models"
    thresholds = IdentityThresholds(min_face_pixels=64)
    detector = _onnx_session(models / str(YUNET["name"]))
    recognizer = _onnx_session(models / str(SFACE["name"]))

    def extract(path: Path) -> Mapping[str, Any]:
        return extract_identity_embedding(
            path,
            models,
            thresholds,
            detector=detector,
            recognizer=recognizer,
        )

    return extract


def _default_style_reader() -> Callable[[Path], Mapping[str, Any]]:
    try:
        from scripts.audit_609_style_head_refinement import compute_style_metrics
    except ImportError:
        from audit_609_style_head_refinement import (  # type: ignore[no-redef]
            compute_style_metrics,
        )

    return compute_style_metrics


def merge_gate_manifest(
    base_manifest: Mapping[str, Any],
    plan: Mapping[str, Any],
    candidate_dirs: Sequence[Path],
    *,
    name_prefix: str = "",
    identity_extractor: Callable[[Path], Mapping[str, Any]] | None = None,
    style_reader: Callable[[Path], Mapping[str, Any]] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    positives = base_manifest.get("positive_samples")
    candidates = base_manifest.get("candidates")
    rows = plan.get("rows")
    if not isinstance(positives, list) or not positives:
        raise ValueError("base manifest has no positive samples")
    if not isinstance(candidates, list):
        raise ValueError("base manifest has no candidates")
    if not isinstance(rows, list):
        raise ValueError("plan has no rows")
    merged = {
        "schema_version": 1,
        "positive_samples": copy.deepcopy(positives),
        "candidates": copy.deepcopy(candidates),
    }
    names = {str(item.get("name") or "") for item in merged["candidates"]}
    source_cache: dict[str, list[float]] = {}
    added = 0
    missing: list[str] = []
    measured: list[str] = []

    extract = identity_extractor
    read_style = style_reader
    for row in rows:
        raw_name = str(row["name"])
        candidate_path = next(
            (
                (directory / f"{raw_name}.png").resolve()
                for directory in candidate_dirs
                if (directory / f"{raw_name}.png").is_file()
            ),
            None,
        )
        if candidate_path is None:
            missing.append(raw_name)
            continue
        if extract is None:
            extract = _default_identity_extractor()
        if read_style is None:
            read_style = _default_style_reader()
        trial = extract(candidate_path)
        embedding = [float(value) for value in trial["embedding"]]
        source_key = str(row.get("source_reference") or "")
        if not source_key:
            raise ValueError(f"plan row has no source_reference: {raw_name}")
        if source_key not in source_cache:
            baseline = extract(Path(source_key))
            source_cache[source_key] = [float(value) for value in baseline["embedding"]]
        name = f"{name_prefix}{raw_name}"
        if name in names:
            raise ValueError(f"duplicate merged candidate name: {name}")
        names.add(name)
        record = {
            "name": name,
            "base_name": str(row["base_name"]),
            "role_id": str(row["role_id"]),
            "path": str(candidate_path),
            "face_count": int(trial["face_count"]),
            "identity_similarity": round(
                _cosine(source_cache[source_key], embedding),
                6,
            ),
            "embedding": embedding,
            "style_metrics": _sinteger_json(read_style(candidate_path)),
            "sha256": _sha256(candidate_path),
        }
        merged["candidates"].append(record)
        measured.append(name)
        added += 1

    report = {
        "schema_version": 1,
        "added": added,
        "missing": missing,
        "measured": measured,
        "total_candidates": len(merged["candidates"]),
    }
    return merged, report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Merge measured round candidates into a portable gate manifest."
    )
    parser.add_argument("--base-manifest", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--candidate-dir", type=Path, action="append", required=True)
    parser.add_argument("--name-prefix", default="")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        base = json.loads(args.base_manifest.read_text(encoding="utf-8"))
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        merged, report = merge_gate_manifest(
            base,
            plan,
            args.candidate_dir,
            name_prefix=args.name_prefix,
        )
        _write_json(args.output, merged)
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(
        json.dumps(
            {
                **report,
                "output": str(args.output),
            },
            ensure_ascii=False,
        )
    )
    return 0 if not report["missing"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
