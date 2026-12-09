from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image, ImageDraw, ImageFont

try:
    from scripts import identity_qa
except ImportError:
    import identity_qa  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
PRODUCTION_ROOT = Path("productions/610_620_missing_figures_20261208")
DEFAULT_PLAN = PRODUCTION_ROOT / "plan.json"
DEFAULT_OUTPUT_DIR = PRODUCTION_ROOT / "frontal_candidates"
DEFAULT_MANIFEST = PRODUCTION_ROOT / "manifests" / "figure_candidates_frontal.csv"
DEFAULT_QA = PRODUCTION_ROOT / "reports" / "frontal_qa.json"
DEFAULT_CONTACTS = PRODUCTION_ROOT / "frontal_contacts"
DEFAULT_ACTIVE_DIR = Path("review/head_review/candidates")
DEFAULT_QUARANTINE = (
    Path("review/head_review/rejected_candidates")
    / PRODUCTION_ROOT
    / "superseded_nonfrontal"
)
EXPECTED_SIZE = (736, 1312)
FRONTAL_YAW_LIMIT = 0.15
FRONTAL_ROLL_LIMIT_DEGREES = 8.0
MIN_FACE_HEIGHT_RATIO = 0.075
MIN_IDENTITY_SIMILARITY = 0.50
MIN_IDENTITY_MARGIN = 0.05

VARIANT_POSES = (
    (
        "Variant A: relaxed standing pose, hands at the sides, shoulders square "
        "to the camera, feet slightly apart."
    ),
    (
        "Variant B: upright ceremonial pose, hands clasped at the waist, "
        "torso square to the camera, both feet planted."
    ),
    (
        "Variant C: calm forward step, one foot slightly advanced, "
        "torso and shoulders still square to the camera."
    ),
)
FRONTAL_CONTRACT = (
    "one person, strictly frontal full-face view, eyes and nose aimed straight "
    "at the viewer, neutral head angle, head-to-boots, both feet fully visible."
)
FRONTAL_NEGATIVE = (
    "three-quarter/profile view, turned or tilted head, looking away, hidden or "
    "cropped face, cropped body or feet, bust portrait, extra people, duplicate "
    "faces, identity drift, costume substitution, modern clothing, 3D, "
    "photorealistic, scenery, text, watermark, logo, malformed hands"
)
NEGATIVE_PREFIX = "\nNegative constraints (never render these): "
MAX_COMBINED_PROMPT = 1_600


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def _write_json_atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        newline="\n",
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


def _strip_pose(prompt: str) -> str:
    value = re.sub(
        r"(?is)\bone\s+person\s*,.*$",
        "",
        str(prompt),
    ).strip()
    value = re.sub(r"(?is)\bvariant\s+[abc]\s*:.*$", "", value).strip()
    return value.rstrip(" .") + "."


def _append_negative(prompt: str) -> str:
    lowered = prompt.casefold()
    missing = [
        item.strip()
        for item in FRONTAL_NEGATIVE.split(",")
        if item.strip().casefold() not in lowered
    ]
    return ", ".join([prompt.rstrip(" ,"), *missing])


def _fit_base_prompt(value: str, limit: int) -> str:
    value = re.sub(r"\s+", " ", value).strip()
    if len(value) <= limit:
        return value
    shortened = value[: max(1, limit)].rsplit(" ", 1)[0].rstrip(" ,.;")
    return shortened + "."


def build_frontal_manifest(
    plan: Mapping[str, Any],
    *,
    stamp: str,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
) -> list[dict[str, str]]:
    targets = plan.get("targets")
    seed_rows = plan.get("rows")
    if not isinstance(targets, list) or not isinstance(seed_rows, list):
        raise ValueError("plan requires targets and rows")
    seeds: dict[str, Mapping[str, Any]] = {}
    for row in seed_rows:
        if not isinstance(row, Mapping):
            continue
        asset_key = str(row.get("asset_key") or "")
        if asset_key and asset_key not in seeds:
            seeds[asset_key] = row
    style_board = str(plan.get("style_board") or "")
    size = str(plan.get("size") or "736*1312")
    provider = "new-api-muse"
    model = "muse-image"
    rows: list[dict[str, str]] = []
    output_root = Path(output_dir)
    for target in targets:
        if not isinstance(target, Mapping):
            continue
        asset_key = str(target.get("asset_key") or "")
        role_id = str(target.get("role_id") or "")
        stage_id = str(target.get("stage_id") or "")
        display_name = str(target.get("display_name") or role_id)
        finalized_head = str(target.get("finalized_head") or "")
        seed = seeds.get(asset_key, {})
        base_prompt = f"Ming historical full-body 2D figure of {display_name}."
        reference_images: list[str]
        try:
            parsed = json.loads(str(seed.get("ref_images_json") or "[]"))
            reference_images = [str(value) for value in parsed if str(value)]
        except json.JSONDecodeError:
            reference_images = []
        if len(reference_images) < 2:
            reference_images = [finalized_head, style_board]
        for index, pose in enumerate(VARIANT_POSES, 1):
            variant_id = f"f{index:02d}"
            name = (
                f"{role_id}_{stage_id}__figure__{variant_id}__{stamp}"
            )
            negative_prompt = FRONTAL_NEGATIVE
            prompt_limit = (
                MAX_COMBINED_PROMPT
                - len(NEGATIVE_PREFIX)
                - len(negative_prompt)
            )
            identity_contract = (
                " Use [image1] as the sole identity and costume anchor; preserve "
                "the exact face, gaze, facial hair, cap, robe color and pattern. "
                "Use [image2] only for 609 full-body proportions, line weight, "
                "flat-gouache texture and palette."
            )
            suffix = f" {FRONTAL_CONTRACT}{identity_contract} {pose}"
            base_prompt = _fit_base_prompt(
                base_prompt,
                prompt_limit - len(suffix),
            )
            prompt = (
                f"{base_prompt} {FRONTAL_CONTRACT} "
                f"Use [image1] as the sole identity and costume anchor; preserve "
                f"the exact face, gaze, facial hair, cap, robe color and pattern. "
                f"Use [image2] only for 609 full-body proportions, line weight, "
                f"flat-gouache texture and palette. {pose}"
            )
            output = (
                output_root / f"{name}.png"
            ).as_posix()
            rows.append(
                {
                    "name": name,
                    "prompt": re.sub(r"\s+", " ", prompt).strip(),
                    "size": size,
                    "negative_prompt": negative_prompt,
                    "ref_images_json": json.dumps(
                        reference_images,
                        ensure_ascii=False,
                        separators=(",", ":"),
                    ),
                    "provider": provider,
                    "model": model,
                    "asset_key": asset_key,
                    "role_id": role_id,
                    "display_name": display_name,
                    "stage_id": stage_id,
                    "stage_label": str(target.get("stage_label") or ""),
                    "variant_id": variant_id,
                    "output": output,
                }
            )
    if len(rows) != len(targets) * 3:
        raise ValueError(
            f"expected {len(targets) * 3} frontal candidates, built {len(rows)}"
        )
    return rows


def build_supplemental_manifest(
    seed_rows: Sequence[Mapping[str, Any]],
    qa_report: Mapping[str, Any],
    *,
    stamp: str,
    required_slots: int = 3,
) -> list[dict[str, str]]:
    grouped: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in seed_rows:
        grouped[str(row.get("asset_key") or "")].append(row)
    accepted = qa_report.get("per_stage_accepted")
    accepted_counts = accepted if isinstance(accepted, Mapping) else {}
    rows: list[dict[str, str]] = []
    for asset_key, asset_rows in sorted(grouped.items()):
        missing = max(0, required_slots - int(accepted_counts.get(asset_key) or 0))
        if missing == 0:
            continue
        ordered = sorted(asset_rows, key=lambda item: str(item.get("variant_id") or ""))
        seed = ordered[0]
        output_parent = Path(str(seed.get("output") or "")).parent
        for index in range(1, missing + 1):
            variant_id = f"s{index:02d}"
            name = (
                f"{seed.get('role_id')}_{seed.get('stage_id')}"
                f"__figure__{variant_id}__{stamp}"
            )
            prompt = re.sub(
                r"(?is)\bvariant\s+[abc]\s*:.*$",
                "",
                str(seed.get("prompt") or ""),
            ).rstrip()
            pose = VARIANT_POSES[(index - 1) % len(VARIANT_POSES)]
            row = {
                key: str(value)
                for key, value in seed.items()
                if key
                not in {
                    "accepted",
                    "issues",
                    "path",
                    "sha256",
                    "face_count",
                    "face_area",
                    "face_height_ratio",
                    "detector_score",
                    "target_similarity",
                    "best_role",
                    "best_similarity",
                    "second_role",
                    "second_similarity",
                    "identity_margin",
                }
            }
            row.update(
                {
                    "name": name,
                    "prompt": f"{prompt} {pose}",
                    "variant_id": variant_id,
                    "output": (output_parent / f"{name}.png").as_posix(),
                }
            )
            rows.append(row)
    return rows


def write_manifest(path: Path, rows: Sequence[Mapping[str, str]]) -> None:
    import csv

    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0]) if rows else []
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def face_frontality(
    landmarks: Sequence[Sequence[float]],
) -> dict[str, Any]:
    if len(landmarks) != 5:
        raise ValueError("frontality requires exactly five face landmarks")
    right_eye, left_eye, nose = landmarks[:3]
    eye_mid_x = (float(right_eye[0]) + float(left_eye[0])) / 2
    eye_distance = math.dist(right_eye, left_eye)
    if eye_distance <= 0:
        raise ValueError("eye landmarks must not coincide")
    yaw_ratio = abs(float(nose[0]) - eye_mid_x) / eye_distance
    roll_degrees = abs(
        math.degrees(
            math.atan2(
                float(left_eye[1]) - float(right_eye[1]),
                float(left_eye[0]) - float(right_eye[0]),
            )
        )
    )
    return {
        "yaw_ratio": round(yaw_ratio, 6),
        "roll_degrees": round(roll_degrees, 6),
        "is_frontal": (
            yaw_ratio <= FRONTAL_YAW_LIMIT
            and roll_degrees <= FRONTAL_ROLL_LIMIT_DEGREES
        ),
    }


def evaluate_identity_gate(
    *,
    similarities: Mapping[str, float],
    target_asset: str,
    role_by_asset: Mapping[str, str],
) -> dict[str, Any]:
    target_role = str(role_by_asset.get(target_asset) or "")
    role_similarities: dict[str, float] = {}
    best_asset_by_role: dict[str, str] = {}
    for asset_key, similarity in similarities.items():
        role_id = str(role_by_asset.get(asset_key) or "")
        if not role_id:
            continue
        value = float(similarity)
        if value > role_similarities.get(role_id, -1.0):
            role_similarities[role_id] = value
            best_asset_by_role[role_id] = asset_key
    ranked = sorted(
        role_similarities.items(),
        key=lambda item: (-item[1], item[0]),
    )
    target_similarity = float(similarities.get(target_asset) or 0.0)
    best_role = ranked[0][0] if ranked else ""
    second_role = ranked[1][0] if len(ranked) > 1 else ""
    margin = (
        role_similarities.get(target_role, 0.0)
        - (ranked[1][1] if len(ranked) > 1 else 0.0)
    )
    issues: list[str] = []
    if target_similarity < MIN_IDENTITY_SIMILARITY:
        issues.append(
            f"identity_similarity:{target_similarity:.4f}<{MIN_IDENTITY_SIMILARITY}"
        )
    if not target_role or best_role != target_role:
        issues.append(f"wrong_top1_role:{best_role or 'none'}")
    if margin < MIN_IDENTITY_MARGIN:
        issues.append(f"identity_margin:{margin:.4f}<{MIN_IDENTITY_MARGIN}")
    return {
        "accepted": not issues,
        "target_role": target_role,
        "target_similarity": round(target_similarity, 6),
        "best_role": best_role,
        "best_asset": best_asset_by_role.get(best_role, ""),
        "best_similarity": round(role_similarities.get(best_role, 0.0), 6),
        "second_role": second_role,
        "second_similarity": round(role_similarities.get(second_role, 0.0), 6),
        "identity_margin": round(float(margin), 6),
        "issues": issues,
    }


def _load_models(model_dir: Path):
    for spec in (identity_qa.YUNET, identity_qa.SFACE):
        identity_qa.ensure_model(
            model_dir / str(spec["name"]),
            url=str(spec["url"]),
            expected_bytes=int(spec["bytes"]),
            expected_sha256=str(spec["sha256"]),
        )
    detector = identity_qa._onnx_session(model_dir / identity_qa.YUNET["name"])
    recognizer = identity_qa._onnx_session(model_dir / identity_qa.SFACE["name"])
    return detector, recognizer


def _primary_face(path: Path, detector: Any) -> Any:
    with Image.open(path) as source:
        source.load()
        detections = identity_qa.detect_faces(
            source,
            detector,
            score_threshold=identity_qa.IDENTITY_REVIEW_FLOOR["detector_score"],
            min_face_pixels=48,
        )
    if not detections:
        raise identity_qa.IdentityQaError(f"YuNet found no face in {path}")
    return max(detections, key=identity_qa._detection_bbox_area)


def _embedding_for_detection(
    path: Path,
    detection: Any,
    recognizer: Any,
) -> list[float]:
    with Image.open(path) as source:
        source.load()
        aligned = identity_qa.align_face(source, detection.landmarks)
        try:
            return [
                float(value)
                for value in identity_qa._sface_embedding(aligned, recognizer)
            ]
        finally:
            aligned.close()


def _cosine(first: Sequence[float], second: Sequence[float]) -> float:
    if not first or not second or len(first) != len(second):
        return 0.0
    dot = sum(float(a) * float(b) for a, b in zip(first, second))
    first_norm = math.sqrt(sum(float(value) ** 2 for value in first))
    second_norm = math.sqrt(sum(float(value) ** 2 for value in second))
    if first_norm == 0 or second_norm == 0:
        return 0.0
    return dot / (first_norm * second_norm)


def audit_frontal_batch(
    root: Path,
    rows: Sequence[Mapping[str, Any]],
    *,
    plan: Mapping[str, Any],
    model_dir: Path,
) -> dict[str, Any]:
    root = root.resolve()
    detector, recognizer = _load_models(model_dir)
    targets = {
        str(target.get("asset_key") or ""): target
        for target in plan.get("targets", [])
        if isinstance(target, Mapping)
    }
    role_by_asset = {
        asset_key: str(target.get("role_id") or "")
        for asset_key, target in targets.items()
    }
    reference_embeddings: dict[str, list[float]] = {}
    reference_errors: dict[str, str] = {}
    for asset_key, target in targets.items():
        path = root / str(target.get("finalized_head") or "")
        try:
            detection = _primary_face(path, detector)
            reference_embeddings[asset_key] = _embedding_for_detection(
                path,
                detection,
                recognizer,
            )
        except Exception as error:
            reference_errors[asset_key] = str(error)
    results: list[dict[str, Any]] = []
    for row in rows:
        path = root / str(row.get("output") or "")
        record = {**dict(row), "path": str(path.resolve())}
        issues: list[str] = []
        try:
            with Image.open(path) as source:
                source.load()
                width, height = source.size
        except Exception as error:
            record.update(
                {
                    "accepted": False,
                    "issues": [f"image_unmeasurable:{error}"],
                }
            )
            results.append(record)
            continue
        if (width, height) != EXPECTED_SIZE:
            issues.append(f"image_size:{width}x{height}!={EXPECTED_SIZE[0]}x{EXPECTED_SIZE[1]}")
        try:
            detection = _primary_face(path, detector)
            bbox = detection.bbox
            face_width = max(0.0, float(bbox[2]) - float(bbox[0]))
            face_height = max(0.0, float(bbox[3]) - float(bbox[1]))
            face_area = int(round(face_width * face_height))
            face_height_ratio = face_height / height if height else 0.0
            frontality = face_frontality(detection.landmarks)
            embedding = _embedding_for_detection(path, detection, recognizer)
        except Exception as error:
            record.update(
                {
                    "accepted": False,
                    "issues": [f"face_unmeasurable:{error}"],
                }
            )
            results.append(record)
            continue
        if not frontality["is_frontal"]:
            issues.append(
                "face_not_frontal:"
                f"yaw={frontality['yaw_ratio']:.3f},"
                f"roll={frontality['roll_degrees']:.1f}"
            )
        if face_height_ratio < MIN_FACE_HEIGHT_RATIO:
            issues.append(
                f"face_height_ratio:{face_height_ratio:.4f}<{MIN_FACE_HEIGHT_RATIO}"
            )
        similarities = {
            asset_key: _cosine(embedding, reference)
            for asset_key, reference in reference_embeddings.items()
        }
        target_key = str(row.get("asset_key") or "")
        identity = evaluate_identity_gate(
            similarities=similarities,
            target_asset=target_key,
            role_by_asset=role_by_asset,
        )
        issues.extend(identity["issues"])
        record.update(
            {
                "size": [width, height],
                "sha256": _sha256(path),
                "face_count": 1,
                "face_area": face_area,
                "face_height_ratio": round(face_height_ratio, 6),
                "detector_score": round(float(detection.score), 6),
                **{f"frontal_{key}": value for key, value in frontality.items()},
                "target_role": identity["target_role"],
                "target_similarity": identity["target_similarity"],
                "best_role": identity["best_role"],
                "best_asset": identity["best_asset"],
                "best_similarity": identity["best_similarity"],
                "second_role": identity["second_role"],
                "second_similarity": identity["second_similarity"],
                "identity_margin": identity["identity_margin"],
                "issues": issues,
                "accepted": not issues,
            }
        )
        results.append(record)
    counts = Counter()
    per_stage: dict[str, int] = defaultdict(int)
    for row in results:
        counts["accepted" if row["accepted"] else "rejected"] += 1
        if row["accepted"]:
            per_stage[str(row.get("asset_key") or "")] += 1
    unmet = sorted(
        asset_key for asset_key in targets if per_stage[asset_key] < 3
    )
    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "accepted" if not unmet else "rejected",
        "target_count": len(targets),
        "candidate_count": len(results),
        "accepted_count": counts["accepted"],
        "rejected_count": counts["rejected"],
        "per_stage_accepted": dict(sorted(per_stage.items())),
        "unmet_assets": unmet,
        "reference_errors": reference_errors,
        "gates": {
            "expected_size": list(EXPECTED_SIZE),
            "frontal_yaw_limit": FRONTAL_YAW_LIMIT,
            "frontal_roll_limit_degrees": FRONTAL_ROLL_LIMIT_DEGREES,
            "minimum_face_height_ratio": MIN_FACE_HEIGHT_RATIO,
            "minimum_identity_similarity": MIN_IDENTITY_SIMILARITY,
            "minimum_identity_margin": MIN_IDENTITY_MARGIN,
        },
        "rows": results,
    }


def merge_qa_reports(
    base: Mapping[str, Any],
    supplement: Mapping[str, Any],
    *,
    required_slots: int = 3,
) -> dict[str, Any]:
    rows_by_output: dict[str, dict[str, Any]] = {}
    for report in (base, supplement):
        rows = report.get("rows")
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            key = str(row.get("output") or row.get("path") or "")
            if key:
                rows_by_output[key] = dict(row)
    rows = list(rows_by_output.values())
    asset_keys = sorted(
        {
            str(row.get("asset_key") or "")
            for row in rows
            if row.get("asset_key")
        }
    )
    per_stage: dict[str, int] = defaultdict(int)
    for row in rows:
        if row.get("accepted"):
            per_stage[str(row.get("asset_key") or "")] += 1
    unmet = [
        asset_key
        for asset_key in asset_keys
        if per_stage[asset_key] < required_slots
    ]
    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "accepted" if not unmet else "rejected",
        "target_count": len(asset_keys),
        "candidate_count": len(rows),
        "accepted_count": sum(1 for row in rows if row.get("accepted")),
        "rejected_count": sum(1 for row in rows if not row.get("accepted")),
        "per_stage_accepted": {
            asset_key: per_stage[asset_key]
            for asset_key in asset_keys
        },
        "unmet_assets": unmet,
        "base_generated_at": base.get("generated_at"),
        "supplement_generated_at": supplement.get("generated_at"),
        "rows": rows,
    }


def _font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.truetype("arial.ttf", size=size)
    except OSError:
        return ImageFont.load_default()


def render_contacts(
    root: Path,
    rows: Sequence[Mapping[str, Any]],
    output_dir: Path,
) -> list[str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    sheet_paths: list[str] = []
    card_width = 300
    card_height = 620
    columns = 3
    rows_per_sheet = 3
    per_sheet = columns * rows_per_sheet
    for sheet_index, start in enumerate(range(0, len(rows), per_sheet), 1):
        subset = rows[start : start + per_sheet]
        canvas = Image.new(
            "RGB",
            (columns * card_width, rows_per_sheet * card_height),
            (24, 24, 26),
        )
        draw = ImageDraw.Draw(canvas)
        for index, row in enumerate(subset):
            source_path = root / str(row.get("output") or row.get("path") or "")
            try:
                with Image.open(source_path) as source:
                    source.load()
                    image = source.convert("RGB")
            except Exception:
                continue
            image.thumbnail((card_width - 20, card_height - 80), Image.Resampling.LANCZOS)
            column = index % columns
            line = index // columns
            x = column * card_width + (card_width - image.width) // 2
            y = line * card_height + 10
            canvas.paste(image, (x, y))
            label = (
                f"{row.get('display_name')} / {row.get('stage_label')} "
                f"/ {row.get('variant_id')} "
                f"{'OK' if row.get('accepted') else 'REVIEW'}"
            )
            draw.text(
                (column * card_width + 10, y + image.height + 8),
                label,
                fill=(240, 240, 240),
                font=_font(16),
            )
        path = output_dir / f"contact_{sheet_index:02d}.jpg"
        canvas.save(path, format="JPEG", quality=88, optimize=True)
        sheet_paths.append(path.as_posix())
    return sheet_paths


def _protected_asset_paths(root: Path) -> set[str]:
    protected: set[str] = set()
    finalization = root / "review/head_review/state/finalizations.json"
    if finalization.is_file():
        value = _read_json(finalization)
        assets = value.get("assets")
        if isinstance(assets, Mapping):
            for record in assets.values():
                if not isinstance(record, Mapping):
                    continue
                for key in ("source_path", "finalized_path"):
                    if record.get(key):
                        protected.add(Path(str(record[key])).name)
    return protected


def install_frontal_candidates(
    root: Path,
    *,
    active_dir: Path,
    replacement_dir: Path,
    protected_paths: Sequence[str] = (),
    accepted_paths: Sequence[str] | None = None,
    quarantine_dir: Path = DEFAULT_QUARANTINE,
) -> dict[str, Any]:
    root = root.resolve()
    active = (root / active_dir).resolve()
    replacement = (root / replacement_dir).resolve()
    quarantine_root = (root / quarantine_dir).resolve()
    protected_names = {Path(value).name for value in protected_paths}
    protected_names.update(_protected_asset_paths(root))
    accepted_names = (
        {Path(value).name for value in accepted_paths}
        if accepted_paths is not None
        else None
    )
    replacements = sorted(
        path
        for path in replacement.glob("*.png")
        if accepted_names is None or path.name in accepted_names
    )
    if not replacements:
        raise ValueError(f"no replacement candidates in {replacement}")
    quarantined: list[str] = []
    preserved_finalized: list[str] = []
    for path in sorted(active.glob("*__figure__*.png")):
        if path.name in protected_names:
            preserved_finalized.append(path.name)
            continue
        destination = quarantine_root / path.name
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            destination = destination.with_name(
                f"{destination.stem}__{_sha256(path)[:12]}{destination.suffix}"
            )
        shutil.move(str(path), str(destination))
        quarantined.append(path.name)
    for path in replacements:
        destination = active / path.name
        if destination.exists():
            raise FileExistsError(f"refusing to overwrite active candidate: {destination}")
        shutil.copy2(path, destination)
    return {
        "status": "installed",
        "installed_count": len(replacements),
        "quarantined_count": len(quarantined),
        "quarantined": quarantined,
        "preserved_finalized": preserved_finalized,
        "quarantine_dir": quarantine_root.relative_to(root).as_posix(),
        "active_dir": active.relative_to(root).as_posix(),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build, audit, and install frontal 610-620 full-body candidates."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    plan_parser = subparsers.add_parser("plan")
    plan_parser.add_argument("--stamp", required=True)
    plan_parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    plan_parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    plan_parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)

    audit_parser = subparsers.add_parser("audit")
    audit_parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    audit_parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    audit_parser.add_argument("--output", type=Path, default=DEFAULT_QA)
    audit_parser.add_argument(
        "--contacts",
        type=Path,
        default=DEFAULT_CONTACTS,
    )
    audit_parser.add_argument(
        "--model-dir",
        type=Path,
        default=ROOT / "tmp/identity_models",
    )

    install_parser = subparsers.add_parser("install")
    install_parser.add_argument("--report", type=Path, default=DEFAULT_QA)
    install_parser.add_argument("--replacement-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    install_parser.add_argument("--active-dir", type=Path, default=DEFAULT_ACTIVE_DIR)

    supplement_parser = subparsers.add_parser("supplement")
    supplement_parser.add_argument("--manifest", type=Path, required=True)
    supplement_parser.add_argument("--qa", type=Path, required=True)
    supplement_parser.add_argument("--stamp", required=True)
    supplement_parser.add_argument("--output", type=Path, required=True)

    merge_parser = subparsers.add_parser("merge-qa")
    merge_parser.add_argument("--base", type=Path, required=True)
    merge_parser.add_argument("--supplement", type=Path, required=True)
    merge_parser.add_argument("--output", type=Path, required=True)

    args = parser.parse_args(argv)
    root = ROOT
    if args.command == "plan":
        plan = _read_json(root / args.plan)
        rows = build_frontal_manifest(
            plan,
            stamp=args.stamp,
            output_dir=args.output_dir,
        )
        write_manifest(root / args.manifest, rows)
        print(
            json.dumps(
                {
                    "status": "planned",
                    "candidate_count": len(rows),
                    "manifest": args.manifest.as_posix(),
                },
                ensure_ascii=False,
            )
        )
        return 0
    if args.command == "audit":
        import csv

        plan = _read_json(root / args.plan)
        with (root / args.manifest).open(
            encoding="utf-8-sig",
            newline="",
        ) as handle:
            rows = list(csv.DictReader(handle))
        report = audit_frontal_batch(
            root,
            rows,
            plan=plan,
            model_dir=root / args.model_dir,
        )
        report["contacts"] = render_contacts(
            root,
            rows,
            root / args.contacts,
        )
        _write_json_atomic(root / args.output, report)
        print(
            json.dumps(
                {
                    "status": report["status"],
                    "accepted": report["accepted_count"],
                    "rejected": report["rejected_count"],
                    "unmet_assets": len(report["unmet_assets"]),
                    "report": args.output.as_posix(),
                },
                ensure_ascii=False,
            )
        )
        return 0 if report["status"] == "accepted" else 2
    if args.command == "supplement":
        import csv

        with (root / args.manifest).open(
            encoding="utf-8-sig",
            newline="",
        ) as handle:
            seed_rows = list(csv.DictReader(handle))
        qa_report = _read_json(root / args.qa)
        rows = build_supplemental_manifest(
            seed_rows,
            qa_report,
            stamp=args.stamp,
        )
        write_manifest(root / args.output, rows)
        print(
            json.dumps(
                {
                    "status": "planned" if rows else "complete",
                    "candidate_count": len(rows),
                    "manifest": args.output.as_posix(),
                },
                ensure_ascii=False,
            )
        )
        return 0
    if args.command == "merge-qa":
        merged = merge_qa_reports(
            _read_json(root / args.base),
            _read_json(root / args.supplement),
        )
        _write_json_atomic(root / args.output, merged)
        print(
            json.dumps(
                {
                    "status": merged["status"],
                    "accepted": merged["accepted_count"],
                    "rejected": merged["rejected_count"],
                    "unmet_assets": len(merged["unmet_assets"]),
                    "report": args.output.as_posix(),
                },
                ensure_ascii=False,
            )
        )
        return 0 if merged["status"] == "accepted" else 2
    report = _read_json(root / args.report)
    if report.get("status") != "accepted":
        raise ValueError("frontal QA must pass before installation")
    result = install_frontal_candidates(
        root,
        active_dir=args.active_dir,
        replacement_dir=args.replacement_dir,
        accepted_paths=[
            Path(str(row.get("output") or "")).name
            for row in report.get("rows", [])
            if isinstance(row, Mapping) and row.get("accepted")
        ],
    )
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
