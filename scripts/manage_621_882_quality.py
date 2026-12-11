from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image

try:
    from scripts import audit_review_candidate_quality, head_review_app
except ImportError:
    import audit_review_candidate_quality  # type: ignore[no-redef]
    import head_review_app  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPORT = ROOT / "review" / "head_review" / "candidate_quality_report.json"
DEFAULT_OUTPUT = ROOT / "review" / "head_review" / "quality_621_882.json"
DEFAULT_QUALITY_MANIFEST = ROOT / "review" / "head_review" / "candidate_quality.json"
DEFAULT_QUARANTINE = (
    ROOT
    / "review"
    / "head_review"
    / "rejected_candidates"
    / "quality_below_70_621_882"
)
DEFAULT_SELECTION_ROOT = ROOT / "productions" / "621_882_head_candidates_20261209" / "selected"
DEFAULT_STYLE_MEASUREMENTS = (
    DEFAULT_SELECTION_ROOT.parent
    / "reports"
    / "qualified_accepted_measurements_v6.json"
)
BIBLE = ROOT / "character_refs" / "_character_bible.json"
EPISODE_RANGE = (621, 882)
MINIMUM_SCORE = 70.0
MINIMUM_CANDIDATES = 3
EXPECTED_SIZE = (1792, 1024)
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


def target_bases(
    *,
    bible_path: Path = BIBLE,
    episode_range: tuple[int, int] = EPISODE_RANGE,
) -> dict[str, dict[str, Any]]:
    del bible_path
    data = head_review_app.build_review_data(head_review_app.ROOT)
    result: dict[str, dict[str, Any]] = {}
    for role in data.get("roles", []):
        if not isinstance(role, Mapping):
            continue
        for stage in role.get("stages", []):
            if not isinstance(stage, Mapping):
                continue
            appearances = [
                int(value)
                for value in stage.get("appearances", [])
                if isinstance(value, (int, float)) or str(value).isdigit()
            ]
            if not any(
                episode_range[0] <= episode <= episode_range[1]
                for episode in appearances
            ):
                continue
            base_name = str(stage.get("base_name") or "")
            if not base_name:
                continue
            result.setdefault(
                base_name,
                {
                    "base_name": base_name,
                    "role_id": str(role.get("role_id") or ""),
                    "stage_id": str(stage.get("stage_id") or ""),
                    "display_name": str(role.get("display_name") or ""),
                    "stage_label": str(stage.get("stage_label") or ""),
                    "first_episode": int(role.get("first_episode") or 0),
                    "appearances": appearances,
                },
            )
    return result


def assess_quality(
    report: Mapping[str, Any],
    targets: Mapping[str, Mapping[str, Any]],
    *,
    minimum_score: float = MINIMUM_SCORE,
    minimum_candidates: int = MINIMUM_CANDIDATES,
    episode_range: tuple[int, int] = EPISODE_RANGE,
) -> dict[str, Any]:
    rows = report.get("rows")
    if not isinstance(rows, list):
        raise ValueError("quality report has no rows list")
    by_base: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen_qualified_hashes: dict[str, set[str]] = defaultdict(set)
    protected_low: list[dict[str, Any]] = []
    low_candidates: list[dict[str, Any]] = []
    for raw in rows:
        if not isinstance(raw, Mapping) or raw.get("kind") != "head":
            continue
        base_name = str(raw.get("base_name") or "")
        relative_path = str(raw.get("relative_path") or "")
        if base_name not in targets:
            continue
        quality = raw.get("quality")
        if not isinstance(quality, Mapping):
            continue
        score = quality.get("score")
        score_value = float(score) if isinstance(score, (int, float)) else None
        measurements = quality.get("measurements")
        width = (
            int(measurements.get("width") or 0)
            if isinstance(measurements, Mapping)
            else 0
        )
        height = (
            int(measurements.get("height") or 0)
            if isinstance(measurements, Mapping)
            else 0
        )
        face_count = (
            int(measurements.get("face_count") or 0)
            if isinstance(measurements, Mapping)
            else 0
        )
        raw_hard_failures = quality.get("hard_failures")
        hard_failures = (
            [str(value) for value in raw_hard_failures]
            if isinstance(raw_hard_failures, list)
            else ["missing_hard_failures"]
        )
        raw_disqualifying = quality.get("disqualifying_failures")
        disqualifying_failures = (
            [str(value) for value in raw_disqualifying]
            if isinstance(raw_disqualifying, list)
            else ["missing_disqualifying_failures"]
        )
        item = {
            "candidate_id": raw.get("candidate_id"),
            "base_name": base_name,
            "role_id": raw.get("role_id"),
            "stage_id": raw.get("stage_id"),
            "relative_path": str(raw.get("relative_path") or ""),
            "sha256": str(raw.get("sha256") or ""),
            "score": score_value,
            "grade": quality.get("grade"),
            "protected": bool(raw.get("protected")),
            "width": width,
            "height": height,
            "face_count": face_count,
            "hard_failures": hard_failures,
            "disqualifying_failures": disqualifying_failures,
        }
        strict_failures = list(
            dict.fromkeys([*hard_failures, *disqualifying_failures])
        )
        if GEOMETRIC_WARP_TOKEN in relative_path:
            strict_failures.append("geometric_warp_not_allowed")
        if (width, height) != EXPECTED_SIZE:
            strict_failures.append("image_size_not_1792x1024")
        if face_count != 1:
            strict_failures.append("face_count_not_one")
        if not item["sha256"]:
            strict_failures.append("missing_sha256")
        item["strict_failures"] = list(dict.fromkeys(strict_failures))
        qualified = (
            score_value is not None
            and score_value >= minimum_score
            and not item["strict_failures"]
        )
        if qualified and item["sha256"] in seen_qualified_hashes[base_name]:
            item["strict_failures"].append("duplicate_sha256")
            qualified = False
        if qualified:
            by_base[base_name].append(item)
            seen_qualified_hashes[base_name].add(item["sha256"])
        elif item["protected"]:
            protected_low.append(item)
        else:
            low_candidates.append(item)
    coverage: dict[str, Any] = {}
    unmet: list[str] = []
    for base_name, target in sorted(targets.items()):
        qualified = sorted(
            by_base.get(base_name, []),
            key=lambda item: (-float(item["score"]), str(item["candidate_id"])),
        )
        record = {
            **dict(target),
            "qualified_count": len(qualified),
            "qualified": qualified,
        }
        coverage[base_name] = record
        if len(qualified) < minimum_candidates:
            unmet.append(base_name)
    return {
        "schema_version": 2,
        "status": "accepted" if not unmet else "blocked",
        "episode_range": list(episode_range),
        "minimum_score": minimum_score,
        "minimum_candidates": minimum_candidates,
        "required_size": list(EXPECTED_SIZE),
        "required_face_count": 1,
        "required_hard_failures": [],
        "target_count": len(targets),
        "covered_count": len(targets) - len(unmet),
        "unmet_count": len(unmet),
        "unmet_bases": unmet,
        "qualified_candidate_count": sum(len(values) for values in by_base.values()),
        "low_candidate_count": len(low_candidates),
        "protected_low_count": len(protected_low),
        "low_candidates": low_candidates,
        "protected_low": protected_low,
        "coverage": coverage,
    }


def cleanup_low_quality(
    assessment: Mapping[str, Any],
    *,
    root: Path = ROOT,
    quarantine_root: Path = DEFAULT_QUARANTINE,
    apply: bool = False,
) -> dict[str, Any]:
    root = root.resolve()
    quarantine_root = quarantine_root.resolve()
    low = assessment.get("low_candidates")
    if not isinstance(low, list):
        raise ValueError("assessment has no low_candidates list")
    moved: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for raw in low:
        if not isinstance(raw, Mapping):
            continue
        relative_path = str(raw.get("relative_path") or "")
        source = (root / relative_path).resolve()
        try:
            source.relative_to(root)
        except ValueError:
            skipped.append({**dict(raw), "reason": "outside_project"})
            continue
        if not source.is_file():
            skipped.append({**dict(raw), "reason": "missing"})
            continue
        destination = (quarantine_root / relative_path).resolve()
        try:
            destination.relative_to(quarantine_root)
        except ValueError:
            skipped.append({**dict(raw), "reason": "outside_quarantine"})
            continue
        record = {
            **dict(raw),
            "source_path": source.relative_to(root).as_posix(),
            "quarantine_path": destination.relative_to(root).as_posix(),
        }
        if apply:
            audit_review_candidate_quality._quarantine(
                root,
                relative_path,
                quarantine_root,
            )
            record["action"] = "quarantined"
        else:
            record["action"] = "would_quarantine"
        moved.append(record)
    return {
        "schema_version": 1,
        "status": "applied" if apply else "dry_run",
        "candidate_count": len(moved),
        "skipped": skipped,
        "candidates": moved,
        "quarantine_root": str(quarantine_root),
    }


def audit_quarantine(
    *,
    root: Path = ROOT,
    quarantine_root: Path = DEFAULT_QUARANTINE,
    manifest_path: Path = DEFAULT_QUALITY_MANIFEST,
) -> dict[str, Any]:
    root = root.resolve()
    quarantine_root = quarantine_root.resolve()
    manifest = _load_json(manifest_path)
    candidates = manifest.get("candidates")
    if not isinstance(candidates, list):
        raise ValueError("quality manifest has no candidates list")
    by_path = {
        str(candidate.get("relative_path") or ""): candidate
        for candidate in candidates
        if isinstance(candidate, Mapping)
    }
    records: list[dict[str, Any]] = []
    unknown: list[str] = []
    total_bytes = 0
    for path in sorted(quarantine_root.rglob("*.png")):
        try:
            original = path.relative_to(quarantine_root).as_posix()
        except ValueError:
            continue
        total_bytes += path.stat().st_size
        candidate = by_path.get(original)
        if not isinstance(candidate, Mapping):
            unknown.append(original)
            continue
        quality = candidate.get("quality")
        quality = quality if isinstance(quality, Mapping) else {}
        measurements = quality.get("measurements")
        measurements = (
            measurements if isinstance(measurements, Mapping) else {}
        )
        records.append(
            {
                "relative_path": original,
                "quarantine_path": path.relative_to(root).as_posix(),
                "sha256": str(candidate.get("sha256") or ""),
                "score": quality.get("score"),
                "grade": quality.get("grade"),
                "width": measurements.get("width"),
                "height": measurements.get("height"),
                "face_count": measurements.get("face_count"),
                "hard_failures": list(quality.get("hard_failures") or []),
                "disqualifying_failures": list(
                    quality.get("disqualifying_failures") or []
                ),
                "current_size": path.stat().st_size,
            }
        )
    return {
        "schema_version": 1,
        "status": "accepted" if not unknown else "review",
        "quarantine_root": str(quarantine_root),
        "candidate_count": len(records),
        "unknown_count": len(unknown),
        "total_bytes": total_bytes,
        "unknown": unknown,
        "candidates": records,
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_style_metrics_index(
    path: Path | None,
) -> dict[str, dict[str, Any]]:
    if path is None or not path.is_file():
        return {}
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = (
        value.get("records") or value.get("measurements") or value.get("rows")
        if isinstance(value, Mapping)
        else value
    )
    if not isinstance(rows, list):
        return {}
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        sha256 = str(row.get("sha256") or "")
        metrics = row.get("style_metrics")
        if not isinstance(metrics, Mapping):
            quality = row.get("quality")
            if isinstance(quality, Mapping):
                metrics = quality.get("measurements")
        if sha256 and isinstance(metrics, Mapping):
            result[sha256] = dict(metrics)
    return result


def _style_distance(
    first: Mapping[str, Any],
    second: Mapping[str, Any],
) -> float:
    scales = (
        ("flat_ratio", 0.25),
        ("edge_density", 0.08),
        ("palette_80", 16.0),
        ("mean_luma", 60.0),
        ("mean_saturation", 0.30),
    )
    squared = [
        ((float(first.get(key) or 0.0) - float(second.get(key) or 0.0)) / scale)
        ** 2
        for key, scale in scales
    ]
    return math.sqrt(sum(squared) / len(squared))


def _style_coherent_top_three(
    standard: Sequence[Mapping[str, Any]],
    *,
    preferred_sha256: str = "",
    style_index: Mapping[str, Mapping[str, Any]],
) -> tuple[list[Mapping[str, Any]], str]:
    if not standard:
        return [], ""
    preferred = next(
        (
            item
            for item in standard
            if str(item.get("sha256") or "") == preferred_sha256
        ),
        None,
    )
    anchor = preferred or standard[0]
    anchor_sha256 = str(anchor.get("sha256") or "")
    anchor_metrics = style_index.get(anchor_sha256)
    remaining = [
        item
        for item in standard
        if str(item.get("sha256") or "") != anchor_sha256
    ]
    if anchor_metrics is None:
        return [anchor, *remaining[:2]], anchor_sha256
    remaining.sort(
        key=lambda item: (
            _style_distance(
                anchor_metrics,
                style_index.get(str(item.get("sha256") or ""), {}),
            )
            if str(item.get("sha256") or "") in style_index
            else float("inf"),
            -float(item.get("score") or 0.0),
            str(item.get("candidate_id") or ""),
        )
    )
    return [anchor, *remaining[:2]], anchor_sha256


def _parse_candidate_path_filters(
    values: Sequence[str],
) -> dict[str, tuple[str, ...]]:
    result: dict[str, tuple[str, ...]] = {}
    for value in values:
        base_name, separator, token = value.partition("=")
        base_name = base_name.strip()
        token = token.strip()
        if not separator or not base_name or not token:
            raise ValueError(
                "candidate path filter must use BASE=SUBSTRING syntax"
            )
        result[base_name] = (*result.get(base_name, ()), token)
    return result


def materialize_top_three(
    assessment: Mapping[str, Any],
    *,
    root: Path = ROOT,
    selection_root: Path = DEFAULT_SELECTION_ROOT,
    report_path: Path | None = None,
    preferred_sha256: Mapping[str, str] | None = None,
    style_measurements: Path | None = None,
    style_report: Path | None = None,
    candidate_path_filters: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, Any]:
    if assessment.get("status") != "accepted":
        raise ValueError("quality assessment is not accepted")
    coverage = assessment.get("coverage")
    if not isinstance(coverage, Mapping):
        raise ValueError("assessment has no coverage object")
    root = root.resolve()
    selection_root = selection_root.resolve()
    style_index = _load_style_metrics_index(style_report)
    style_index.update(_load_style_metrics_index(style_measurements))
    records: list[dict[str, Any]] = []
    selected_hashes: set[str] = set()
    for base_name, raw in sorted(coverage.items()):
        if not isinstance(raw, Mapping):
            continue
        qualified = raw.get("qualified")
        if not isinstance(qualified, list) or len(qualified) < 3:
            raise ValueError(f"base does not have three qualified candidates: {base_name}")
        standard = []
        base_hashes: set[str] = set()
        for item in qualified:
            if not isinstance(item, Mapping):
                continue
            if GEOMETRIC_WARP_TOKEN in str(item.get("relative_path") or ""):
                continue
            if int(item.get("width") or 0) != EXPECTED_SIZE[0]:
                continue
            if int(item.get("height") or 0) != EXPECTED_SIZE[1]:
                continue
            if int(item.get("face_count") or 0) != 1:
                continue
            if item.get("hard_failures") or item.get("disqualifying_failures"):
                continue
            sha256 = str(item.get("sha256") or "")
            if not sha256 or sha256 in base_hashes or sha256 in selected_hashes:
                continue
            filters = (candidate_path_filters or {}).get(base_name, ())
            if filters and not any(
                token in str(item.get("relative_path") or "")
                for token in filters
            ):
                continue
            base_hashes.add(sha256)
            standard.append(item)
        if len(standard) < 3:
            raise ValueError(
                f"base does not have three unique strict qualified candidates: {base_name}"
            )
        preferred = (preferred_sha256 or {}).get(base_name)
        if preferred and not any(
            str(item.get("sha256") or "") == preferred
            for item in standard
        ):
            raise ValueError(
                f"joint representative is not strict-qualified: {base_name}"
            )
        selected_standard, style_anchor_sha256 = _style_coherent_top_three(
            standard,
            preferred_sha256=preferred or "",
            style_index=style_index,
        )
        anchor_metrics = style_index.get(style_anchor_sha256)
        for index, item in enumerate(selected_standard[:3], 1):
            if not isinstance(item, Mapping):
                raise ValueError(f"invalid qualified candidate for {base_name}")
            score = float(item.get("score") or 0.0)
            if score < 70:
                raise ValueError(f"candidate below score 70: {item.get('candidate_id')}")
            source = (root / str(item["relative_path"])).resolve()
            source.relative_to(root)
            if not source.is_file():
                raise FileNotFoundError(source)
            source_sha256 = _sha256(source)
            if source_sha256 != str(item["sha256"]):
                raise ValueError(
                    f"source hash does not match quality report: {source}"
                )
            with Image.open(source) as image:
                if image.size != EXPECTED_SIZE:
                    raise ValueError(
                        f"source image is not 1792x1024: {source}"
                    )
            destination = selection_root / f"{base_name}__q{index:02d}.png"
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_name(
                f".{destination.name}.{os.getpid()}.tmp"
            )
            try:
                shutil.copyfile(source, temporary)
                if _sha256(source) != _sha256(temporary):
                    raise ValueError(f"copy verification failed: {source}")
                os.replace(temporary, destination)
            finally:
                temporary.unlink(missing_ok=True)
            records.append(
                {
                    "base_name": base_name,
                    "rank": index,
                    "score": score,
                    "display_name": str(raw.get("display_name") or base_name),
                    "stage_id": str(raw.get("stage_id") or ""),
                    "stage_label": str(raw.get("stage_label") or ""),
                    "first_episode": int(raw.get("first_episode") or 0),
                    "appearances": list(raw.get("appearances") or []),
                    "source_path": source.relative_to(root).as_posix(),
                    "selected_path": destination.relative_to(root).as_posix(),
                    "sha256": source_sha256,
                    "style_anchor_sha256": style_anchor_sha256,
                    "style_distance_to_anchor": (
                        round(
                            _style_distance(
                                anchor_metrics,
                                style_index.get(source_sha256, {}),
                            ),
                            6,
                        )
                        if anchor_metrics is not None
                        and source_sha256 in style_index
                        else None
                    ),
                    "face_count": int(item.get("face_count") or 0),
                    "hard_failures": list(item.get("hard_failures") or []),
                    "disqualifying_failures": list(
                        item.get("disqualifying_failures") or []
                    ),
                }
            )
            selected_hashes.add(source_sha256)
    result = {
        "schema_version": 2,
        "status": "accepted",
        "base_count": len(coverage),
        "selected_count": len(records),
        "unique_sha256_count": len({str(item["sha256"]) for item in records}),
        "minimum_score": min(float(item["score"]) for item in records),
        "required_size": list(EXPECTED_SIZE),
        "required_face_count": 1,
        "selection_root": str(selection_root),
        "style_measurements": (
            str(style_measurements.resolve())
            if style_measurements is not None
            else None
        ),
        "style_report": (
            str(style_report.resolve())
            if style_report is not None
            else None
        ),
        "records": records,
    }
    report = report_path or (
        ROOT
        / "productions"
        / "621_882_head_candidates_20261209"
        / "reports"
        / "high_quality_selection.json"
    )
    _write_json(report, result)
    summary = {key: value for key, value in result.items() if key != "records"}
    summary["contact_sheets"] = render_selection_contact_sheets(
        result,
        root=root,
        output_dir=selection_root.parent / "review",
    )
    return summary


def render_selection_contact_sheets(
    selection: Mapping[str, Any],
    *,
    root: Path = ROOT,
    output_dir: Path | None = None,
) -> list[dict[str, Any]]:
    try:
        from scripts.audit_1_608_style_pilot import _write_contact_sheet
    except ImportError:
        from audit_1_608_style_pilot import _write_contact_sheet  # type: ignore[no-redef]

    records = selection.get("records")
    if not isinstance(records, list):
        raise ValueError("selection has no records list")
    root = root.resolve()
    output_dir = (
        output_dir
        or root
        / "productions"
        / "621_882_head_candidates_20261209"
        / "review"
    ).resolve()
    groups = {
        "621_630": (621, 630),
        "631_700": (631, 700),
        "701_750": (701, 750),
        "751_810": (751, 810),
        "811_882": (811, 882),
    }
    rendered: list[dict[str, Any]] = []
    for label, (start, end) in groups.items():
        group_records: list[dict[str, Any]] = []
        for raw in records:
            if not isinstance(raw, Mapping):
                continue
            appearances = [
                int(value)
                for value in raw.get("appearances", [])
                if isinstance(value, (int, float)) or str(value).isdigit()
            ]
            in_range = [value for value in appearances if 621 <= value <= 882]
            anchor = min(in_range) if in_range else int(raw.get("first_episode") or 0)
            if not (start <= anchor <= end):
                continue
            group_records.append(
                {
                    "path": str(root / str(raw["selected_path"])),
                    "display_name": str(raw.get("display_name") or raw["base_name"]),
                    "stage_id": str(raw.get("stage_id") or ""),
                    "variant": f"q{raw.get('rank')} · {raw.get('score')}",
                    "face_count": 1,
                    "identity_similarity": None,
                    "style_status": f"score {raw.get('score')}",
                }
            )
        if not group_records:
            continue
        destination = output_dir / f"selected_{label}.jpg"
        _write_contact_sheet(
            group_records,
            destination=destination,
            columns=6,
            title=f"621-882 high-quality head candidates · {start}-{end}",
        )
        rendered.append(
            {
                "episode_range": [start, end],
                "path": str(destination),
                "record_count": len(group_records),
            }
        )
    return rendered


def verify_selection(
    assessment: Mapping[str, Any],
    selection: Mapping[str, Any],
    *,
    root: Path = ROOT,
) -> dict[str, Any]:
    if assessment.get("status") != "accepted":
        raise ValueError("quality assessment is not accepted")
    coverage = assessment.get("coverage")
    records = selection.get("records")
    if not isinstance(coverage, Mapping):
        raise ValueError("assessment has no coverage object")
    if not isinstance(records, list):
        raise ValueError("selection has no records list")
    root = root.resolve()
    minimum_candidates = int(
        assessment.get("minimum_candidates") or MINIMUM_CANDIDATES
    )
    target_count = int(assessment.get("target_count") or len(coverage))
    expected_count = target_count * minimum_candidates
    issues: list[dict[str, Any]] = []
    per_base: Counter[str] = Counter()
    hashes: Counter[str] = Counter()
    scores: list[float] = []
    qualified_by_base: dict[str, set[str]] = {}
    for base_name, raw in coverage.items():
        if not isinstance(raw, Mapping):
            continue
        qualified = raw.get("qualified")
        if not isinstance(qualified, list):
            qualified = []
        qualified_by_base[str(base_name)] = {
            str(item.get("sha256") or "")
            for item in qualified
            if isinstance(item, Mapping)
        }
    for raw in records:
        if not isinstance(raw, Mapping):
            issues.append({"reason": "invalid_record"})
            continue
        base_name = str(raw.get("base_name") or "")
        selected_path = str(raw.get("selected_path") or "")
        source_path = str(raw.get("source_path") or "")
        per_base[base_name] += 1
        if base_name not in coverage:
            issues.append(
                {"reason": "unknown_base", "base_name": base_name}
            )
        path = (root / selected_path).resolve()
        try:
            path.relative_to(root)
        except ValueError:
            issues.append(
                {
                    "reason": "outside_project",
                    "base_name": base_name,
                    "selected_path": selected_path,
                }
            )
            continue
        if not path.is_file():
            issues.append(
                {
                    "reason": "missing_file",
                    "base_name": base_name,
                    "selected_path": selected_path,
                }
            )
            continue
        digest = _sha256(path)
        hashes[digest] += 1
        if digest != str(raw.get("sha256") or ""):
            issues.append(
                {
                    "reason": "sha256_mismatch",
                    "base_name": base_name,
                    "selected_path": selected_path,
                }
            )
        if digest not in qualified_by_base.get(base_name, set()):
            issues.append(
                {
                    "reason": "not_in_strict_qualified_set",
                    "base_name": base_name,
                    "selected_path": selected_path,
                }
            )
        if GEOMETRIC_WARP_TOKEN in source_path:
            issues.append(
                {
                    "reason": "geometric_warp_not_allowed",
                    "base_name": base_name,
                    "selected_path": selected_path,
                    "source_path": source_path,
                }
            )
        try:
            with Image.open(path) as image:
                if image.size != EXPECTED_SIZE:
                    issues.append(
                        {
                            "reason": "wrong_size",
                            "base_name": base_name,
                            "selected_path": selected_path,
                            "size": list(image.size),
                        }
                    )
        except Exception as error:
            issues.append(
                {
                    "reason": "unreadable_image",
                    "base_name": base_name,
                    "selected_path": selected_path,
                    "error": str(error),
                }
            )
            continue
        score = float(raw.get("score") or 0.0)
        scores.append(score)
        if score < 70:
            issues.append(
                {
                    "reason": "score_below_70",
                    "base_name": base_name,
                    "selected_path": selected_path,
                    "score": score,
                }
            )
        if int(raw.get("face_count") or 0) != 1:
            issues.append(
                {
                    "reason": "face_count_not_one",
                    "base_name": base_name,
                    "selected_path": selected_path,
                }
            )
        if raw.get("hard_failures") or raw.get("disqualifying_failures"):
            issues.append(
                {
                    "reason": "hard_failure",
                    "base_name": base_name,
                    "selected_path": selected_path,
                }
            )
        if not source_path:
            issues.append(
                {
                    "reason": "missing_source_path",
                    "base_name": base_name,
                    "selected_path": selected_path,
                }
            )
    for base_name in coverage:
        if per_base[str(base_name)] != minimum_candidates:
            issues.append(
                {
                    "reason": "wrong_base_count",
                    "base_name": str(base_name),
                    "count": per_base[str(base_name)],
                }
            )
    duplicates = [
        {"sha256": digest, "count": count}
        for digest, count in sorted(hashes.items())
        if count > 1
    ]
    for duplicate in duplicates:
        issues.append({"reason": "duplicate_sha256", **duplicate})
    if len(records) != expected_count:
        issues.append(
            {
                "reason": "wrong_record_count",
                "expected": expected_count,
                "actual": len(records),
            }
        )
    return {
        "schema_version": 1,
        "status": "accepted" if not issues else "rejected",
        "target_count": target_count,
        "expected_selected_count": expected_count,
        "selected_count": len(records),
        "unique_sha256_count": len(hashes),
        "minimum_score": min(scores) if scores else None,
        "required_size": list(EXPECTED_SIZE),
        "required_face_count": 1,
        "issue_count": len(issues),
        "issues": issues,
    }


def write_identity_measurement_manifest(
    selection: Mapping[str, Any],
    template_manifest: Path,
    output_path: Path,
    *,
    root: Path = ROOT,
) -> dict[str, Any]:
    records = selection.get("records")
    if not isinstance(records, list):
        raise ValueError("selection has no records list")
    import csv

    root = root.resolve()
    templates: dict[str, dict[str, str]] = {}
    with template_manifest.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            base_name = str(row.get("base_name") or "")
            if base_name:
                templates.setdefault(base_name, dict(row))
    rows: list[dict[str, Any]] = []
    for raw in records:
        if not isinstance(raw, Mapping):
            continue
        base_name = str(raw.get("base_name") or "")
        template = templates.get(base_name)
        if template is None:
            raise ValueError(f"identity template is missing: {base_name}")
        selected_path = (root / str(raw["selected_path"])).resolve()
        rows.append(
            {
                "name": selected_path.stem,
                "base_name": base_name,
                "role_id": str(template["role_id"]),
                "path": str(selected_path),
                "identity_reference": str(template["identity_reference"]),
                "origin": f"621-882 strict selection q{int(raw['rank']):02d}",
            }
        )
    rows.sort(key=lambda row: (str(row["base_name"]), str(row["name"])))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(
        f".{output_path.name}.{os.getpid()}.tmp"
    )
    try:
        with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=(
                    "name",
                    "base_name",
                    "role_id",
                    "path",
                    "identity_reference",
                    "origin",
                ),
            )
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, output_path)
    finally:
        temporary.unlink(missing_ok=True)
    return {
        "schema_version": 1,
        "status": "written",
        "row_count": len(rows),
        "base_count": len({str(row["base_name"]) for row in rows}),
        "manifest": str(output_path.resolve()),
    }


def write_qualified_identity_manifest(
    assessment: Mapping[str, Any],
    template_manifest: Path,
    output_path: Path,
    *,
    root: Path = ROOT,
) -> dict[str, Any]:
    coverage = assessment.get("coverage")
    if not isinstance(coverage, Mapping):
        raise ValueError("assessment has no coverage object")
    import csv

    root = root.resolve()
    templates: dict[str, dict[str, str]] = {}
    with template_manifest.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            base_name = str(row.get("base_name") or "")
            if base_name:
                templates.setdefault(base_name, dict(row))
    rows: list[dict[str, Any]] = []
    for base_name, raw in sorted(coverage.items()):
        if not isinstance(raw, Mapping):
            continue
        template = templates.get(str(base_name))
        if template is None:
            raise ValueError(f"identity template is missing: {base_name}")
        qualified = raw.get("qualified")
        if not isinstance(qualified, list):
            continue
        for candidate in qualified:
            if not isinstance(candidate, Mapping):
                continue
            sha256 = str(candidate.get("sha256") or "")
            if not sha256:
                continue
            rows.append(
                {
                    "name": f"{base_name}__qualified_{sha256[:12]}",
                    "base_name": str(base_name),
                    "role_id": str(template.get("role_id") or ""),
                    "path": str((root / str(candidate["relative_path"])).resolve()),
                    "identity_reference": str(template["identity_reference"]),
                    "origin": "621-882 strict qualified pool",
                }
            )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(
        f".{output_path.name}.{os.getpid()}.tmp"
    )
    try:
        with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=(
                    "name",
                    "base_name",
                    "role_id",
                    "path",
                    "identity_reference",
                    "origin",
                ),
            )
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, output_path)
    finally:
        temporary.unlink(missing_ok=True)
    return {
        "schema_version": 1,
        "status": "written",
        "row_count": len(rows),
        "base_count": len({str(row["base_name"]) for row in rows}),
        "manifest": str(output_path.resolve()),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Assess and clean 621-882 head candidates below score 70."
    )
    parser.add_argument(
        "command",
        choices=(
            "audit",
            "cleanup",
            "select",
            "verify",
            "quarantine-audit",
            "identity-manifest",
        ),
    )
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--quarantine-root", type=Path, default=DEFAULT_QUARANTINE)
    parser.add_argument("--selection-root", type=Path, default=DEFAULT_SELECTION_ROOT)
    parser.add_argument(
        "--selection-report",
        type=Path,
        default=(
            DEFAULT_SELECTION_ROOT.parent
            / "reports"
            / "high_quality_selection.json"
        ),
    )
    parser.add_argument(
        "--verification-report",
        type=Path,
        default=(
            DEFAULT_SELECTION_ROOT.parent
            / "reports"
            / "selection_verification.json"
        ),
    )
    parser.add_argument(
        "--quality-manifest",
        type=Path,
        default=DEFAULT_QUALITY_MANIFEST,
    )
    parser.add_argument(
        "--quarantine-report",
        type=Path,
        default=ROOT
        / "review"
        / "head_review"
        / "quality_621_882_quarantine_inventory.json",
    )
    parser.add_argument(
        "--joint-report",
        type=Path,
        help="Prioritize the accepted joint-gate representative in each top three.",
    )
    parser.add_argument(
        "--style-measurements",
        type=Path,
        default=DEFAULT_STYLE_MEASUREMENTS,
        help="Use measured style distance to keep each three-candidate set coherent.",
    )
    parser.add_argument(
        "--style-report",
        type=Path,
        default=DEFAULT_REPORT,
        help="Use current quality metrics as a fallback style-distance source.",
    )
    parser.add_argument(
        "--candidate-path-filter",
        action="append",
        default=[],
        help="Restrict a base to candidates whose path contains BASE=SUBSTRING.",
    )
    parser.add_argument(
        "--identity-template",
        type=Path,
        default=(
            DEFAULT_SELECTION_ROOT.parent
            / "manifests"
            / "selected_q01_measurement.csv"
        ),
    )
    parser.add_argument(
        "--identity-manifest",
        type=Path,
        default=(
            DEFAULT_SELECTION_ROOT.parent
            / "manifests"
            / "selected_all_measurement.csv"
        ),
    )
    parser.add_argument(
        "--all-qualified",
        action="store_true",
        help="Use every strict-qualified candidate for identity measurement.",
    )
    parser.add_argument("--minimum-score", type=float, default=MINIMUM_SCORE)
    parser.add_argument("--minimum-candidates", type=int, default=MINIMUM_CANDIDATES)
    parser.add_argument("--start-episode", type=int, default=EPISODE_RANGE[0])
    parser.add_argument("--end-episode", type=int, default=EPISODE_RANGE[1])
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.start_episode > args.end_episode:
            raise ValueError("start episode must not exceed end episode")
        episode_range = (args.start_episode, args.end_episode)
        if args.command == "quarantine-audit":
            result = audit_quarantine(
                quarantine_root=args.quarantine_root,
                manifest_path=args.quality_manifest,
            )
            _write_json(args.quarantine_report, result)
            print(
                json.dumps(
                    {
                        "status": result["status"],
                        "candidate_count": result["candidate_count"],
                        "unknown_count": result["unknown_count"],
                        "total_bytes": result["total_bytes"],
                        "report": str(args.quarantine_report.resolve()),
                    },
                    ensure_ascii=False,
                )
            )
            return 0
        if args.command == "identity-manifest":
            if args.all_qualified:
                result = write_qualified_identity_manifest(
                    _load_json(args.output),
                    args.identity_template,
                    args.identity_manifest,
                )
            else:
                result = write_identity_measurement_manifest(
                    _load_json(args.selection_report),
                    args.identity_template,
                    args.identity_manifest,
                )
            print(json.dumps(result, ensure_ascii=False))
            return 0
        assessment = assess_quality(
            _load_json(args.report),
            target_bases(episode_range=episode_range),
            minimum_score=args.minimum_score,
            minimum_candidates=args.minimum_candidates,
            episode_range=episode_range,
        )
        if args.command == "audit":
            _write_json(args.output, assessment)
            result = {
                key: assessment[key]
                for key in (
                    "status",
                    "target_count",
                    "covered_count",
                    "unmet_count",
                    "qualified_candidate_count",
                    "low_candidate_count",
                    "protected_low_count",
                )
            }
            result["output"] = str(args.output.resolve())
        elif args.command == "cleanup":
            result = cleanup_low_quality(
                assessment,
                quarantine_root=args.quarantine_root,
                apply=args.apply,
            )
            report_path = args.output.with_name(
                "quality_621_882_cleanup.json"
            )
            _write_json(report_path, result)
            result["report"] = str(report_path.resolve())
        elif args.command == "select":
            preferred_sha256: dict[str, str] | None = None
            if args.joint_report is not None:
                joint_report = _load_json(args.joint_report)
                selected = joint_report.get("selected")
                if not isinstance(selected, Mapping):
                    raise ValueError("joint report has no selected object")
                preferred_sha256 = {
                    str(base_name): str(item.get("sha256") or "")
                    for base_name, item in selected.items()
                    if isinstance(item, Mapping) and item.get("sha256")
                }
            result = materialize_top_three(
                assessment,
                selection_root=args.selection_root,
                report_path=args.selection_report,
                preferred_sha256=preferred_sha256,
                style_measurements=args.style_measurements,
                style_report=args.style_report,
                candidate_path_filters=_parse_candidate_path_filters(
                    args.candidate_path_filter
                ),
            )
        else:
            result = verify_selection(
                assessment,
                _load_json(args.selection_report),
            )
            _write_json(args.verification_report, result)
            if result["status"] != "accepted":
                print(json.dumps(result, ensure_ascii=False))
                return 2
        print(json.dumps(result, ensure_ascii=False))
        return (
            0
            if args.command in {"cleanup", "verify"}
            or assessment["status"] == "accepted"
            else 2
        )
    except Exception as error:
        print(f"error: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
