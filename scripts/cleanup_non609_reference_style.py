from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import sys
import tempfile
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

try:
    from scripts import identity_qa
except ImportError:
    import identity_qa  # type: ignore[no-redef]

try:
    import onnxruntime as ort

    ort.set_default_logger_severity(3)
except Exception:
    pass


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_QUARANTINE_ROOT = (
    ROOT.parent / "ming-dynasty-portrait_quarantine" / "20261206_non609_reference_style_cleanup"
)
DEFAULT_REPORT = ROOT / "character_refs" / "_non609_reference_style_cleanup.json"
DEFAULT_MARKDOWN = ROOT / "docs" / "NON609_REFERENCE_STYLE_CLEANUP_2026-12-06.md"
DEFAULT_REVIEW_CONTACT = (
    ROOT / "character_refs" / "_non609_reference_style_review_contact.jpg"
)
DEFAULT_QUARANTINE_CONTACT = (
    ROOT / "character_refs" / "_non609_reference_style_quarantine_contact.jpg"
)


@dataclass(frozen=True)
class Thresholds:
    min_identity_similarity: float = 0.30
    min_style_similarity: float = 0.50
    min_head_face_area_ratio: float = 0.03
    detector_score: float = 0.35
    min_face_pixels: int = 40


@dataclass(frozen=True)
class LibrarySpec:
    library_id: str
    bible_path: Path
    head_dir: Path
    figure_dir: Path


@dataclass(frozen=True)
class AssetRecord:
    library_id: str
    role_id: str
    display_name: str
    first_episode: int
    stage_id: str
    reference_path: Path
    head_path: Path | None
    figure_path: Path | None


@dataclass(frozen=True)
class Assessment:
    status: str
    reasons: tuple[str, ...]


@dataclass
class AssetAssessment:
    library_id: str
    role_id: str
    display_name: str
    first_episode: int
    stage_id: str
    kind: str
    path: Path
    identity_similarity: float | None
    style_similarity: float
    reference_rank: int | None
    face_count: int
    face_area_ratio: float
    status: str
    reasons: tuple[str, ...]
    source_root: Path | None = None
    best_reference_role: str | None = None
    best_reference_similarity: float | None = None
    detection_score: float | None = None
    quarantine_path: Path | None = None


@dataclass(frozen=True)
class CleanupReport:
    generated_at: str
    thresholds: Thresholds
    records: tuple[AssetRecord, ...]
    assessments: tuple[AssetAssessment, ...]
    mode: str = "dry-run"
    quarantine_root: Path | None = None


@dataclass(frozen=True)
class StyleSignature:
    histogram: np.ndarray
    numeric: np.ndarray


@dataclass(frozen=True)
class FaceMeasurement:
    embedding: np.ndarray | None
    face_count: int
    detection_score: float
    face_area_ratio: float
    error: str = ""


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def _resolve_path(value: str | Path, *, bible_path: Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    if (ROOT / path).exists() or str(path).startswith(("assets", "character_refs")):
        return ROOT / path
    return bible_path.parent / path


def collect_scope(
    libraries: Sequence[LibrarySpec],
    *,
    exclude_episode: int = 609,
) -> list[AssetRecord]:
    records: list[AssetRecord] = []
    for library in libraries:
        bible = _load_json(library.bible_path)
        roles = bible.get("roles")
        if not isinstance(roles, Mapping):
            raise ValueError(f"character bible has no roles object: {library.bible_path}")
        for role_id, role in roles.items():
            if not isinstance(role, Mapping):
                continue
            episode = int(role.get("first_episode") or 0)
            if episode == exclude_episode:
                continue
            reference_value = str(role.get("reference_file") or "").strip()
            if not reference_value:
                continue
            reference = _resolve_path(reference_value, bible_path=library.bible_path)
            if not reference.is_file():
                continue
            stages = role.get("stages")
            if not isinstance(stages, Mapping):
                continue
            for stage_id in stages:
                base_name = f"{role_id}_{stage_id}"
                head = library.head_dir / f"{base_name}.png"
                figure = library.figure_dir / f"{base_name}.png"
                head_path = head if head.is_file() else None
                figure_path = figure if figure.is_file() else None
                if head_path is None and figure_path is None:
                    continue
                records.append(
                    AssetRecord(
                        library_id=library.library_id,
                        role_id=str(role_id),
                        display_name=str(role.get("display_name") or role_id),
                        first_episode=episode,
                        stage_id=str(stage_id),
                        reference_path=reference.resolve(),
                        head_path=head_path,
                        figure_path=figure_path,
                    )
                )
    return sorted(
        records,
        key=lambda item: (
            item.first_episode,
            item.role_id,
            item.stage_id,
            item.library_id,
        ),
    )


def classify_assessment(
    *,
    identity_similarity: float | None,
    style_similarity: float,
    reference_rank: int | None,
    face_count: int,
    face_area_ratio: float,
    min_identity_similarity: float,
    min_style_similarity: float,
    min_head_face_area_ratio: float,
    require_reference_rank: bool = True,
    require_head_composition: bool = True,
) -> Assessment:
    reasons: list[str] = []
    if identity_similarity is None:
        reasons.append("identity_unmeasurable")
    elif identity_similarity < min_identity_similarity:
        reasons.append("identity_similarity_below_threshold")
    if style_similarity < min_style_similarity:
        reasons.append("style_similarity_below_threshold")
    if require_reference_rank:
        if reference_rank is None:
            reasons.append("reference_rank_unavailable")
        elif reference_rank != 1:
            reasons.append("reference_not_top1")
    if require_head_composition:
        if face_count != 1:
            reasons.append(f"expected_one_face_got_{face_count}")
        if face_area_ratio < min_head_face_area_ratio:
            reasons.append("head_face_area_below_threshold")
    return Assessment(
        status="quarantine" if reasons else "review",
        reasons=tuple(reasons),
    )


def compute_style_signature(image: Image.Image | Path) -> StyleSignature:
    if isinstance(image, Path):
        with Image.open(image) as source:
            source.load()
            rgb = source.convert("RGB")
    else:
        rgb = image.convert("RGB")
    resized = rgb.resize((256, 144), Image.Resampling.BILINEAR)
    pixels = np.asarray(resized, dtype=np.float32)
    height, width, _ = pixels.shape
    band = max(4, int(min(height, width) * 0.12))
    border = np.concatenate(
        [
            pixels[:band].reshape(-1, 3),
            pixels[-band:].reshape(-1, 3),
            pixels[:, :band].reshape(-1, 3),
            pixels[:, -band:].reshape(-1, 3),
        ]
    )
    median = np.median(border, axis=0)
    beige_ratio = float(
        (
            (pixels.min(axis=2) > 155)
            & ((pixels.max(axis=2) - pixels.min(axis=2)) < 45)
        ).mean()
    )
    dark_ratio = float((pixels.mean(axis=2) < 75).mean())
    red_ratio = float(
        (
            (pixels[:, :, 0] > 100)
            & (pixels[:, :, 0] > pixels[:, :, 1] * 1.35)
            & (pixels[:, :, 0] > pixels[:, :, 2] * 1.35)
        ).mean()
    )
    gray = np.asarray(resized.convert("L"), dtype=np.float32)
    dx = np.abs(np.diff(gray, axis=1))
    dy = np.abs(np.diff(gray, axis=0))
    edge_ratio = float(((dx[:-1] + dy[:, :-1]) > 30).mean())
    quantized = (pixels // 32).astype(np.int32)
    indices = (
        quantized[:, :, 0] * 64
        + quantized[:, :, 1] * 8
        + quantized[:, :, 2]
    )
    histogram = np.bincount(indices.ravel(), minlength=512).astype(np.float32)
    histogram /= max(float(histogram.sum()), 1.0)
    numeric = np.asarray(
        [
            median[0],
            median[1],
            median[2],
            beige_ratio,
            dark_ratio,
            red_ratio,
            edge_ratio,
        ],
        dtype=np.float32,
    )
    return StyleSignature(histogram=histogram, numeric=numeric)


def _style_distance(first: StyleSignature, second: StyleSignature) -> float:
    first_root = np.sqrt(first.histogram)
    second_root = np.sqrt(second.histogram)
    histogram_distance = float(
        np.clip(1.0 - np.sum(first_root * second_root), 0.0, 1.0)
    )
    color_distance = float(
        np.linalg.norm(first.numeric[:3] - second.numeric[:3]) / 441.6729559300637
    )
    attribute_distance = float(
        np.mean(np.abs(first.numeric[3:] - second.numeric[3:]))
    )
    return float(
        np.clip(
            0.65 * histogram_distance
            + 0.25 * color_distance
            + 0.10 * attribute_distance,
            0.0,
            1.0,
        )
    )


def style_similarity(
    candidate: StyleSignature,
    baselines: Sequence[StyleSignature],
) -> float:
    if not baselines:
        raise ValueError("style comparison requires at least one baseline")
    return max(1.0 - _style_distance(candidate, baseline) for baseline in baselines)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def move_to_quarantine(
    source: Path,
    *,
    source_root: Path,
    quarantine_root: Path,
    quarantine_prefix: Path | None = None,
) -> Path:
    source = source.resolve()
    source_root = source_root.resolve()
    quarantine_root = quarantine_root.resolve()
    try:
        relative = source.relative_to(source_root)
    except ValueError as error:
        raise ValueError(
            f"source is outside its declared root: {source} not under {source_root}"
        ) from error
    destination = quarantine_root / (quarantine_prefix or Path()) / relative
    if destination.exists():
        digest = _sha256(source)[:12]
        destination = destination.with_name(
            f"{destination.stem}.{digest}{destination.suffix}"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(destination))
    return destination


def apply_quarantine(
    assessments: Iterable[AssetAssessment],
    *,
    quarantine_root: Path,
) -> list[AssetAssessment]:
    result: list[AssetAssessment] = []
    for item in assessments:
        if item.status != "quarantine" or item.source_root is None:
            result.append(item)
            continue
        destination = move_to_quarantine(
            item.path,
            source_root=item.source_root,
            quarantine_root=quarantine_root,
            quarantine_prefix=Path("heads" if item.kind == "head" else "figures"),
        )
        result.append(replace(item, quarantine_path=destination))
    return result


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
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
        temporary.unlink(missing_ok=True)


def _report_json(report: CleanupReport) -> dict[str, Any]:
    review = [item for item in report.assessments if item.status == "review"]
    quarantine = [
        item for item in report.assessments if item.status == "quarantine"
    ]
    return {
        "schema_version": 1,
        "generated_at": report.generated_at,
        "mode": report.mode,
        "thresholds": asdict(report.thresholds),
        "scope": {
            "libraries": sorted({item.library_id for item in report.records}),
            "roles": len({item.role_id for item in report.records}),
            "stages": len(report.records),
            "heads": sum(item.head_path is not None for item in report.records),
            "figures": sum(item.figure_path is not None for item in report.records),
        },
        "summary": {
            "review": len(review),
            "quarantine": len(quarantine),
            "review_heads": sum(item.kind == "head" for item in review),
            "review_figures": sum(item.kind == "figure" for item in review),
            "quarantine_heads": sum(item.kind == "head" for item in quarantine),
            "quarantine_figures": sum(item.kind == "figure" for item in quarantine),
        },
        "records": [
            {
                **asdict(item),
                "reference_path": str(item.reference_path),
                "head_path": str(item.head_path) if item.head_path else None,
                "figure_path": str(item.figure_path) if item.figure_path else None,
            }
            for item in report.records
        ],
        "assessments": [
            {
                **asdict(item),
                "path": str(item.path),
                "source_root": str(item.source_root) if item.source_root else None,
                "quarantine_path": (
                    str(item.quarantine_path) if item.quarantine_path else None
                ),
            }
            for item in report.assessments
        ],
        "quarantine_root": (
            str(report.quarantine_root) if report.quarantine_root else None
        ),
    }


def _format_similarity(value: float | None) -> str:
    return "不可测" if value is None else f"{value:.3f}"


def render_markdown(report: CleanupReport) -> str:
    review = [item for item in report.assessments if item.status == "review"]
    quarantine = [
        item for item in report.assessments if item.status == "quarantine"
    ]
    lines = [
        "# 非 609 参考图与产物清理",
        "",
        f"生成时间：`{report.generated_at}`",
        "",
        "## 结论",
        "",
        f"- 审核项：`{len(review)}`",
        f"- 隔离项：`{len(quarantine)}`",
        f"- 头像相似度阈值：`{report.thresholds.min_identity_similarity:.2f}`",
        f"- 609 风格相似度阈值：`{report.thresholds.min_style_similarity:.2f}`",
        f"- 头像脸区占比阈值：`{report.thresholds.min_head_face_area_ratio:.2%}`",
        "",
        "## 高相似度且风格一致，待人工审核",
        "",
    ]
    if review:
        lines.extend(
            [
                "| 角色 | 阶段 | 类型 | 参考相似度 | 参考排名 | 609 风格相似度 | 脸区占比 | 文件 |",
                "| --- | --- | --- | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for item in sorted(
            review,
            key=lambda value: (
                value.first_episode,
                value.role_id,
                value.stage_id,
                value.kind,
            ),
        ):
            lines.append(
                "| "
                + " | ".join(
                    [
                        item.display_name,
                        item.stage_id,
                        "头像" if item.kind == "head" else "全身图",
                        _format_similarity(item.identity_similarity),
                        (
                            str(item.reference_rank)
                            if item.reference_rank is not None
                            else "不适用"
                        ),
                        f"{item.style_similarity:.3f}",
                        f"{item.face_area_ratio:.2%}",
                        f"`{item.path.as_posix()}`",
                    ]
                )
                + " |"
            )
    else:
        lines.append("本轮没有同时满足相似度、参考排名和 609 风格的产物。")

    lines.extend(
        [
            "",
            "## 已判定隔离",
            "",
            "| 角色 | 阶段 | 类型 | 参考相似度 | 609 风格相似度 | 原因 | 文件 |",
            "| --- | --- | --- | ---: | ---: | --- | --- |",
        ]
    )
    for item in sorted(
        quarantine,
        key=lambda value: (
            value.first_episode,
            value.role_id,
            value.stage_id,
            value.kind,
        ),
    ):
        lines.append(
            "| "
            + " | ".join(
                [
                    item.display_name,
                    item.stage_id,
                    "头像" if item.kind == "head" else "全身图",
                    _format_similarity(item.identity_similarity),
                    f"{item.style_similarity:.3f}",
                    ", ".join(item.reasons),
                    f"`{item.path.as_posix()}`",
                ]
            )
            + " |"
        )
    if not quarantine:
        lines.append("| - | - | - | - | - | 无 | - |")
    lines.extend(
        [
            "",
            "## 口径",
            "",
            "- `first_episode=609` 的 609 本尊永不进入清理范围。",
            "- 头像以角色自己的参考图做人脸相似度基准，并要求目标角色参考排名第一。",
            "- 全身图继承同阶段头像的参考结论，并以 609 全身图为风格基线。",
            "- 参考图不可测、脸数不为 1、脸区过小、目标参考非第一名，均不列为高置信审核项。",
            "- 隔离操作为可恢复移动，不物理销毁文件。",
            "",
        ]
    )
    return "\n".join(lines)


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (
        Path(r"C:\Windows\Fonts\msyh.ttc"),
        Path(r"C:\Windows\Fonts\simhei.ttf"),
        Path(r"C:\Windows\Fonts\arial.ttf"),
    ):
        if candidate.is_file():
            try:
                return ImageFont.truetype(str(candidate), size=size)
            except OSError:
                pass
    return ImageFont.load_default()


def _image_path_for_contact(
    assessment: AssetAssessment,
) -> Path:
    if assessment.quarantine_path and assessment.quarantine_path.is_file():
        return assessment.quarantine_path
    return assessment.path


def render_contact_sheet(
    report: CleanupReport,
    output: Path,
    *,
    status: str,
) -> None:
    by_stage: dict[tuple[str, str, str], dict[str, AssetAssessment]] = {}
    for assessment in report.assessments:
        if assessment.status != status:
            continue
        key = (assessment.library_id, assessment.role_id, assessment.stage_id)
        by_stage.setdefault(key, {})[assessment.kind] = assessment
    records = {
        (item.library_id, item.role_id, item.stage_id): item for item in report.records
    }
    keys = sorted(
        by_stage,
        key=lambda key: (
            records[key].first_episode,
            records[key].role_id,
            records[key].stage_id,
        ),
    )
    if not keys:
        return
    cell_width = 360
    image_height = 230
    label_height = 48
    cell_height = image_height + label_height
    columns = 3
    rows = math.ceil(len(keys) / columns)
    sheet = Image.new("RGB", (cell_width * columns, cell_height * rows), (24, 29, 36))
    draw = ImageDraw.Draw(sheet)
    title_font = _font(18)
    small_font = _font(14)
    for index, key in enumerate(keys):
        record = records[key]
        assessment_by_kind = by_stage[key]
        x = (index % columns) * cell_width
        y = (index // columns) * cell_height
        images: list[tuple[str, Path]] = [("参考图", record.reference_path)]
        if record.head_path is not None:
            head = assessment_by_kind.get("head")
            images.append(
                ("头像", _image_path_for_contact(head) if head else record.head_path)
            )
        if record.figure_path is not None:
            figure = assessment_by_kind.get("figure")
            images.append(
                (
                    "全身图",
                    _image_path_for_contact(figure) if figure else record.figure_path,
                )
            )
        slot_width = cell_width // max(len(images), 1)
        for image_index, (label, path) in enumerate(images):
            if not path.is_file():
                continue
            with Image.open(path) as source:
                source.load()
                thumb = ImageOps.contain(
                    source.convert("RGB"),
                    (slot_width - 8, image_height - 10),
                    Image.Resampling.LANCZOS,
                )
            image_x = x + image_index * slot_width + (slot_width - thumb.width) // 2
            image_y = y + (image_height - thumb.height) // 2
            sheet.paste(thumb, (image_x, image_y))
            draw.text(
                (x + image_index * slot_width + 8, y + 4),
                label,
                fill=(238, 217, 157),
                font=small_font,
            )
        metrics = next(iter(assessment_by_kind.values()))
        label = (
            f"{record.display_name} / {record.stage_id} / 第{record.first_episode}集\n"
            f"身份 {_format_similarity(metrics.identity_similarity)}  "
            f"609风格 {metrics.style_similarity:.3f}"
        )
        draw.multiline_text(
            (x + 10, y + image_height + 4),
            label,
            fill=(235, 238, 242),
            font=title_font,
            spacing=2,
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(f".{output.stem}.{os.getpid()}.part.jpg")
    sheet.save(temporary, quality=92)
    os.replace(temporary, output)


def _extract_face(
    path: Path,
    *,
    detector: Any,
    recognizer: Any,
    thresholds: Thresholds,
) -> FaceMeasurement:
    try:
        with Image.open(path) as source:
            source.load()
            width, height = source.size
            detections = identity_qa._detect_faces_in_region(
                source,
                (0, 0, width, height),
                detector,
                score_threshold=thresholds.detector_score,
                min_face_pixels=thresholds.min_face_pixels,
            )
            if not detections:
                return FaceMeasurement(
                    embedding=None,
                    face_count=0,
                    detection_score=0.0,
                    face_area_ratio=0.0,
                    error="no qualifying face",
                )
            primary = max(
                detections,
                key=lambda detection: identity_qa._detection_bbox_area(detection),
            )
            aligned = identity_qa.align_face(source, primary.landmarks)
            try:
                embedding = np.asarray(
                    identity_qa._sface_embedding(aligned, recognizer),
                    dtype=np.float32,
                )
            finally:
                aligned.close()
            face_area = identity_qa._detection_bbox_area(primary)
            return FaceMeasurement(
                embedding=embedding,
                face_count=len(detections),
                detection_score=float(primary.score),
                face_area_ratio=float(face_area / max(width * height, 1)),
            )
    except Exception as error:
        return FaceMeasurement(
            embedding=None,
            face_count=0,
            detection_score=0.0,
            face_area_ratio=0.0,
            error=str(error),
        )


def _cosine(first: np.ndarray | None, second: np.ndarray | None) -> float | None:
    if first is None or second is None:
        return None
    return float(identity_qa.cosine_similarity(first, second))


def _load_models(model_dir: Path) -> tuple[Any, Any]:
    for spec in (identity_qa.YUNET, identity_qa.SFACE):
        identity_qa.ensure_model(
            model_dir / str(spec["name"]),
            url=str(spec["url"]),
            expected_bytes=int(spec["bytes"]),
            expected_sha256=str(spec["sha256"]),
        )
    return (
        identity_qa._onnx_session(model_dir / str(identity_qa.YUNET["name"])),
        identity_qa._onnx_session(model_dir / str(identity_qa.SFACE["name"])),
    )


def _collect_reference_roles(
    libraries: Sequence[LibrarySpec],
) -> dict[str, Path]:
    result: dict[str, Path] = {}
    for library in libraries:
        bible = _load_json(library.bible_path)
        roles = bible.get("roles")
        if not isinstance(roles, Mapping):
            continue
        for role_id, role in roles.items():
            if not isinstance(role, Mapping):
                continue
            value = str(role.get("reference_file") or "").strip()
            if not value:
                continue
            path = _resolve_path(value, bible_path=library.bible_path)
            if path.is_file():
                result.setdefault(str(role_id), path.resolve())
    return result


def _collect_style_baselines(
    records: Sequence[AssetRecord],
    *,
    kind: str,
) -> list[StyleSignature]:
    paths = sorted(
        {
            path
            for record in records
            for path in (
                [record.head_path] if kind == "head" else [record.figure_path]
            )
            if path is not None
        }
    )
    return [compute_style_signature(path) for path in paths]


def _style_baselines_from_bible(
    libraries: Sequence[LibrarySpec],
    *,
    kind: str,
) -> list[StyleSignature]:
    signatures: list[StyleSignature] = []
    for library in libraries:
        bible = _load_json(library.bible_path)
        roles = bible.get("roles")
        if not isinstance(roles, Mapping):
            continue
        for role_id, role in roles.items():
            if not isinstance(role, Mapping) or int(role.get("first_episode") or 0) != 609:
                continue
            stages = role.get("stages")
            if not isinstance(stages, Mapping):
                continue
            root = library.head_dir if kind == "head" else library.figure_dir
            for stage_id in stages:
                path = root / f"{role_id}_{stage_id}.png"
                if path.is_file():
                    signatures.append(compute_style_signature(path))
    if not signatures:
        raise ValueError(f"no 609 {kind} style baselines exist")
    return signatures


def _ranking_for_output(
    target_role: str,
    embedding: np.ndarray | None,
    reference_embeddings: Mapping[str, np.ndarray],
) -> tuple[int | None, str | None, float | None]:
    if embedding is None:
        return None, None, None
    scores = sorted(
        (
            (role_id, _cosine(embedding, reference_embedding))
            for role_id, reference_embedding in reference_embeddings.items()
        ),
        key=lambda item: (-float(item[1] or -1.0), item[0]),
    )
    best_role = scores[0][0] if scores else None
    best_similarity = float(scores[0][1]) if scores else None
    rank = next(
        (index + 1 for index, (role_id, _) in enumerate(scores) if role_id == target_role),
        None,
    )
    return rank, best_role, best_similarity


def audit_assets(
    libraries: Sequence[LibrarySpec],
    *,
    thresholds: Thresholds = Thresholds(),
    model_dir: Path = ROOT / "tmp" / "identity_models",
    execute: bool = False,
    quarantine_root: Path = DEFAULT_QUARANTINE_ROOT,
) -> CleanupReport:
    records = collect_scope(libraries)
    detector, recognizer = _load_models(model_dir)
    style_baselines = {
        "head": _style_baselines_from_bible(libraries, kind="head"),
        "figure": _style_baselines_from_bible(libraries, kind="figure"),
    }

    reference_roles = _collect_reference_roles(libraries)
    reference_embeddings: dict[str, np.ndarray] = {}
    print(
        f"参考图人脸提取：{len(reference_roles)} 个角色",
        file=sys.stderr,
        flush=True,
    )
    for index, (role_id, path) in enumerate(sorted(reference_roles.items()), 1):
        measurement = _extract_face(
            path,
            detector=detector,
            recognizer=recognizer,
            thresholds=thresholds,
        )
        if measurement.embedding is not None:
            reference_embeddings[role_id] = measurement.embedding
        if index % 20 == 0 or index == len(reference_roles):
            print(
                f"参考图进度 {index}/{len(reference_roles)}",
                file=sys.stderr,
                flush=True,
            )

    assessments: list[AssetAssessment] = []
    source_roots = {
        "head": {library.library_id: library.head_dir.resolve() for library in libraries},
        "figure": {
            library.library_id: library.figure_dir.resolve() for library in libraries
        },
    }
    for index, record in enumerate(records, 1):
        baseline_record = record.head_path or record.figure_path
        if baseline_record is None:
            continue
        head_measurement: FaceMeasurement | None = None
        head_assessment: AssetAssessment | None = None
        if record.head_path is not None:
            head_measurement = _extract_face(
                record.head_path,
                detector=detector,
                recognizer=recognizer,
                thresholds=thresholds,
            )
            reference_embedding = reference_embeddings.get(record.role_id)
            identity_similarity = _cosine(
                head_measurement.embedding,
                reference_embedding,
            )
            rank, best_role, best_similarity = _ranking_for_output(
                record.role_id,
                head_measurement.embedding,
                reference_embeddings,
            )
            style_score = style_similarity(
                compute_style_signature(record.head_path),
                style_baselines["head"],
            )
            assessment = classify_assessment(
                identity_similarity=identity_similarity,
                style_similarity=style_score,
                reference_rank=rank,
                face_count=head_measurement.face_count,
                face_area_ratio=head_measurement.face_area_ratio,
                min_identity_similarity=thresholds.min_identity_similarity,
                min_style_similarity=thresholds.min_style_similarity,
                min_head_face_area_ratio=thresholds.min_head_face_area_ratio,
            )
            head_assessment = AssetAssessment(
                library_id=record.library_id,
                role_id=record.role_id,
                display_name=record.display_name,
                first_episode=record.first_episode,
                stage_id=record.stage_id,
                kind="head",
                path=record.head_path,
                identity_similarity=identity_similarity,
                style_similarity=style_score,
                reference_rank=rank,
                face_count=head_measurement.face_count,
                face_area_ratio=head_measurement.face_area_ratio,
                status=assessment.status,
                reasons=assessment.reasons,
                source_root=source_roots["head"][record.library_id],
                best_reference_role=best_role,
                best_reference_similarity=best_similarity,
                detection_score=head_measurement.detection_score,
            )
            assessments.append(head_assessment)

        if record.figure_path is None:
            continue
        figure_measurement = _extract_face(
            record.figure_path,
            detector=detector,
            recognizer=recognizer,
            thresholds=thresholds,
        )
        figure_style = style_similarity(
            compute_style_signature(record.figure_path),
            style_baselines["figure"],
        )
        figure_identity = _cosine(
            figure_measurement.embedding,
            head_measurement.embedding if head_measurement else None,
        )
        if head_assessment is None:
            figure_result = Assessment(
                status="quarantine",
                reasons=("missing_head_identity_anchor",),
            )
        elif head_assessment.status == "quarantine":
            figure_result = Assessment(
                status="quarantine",
                reasons=("paired_head_rejected",),
            )
        else:
            figure_result = classify_assessment(
                identity_similarity=figure_identity,
                style_similarity=figure_style,
                reference_rank=None,
                face_count=figure_measurement.face_count,
                face_area_ratio=figure_measurement.face_area_ratio,
                min_identity_similarity=thresholds.min_identity_similarity,
                min_style_similarity=thresholds.min_style_similarity,
                min_head_face_area_ratio=thresholds.min_head_face_area_ratio,
                require_reference_rank=False,
                require_head_composition=False,
            )
        assessments.append(
            AssetAssessment(
                library_id=record.library_id,
                role_id=record.role_id,
                display_name=record.display_name,
                first_episode=record.first_episode,
                stage_id=record.stage_id,
                kind="figure",
                path=record.figure_path,
                identity_similarity=figure_identity,
                style_similarity=figure_style,
                reference_rank=None,
                face_count=figure_measurement.face_count,
                face_area_ratio=figure_measurement.face_area_ratio,
                status=figure_result.status,
                reasons=figure_result.reasons,
                source_root=source_roots["figure"][record.library_id],
                detection_score=figure_measurement.detection_score,
            )
        )
        if index % 10 == 0 or index == len(records):
            print(
                f"产物审计进度 {index}/{len(records)}",
                file=sys.stderr,
                flush=True,
            )

    generated_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    report = CleanupReport(
        generated_at=generated_at,
        thresholds=thresholds,
        records=tuple(records),
        assessments=tuple(assessments),
        mode="execute" if execute else "dry-run",
        quarantine_root=quarantine_root if execute else None,
    )
    if execute:
        report = replace(
            report,
            assessments=tuple(
                apply_quarantine(
                    report.assessments,
                    quarantine_root=quarantine_root,
                )
            ),
        )
    return report


def write_outputs(
    report: CleanupReport,
    *,
    report_path: Path,
    markdown_path: Path,
    review_contact: Path,
    quarantine_contact: Path,
) -> None:
    _atomic_json(report_path, _report_json(report))
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(render_markdown(report), encoding="utf-8", newline="\n")
    render_contact_sheet(report, review_contact, status="review")
    render_contact_sheet(report, quarantine_contact, status="quarantine")


def _default_libraries() -> list[LibrarySpec]:
    return [
        LibrarySpec(
            library_id="609_882",
            bible_path=ROOT / "character_refs" / "_character_bible.json",
            head_dir=ROOT / "assets" / "character_heads",
            figure_dir=ROOT / "assets" / "character_figures_v1",
        ),
        LibrarySpec(
            library_id="1_608",
            bible_path=ROOT / "character_refs" / "_character_bible_1_608.json",
            head_dir=ROOT / "assets" / "character_heads_1_608",
            figure_dir=ROOT / "assets" / "character_figures_v1_1_608",
        ),
    ]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Audit non-609 generated heads and figures against their reference "
            "images and the approved 609 style anchors."
        )
    )
    parser.add_argument("--bible", type=Path, action="append")
    parser.add_argument("--heads-dir", type=Path)
    parser.add_argument("--figures-dir", type=Path)
    parser.add_argument("--model-dir", type=Path, default=ROOT / "tmp" / "identity_models")
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    parser.add_argument("--review-contact", type=Path, default=DEFAULT_REVIEW_CONTACT)
    parser.add_argument(
        "--quarantine-contact",
        type=Path,
        default=DEFAULT_QUARANTINE_CONTACT,
    )
    parser.add_argument("--quarantine-root", type=Path, default=DEFAULT_QUARANTINE_ROOT)
    parser.add_argument("--identity-threshold", type=float, default=0.30)
    parser.add_argument("--style-threshold", type=float, default=0.50)
    parser.add_argument("--face-area-threshold", type=float, default=0.03)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)

    if args.bible:
        if not args.heads_dir or not args.figures_dir:
            parser.error("--heads-dir and --figures-dir are required with --bible")
        libraries = [
            LibrarySpec(
                library_id=f"custom_{index}",
                bible_path=path,
                head_dir=args.heads_dir,
                figure_dir=args.figures_dir,
            )
            for index, path in enumerate(args.bible, 1)
        ]
    else:
        libraries = _default_libraries()
    thresholds = Thresholds(
        min_identity_similarity=args.identity_threshold,
        min_style_similarity=args.style_threshold,
        min_head_face_area_ratio=args.face_area_threshold,
    )
    try:
        report = audit_assets(
            libraries,
            thresholds=thresholds,
            model_dir=args.model_dir,
            execute=args.execute,
            quarantine_root=args.quarantine_root,
        )
        write_outputs(
            report,
            report_path=args.report,
            markdown_path=args.markdown,
            review_contact=args.review_contact,
            quarantine_contact=args.quarantine_contact,
        )
    except (OSError, ValueError, identity_qa.IdentityQaError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    summary = _report_json(report)["summary"]
    print(
        json.dumps(
            {
                **summary,
                "mode": report.mode,
                "report": str(args.report),
                "markdown": str(args.markdown),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
