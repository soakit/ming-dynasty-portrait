from __future__ import annotations

import argparse
import csv
import hashlib
import importlib
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image


CANVAS = (736, 1312)
BUST_SIZE = "1312*736"
FIGURE_SIZE = "736*1312"
PROVIDER = "new-api-image"
MODEL = "gpt-image-2.6-flare"
BUST_SIMILARITY = 0.60
FIGURE_SIMILARITY = 0.50
IDENTITY_MARGIN = 0.05
CANDIDATE_COUNT = 3
DEFAULT_MODEL_DIR = Path("tmp") / "identity_models"
DEFAULT_FINALIZATIONS = Path("review") / "head_review" / "state" / "finalizations.json"
DEFAULT_RELEASE_MANIFEST = Path("character_refs") / "_release_manifest.json"
DEFAULT_RELEASE_LIBRARIES = Path("character_refs") / "_release_libraries.json"
REQUIRED_FILES = (
    "scripts/generate_images.py",
    "scripts/identity_qa.py",
    "scripts/plan_identity_figure_bootstrap.py",
    "scripts/produce_609_style_figures.py",
    "scripts/release_manifest.py",
    "character_refs/_release_manifest.json",
    "review/head_review/state/finalizations.json",
)
PROTECTED_OUTPUT_PARTS = {
    "assets",
    "character_refs",
    "review/head_review/finalized_heads",
    "review/head_review/finalized_figures",
}


class FigureSkillError(RuntimeError):
    pass


def _project_root() -> Path:
    return Path(__file__).resolve().parents[4]


def _root(value: Path | None) -> Path:
    root = (value or _project_root()).resolve()
    if not (root / "character_refs").is_dir():
        raise FigureSkillError(f"not a Ming portrait project: {root}")
    return root


def _load_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError as error:
        raise FigureSkillError(f"{label} is missing: {path}") from error
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise FigureSkillError(f"{label} cannot be decoded: {path}: {error}") from error
    if not isinstance(value, dict):
        raise FigureSkillError(f"{label} must be a JSON object: {path}")
    return value


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise FigureSkillError(f"{label} must be an object")
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(
            json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _atomic_csv(
    path: Path,
    rows: Sequence[Mapping[str, Any]],
    fields: Sequence[str],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _project_path(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def _ensure_candidate_output(root: Path, output: Path) -> None:
    resolved = output.resolve()
    for relative in PROTECTED_OUTPUT_PARTS:
        protected = (root / relative).resolve()
        if resolved == protected or protected in resolved.parents:
            raise FigureSkillError(f"output targets protected path: {resolved}")


def _scripts(root: Path) -> None:
    path = str(root / "scripts")
    if path not in sys.path:
        sys.path.insert(0, path)


def _module(name: str):
    return importlib.import_module(name)


def _libraries(root: Path) -> dict[str, dict[str, Any]]:
    _scripts(root)
    release = _load_json(root / DEFAULT_RELEASE_MANIFEST, "release manifest")
    libraries: dict[str, dict[str, Any]] = {}
    for raw in release.get("libraries", []):
        if not isinstance(raw, Mapping):
            continue
        library_id = str(raw.get("library_id") or "")
        bible = str(raw.get("bible") or "")
        head_root = str(raw.get("head_root") or "")
        figure_root = str(raw.get("figure_root") or "")
        if library_id and bible:
            libraries[library_id] = {
                "library_id": library_id,
                "bible": (root / bible).resolve(),
                "head_root": head_root,
                "figure_root": figure_root,
            }
    if not libraries:
        raise FigureSkillError("release manifest has no libraries")
    return libraries


def _bible_stage_index(
    libraries: Mapping[str, Mapping[str, Any]],
) -> dict[tuple[str, str], dict[str, Any]]:
    index: dict[tuple[str, str], dict[str, Any]] = {}
    for library_id, spec in libraries.items():
        bible = _load_json(Path(spec["bible"]), f"character bible {library_id}")
        roles = _mapping(bible.get("roles"), f"roles {library_id}")
        for role_id, raw_role in roles.items():
            role = _mapping(raw_role, f"role {library_id}:{role_id}")
            stages = _mapping(role.get("stages"), f"stages {library_id}:{role_id}")
            for stage_id, raw_stage in stages.items():
                stage = _mapping(raw_stage, f"stage {library_id}:{role_id}_{stage_id}")
                base_name = f"{role_id}_{stage_id}"
                index[(library_id, base_name)] = {
                    "library_id": library_id,
                    "base_name": base_name,
                    "role_id": str(role_id),
                    "stage_id": str(stage_id),
                    "role": role,
                    "stage": stage,
                    "first_episode": int(role.get("first_episode") or 0),
                }
    return index


def _validated_head(
    *,
    root: Path,
    record: Mapping[str, Any],
    path_value: str,
    expected_sha: str,
    source: str,
    stage_index: Mapping[tuple[str, str], Mapping[str, Any]],
) -> dict[str, Any] | None:
    library_id = str(record.get("library_id") or "")
    role_id = str(record.get("role_id") or "")
    stage_id = str(record.get("stage_id") or "")
    base_name = f"{role_id}_{stage_id}"
    stage_record = stage_index.get((library_id, base_name))
    if stage_record is None:
        return None
    path = _project_path(root, path_value).resolve()
    if not path.is_file():
        return None
    actual_sha = _sha256(path)
    if expected_sha and actual_sha.lower() != expected_sha.lower():
        raise FigureSkillError(
            f"finalized head SHA mismatch for {library_id}:{base_name}: {path}"
        )
    return {
        **stage_record,
        "head_path": path,
        "head_sha256": actual_sha,
        "finalization_source": source,
        "display_name": str(
            record.get("display_name")
            or stage_record["role"].get("display_name")
            or role_id
        ),
        "stage_label": str(
            record.get("stage_label")
            or stage_record["stage"].get("label")
            or stage_id
        ),
    }


def finalized_heads(root: Path) -> list[dict[str, Any]]:
    root = _root(root)
    libraries = _libraries(root)
    stages = _bible_stage_index(libraries)
    by_key: dict[tuple[str, str], dict[str, Any]] = {}

    release = _load_json(root / DEFAULT_RELEASE_MANIFEST, "release manifest")
    for raw in release.get("assets", []):
        if not isinstance(raw, Mapping) or raw.get("kind") != "head":
            continue
        item = _validated_head(
            root=root,
            record=raw,
            path_value=str(raw.get("path") or ""),
            expected_sha=str(raw.get("sha256") or ""),
            source="release_manifest",
            stage_index=stages,
        )
        if item:
            by_key[(item["library_id"], item["base_name"])] = item

    state_path = root / DEFAULT_FINALIZATIONS
    if state_path.is_file():
        state = _load_json(state_path, "workspace finalizations")
        assets = state.get("assets", {})
        if isinstance(assets, Mapping):
            for raw in assets.values():
                if not isinstance(raw, Mapping) or raw.get("kind") != "head":
                    continue
                item = _validated_head(
                    root=root,
                    record=raw,
                    path_value=str(raw.get("finalized_path") or ""),
                    expected_sha=str(raw.get("sha256") or ""),
                    source="workspace_finalization",
                    stage_index=stages,
                )
                if item:
                    by_key.setdefault(
                        (item["library_id"], item["base_name"]),
                        item,
                    )
    return sorted(
        by_key.values(),
        key=lambda item: (
            item["first_episode"],
            item["library_id"],
            item["role_id"],
            item["stage_id"],
        ),
    )


def select_heads(
    records: Sequence[Mapping[str, Any]],
    *,
    bases: Sequence[str] = (),
    episode: int | None = None,
    all_finalized: bool = False,
    library_id: str | None = None,
) -> list[dict[str, Any]]:
    scoped = [
        dict(record)
        for record in records
        if library_id is None or record["library_id"] == library_id
    ]
    if bases:
        if episode is not None or all_finalized:
            raise FigureSkillError("use --base-name without episode or all-finalized")
        requested = set(bases)
        grouped: dict[str, list[dict[str, Any]]] = {}
        for record in scoped:
            if record["base_name"] in requested:
                grouped.setdefault(record["base_name"], []).append(record)
        missing = sorted(requested - set(grouped))
        if missing:
            raise FigureSkillError(
                "no finalized head for base: " + ", ".join(missing)
            )
        selected = [
            sorted(
                values,
                key=lambda item: (
                    item["library_id"] != "609_882",
                    item["finalization_source"] != "release_manifest",
                    item["library_id"],
                ),
            )[0]
            for values in grouped.values()
        ]
    elif episode is not None:
        selected = [
            record for record in scoped if record["first_episode"] == episode
        ]
    elif all_finalized:
        selected = scoped
    else:
        raise FigureSkillError(
            "provide --base-name, --episode, or --all-finalized"
        )
    deduped: dict[str, dict[str, Any]] = {}
    for record in sorted(
        selected,
        key=lambda item: (
            item["base_name"],
            item["library_id"] != "609_882",
            item["finalization_source"] != "release_manifest",
        ),
    ):
        deduped.setdefault(record["base_name"], record)
    if not deduped:
        raise FigureSkillError("no finalized heads matched the requested scope")
    return sorted(
        deduped.values(),
        key=lambda item: (
            item["first_episode"],
            item["library_id"],
            item["role_id"],
            item["stage_id"],
        ),
    )


def _identity_roles(
    root: Path,
    targets: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    _scripts(root)
    bootstrap = _module("plan_identity_figure_bootstrap")
    roles: dict[str, Any] = {}
    for target in targets:
        role = _mapping(target["role"], "target role")
        stage = _mapping(target["stage"], "target stage")
        base_name = str(target["base_name"])
        roles[base_name] = bootstrap.IdentityRole(
            base_name=base_name,
            role_id=str(target["role_id"]),
            display_name=str(target["display_name"]),
            identity_dna=str(role.get("identity_dna") or ""),
            costume=str(role.get("costume") or ""),
            stage_label=str(target["stage_label"]),
            stage_prompt=str(stage.get("prompt") or ""),
            head_path=Path(target["head_path"]),
            stage_id=str(target["stage_id"]),
        )
    return roles


def _dry_run(root: Path, manifest: Path, output_dir: Path) -> int:
    _scripts(root)
    result = _module("generate_images").run_batch(
        manifest,
        output_dir,
        dry_run=True,
        min_interval=0,
    )
    return len(result)


def plan_heads(
    root: Path,
    *,
    bases: Sequence[str],
    episode: int | None,
    all_finalized: bool,
    library_id: str | None,
    output_dir: Path,
    candidates: int = CANDIDATE_COUNT,
) -> dict[str, Any]:
    root = _root(root)
    output = output_dir if output_dir.is_absolute() else root / output_dir
    _ensure_candidate_output(root, output)
    records = finalized_heads(root)
    targets = select_heads(
        records,
        bases=bases,
        episode=episode,
        all_finalized=all_finalized,
        library_id=library_id,
    )
    roles = _identity_roles(root, targets)
    _scripts(root)
    bootstrap = _module("plan_identity_figure_bootstrap")
    bust_rows = bootstrap.build_bust_rows(
        roles,
        candidates=candidates,
        provider=PROVIDER,
        model=MODEL,
    )
    manifest = output / "manifests" / "bust_candidates.csv"
    bootstrap.write_manifest(manifest, bust_rows)
    planned = _dry_run(root, manifest, output / "bust_candidates")
    if planned != len(bust_rows):
        raise FigureSkillError(
            f"bust dry-run planned {planned} requests, expected {len(bust_rows)}"
        )
    plan = {
        "schema_version": 1,
        "skill": "generate-ming-character-figures",
        "candidate_count": candidates,
        "bust_size": BUST_SIZE,
        "figure_size": FIGURE_SIZE,
        "targets": {
            target["base_name"]: {
                key: value
                for key, value in target.items()
                if key not in {"role", "stage"}
            }
            for target in targets
        },
        "bust_manifest": str(manifest.resolve()),
        "bust_candidate_count": len(bust_rows),
        "dry_run": "accepted",
    }
    _atomic_json(output / "plan.json", plan)
    return {
        "status": "planned",
        "head_count": len(targets),
        "bust_candidate_count": len(bust_rows),
        "manifest": str(manifest.resolve()),
        "dry_run": "accepted",
    }


def _head_embeddings(
    root: Path,
    model_dir: Path,
) -> tuple[dict[str, Any], dict[str, str], dict[str, Any]]:
    _scripts(root)
    production = _module("produce_609_style_figures")
    records = finalized_heads(root)
    paths: dict[str, Path] = {}
    base_to_key: dict[str, str] = {}
    for record in records:
        key = f"{record['library_id']}::{record['base_name']}"
        paths[key] = Path(record["head_path"])
        base_to_key.setdefault(record["base_name"], key)
    embeddings, metadata = production.build_head_embeddings(
        paths,
        (root / model_dir).resolve(),
    )
    return embeddings, base_to_key, metadata


def _candidate_rows(manifest: Path) -> list[dict[str, str]]:
    with manifest.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def anchor_gate(
    root: Path,
    *,
    manifest: Path,
    candidates_dir: Path,
    selection_dir: Path,
    report_path: Path,
    model_dir: Path,
) -> dict[str, Any]:
    root = _root(root)
    manifest = _project_path(root, manifest).resolve()
    candidates = _project_path(root, candidates_dir).resolve()
    selection = _project_path(root, selection_dir).resolve()
    report = _project_path(root, report_path).resolve()
    _scripts(root)
    production = _module("produce_609_style_figures")
    embeddings, base_to_key, identity_metadata = _head_embeddings(root, model_dir)
    rows = _candidate_rows(manifest)
    results: list[dict[str, Any]] = []
    selected: dict[str, dict[str, Any]] = {}
    selection.mkdir(parents=True, exist_ok=True)
    for row in rows:
        base_name = str(row.get("base_name") or "")
        target = base_to_key.get(base_name)
        if target is None:
            results.append(
                {
                    "name": row.get("name"),
                    "base_name": base_name,
                    "accepted": False,
                    "issues": ["finalized head not found for target"],
                }
            )
            continue
        path = candidates / f"{row['name']}.png"
        if not path.is_file():
            results.append(
                {
                    "name": row["name"],
                    "base_name": base_name,
                    "accepted": False,
                    "issues": ["candidate_missing"],
                }
            )
            continue
        try:
            identity = production.evaluate_figure_identity(
                path,
                target=target,
                head_embeddings=embeddings,
                model_dir=(root / model_dir).resolve(),
                min_similarity=BUST_SIMILARITY,
                min_margin=IDENTITY_MARGIN,
                allow_competing=False,
            )
        except Exception as error:
            results.append(
                {
                    "name": row["name"],
                    "base_name": base_name,
                    "accepted": False,
                    "issues": [str(error)],
                }
            )
            continue
        item = {
            "name": row["name"],
            "base_name": base_name,
            "path": str(path),
            "identity": identity,
            "accepted": bool(identity.get("accepted")),
        }
        results.append(item)
        if item["accepted"]:
            previous = selected.get(base_name)
            if (
                previous is None
                or float(identity.get("similarity") or 0)
                > float(previous["identity"].get("similarity") or 0)
            ):
                selected[base_name] = item
    for base_name, item in selected.items():
        shutil.copy2(item["path"], selection / f"{base_name}.png")
    report_value = {
        "schema_version": 1,
        "status": (
            "accepted"
            if selected and all(
                record["base_name"] in selected for record in rows
            )
            else "rejected"
        ),
        "thresholds": {
            "identity_similarity": BUST_SIMILARITY,
            "identity_margin": IDENTITY_MARGIN,
        },
        "identity_metadata": identity_metadata,
        "selected": {
            base: {
                "name": item["name"],
                "path": str((selection / f"{base}.png").resolve()),
                "identity": item["identity"],
            }
            for base, item in sorted(selected.items())
        },
        "results": results,
    }
    _atomic_json(report, report_value)
    return report_value


def plan_figures(
    root: Path,
    *,
    plan_path: Path,
    anchors_dir: Path,
    output_dir: Path,
) -> dict[str, Any]:
    root = _root(root)
    plan_path = _project_path(root, plan_path).resolve()
    anchors = _project_path(root, anchors_dir).resolve()
    output = _project_path(root, output_dir).resolve()
    _ensure_candidate_output(root, output)
    plan = _load_json(plan_path, "figure plan")
    raw_targets = _mapping(plan.get("targets"), "figure plan targets")
    libraries = _libraries(root)
    stages = _bible_stage_index(libraries)
    targets: list[dict[str, Any]] = []
    for base_name, raw_target in raw_targets.items():
        target = dict(_mapping(raw_target, f"target {base_name}"))
        stage_record = stages.get((target["library_id"], base_name))
        if stage_record is None:
            raise FigureSkillError(f"target is no longer in the bible: {base_name}")
        targets.append({**stage_record, **target, "base_name": base_name})
    roles = _identity_roles(root, targets)
    anchor_map = {
        base_name: anchors / f"{base_name}.png" for base_name in roles
    }
    missing = [name for name, path in anchor_map.items() if not path.is_file()]
    if missing:
        raise FigureSkillError(
            "verified anchors are missing: " + ", ".join(sorted(missing))
        )
    _scripts(root)
    bootstrap = _module("plan_identity_figure_bootstrap")
    figure_rows = bootstrap.build_figure_rows(
        roles,
        anchors=anchor_map,
        candidates=int(plan.get("candidate_count") or CANDIDATE_COUNT),
        provider=PROVIDER,
        model=MODEL,
    )
    manifest = output / "manifests" / "figure_candidates.csv"
    bootstrap.write_manifest(manifest, figure_rows)
    planned = _dry_run(root, manifest, output / "figure_candidates")
    if planned != len(figure_rows):
        raise FigureSkillError(
            f"figure dry-run planned {planned}, expected {len(figure_rows)}"
        )
    summary = {
        "status": "planned",
        "figure_candidate_count": len(figure_rows),
        "manifest": str(manifest.resolve()),
        "dry_run": "accepted",
    }
    _atomic_json(output / "figure_plan.json", summary)
    return summary


def verify_figures(
    root: Path,
    *,
    manifest: Path,
    candidates_dir: Path,
    output: Path | None,
) -> dict[str, Any]:
    root = _root(root)
    manifest = _project_path(root, manifest).resolve()
    candidates = _project_path(root, candidates_dir).resolve()
    rows = _candidate_rows(manifest)
    issues: list[dict[str, Any]] = []
    hashes: dict[str, list[str]] = {}
    by_base: dict[str, int] = {}
    valid_count = 0
    for row in rows:
        base_name = str(row.get("base_name") or "")
        by_base[base_name] = by_base.get(base_name, 0) + 1
        path = candidates / f"{row.get('name', '')}.png"
        if not path.is_file():
            issues.append({"name": row.get("name"), "code": "missing"})
            continue
        try:
            with Image.open(path) as image:
                image.verify()
            with Image.open(path) as image:
                size = image.size
                image_format = image.format
        except (OSError, ValueError) as error:
            issues.append(
                {"name": row.get("name"), "code": "decode_failed", "error": str(error)}
            )
            continue
        if image_format != "PNG" or size != CANVAS:
            issues.append(
                {
                    "name": row.get("name"),
                    "code": "invalid_geometry",
                    "format": image_format,
                    "size": list(size),
                }
            )
            continue
        digest = _sha256(path)
        hashes.setdefault(digest, []).append(str(row.get("name")))
        valid_count += 1
    duplicates = [names for names in hashes.values() if len(names) > 1]
    expected_count = max(by_base.values(), default=0)
    variant_counts = {
        base: count
        for base, count in by_base.items()
        if count != expected_count
    }
    report = {
        "schema_version": 1,
        "status": (
            "accepted"
            if rows and not issues and not duplicates and not variant_counts
            else "rejected"
        ),
        "expected_candidates": len(rows),
        "valid_candidates": valid_count,
        "base_count": len(by_base),
        "candidates_per_base": expected_count,
        "duplicate_hashes": duplicates,
        "issues": issues,
        "variant_violations": variant_counts,
    }
    path = (
        _project_path(root, output)
        if output is not None
        else manifest.parent.parent / "reports" / "figure_generation_verification.json"
    )
    _atomic_json(path, report)
    report["report"] = str(path.resolve())
    return report


def final_gate(
    root: Path,
    *,
    manifest: Path,
    candidates_dir: Path,
    selection_dir: Path,
    report_path: Path,
    model_dir: Path,
) -> dict[str, Any]:
    root = _root(root)
    manifest = _project_path(root, manifest).resolve()
    candidates = _project_path(root, candidates_dir).resolve()
    selection = _project_path(root, selection_dir).resolve()
    report_path = _project_path(root, report_path).resolve()
    normalized = report_path.parent / "normalized_candidates"
    _scripts(root)
    production = _module("produce_609_style_figures")
    embeddings, base_to_key, identity_metadata = _head_embeddings(root, model_dir)
    selection.mkdir(parents=True, exist_ok=True)
    normalized.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    selected: dict[str, dict[str, Any]] = {}
    for row in _candidate_rows(manifest):
        name = str(row.get("name") or "")
        base_name = str(row.get("base_name") or "")
        target = base_to_key.get(base_name)
        source = candidates / f"{name}.png"
        if target is None or not source.is_file():
            results.append(
                {
                    "name": name,
                    "base_name": base_name,
                    "accepted": False,
                    "issues": [
                        "finalized head not found"
                        if target is None
                        else "candidate_missing"
                    ],
                }
            )
            continue
        destination = normalized / f"{name}.png"
        try:
            production.normalize_figure_image(source, destination)
            metrics = production.figure_metrics(destination)
            identity = production.evaluate_figure_identity(
                destination,
                target=target,
                head_embeddings=embeddings,
                model_dir=(root / model_dir).resolve(),
                min_similarity=FIGURE_SIMILARITY,
                min_margin=IDENTITY_MARGIN,
                allow_competing=False,
            )
        except Exception as error:
            results.append(
                {
                    "name": name,
                    "base_name": base_name,
                    "accepted": False,
                    "issues": [str(error)],
                }
            )
            continue
        accepted = bool(metrics.get("accepted")) and bool(identity.get("accepted"))
        item = {
            "name": name,
            "base_name": base_name,
            "normalized_path": str(destination),
            "metrics": metrics,
            "identity": identity,
            "accepted": accepted,
        }
        results.append(item)
        if accepted:
            previous = selected.get(base_name)
            if (
                previous is None
                or float(identity.get("similarity") or 0)
                > float(previous["identity"].get("similarity") or 0)
            ):
                selected[base_name] = item
    for base_name, item in selected.items():
        shutil.copy2(
            item["normalized_path"],
            selection / f"{base_name}.png",
        )
    report = {
        "schema_version": 1,
        "status": (
            "accepted"
            if selected
            and all(
                str(row.get("base_name") or "") in selected
                for row in _candidate_rows(manifest)
            )
            else "rejected"
        ),
        "thresholds": {
            "identity_similarity": FIGURE_SIMILARITY,
            "identity_margin": IDENTITY_MARGIN,
            "canvas": list(CANVAS),
        },
        "identity_metadata": identity_metadata,
        "selected": {
            base: {
                "name": item["name"],
                "path": str((selection / f"{base}.png").resolve()),
                "metrics": item["metrics"],
                "identity": item["identity"],
            }
            for base, item in sorted(selected.items())
        },
        "results": results,
    }
    _atomic_json(report_path, report)
    return report


def doctor(root: Path) -> dict[str, Any]:
    root = _root(root)
    missing = [value for value in REQUIRED_FILES if not (root / value).is_file()]
    dependencies: dict[str, str] = {}
    for name in ("PIL", "numpy", "onnxruntime"):
        try:
            module = importlib.import_module(name)
            dependencies[name] = str(getattr(module, "__version__", "available"))
        except Exception as error:  # pragma: no cover - environment dependent
            dependencies[name] = f"missing: {error}"
    models = sorted(
        path.name for path in (root / DEFAULT_MODEL_DIR).glob("*.onnx")
    )
    heads = finalized_heads(root)
    return {
        "schema_version": 1,
        "root": str(root),
        "status": (
            "accepted"
            if not missing
            and heads
            and all(not value.startswith("missing:") for value in dependencies.values())
            else "rejected"
        ),
        "missing": missing,
        "dependencies": dependencies,
        "model_files": models,
        "finalized_head_count": len(heads),
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate 609-style full-body candidates from finalized heads."
    )
    parser.add_argument("--root", type=Path, default=_project_root())
    commands = parser.add_subparsers(dest="command", required=True)

    doctor_parser = commands.add_parser("doctor")
    doctor_parser.add_argument("--output", type=Path)

    plan = commands.add_parser("plan")
    plan.add_argument("--base-name", action="append", default=[])
    plan.add_argument("--episode", type=int)
    plan.add_argument("--all-finalized", action="store_true")
    plan.add_argument("--library-id")
    plan.add_argument("--candidates", type=int, default=CANDIDATE_COUNT)
    plan.add_argument("--output-dir", type=Path, required=True)

    anchor = commands.add_parser("anchor-gate")
    anchor.add_argument("--manifest", type=Path, required=True)
    anchor.add_argument("--candidates-dir", type=Path, required=True)
    anchor.add_argument("--selection-dir", type=Path, required=True)
    anchor.add_argument("--report", type=Path, required=True)
    anchor.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)

    figures = commands.add_parser("figure-plan")
    figures.add_argument("--plan", type=Path, required=True)
    figures.add_argument("--anchors-dir", type=Path, required=True)
    figures.add_argument("--output-dir", type=Path, required=True)

    verify = commands.add_parser("verify")
    verify.add_argument("--manifest", type=Path, required=True)
    verify.add_argument("--candidates-dir", type=Path, required=True)
    verify.add_argument("--output", type=Path)

    gate = commands.add_parser("final-gate")
    gate.add_argument("--manifest", type=Path, required=True)
    gate.add_argument("--candidates-dir", type=Path, required=True)
    gate.add_argument("--selection-dir", type=Path, required=True)
    gate.add_argument("--report", type=Path, required=True)
    gate.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        root = _root(args.root)
        if args.command == "doctor":
            result = doctor(root)
            if args.output:
                _atomic_json(_project_path(root, args.output), result)
        elif args.command == "plan":
            result = plan_heads(
                root,
                bases=tuple(args.base_name),
                episode=args.episode,
                all_finalized=args.all_finalized,
                library_id=args.library_id,
                output_dir=args.output_dir,
                candidates=args.candidates,
            )
        elif args.command == "anchor-gate":
            result = anchor_gate(
                root,
                manifest=args.manifest,
                candidates_dir=args.candidates_dir,
                selection_dir=args.selection_dir,
                report_path=args.report,
                model_dir=args.model_dir,
            )
        elif args.command == "figure-plan":
            result = plan_figures(
                root,
                plan_path=args.plan,
                anchors_dir=args.anchors_dir,
                output_dir=args.output_dir,
            )
        elif args.command == "verify":
            result = verify_figures(
                root,
                manifest=args.manifest,
                candidates_dir=args.candidates_dir,
                output=args.output,
            )
        else:
            result = final_gate(
                root,
                manifest=args.manifest,
                candidates_dir=args.candidates_dir,
                selection_dir=args.selection_dir,
                report_path=args.report,
                model_dir=args.model_dir,
            )
    except (FigureSkillError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("status") in {"accepted", "planned"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
