from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
import threading
import uuid
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping
from urllib.parse import parse_qs, unquote, urlparse

from PIL import Image, UnidentifiedImageError


ROOT = Path(__file__).resolve().parents[1]
LIBRARY_ID = "609_882"
EPISODE_START = 1
EPISODE_END = 882
STATE_ROOT = Path("review/head_review/state")
FINALIZED_ROOT = Path("review/head_review/finalized_heads")
REGENERATED_ROOT = Path("review/head_review/candidates")
STRICT_DELIVERY_ROOTS = (
    Path("productions/621_882_head_candidates_20261209/selected_621_882_strict"),
    Path("productions/621_700_head_candidates_20261209/selected_621_700_strict"),
)
JOBS_ROOT = Path("review/head_review/jobs")
JOBS_STATE_ROOT = Path("review/head_review/state/jobs")
THUMBNAIL_ROOT = Path("review/head_review/.cache/thumbs")
CANDIDATE_QUALITY_MANIFEST = Path("review/head_review/candidate_quality.json")
CANDIDATE_DELETION_ROOT = Path("review/head_review/rejected_candidates/user_deleted")
REFERENCE_AUDIT = Path("character_refs/_reference_audit.json")

HEAD_CANDIDATE_SOURCES_609_882 = (
    ("当前正式版", Path("assets/character_heads")),
    (
        "609 定稿风格",
        Path(
            "productions/609_882_head_style_postpass_20261207/"
            "heads_style_balanced_final_1792x1024"
        ),
    ),
    (
        "重建修正",
        Path("productions/non_609_head_rebuild/planned/heads_1792x1024"),
    ),
    (
        "初轮候选",
        Path("productions/609_882_head_candidates_20261206/candidates"),
    ),
    (
        "风格重绘候选",
        Path("productions/609_882_head_style_refinement_20261207/candidates"),
    ),
    (
        "621-700 本轮",
        Path("productions/621_700_head_candidates_20261209/candidates"),
    ),
    (
        "身份重建候选",
        Path("productions/609_identity_global_rebuild_20261208/candidates"),
    ),
    (
        "621-882 本轮",
        Path("productions/621_882_head_candidates_20261209/candidates"),
    ),
    (
        "621-882 风格修正",
        Path("productions/621_882_head_candidates_20261209/style_postpass"),
    ),
    (
        "621-882 风格修正2",
        Path("productions/621_882_head_candidates_20261209/style_postpass2"),
    ),
    (
        "621-882 风格修正3",
        Path("productions/621_882_head_candidates_20261209/style_postpass3"),
    ),
)
FIGURE_CANDIDATE_SOURCES_609_882 = (
    ("当前正式版", Path("assets/character_figures_v1")),
)
HEAD_CANDIDATE_SOURCES_1_608 = (
    (
        "609 定稿风格",
        Path(
            "productions/609_style_heads_1_608_20261207/"
            "heads_final_1792x1024"
        ),
    ),
    (
        "构图安全版",
        Path(
            "productions/609_style_heads_1_608_20261207/"
            "heads_face_safe_1792x1024"
        ),
    ),
    (
        "AINC 全量候选",
        Path("productions/609_style_heads_1_608_pilot_20261207/candidates"),
    ),
    (
        "本地混合候选",
        Path(
            "productions/609_style_heads_1_608_pilot_20261207/"
            "local_hybrid/candidates"
        ),
    ),
    (
        "定向返工",
        Path("productions/609_style_heads_1_608_retry_20261207/candidates"),
    ),
    (
        "第三轮返工",
        Path("productions/609_style_heads_1_608_round3_20261207/candidates"),
    ),
    (
        "第四轮返工",
        Path("productions/609_style_heads_1_608_round4_20261207/candidates"),
    ),
    (
        "第五轮返工",
        Path("productions/609_style_heads_1_608_round5_20261207/candidates"),
    ),
    (
        "第六轮返工",
        Path("productions/609_style_heads_1_608_round6_20261207/candidates"),
    ),
    (
        "621-882 本轮",
        Path("productions/621_882_head_candidates_20261209/candidates"),
    ),
    (
        "621-882 风格修正",
        Path("productions/621_882_head_candidates_20261209/style_postpass"),
    ),
    (
        "621-882 风格修正2",
        Path("productions/621_882_head_candidates_20261209/style_postpass2"),
    ),
    (
        "621-882 风格修正3",
        Path("productions/621_882_head_candidates_20261209/style_postpass3"),
    ),
)
LIBRARY_CONFIGS = {
    "1_608": {
        "label": "1–608",
        "bible": Path("character_refs/_character_bible_1_608.json"),
        "sources": {
            "head": HEAD_CANDIDATE_SOURCES_1_608,
            "figure": (
                ("当前正式版", Path("assets/character_figures_v1_1_608")),
            ),
        },
        "can_regenerate_head": False,
    },
    "609_882": {
        "label": "609–882",
        "bible": Path("character_refs/_character_bible.json"),
        "sources": {
            "head": HEAD_CANDIDATE_SOURCES_609_882,
            "figure": FIGURE_CANDIDATE_SOURCES_609_882,
        },
        "head_candidate_subdir_sources": (
            (
                "身份重建",
                Path("productions/609_identity_global_rebuild_20261208"),
            ),
        ),
        "can_regenerate_head": True,
    },
}
ASSET_KIND_CONFIGS = {
    "head": {
        "label": "头图",
        "finalized_root": FINALIZED_ROOT,
    },
    "figure": {
        "label": "全身图",
        "finalized_root": Path("review/head_review/finalized_figures"),
    },
}
PRESENTATION_REUSE = {
    "chou_luan_decline": "chou_luan_prime",
    "shen_lian_exile": "shen_lian_prime",
    "yan_shifan_fall": "yan_shifan_prime",
}


class ReviewDataError(RuntimeError):
    pass


class ProtectedCandidateError(ValueError):
    pass


def _read_json(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _write_json_atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        temporary = Path(handle.name)
    os.replace(temporary, path)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _image_size(path: Path) -> tuple[int, int]:
    try:
        with Image.open(path) as image:
            return image.size
    except (OSError, UnidentifiedImageError):
        return (0, 0)


def _media_id(prefix: str, value: str) -> str:
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:20]
    return f"{prefix}-{digest}"


def _relative(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _candidate_record(
    root: Path,
    path: Path,
    source: str,
    kind: str,
    quality_index: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    relative_path = _relative(root, path)
    sha256 = _sha256(path)
    width, height = _image_size(path)
    candidate_id = _media_id("candidate", f"{relative_path}:{sha256}")
    quality = None
    if quality_index is not None:
        quality = quality_index.get(sha256) or quality_index.get(
            relative_path.casefold()
        )
    if not isinstance(quality, Mapping):
        quality = _provisional_candidate_quality(path, kind)
    return {
        "id": candidate_id,
        "source": source,
        "filename": path.name,
        "relative_path": relative_path,
        "sha256": sha256,
        "width": width,
        "height": height,
        "bytes": path.stat().st_size,
        "modified_at": datetime.fromtimestamp(
            path.stat().st_mtime,
            tz=timezone.utc,
        ).isoformat(),
        "quality": dict(quality),
        "thumb_url": f"/media/{candidate_id}?variant=thumb",
        "full_url": f"/media/{candidate_id}?variant=full",
    }


def _provisional_candidate_quality(
    path: Path,
    kind: str,
) -> dict[str, Any]:
    try:
        from scripts.audit_609_style_head_refinement import compute_style_metrics
    except ImportError:
        from audit_609_style_head_refinement import compute_style_metrics  # type: ignore[no-redef]

    try:
        metrics = compute_style_metrics(path)
    except Exception as error:
        return {
            "score": 0.0,
            "grade": "reject",
            "score_basis": "unmeasurable",
            "kind": kind,
            "provisional": True,
            "components": {"identity": None, "style": 0.0, "face": None},
            "measurements": {"error": str(error), "face_measured": False},
            "hard_failures": ["image_unmeasurable"],
            "warnings": [],
            "disqualifying_failures": ["image_unmeasurable"],
        }

    expected_size = (1792, 1024) if kind == "head" else (736, 1312)
    thresholds = (
        {
            "min_flat_ratio": 0.6125,
            "max_edge_density": 0.0833,
            "max_palette_80": 20,
        }
        if kind == "head"
        else {
            "min_flat_ratio": 0.52,
            "max_edge_density": 0.09,
            "max_palette_80": 20,
        }
    )
    flat_ratio = float(metrics.get("flat_ratio") or 0.0)
    edge_density = float(metrics.get("edge_density") or 1.0)
    palette_80 = int(metrics.get("palette_80") or 10**9)
    flat_score = min(1.0, max(0.0, (flat_ratio - 0.45) / 0.35))
    edge_score = min(1.0, max(0.0, (0.12 - edge_density) / 0.10))
    palette_score = min(1.0, max(0.0, (24 - palette_80) / 20))
    style_score = round(
        100
        * (
            flat_score * 0.40
            + edge_score * 0.35
            + palette_score * 0.25
        ),
        1,
    )
    style_failures = []
    if flat_ratio < thresholds["min_flat_ratio"]:
        style_failures.append("flat_ratio_below_positive_floor")
    if edge_density > thresholds["max_edge_density"]:
        style_failures.append("edge_density_above_positive_ceiling")
    if palette_80 > thresholds["max_palette_80"]:
        style_failures.append("palette_80_above_positive_ceiling")
    severe = (
        flat_ratio < thresholds["min_flat_ratio"] * 0.85
        or edge_density > thresholds["max_edge_density"] * 1.45
        or palette_80 > thresholds["max_palette_80"] * 1.6
    )
    disqualifying = (
        style_failures if severe or len(style_failures) >= 2 else []
    )
    warnings = []
    if (int(metrics.get("width") or 0), int(metrics.get("height") or 0)) != expected_size:
        warnings.append(
            "image_size_not_"
            + "x".join(str(value) for value in expected_size)
        )
    return {
        "score": None,
        "grade": "reject" if disqualifying else "unscored",
        "score_basis": "style_only",
        "kind": kind,
        "provisional": True,
        "components": {"identity": None, "style": style_score, "face": None},
        "measurements": {
            **metrics,
            "face_measured": False,
        },
        "hard_failures": style_failures,
        "warnings": [
            "identity_unmeasured",
            "face_unmeasured",
            *warnings,
        ],
        "disqualifying_failures": disqualifying,
    }


def _candidate_paths(directory: Path, base_name: str) -> list[Path]:
    if not directory.is_dir():
        return []
    paths = {
        directory / f"{base_name}.png",
        *directory.glob(f"{base_name}__*.png"),
        *directory.glob(f"*__{base_name}__*.png"),
    }
    return sorted(path for path in paths if path.is_file())


def _asset_candidates(
    root: Path,
    library_id: str,
    base_name: str,
    kind: str,
    quality_index: Mapping[str, Mapping[str, Any]] | None = None,
    *,
    strict_delivery: bool = True,
) -> list[dict[str, Any]]:
    if kind == "head" and strict_delivery:
        for relative_root, label in (
            (STRICT_DELIVERY_ROOTS[0], "621-882 严格合格"),
            (STRICT_DELIVERY_ROOTS[1], "621-700 严格合格"),
        ):
            delivery_paths = _candidate_paths(root / relative_root, base_name)
            if delivery_paths:
                return [
                    _candidate_record(
                        root,
                        path,
                        label,
                        kind,
                        quality_index,
                    )
                    for path in delivery_paths
                ]

    library = LIBRARY_CONFIGS[library_id]
    seen_hashes: set[str] = set()
    candidates: list[dict[str, Any]] = []
    for source, relative_dir in library["sources"][kind]:
        for path in _candidate_paths(root / relative_dir, base_name):
            record = _candidate_record(
                root,
                path,
                source,
                kind,
                quality_index,
            )
            if record["sha256"] in seen_hashes:
                continue
            seen_hashes.add(record["sha256"])
            candidates.append(record)

    if kind == "head":
        for source_prefix, relative_root in library.get(
            "head_candidate_subdir_sources",
            (),
        ):
            source_root = root / relative_root
            if not source_root.is_dir():
                continue
            for directory in sorted(source_root.glob("*_candidates")):
                if not directory.is_dir():
                    continue
                source = (
                    f"{source_prefix}·"
                    f"{directory.name.removesuffix('_candidates')}"
                )
                for path in _candidate_paths(directory, base_name):
                    record = _candidate_record(
                        root,
                        path,
                        source,
                        kind,
                        quality_index,
                    )
                    if record["sha256"] in seen_hashes:
                        continue
                    seen_hashes.add(record["sha256"])
                    candidates.append(record)

    generated_dir = root / REGENERATED_ROOT
    if generated_dir.is_dir():
        generated_paths = _candidate_paths(generated_dir, base_name)
        for path in generated_paths:
            is_figure_candidate = "__figure__" in path.name
            if kind == "head" and is_figure_candidate:
                continue
            if kind == "figure" and not is_figure_candidate:
                continue
            record = _candidate_record(
                root,
                path,
                "页面生成全身候选" if kind == "figure" else "页面重生成",
                kind,
                quality_index,
            )
            if record["sha256"] in seen_hashes:
                continue
            seen_hashes.add(record["sha256"])
            candidates.append(record)
    return candidates


def _stage_candidates(root: Path, base_name: str) -> list[dict[str, Any]]:
    return _asset_candidates(root, LIBRARY_ID, base_name, "head")


def _load_reference_audit_index(
    root: Path,
) -> dict[str, Mapping[str, Any]]:
    audit = _read_json(root / REFERENCE_AUDIT, {"references": []})
    records = audit.get("references", [])
    if not isinstance(records, list):
        return {}
    index: dict[str, Mapping[str, Any]] = {}
    for record in records:
        if not isinstance(record, dict):
            continue
        role_ids = record.get("role_ids")
        if not isinstance(role_ids, list):
            continue
        rank = (
            str(record.get("reviewed_at") or ""),
            str(record.get("status") or "") == "verified",
        )
        for role_id_value in role_ids:
            role_id = str(role_id_value or "").strip()
            if not role_id:
                continue
            current = index.get(role_id)
            current_rank = (
                (
                    str(current.get("reviewed_at") or ""),
                    str(current.get("status") or "") == "verified",
                )
                if current is not None
                else ("", False)
            )
            if current is None or rank >= current_rank:
                index[role_id] = record
    return index


def _missing_reference(
    status: str,
    reason: str,
    audit_record: Mapping[str, Any] | None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "kind": "missing",
        "status": status,
        "reason": reason,
    }
    if audit_record is not None:
        result.update(
            {
                "rejection_code": audit_record.get("rejection_code") or "",
                "reviewed_at": audit_record.get("reviewed_at") or "",
            }
        )
    return result


def _reference_record(
    root: Path,
    role: Mapping[str, Any],
    audit_record: Mapping[str, Any] | None,
) -> dict[str, Any]:
    role_status = str(role.get("reference_status") or "").strip()
    if audit_record is None:
        result = _missing_reference(
            "not-audited",
            "该参考图未列入单人物与身份一致性核验清单，已按无可靠参考图处理。",
            None,
        )
        result["role_status"] = role_status
        return result

    audit_status = str(audit_record.get("status") or "").strip()
    if audit_status != "verified":
        reason = str(
            audit_record.get("rejection_reason")
            or audit_record.get("reason")
            or "参考图未通过单人物与身份一致性核验，已按无可靠参考图处理。"
        ).strip()
        return _missing_reference(
            audit_status or role_status or "rejected",
            reason,
            audit_record,
        )
    if audit_record.get("person_or_statue") is not True:
        return _missing_reference(
            "rejected-non-person",
            "参考图审计未确认画面是目标人物画像或人物雕像，已按无可靠参考图处理。",
            audit_record,
        )

    expected_sha256 = str(audit_record.get("sha256") or "").strip().lower()
    value = str(audit_record.get("local_file") or "").strip()
    if not value or not expected_sha256:
        return _missing_reference(
            "audit-incomplete",
            "参考图审计记录缺少本地文件或 SHA-256，未向网页暴露图片。",
            audit_record,
        )
    path = root / value
    try:
        relative_path = _relative(root, path)
    except ValueError:
        return _missing_reference(
            "audit-path-invalid",
            "参考图审计路径超出项目目录，已拒绝展示。",
            audit_record,
        )
    if not path.is_file():
        return _missing_reference(
            "audit-file-missing",
            "审计通过的首选参考图文件不存在，已按无可靠参考图处理。",
            audit_record,
        )
    sha256 = _sha256(path)
    if sha256 != expected_sha256:
        return _missing_reference(
            "audit-hash-mismatch",
            "参考图文件与审计 SHA-256 不一致，已拒绝展示。",
            audit_record,
        )

    reference_id = _media_id("reference", f"{relative_path}:{sha256}")
    width, height = _image_size(path)
    return {
        "kind": "image",
        "id": reference_id,
        "relative_path": relative_path,
        "sha256": sha256,
        "width": width,
        "height": height,
        "thumb_url": f"/media/{reference_id}?variant=thumb",
        "full_url": f"/media/{reference_id}?variant=full",
        "status": audit_status,
        "role_status": role_status,
        "source_url": audit_record.get("verified_source_page")
        or role.get("reference_url")
        or "",
        "reviewed_at": audit_record.get("reviewed_at") or "",
    }


def _episode_texts(root: Path) -> dict[int, str]:
    import csv

    texts: dict[int, str] = {}
    for path in sorted((root / "ai_manifests").glob("第*集_manifest.csv")):
        match = re.fullmatch(r"第(\d+)集_manifest\.csv", path.name)
        if match is None:
            continue
        episode = int(match.group(1))
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = csv.DictReader(handle)
            texts[episode] = "\n".join(str(row.get("prompt") or "") for row in rows)
    return texts


def _role_needles(role_id: str, role: Mapping[str, Any]) -> tuple[str, ...]:
    values: list[str] = [str(role.get("display_name") or "")]
    aliases = role.get("aliases")
    if isinstance(aliases, list):
        values.extend(str(value) for value in aliases)
    display = str(role.get("display_name") or "")
    if display.endswith("帝") and len(display) > 2:
        values.append(display[:-1])
    values.extend([role_id, role_id.replace("_", " "), role_id.title()])
    seen: set[str] = set()
    return tuple(
        value
        for value in (item.strip() for item in values)
        if value and not (value in seen or seen.add(value))
    )


def _role_appearances(
    role_id: str,
    role: Mapping[str, Any],
    episode_texts: Mapping[int, str],
) -> list[int]:
    first_episode = int(role.get("first_episode") or 0)
    needles = _role_needles(role_id, role)
    appearances = [
        episode
        for episode, text in sorted(episode_texts.items())
        if any(needle in text for needle in needles)
    ]
    if first_episode > 0:
        appearances.append(first_episode)
    return sorted(set(appearances))


def _load_finalization_state(root: Path) -> dict[str, Any]:
    return _read_json(
        root / STATE_ROOT / "finalizations.json",
        {"schema_version": 1, "assets": {}},
    )


def _load_release_approvals(
    root: Path,
) -> dict[tuple[str, str, str, str], dict[str, Any]]:
    value = _read_json(
        root / "character_refs/_release_approvals.json",
        {"approvals": []},
    )
    approvals = value.get("approvals", [])
    if not isinstance(approvals, list):
        return {}
    result: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for approval in approvals:
        if not isinstance(approval, dict):
            continue
        library_id = str(approval.get("library_id") or "")
        if library_id not in LIBRARY_CONFIGS:
            continue
        kind = str(approval.get("kind") or "")
        if kind not in ASSET_KIND_CONFIGS:
            continue
        role_id = str(approval.get("role_id") or "")
        stage_id = str(approval.get("stage_id") or "")
        path = str(approval.get("path") or "").replace("\\", "/")
        if role_id and stage_id and path:
            result[(library_id, kind, role_id, stage_id)] = approval
    return result


def _normalized_candidate_path(value: object) -> str:
    return str(value or "").replace("\\", "/").lstrip("./")


def _candidate_protection_sets(
    finalized_assets: Mapping[str, Any],
    release_approvals: Mapping[tuple[str, str, str, str], Mapping[str, Any]],
) -> tuple[set[str], set[str]]:
    paths: set[str] = set()
    hashes: set[str] = set()
    for value in finalized_assets.values():
        if not isinstance(value, Mapping):
            continue
        for key in ("source_path", "finalized_path"):
            path = _normalized_candidate_path(value.get(key))
            if path:
                paths.add(path)
        sha256 = str(value.get("sha256") or "")
        if sha256:
            hashes.add(sha256)
    for value in release_approvals.values():
        path = _normalized_candidate_path(value.get("path"))
        if path:
            paths.add(path)
        sha256 = str(value.get("sha256") or "")
        if sha256:
            hashes.add(sha256)
    return paths, hashes


def _candidate_protection_reason(
    candidate: Mapping[str, Any],
    protected_paths: set[str],
    protected_hashes: set[str],
) -> str:
    relative_path = _normalized_candidate_path(candidate.get("relative_path"))
    sha256 = str(candidate.get("sha256") or "")
    if relative_path in protected_paths or sha256 in protected_hashes:
        return "该候选已定稿或属于正式发布资产，不能删除"
    padded = f"/{relative_path}"
    protected_markers = (
        "/assets/",
        "/finalized_heads/",
        "/finalized_figures/",
        "/selected/",
        "/heads_final_",
        "/heads_style_balanced_final_",
    )
    if any(marker in padded for marker in protected_markers):
        return "该图片属于正式资产或最终交付目录，不能删除"
    return ""


def _build_asset_record(
    root: Path,
    *,
    library_id: str,
    role_id: str,
    stage_id: str,
    base_name: str,
    kind: str,
    finalized_assets: Mapping[str, Any],
    release_approvals: Mapping[tuple[str, str, str, str], Mapping[str, Any]],
    quality_index: Mapping[str, Mapping[str, Any]] | None = None,
    strict_delivery: bool = True,
) -> dict[str, Any]:
    asset_key = f"{library_id}:{role_id}:{stage_id}:{kind}"
    candidates = _asset_candidates(
        root,
        library_id,
        base_name,
        kind,
        quality_index,
        strict_delivery=strict_delivery,
    )
    candidates_by_id = {
        str(candidate["id"]): candidate
        for candidate in candidates
    }
    candidates_by_sha256 = {
        str(candidate["sha256"]): candidate
        for candidate in candidates
    }

    def matching_candidate(value: Mapping[str, Any]) -> dict[str, Any] | None:
        candidate = candidates_by_id.get(str(value.get("candidate_id") or ""))
        if candidate is not None:
            return candidate
        return candidates_by_sha256.get(str(value.get("sha256") or ""))

    def append_finalized_archive(
        *,
        sha256: str,
        path_text: str,
    ) -> dict[str, Any] | None:
        existing = candidates_by_sha256.get(sha256)
        if existing is not None:
            return existing
        if not path_text:
            return None
        path = Path(path_text)
        if not path.is_absolute():
            path = root / path
        path = path.resolve()
        try:
            path.relative_to(root)
        except ValueError:
            return None
        if not path.is_file():
            return None
        record = _candidate_record(
            root,
            path,
            "已定稿归档",
            kind,
            quality_index,
        )
        if record["sha256"] in candidates_by_sha256:
            return candidates_by_sha256[record["sha256"]]
        candidates.append(record)
        candidates_by_id[str(record["id"])] = record
        candidates_by_sha256[str(record["sha256"])] = record
        return record

    finalization = finalized_assets.get(asset_key)
    if isinstance(finalization, dict):
        finalization = {
            **finalization,
            "approval_kind": "workspace_finalization",
        }
    else:
        finalization = next(
            (
                {
                    **value,
                    "approval_kind": "workspace_finalization",
                }
                for value in finalized_assets.values()
                if isinstance(value, Mapping)
                and str(value.get("kind") or "") == kind
                and str(value.get("role_id") or "") == role_id
                and str(value.get("stage_id") or "") == stage_id
            ),
            None,
        )
    approval = release_approvals.get((library_id, kind, role_id, stage_id))
    if approval is None:
        approval = next(
            (
                value
                for (_, approval_kind, approval_role, approval_stage), value
                in release_approvals.items()
                if approval_kind == kind
                and approval_role == role_id
                and approval_stage == stage_id
            ),
            None,
        )
    if not finalization and approval is not None:
        approved_path = str(approval.get("path") or "").replace("\\", "/")
        candidate = candidates_by_sha256.get(
            str(approval.get("sha256") or "")
        ) or next(
            (
                item
                for item in candidates
                if item["relative_path"] == approved_path
            ),
            None,
        )
        if candidate is None:
            candidate = append_finalized_archive(
                sha256=str(approval.get("sha256") or ""),
                path_text=approved_path,
            )
        if candidate is not None:
            finalization = {
                "approval_kind": "release_approval",
                "candidate_id": candidate["id"],
                "candidate_source": candidate["source"],
                "source_path": candidate["relative_path"],
                "finalized_path": approved_path,
                "sha256": candidate["sha256"],
                "finalized_at": approval.get("approved_at") or "",
                "operator": approval.get("operator") or "",
                "reason": approval.get("reason") or "",
                "approval_report": approval.get("approval_report") or "",
            }
    if isinstance(finalization, dict):
        candidate = matching_candidate(finalization)
        if candidate is None:
            candidate = append_finalized_archive(
                sha256=str(finalization.get("sha256") or ""),
                path_text=str(
                    finalization.get("finalized_path")
                    or finalization.get("source_path")
                    or ""
                ),
            )
        if candidate is not None:
            finalization["candidate_id"] = candidate["id"]
            finalization["sha256"] = candidate["sha256"]
    protected_paths, protected_hashes = _candidate_protection_sets(
        finalized_assets,
        release_approvals,
    )
    for candidate in candidates:
        reason = _candidate_protection_reason(
            candidate,
            protected_paths,
            protected_hashes,
        )
        candidate["deletable"] = not bool(reason)
        candidate["delete_blocked_reason"] = reason
    candidates.sort(
        key=lambda item: (
            item["id"] != (finalization or {}).get("candidate_id"),
            -float((item.get("quality") or {}).get("score") or -1),
            item["source"],
            item["relative_path"],
        )
    )
    return {
        "asset_key": asset_key,
        "library_id": library_id,
        "base_name": base_name,
        "kind": kind,
        "candidates": candidates,
        "candidate_count": len(candidates),
        "finalization": finalization,
        "can_regenerate": bool(
            kind == "head"
            and LIBRARY_CONFIGS[library_id]["can_regenerate_head"]
        ),
    }


def _load_candidate_quality(
    root: Path,
) -> dict[str, Mapping[str, Any]]:
    value = _read_json(
        root / CANDIDATE_QUALITY_MANIFEST,
        {"candidates": []},
    )
    candidates = value.get("candidates", [])
    if not isinstance(candidates, list):
        return {}
    index: dict[str, Mapping[str, Any]] = {}
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            continue
        sha256 = str(candidate.get("sha256") or "")
        relative_path = str(candidate.get("relative_path") or "").replace(
            "\\",
            "/",
        ).casefold()
        if sha256:
            existing = index.get(sha256)
            existing_quality = (
                existing.get("quality")
                if isinstance(existing, Mapping)
                and isinstance(existing.get("quality"), Mapping)
                else existing
            )
            existing_score = (
                float(existing_quality.get("score") or -1)
                if isinstance(existing_quality, Mapping)
                else -1.0
            )
            candidate_quality = (
                candidate.get("quality")
                if isinstance(candidate.get("quality"), Mapping)
                else candidate
            )
            candidate_score = float(candidate_quality.get("score") or -1)
            if existing is None or candidate_score >= existing_score:
                index[sha256] = candidate
        if relative_path:
            index[relative_path] = candidate
    return index


def build_review_data(
    root: Path = ROOT,
    *,
    start_episode: int = EPISODE_START,
    end_episode: int = EPISODE_END,
    strict_delivery: bool = True,
) -> dict[str, Any]:
    root = root.resolve()
    episode_texts = _episode_texts(root)
    finalization_state = _load_finalization_state(root)
    release_approvals = _load_release_approvals(root)
    quality_index = _load_candidate_quality(root)
    reference_audit_index = _load_reference_audit_index(root)
    finalized_assets = finalization_state.get("assets", {})
    if not isinstance(finalized_assets, dict):
        finalized_assets = {}

    roles: list[dict[str, Any]] = []
    loaded_libraries: list[str] = []
    bible_bounds: list[tuple[int, int]] = []
    for library_id, library_config in LIBRARY_CONFIGS.items():
        bible_path = root / library_config["bible"]
        if not bible_path.is_file():
            continue
        bible = _read_json(bible_path, {})
        bible_roles = bible.get("roles")
        if not isinstance(bible_roles, dict):
            raise ReviewDataError(f"character bible has no roles: {bible_path}")
        batch = bible.get("batch")
        if not isinstance(batch, dict):
            batch = {}
        bible_bounds.append(
            (
                int(batch.get("start_episode") or EPISODE_START),
                int(batch.get("end_episode") or EPISODE_END),
            )
        )
        loaded_libraries.append(library_id)
        for role_id, role_value in bible_roles.items():
            if not isinstance(role_value, dict):
                continue
            first_episode = int(role_value.get("first_episode") or 0)
            if first_episode > end_episode:
                continue
            appearances = _role_appearances(role_id, role_value, episode_texts)
            stages_value = role_value.get("stages")
            if not isinstance(stages_value, dict):
                continue
            stages: list[dict[str, Any]] = []
            for stage_id, stage_value in stages_value.items():
                stage = stage_value if isinstance(stage_value, dict) else {}
                base_name = f"{role_id}_{stage_id}"
                asset_records = {
                    kind: _build_asset_record(
                        root,
                        library_id=library_id,
                        role_id=role_id,
                        stage_id=stage_id,
                        base_name=base_name,
                        kind=kind,
                        finalized_assets=finalized_assets,
                        release_approvals=release_approvals,
                        quality_index=quality_index,
                        strict_delivery=strict_delivery,
                    )
                    for kind in ASSET_KIND_CONFIGS
                }
                stage_assets = {
                    kind: value
                    for kind, value in asset_records.items()
                    if value["candidates"] or kind == "head"
                }
                head_asset = asset_records["head"]
                stages.append(
                    {
                        "asset_key": head_asset["asset_key"],
                        "library_id": library_id,
                        "base_name": base_name,
                        "stage_id": stage_id,
                        "stage_label": stage.get("label") or stage_id,
                        "age": stage.get("age") or "",
                        "prompt": stage.get("prompt") or "",
                        "appearances": appearances,
                        "candidates": head_asset["candidates"],
                        "candidate_count": head_asset["candidate_count"],
                        "finalization": head_asset["finalization"],
                        "assets": stage_assets,
                    }
                )
            stages_by_id = {stage["stage_id"]: stage for stage in stages}
            for stage in stages:
                head_asset = stage["assets"].get("head")
                if head_asset is None or head_asset["candidates"]:
                    continue
                base_name = PRESENTATION_REUSE.get(stage["base_name"])
                if not base_name:
                    continue
                source_stage = next(
                    (
                        value
                        for value in stages
                        if value["base_name"] == base_name
                    ),
                    stages_by_id.get(base_name.removeprefix(f"{role_id}_")),
                )
                source_head = (
                    source_stage["assets"].get("head") if source_stage else None
                )
                if not source_head or not source_head["candidates"]:
                    continue
                head_asset["candidates"] = [
                    {
                        **candidate,
                        "source": f"复用「{source_stage['stage_label']}」身份",
                        "reused_from": source_head["asset_key"],
                    }
                    for candidate in source_head["candidates"]
                ]
                head_asset["candidate_count"] = len(head_asset["candidates"])
                head_asset["presentation_reuse"] = source_head["asset_key"]
            for stage in stages:
                head_asset = stage["assets"].get("head", {})
                stage["asset_key"] = head_asset.get("asset_key", "")
                stage["candidates"] = head_asset.get("candidates", [])
                stage["candidate_count"] = head_asset.get("candidate_count", 0)
                stage["finalization"] = head_asset.get("finalization")
                stage["presentation_reuse"] = head_asset.get("presentation_reuse")
            if not any(
                asset["candidates"]
                for stage in stages
                for asset in stage["assets"].values()
            ):
                continue
            identity_card = role_value.get("identity_card")
            if not isinstance(identity_card, dict):
                identity_card = {}
            reference = _reference_record(
                root,
                role_value,
                reference_audit_index.get(role_id),
            )
            description = {
                "identity_dna": role_value.get("identity_dna") or "",
                "costume": role_value.get("costume") or "",
                "archetype": role_value.get("archetype") or "",
                "review_zh": identity_card.get("review_zh") or "",
                "portrait_description": role_value.get("portrait_description") or "",
                "reference_status": reference.get("status") or "",
            }
            roles.append(
                {
                    "library_id": library_id,
                    "library_label": library_config["label"],
                    "role_id": role_id,
                    "display_name": role_value.get("display_name") or role_id,
                    "first_episode": first_episode,
                    "appearances": appearances,
                    "reference": reference,
                    "description": description,
                    "stages": stages,
                }
            )

    if not loaded_libraries:
        raise ReviewDataError("no character bible is available")

    roles.sort(
        key=lambda item: (
            item["first_episode"],
            item["library_id"],
            item["display_name"],
        )
    )
    manifest_episodes = sorted(episode_texts)
    range_start = min(
        [start_episode, *(value[0] for value in bible_bounds)],
    )
    range_end = max(
        [end_episode, *(value[1] for value in bible_bounds)],
    )
    kind_summaries: dict[str, dict[str, int]] = {}
    for kind, config in ASSET_KIND_CONFIGS.items():
        matching = [
            (role, stage, stage["assets"][kind])
            for role in roles
            for stage in role["stages"]
            if kind in stage["assets"] and stage["assets"][kind]["candidates"]
        ]
        kind_summaries[kind] = {
            "role_count": len(
                {(role["library_id"], role["role_id"]) for role, _, _ in matching}
            ),
            "stage_count": len(matching),
            "candidate_count": sum(
                asset["candidate_count"] for _, _, asset in matching
            ),
            "finalized_count": sum(
                1 for _, _, asset in matching if asset.get("finalization")
            ),
        }
    head_summary = kind_summaries["head"]
    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "library_id": "all",
        "library_ids": loaded_libraries,
        "summary": dict(head_summary),
        "kind_summaries": kind_summaries,
        "asset_kinds": [
            {
                "id": kind,
                "label": config["label"],
                "available_count": kind_summaries[kind]["stage_count"],
                **kind_summaries[kind],
            }
            for kind, config in ASSET_KIND_CONFIGS.items()
        ],
        "episode_range": {
            "start": range_start,
            "end": range_end,
            "manifest_episodes": manifest_episodes,
        },
        "roles": roles,
    }


def _find_stage(
    data: Mapping[str, Any],
    asset_key: str,
) -> tuple[Mapping[str, Any], Mapping[str, Any]]:
    for role in data.get("roles", []):
        for stage in role.get("stages", []):
            if stage.get("asset_key") == asset_key:
                return role, stage
    raise ValueError(f"unknown asset key: {asset_key}")


def _find_asset(
    data: Mapping[str, Any],
    asset_key: str,
) -> tuple[Mapping[str, Any], Mapping[str, Any], Mapping[str, Any]]:
    for role in data.get("roles", []):
        for stage in role.get("stages", []):
            for asset in stage.get("assets", {}).values():
                if asset.get("asset_key") == asset_key:
                    return role, stage, asset
    raise ValueError(f"unknown asset key: {asset_key}")


def finalize_selections(
    root: Path = ROOT,
    items: Iterable[Mapping[str, str]] = (),
    *,
    data: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    review_data = data or build_review_data(root)
    state = _load_finalization_state(root)
    assets = state.setdefault("assets", {})
    if not isinstance(assets, dict):
        assets = {}
        state["assets"] = assets

    pending: list[tuple[str, dict[str, Any], Path]] = []
    for item in items:
        asset_key = str(item.get("asset_key") or "").strip()
        candidate_id = str(item.get("candidate_id") or "").strip()
        if not asset_key or not candidate_id:
            raise ValueError("asset_key and candidate_id are required")
        role, stage, asset = _find_asset(review_data, asset_key)
        candidate = next(
            (
                value
                for value in asset.get("candidates", [])
                if value.get("id") == candidate_id
            ),
            None,
        )
        if candidate is None:
            raise ValueError(
                f"candidate does not belong to asset {asset_key}: {candidate_id}"
            )
        source_path = root / candidate["relative_path"]
        if not source_path.is_file():
            raise ValueError(f"candidate file is missing: {source_path}")
        actual_sha256 = _sha256(source_path)
        if actual_sha256 != candidate["sha256"]:
            raise ValueError(
                f"candidate changed since review data was built: {source_path}"
            )
        library_id = str(asset["library_id"])
        final_name = f"{role['role_id']}_{stage['stage_id']}.png"
        if library_id != LIBRARY_ID:
            final_name = f"{library_id}__{final_name}"
        kind = str(asset["kind"])
        final_root = ASSET_KIND_CONFIGS[kind]["finalized_root"]
        pending.append((asset_key, dict(candidate), source_path))
        assets[asset_key] = {
            "library_id": library_id,
            "role_id": role["role_id"],
            "display_name": role["display_name"],
            "stage_id": stage["stage_id"],
            "stage_label": stage["stage_label"],
            "kind": kind,
            "candidate_id": candidate["id"],
            "candidate_source": candidate["source"],
            "source_path": candidate["relative_path"],
            "sha256": candidate["sha256"],
            "finalized_path": (final_root / final_name).as_posix(),
            "finalized_at": datetime.now(timezone.utc).isoformat(),
        }

    for asset_key, candidate, source_path in pending:
        final_path = root / assets[asset_key]["finalized_path"]
        final_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            dir=final_path.parent,
            prefix=f".{final_path.stem}.",
            suffix=final_path.suffix,
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            handle.close()
        shutil.copyfile(source_path, temporary)
        os.replace(temporary, final_path)

    state["schema_version"] = 1
    state["updated_at"] = datetime.now(timezone.utc).isoformat()
    _write_json_atomic(root / STATE_ROOT / "finalizations.json", state)
    return state


def delete_review_candidate(
    root: Path = ROOT,
    *,
    asset_key: str,
    candidate_id: str,
    data: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    review_data = data or build_review_data(root)
    _, _, asset = _find_asset(review_data, asset_key)
    candidate = next(
        (
            value
            for value in asset.get("candidates", [])
            if value.get("id") == candidate_id
        ),
        None,
    )
    if candidate is None:
        raise ValueError(
            f"candidate does not belong to asset {asset_key}: {candidate_id}"
        )

    relative_path = _normalized_candidate_path(candidate.get("relative_path"))
    source_path = (root / relative_path).resolve()
    try:
        source_path.relative_to(root)
    except ValueError as error:
        raise ValueError("candidate path is outside the project") from error
    if not source_path.is_file():
        raise ValueError(f"candidate file is missing: {source_path}")
    actual_sha256 = _sha256(source_path)
    if actual_sha256 != candidate["sha256"]:
        raise ValueError(
            f"candidate changed since review data was built: {source_path}"
        )

    finalization_state = _load_finalization_state(root)
    finalized_assets = finalization_state.get("assets", {})
    if not isinstance(finalized_assets, Mapping):
        finalized_assets = {}
    release_approvals = _load_release_approvals(root)
    protected_paths, protected_hashes = _candidate_protection_sets(
        finalized_assets,
        release_approvals,
    )
    protection_reason = _candidate_protection_reason(
        candidate,
        protected_paths,
        protected_hashes,
    )
    if protection_reason:
        raise ProtectedCandidateError(protection_reason)

    deleted_at = datetime.now(timezone.utc)
    event_id = uuid.uuid4().hex
    event_name = (
        f"{deleted_at.strftime('%Y%m%dT%H%M%S%fZ')}__{event_id[:12]}"
    )
    event_root = root / CANDIDATE_DELETION_ROOT / event_name
    destination = (event_root / "files" / relative_path).resolve()
    destination.relative_to(event_root.resolve())
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source_path), str(destination))

    thumbnail_pattern = f"{candidate_id}-*.jpg"
    thumbnail_dir = root / THUMBNAIL_ROOT
    if thumbnail_dir.is_dir():
        for thumbnail in thumbnail_dir.glob(thumbnail_pattern):
            if thumbnail.is_file():
                thumbnail.unlink()

    record = {
        "schema_version": 1,
        "event_id": event_id,
        "deleted_at": deleted_at.isoformat(),
        "asset_key": asset_key,
        "library_id": asset.get("library_id"),
        "kind": asset.get("kind"),
        "candidate_id": candidate_id,
        "candidate_source": candidate.get("source") or "",
        "original_path": relative_path,
        "sha256": candidate["sha256"],
        "trash_path": destination.relative_to(root).as_posix(),
        "recoverable": True,
    }
    record_path = event_root / "deletion.json"
    _write_json_atomic(record_path, record)
    return {
        **record,
        "deletion_record_path": record_path.relative_to(root).as_posix(),
    }


def build_regeneration_rows(
    root: Path = ROOT,
    data: Mapping[str, Any] | None = None,
    asset_keys: Iterable[str] = (),
) -> list[dict[str, Any]]:
    root = root.resolve()
    review_data = data or build_review_data(root)
    requested = list(dict.fromkeys(str(value) for value in asset_keys))
    if not requested:
        raise ValueError("at least one asset key is required")
    plan_path = (
        root
        / "productions/609_882_head_candidates_20261206/plan.json"
    )
    plan = _read_json(plan_path, {})
    plan_rows = plan.get("rows") if isinstance(plan, dict) else {}
    if not isinstance(plan_rows, dict):
        plan_rows = {}

    output: list[dict[str, Any]] = []
    for asset_key in requested:
        role, stage = _find_stage(review_data, asset_key)
        base_name = str(stage["base_name"])
        source_base_name = base_name
        reuse_key = str(stage.get("presentation_reuse") or "")
        if plan_rows.get(base_name) is None and reuse_key:
            _, source_stage = _find_stage(review_data, reuse_key)
            source_base_name = str(source_stage["base_name"])
        row = plan_rows.get(base_name)
        if row is None and source_base_name != base_name:
            row = plan_rows.get(source_base_name)
        if not isinstance(row, dict):
            raise ValueError(f"generation plan is missing {base_name}")
        raw_references = row.get("ref_images_json")
        references: list[str] = []
        if isinstance(raw_references, str) and raw_references.strip():
            parsed = json.loads(raw_references)
            if isinstance(parsed, list):
                references.extend(str(value) for value in parsed if value)
        if not references and row.get("ref_image"):
            references.append(str(row["ref_image"]))
        normalized_references = [
            str(
                (Path(value) if Path(value).is_absolute() else root / value).resolve()
            )
            for value in references
        ]
        output.append(
            {
                "asset_key": asset_key,
                "role_id": role["role_id"],
                "display_name": role["display_name"],
                "stage_id": stage["stage_id"],
                "stage_label": stage["stage_label"],
                "name": row.get("name") or base_name,
                "source_base_name": row.get("name") or source_base_name,
                "prompt": row.get("prompt") or "",
                "negative_prompt": row.get("negative_prompt") or "",
                "size": row.get("size") or "1792*1024",
                "provider": row.get("provider") or "new-api-image",
                "model": row.get("model") or "gpt-image-2.6-flare",
                "reference_paths": normalized_references,
            }
        )
    return output


class MediaRegistry:
    def __init__(self, root: Path, data: Mapping[str, Any]) -> None:
        self.root = root.resolve()
        self.paths: dict[str, Path] = {}
        for role in data.get("roles", []):
            reference = role.get("reference", {})
            if reference.get("kind") == "image" and reference.get("id"):
                self.paths[str(reference["id"])] = (
                    self.root / str(reference["relative_path"])
                ).resolve()
            for stage in role.get("stages", []):
                asset_records = stage.get("assets")
                if not isinstance(asset_records, dict):
                    asset_records = {"head": {"candidates": stage.get("candidates", [])}}
                for asset in asset_records.values():
                    for candidate in asset.get("candidates", []):
                        self.paths[str(candidate["id"])] = (
                            self.root / str(candidate["relative_path"])
                        ).resolve()

    def resolve(self, media_id: str) -> Path:
        path = self.paths.get(media_id)
        if path is None:
            raise ValueError(f"unknown media id: {media_id}")
        try:
            path.relative_to(self.root)
        except ValueError as error:
            raise ValueError(f"unknown media id: {media_id}") from error
        if not path.is_file():
            raise ValueError(f"media file is missing: {media_id}")
        return path


def _json_safe_error(error: BaseException) -> str:
    message = str(error).replace(str(ROOT), "<project>")
    return message[:1200]


def _open_file_in_explorer(path: Path) -> None:
    if os.name != "nt":
        raise RuntimeError("opening a local folder is supported on Windows only")
    subprocess.Popen(
        ["explorer.exe", f"/select,{path}"],
        close_fds=True,
    )


def _default_generation_runner(
    rows: list[dict[str, Any]],
    output_dir: Path,
    state_file: Path,
) -> list[dict[str, Any]]:
    try:
        from scripts.generate_images import run_batch
    except ImportError:
        from generate_images import run_batch  # type: ignore[no-redef]

    manifest_path = state_file.parent / "manifest.csv"
    fieldnames = [
        "name",
        "prompt",
        "size",
        "negative_prompt",
        "ref_images_json",
        "provider",
        "model",
    ]
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "name": row["name"],
                    "prompt": row["prompt"],
                    "size": row["size"],
                    "negative_prompt": row["negative_prompt"],
                    "ref_images_json": json.dumps(
                        row["reference_paths"],
                        ensure_ascii=False,
                    ),
                    "provider": row["provider"],
                    "model": row["model"],
                }
            )
    return run_batch(
        manifest_path,
        output_dir,
        dry_run=False,
        overwrite=False,
        retries=2,
        timeout=300.0,
        min_interval=15.0,
        max_concurrent=1,
        max_consecutive_failures=3,
        state_file=state_file,
    )


class ReviewApplication:
    def __init__(
        self,
        root: Path = ROOT,
        *,
        generation_runner: Any = None,
        folder_opener: Any = None,
    ) -> None:
        self.root = root.resolve()
        self.generation_runner = (
            generation_runner or _default_generation_runner
        )
        self.folder_opener = folder_opener or _open_file_in_explorer
        self._lock = threading.RLock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self.data: dict[str, Any] = {}
        self.media_registry = MediaRegistry(self.root, {"roles": []})
        self.refresh()

    def refresh(self) -> dict[str, Any]:
        with self._lock:
            self.data = build_review_data(self.root)
            self.media_registry = MediaRegistry(self.root, self.data)
            return self.data

    def state(self) -> dict[str, Any]:
        return _load_finalization_state(self.root)

    def finalize(self, items: Iterable[Mapping[str, str]]) -> dict[str, Any]:
        normalized = list(items)
        if not normalized:
            raise ValueError("items must contain at least one selection")
        result = finalize_selections(
            self.root,
            normalized,
            data=self.data,
        )
        self.refresh()
        return result

    def delete_candidate(
        self,
        asset_key: str,
        candidate_id: str,
    ) -> dict[str, Any]:
        with self._lock:
            self.refresh()
            result = delete_review_candidate(
                self.root,
                asset_key=asset_key,
                candidate_id=candidate_id,
                data=self.data,
            )
            self.refresh()
            return result

    def _persist_job(self, job: Mapping[str, Any]) -> None:
        _write_json_atomic(
            self.root / JOBS_STATE_ROOT / f"{job['id']}.json",
            job,
        )

    def _update_job(self, job_id: str, **changes: Any) -> dict[str, Any]:
        with self._lock:
            job = self._jobs[job_id]
            job.update(changes)
            job["updated_at"] = datetime.now(timezone.utc).isoformat()
            self._persist_job(job)
            return dict(job)

    def start_regeneration(self, asset_keys: Iterable[str]) -> dict[str, Any]:
        requested = list(dict.fromkeys(str(value) for value in asset_keys))
        if not requested:
            raise ValueError("asset_keys must contain at least one asset")
        self.refresh()
        rows = build_regeneration_rows(self.root, self.data, requested)
        job_id = uuid.uuid4().hex
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        job_dir = self.root / JOBS_ROOT / job_id
        output_dir = self.root / REGENERATED_ROOT
        job_dir.mkdir(parents=True, exist_ok=True)
        output_dir.mkdir(parents=True, exist_ok=True)
        for row in rows:
            row["name"] = f"{row['name']}__regen__{stamp}"
        now = datetime.now(timezone.utc).isoformat()
        job = {
            "id": job_id,
            "status": "queued",
            "created_at": now,
            "updated_at": now,
            "started_at": "",
            "finished_at": "",
            "asset_keys": requested,
            "total": len(rows),
            "completed": 0,
            "results": [],
            "error": "",
        }
        with self._lock:
            self._jobs[job_id] = job
        self._persist_job(job)
        thread = threading.Thread(
            target=self._run_generation_job,
            args=(job_id, rows, output_dir, job_dir / "generation_state.jsonl"),
            name=f"head-review-generation-{job_id[:8]}",
            daemon=True,
        )
        thread.start()
        return dict(job)

    def _run_generation_job(
        self,
        job_id: str,
        rows: list[dict[str, Any]],
        output_dir: Path,
        state_file: Path,
    ) -> None:
        self._update_job(
            job_id,
            status="running",
            started_at=datetime.now(timezone.utc).isoformat(),
        )
        try:
            results = self.generation_runner(rows, output_dir, state_file)
            normalized_results = (
                [dict(value) for value in results]
                if isinstance(results, list)
                else []
            )
            failures = [
                value
                for value in normalized_results
                if str(value.get("status")) in {"failed", "invalid"}
            ]
            completed = len(normalized_results)
            status = "succeeded" if not failures else "partial"
            if not normalized_results and rows:
                status = "failed"
            self.refresh()
            self._update_job(
                job_id,
                status=status,
                completed=completed,
                results=normalized_results,
                finished_at=datetime.now(timezone.utc).isoformat(),
                error=(
                    ""
                    if not failures
                    else f"{len(failures)} of {len(rows)} generations failed"
                ),
            )
        except Exception as error:  # The job must retain a reviewable error.
            self._update_job(
                job_id,
                status="failed",
                finished_at=datetime.now(timezone.utc).isoformat(),
                error=_json_safe_error(error),
            )

    def get_job(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is not None:
                return dict(job)
        path = self.root / JOBS_STATE_ROOT / f"{job_id}.json"
        if not path.is_file():
            raise ValueError(f"unknown generation job: {job_id}")
        return _read_json(path, {})

    def media_bytes(
        self,
        media_id: str,
        *,
        variant: str = "full",
    ) -> tuple[bytes, str]:
        path = self.media_registry.resolve(media_id)
        if variant != "thumb":
            content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            return path.read_bytes(), content_type
        signature = f"{path.stat().st_mtime_ns}-{path.stat().st_size}"
        cache_path = (
            self.root
            / THUMBNAIL_ROOT
            / f"{media_id}-{signature}.jpg"
        )
        if not cache_path.is_file():
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            with Image.open(path) as source:
                source.load()
                image = source.convert("RGB")
                image.thumbnail((960, 960), Image.Resampling.LANCZOS)
                with tempfile.NamedTemporaryFile(
                    dir=cache_path.parent,
                    prefix=f".{cache_path.stem}.",
                    suffix=".jpg",
                    delete=False,
                ) as handle:
                    temporary = Path(handle.name)
                image.save(temporary, format="JPEG", quality=86, optimize=True)
                os.replace(temporary, cache_path)
        return cache_path.read_bytes(), "image/jpeg"

    def open_media_folder(self, media_id: str) -> dict[str, Any]:
        path = self.media_registry.resolve(media_id)
        self.folder_opener(path)
        return {
            "opened": True,
            "filename": path.name,
            "folder": str(path.parent),
        }

    def create_server(
        self,
        *,
        host: str = "127.0.0.1",
        port: int = 8765,
    ) -> "HeadReviewHttpServer":
        return HeadReviewHttpServer((host, port), self)


class HeadReviewHttpServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        app: ReviewApplication,
    ) -> None:
        self.app = app
        super().__init__(server_address, HeadReviewRequestHandler)


class HeadReviewRequestHandler(BaseHTTPRequestHandler):
    server: HeadReviewHttpServer

    def log_message(self, format: str, *args: object) -> None:
        print(
            f"[head-review] {self.address_string()} {format % args}",
            flush=True,
        )

    def _send(
        self,
        status: int,
        body: bytes,
        content_type: str,
        *,
        cache_control: str = "no-store",
        extra_headers: Mapping[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache_control)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, value: object) -> None:
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json(status, {"error": message})

    def _read_json_body(self) -> object:
        raw_length = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_length)
        except ValueError as error:
            raise ValueError("invalid Content-Length") from error
        if length <= 0:
            raise ValueError("request body is required")
        if length > 1_000_000:
            raise ValueError("request body is too large")
        body = self.rfile.read(length)
        try:
            return json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError(f"invalid JSON body: {error}") from error

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/data":
                self._send_json(HTTPStatus.OK, self.server.app.refresh())
                return
            if parsed.path == "/api/state":
                self._send_json(HTTPStatus.OK, self.server.app.state())
                return
            if parsed.path.startswith("/api/jobs/"):
                job_id = unquote(parsed.path.removeprefix("/api/jobs/"))
                self._send_json(HTTPStatus.OK, self.server.app.get_job(job_id))
                return
            if parsed.path.startswith("/media/"):
                media_id = unquote(parsed.path.removeprefix("/media/"))
                variant = parse_qs(parsed.query).get("variant", ["full"])[0]
                body, content_type = self.server.app.media_bytes(
                    media_id,
                    variant=variant,
                )
                cache_control = (
                    "public, max-age=31536000, immutable"
                    if variant == "thumb"
                    else "public, max-age=3600"
                )
                self._send(
                    HTTPStatus.OK,
                    body,
                    content_type,
                    cache_control=cache_control,
                )
                return
            static_name = (
                "index.html"
                if parsed.path in {"", "/"}
                else unquote(parsed.path.lstrip("/"))
            )
            if "/" in static_name or "\\" in static_name:
                self._send_error_json(HTTPStatus.NOT_FOUND, "not found")
                return
            static_path = self.server.app.root / "review/head_review" / static_name
            if not static_path.is_file():
                self._send_error_json(HTTPStatus.NOT_FOUND, "not found")
                return
            content_type = mimetypes.guess_type(static_path.name)[0]
            if content_type is None:
                content_type = "application/octet-stream"
            if content_type.startswith("text/") or content_type in {
                "application/javascript",
                "application/json",
            }:
                content_type += "; charset=utf-8"
            self._send(
                HTTPStatus.OK,
                static_path.read_bytes(),
                content_type,
                cache_control="no-cache",
            )
        except ValueError as error:
            status = (
                HTTPStatus.NOT_FOUND
                if "unknown" in str(error)
                else HTTPStatus.BAD_REQUEST
            )
            self._send_error_json(status, str(error))
        except Exception as error:
            self._send_error_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                _json_safe_error(error),
            )

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            payload = self._read_json_body()
            if not isinstance(payload, dict):
                raise ValueError("JSON body must be an object")
            if parsed.path == "/api/finalize":
                items = payload.get("items")
                if not isinstance(items, list):
                    raise ValueError("items must be an array")
                self._send_json(
                    HTTPStatus.OK,
                    self.server.app.finalize(items),
                )
                return
            if parsed.path == "/api/delete-candidate":
                asset_key = payload.get("asset_key")
                candidate_id = payload.get("candidate_id")
                if not isinstance(asset_key, str) or not asset_key:
                    raise ValueError("asset_key is required")
                if not isinstance(candidate_id, str) or not candidate_id:
                    raise ValueError("candidate_id is required")
                self._send_json(
                    HTTPStatus.OK,
                    self.server.app.delete_candidate(asset_key, candidate_id),
                )
                return
            if parsed.path == "/api/regenerate":
                asset_keys = payload.get("asset_keys")
                if not isinstance(asset_keys, list):
                    raise ValueError("asset_keys must be an array")
                self._send_json(
                    HTTPStatus.ACCEPTED,
                    self.server.app.start_regeneration(asset_keys),
                )
                return
            if parsed.path == "/api/open-folder":
                media_id = payload.get("media_id")
                if not isinstance(media_id, str) or not media_id:
                    raise ValueError("media_id is required")
                self._send_json(
                    HTTPStatus.OK,
                    self.server.app.open_media_folder(media_id),
                )
                return
            self._send_error_json(HTTPStatus.NOT_FOUND, "not found")
        except ProtectedCandidateError as error:
            self._send_error_json(HTTPStatus.CONFLICT, str(error))
        except ValueError as error:
            status = (
                HTTPStatus.NOT_FOUND
                if "unknown" in str(error)
                else HTTPStatus.BAD_REQUEST
            )
            self._send_error_json(status, str(error))
        except Exception as error:
            self._send_error_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                _json_safe_error(error),
            )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the local Ming-dynasty head review workspace.",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the review page automatically.",
    )
    args = parser.parse_args()
    app = ReviewApplication(ROOT)
    server = app.create_server(host=args.host, port=args.port)
    host, port = server.server_address
    browser_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    url = f"http://{browser_host}:{port}/"
    print(f"Head review workspace: {url}", flush=True)
    print("Press Ctrl+C to stop.", flush=True)
    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping head review workspace.", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
