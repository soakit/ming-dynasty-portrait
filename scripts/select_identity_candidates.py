from __future__ import annotations

import argparse
import itertools
import json
import math
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

try:
    from scripts import identity_qa
except ImportError:  # Direct CLI execution.
    import identity_qa  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
REBUILD_ROLES = (
    "yan_song",
    "zhang_cong",
    "jiajing",
    "xia_yan",
    "zeng_xian",
    "lu_bing",
)
DEFAULT_CANDIDATES_DIR = (
    ROOT / "productions" / "609_quality_v3" / "identity_rebuild" / "candidates"
)
DEFAULT_CANONICAL_HEADS_DIR = (
    ROOT / "productions" / "609_quality_v3" / "identity" / "canonical_heads"
)
DEFAULT_MODEL_DIR = ROOT / "tmp" / "identity_models"
DEFAULT_MAX_PAIR_SIMILARITY = 0.55
DEFAULT_MIN_FACE_AREA = 4096


@dataclass(frozen=True)
class CandidateMeasurement:
    role_id: str
    name: str
    path: Path
    embedding: np.ndarray | None
    face_count: int
    detection_score: float
    face_area: int
    issues: tuple[str, ...]

    @property
    def valid(self) -> bool:
        return self.embedding is not None and not self.issues

    def summary(self) -> dict[str, Any]:
        return {
            "role": self.role_id,
            "name": self.name,
            "path": str(self.path),
            "face_count": self.face_count,
            "detection_score": self.detection_score,
            "face_area": self.face_area,
            "valid": self.valid,
            "issues": list(self.issues),
        }


def candidate_paths(candidates_dir: Path, role_id: str) -> list[Path]:
    pattern = re.compile(rf"^{re.escape(role_id)}_c(\d+)\.png$")
    candidates: list[tuple[int, Path]] = []
    for path in candidates_dir.iterdir():
        match = pattern.fullmatch(path.name)
        if match and path.is_file():
            candidates.append((int(match.group(1)), path))
    return [path for _, path in sorted(candidates)]


def _pairwise_measurements(
    measurements: Mapping[str, CandidateMeasurement],
) -> list[dict[str, Any]]:
    pairs: list[dict[str, Any]] = []
    roles = sorted(measurements)
    for index, first in enumerate(roles):
        for second in roles[index + 1 :]:
            first_embedding = measurements[first].embedding
            second_embedding = measurements[second].embedding
            if first_embedding is None or second_embedding is None:
                raise ValueError("pairwise similarity requires valid embeddings")
            pairs.append(
                {
                    "roles": [first, second],
                    "similarity": float(
                        identity_qa.cosine_similarity(
                            first_embedding,
                            second_embedding,
                        )
                    ),
                }
            )
    pairs.sort(key=lambda item: float(item["similarity"]), reverse=True)
    return pairs


def _matrix(
    measurements: Mapping[str, CandidateMeasurement],
    pairs: Sequence[Mapping[str, Any]],
) -> dict[str, dict[str, float]]:
    roles = sorted(measurements)
    lookup = {
        tuple(sorted(str(role) for role in pair["roles"])): float(
            pair["similarity"]
        )
        for pair in pairs
    }
    return {
        first: {
            second: (
                1.0
                if first == second
                else lookup[tuple(sorted((first, second)))]
            )
            for second in roles
        }
        for first in roles
    }


def select_joint_combination(
    candidate_groups: Mapping[str, Sequence[CandidateMeasurement]],
    fixed: Mapping[str, CandidateMeasurement],
    *,
    max_pair_similarity: float = DEFAULT_MAX_PAIR_SIMILARITY,
) -> dict[str, Any]:
    if not candidate_groups:
        raise ValueError("joint selection requires at least one candidate role")
    if not math.isfinite(max_pair_similarity):
        raise ValueError("max_pair_similarity must be finite")
    overlap = set(candidate_groups) & set(fixed)
    if overlap:
        raise ValueError(
            "fixed roles overlap candidate roles: " + ", ".join(sorted(overlap))
        )

    candidate_payload = {
        role_id: [candidate.summary() for candidate in candidates]
        for role_id, candidates in candidate_groups.items()
    }
    valid_groups: dict[str, list[CandidateMeasurement]] = {}
    issues: list[dict[str, Any]] = []
    for role_id, candidates in candidate_groups.items():
        if not candidates:
            issues.append(
                {
                    "role": role_id,
                    "issue": "no candidates were discovered",
                }
            )
            continue
        valid = [candidate for candidate in candidates if candidate.valid]
        if valid:
            valid_groups[role_id] = valid
        else:
            issues.append(
                {
                    "role": role_id,
                    "issue": "all candidates failed face-quality checks",
                }
            )

    best_key: tuple[float, float, float] | None = None
    best_combination: dict[str, Any] | None = None
    evaluated_combinations = 0
    if len(valid_groups) == len(candidate_groups):
        roles = list(candidate_groups)
        all_measurements = [
            candidate
            for candidates in valid_groups.values()
            for candidate in candidates
        ]
        all_measurements.extend(fixed.values())
        pair_lookup: dict[tuple[tuple[str, str], tuple[str, str]], dict[str, Any]] = {}
        for index, first in enumerate(all_measurements):
            for second in all_measurements[index + 1 :]:
                first_key = (first.role_id, first.name)
                second_key = (second.role_id, second.name)
                key = tuple(sorted((first_key, second_key)))
                if first.embedding is None or second.embedding is None:
                    raise ValueError("joint selection requires valid embeddings")
                pair_lookup[key] = {
                    "roles": sorted((first.role_id, second.role_id)),
                    "similarity": float(
                        identity_qa.cosine_similarity(
                            first.embedding,
                            second.embedding,
                        )
                    ),
                }
        for combination in itertools.product(
            *(valid_groups[role_id] for role_id in roles)
        ):
            selected = {
                role_id: candidate
                for role_id, candidate in zip(roles, combination, strict=True)
            }
            selected_measurements = [*selected.values(), *fixed.values()]
            pairs = [
                pair_lookup[
                    tuple(
                        sorted(
                            (
                                (first.role_id, first.name),
                                (second.role_id, second.name),
                            )
                        )
                    )
                ]
                for index, first in enumerate(selected_measurements)
                for second in selected_measurements[index + 1 :]
            ]
            max_pair = max(
                pairs,
                key=lambda pair: float(pair["similarity"]),
                default=None,
            )
            max_similarity = (
                float(max_pair["similarity"]) if max_pair is not None else 0.0
            )
            min_score = min(
                candidate.detection_score for candidate in combination
            )
            min_area = min(candidate.face_area for candidate in combination)
            key = (max_similarity, -min_score, -float(min_area))
            evaluated_combinations += 1
            if best_key is not None and key >= best_key:
                continue
            best_key = key
            best_combination = {
                "roles": sorted({**fixed, **selected}),
                "max_pair": max_pair,
                "selected": {
                    role_id: candidate.summary()
                    for role_id, candidate in selected.items()
                },
                "min_detection_score": min_score,
                "min_face_area": min_area,
                "matrix": _matrix(
                    {**fixed, **selected},
                    sorted(
                        pairs,
                        key=lambda pair: float(pair["similarity"]),
                        reverse=True,
                    ),
                ),
            }

    accepted = bool(
        best_combination is not None
        and float(best_combination["max_pair"]["similarity"])
        <= max_pair_similarity
        and not issues
    )
    selected_payload = (
        best_combination["selected"]
        if accepted and best_combination is not None
        else {}
    )
    return {
        "schema_version": 1,
        "status": "accepted" if accepted else "rejected",
        "max_pair_similarity": max_pair_similarity,
        "evaluated_combinations": evaluated_combinations,
        "roles": list(candidate_groups),
        "fixed_roles": sorted(fixed),
        "selected": selected_payload,
        "proposed": (
            best_combination["selected"] if best_combination is not None else {}
        ),
        "best_combination": best_combination,
        "candidate_groups": candidate_payload,
        "fixed": {
            role_id: candidate.summary()
            for role_id, candidate in sorted(fixed.items())
        },
        "issues": issues,
    }


def inspect_candidate(
    path: Path,
    role_id: str,
    model_dir: Path,
    thresholds: identity_qa.IdentityThresholds,
    *,
    detector: Any,
    recognizer: Any,
    min_face_area: int = DEFAULT_MIN_FACE_AREA,
) -> CandidateMeasurement:
    try:
        extracted = identity_qa.extract_identity_embedding(
            path,
            model_dir,
            thresholds,
            detector=detector,
            recognizer=recognizer,
        )
    except (identity_qa.IdentityQaError, OSError, UnidentifiedImageError) as error:
        return CandidateMeasurement(
            role_id=role_id,
            name=path.stem,
            path=path,
            embedding=None,
            face_count=0,
            detection_score=0.0,
            face_area=0,
            issues=(str(error),),
        )

    detection = extracted["detection"]
    bbox = detection["bbox"]
    face_area = max(0, int(round((bbox[2] - bbox[0]) * (bbox[3] - bbox[1]))))
    face_count = int(extracted["face_count"])
    detection_score = float(detection["score"])
    issues: list[str] = []
    if face_count != 1:
        issues.append(f"face_count:{face_count}")
    if face_area < min_face_area:
        issues.append(f"face_area:{face_area}<{min_face_area}")
    return CandidateMeasurement(
        role_id=role_id,
        name=path.stem,
        path=path,
        embedding=np.asarray(extracted["embedding"], dtype=np.float32),
        face_count=face_count,
        detection_score=detection_score,
        face_area=face_area,
        issues=tuple(issues),
    )


def _load_face_sessions(model_dir: Path) -> tuple[Any, Any]:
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


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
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


def _font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def write_contact_sheet(
    items: Sequence[tuple[Path, str, str]],
    output: Path,
    *,
    columns: int = 4,
) -> Path:
    if not items:
        raise ValueError("contact sheet has no items")
    if columns < 1:
        raise ValueError("contact sheet columns must be positive")
    cell_width = 360
    image_height = 260
    label_height = 62
    rows = math.ceil(len(items) / columns)
    canvas = Image.new(
        "RGB",
        (cell_width * columns, (image_height + label_height) * rows),
        (24, 27, 31),
    )
    draw = ImageDraw.Draw(canvas)
    title_font = _font(16)
    for index, (path, label, status) in enumerate(items):
        row, column = divmod(index, columns)
        left = column * cell_width
        top = row * (image_height + label_height)
        try:
            with Image.open(path) as source:
                source.load()
                thumbnail = ImageOps.contain(
                    source.convert("RGB"),
                    (cell_width - 12, image_height - 12),
                    Image.Resampling.LANCZOS,
                )
        except (OSError, UnidentifiedImageError):
            thumbnail = Image.new(
                "RGB",
                (cell_width - 12, image_height - 12),
                (64, 24, 24),
            )
        x = left + (cell_width - thumbnail.width) // 2
        y = top + (image_height - thumbnail.height) // 2
        canvas.paste(thumbnail, (x, y))
        color = (88, 210, 130) if status == "accepted" else (242, 174, 77)
        draw.multiline_text(
            (left + 8, top + image_height + 3),
            f"{label}\n{status}",
            font=title_font,
            fill=color,
            spacing=2,
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(f".{output.name}.{os.getpid()}.part")
    try:
        canvas.save(temporary, format="JPEG", quality=92)
        os.replace(temporary, output)
    finally:
        canvas.close()
        if temporary.exists():
            temporary.unlink()
    return output


def write_report_contact_sheets(
    report: Mapping[str, Any],
    *,
    selected_output: Path,
    candidates_output: Path,
) -> tuple[Path, Path]:
    proposed = report.get("proposed")
    if not isinstance(proposed, dict) or not proposed:
        raise ValueError("report has no proposed combination")
    best = report["best_combination"]
    selected_items: list[tuple[Path, str, str]] = []
    for role_id, item in sorted(
        {**report.get("fixed", {}), **proposed}.items()
    ):
        max_pair = best.get("max_pair") or {}
        pair_text = ""
        if role_id in max_pair.get("roles", []):
            pair_text = f" max={float(max_pair['similarity']):.3f}"
        selected_items.append(
            (
                Path(item["path"]),
                f"{role_id} {Path(item['path']).stem}{pair_text}",
                str(report["status"]),
            )
        )
    candidate_items: list[tuple[Path, str, str]] = []
    for role_id, candidates in report["candidate_groups"].items():
        for item in candidates:
            candidate_items.append(
                (
                    Path(item["path"]),
                    f"{role_id} {item['name']} score={item['detection_score']:.2f} area={item['face_area']}",
                    "accepted" if item["valid"] else "rejected",
                )
            )
    write_contact_sheet(selected_items, selected_output, columns=4)
    write_contact_sheet(
        candidate_items,
        candidates_output,
        columns=max(
            len(report["candidate_groups"].get(role_id, []))
            for role_id in report["roles"]
        ),
    )
    return selected_output, candidates_output


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Select one identity-head candidate per role under a full-cast "
            "pairwise SFace similarity gate."
        )
    )
    parser.add_argument(
        "--candidates-dir",
        type=Path,
        default=DEFAULT_CANDIDATES_DIR,
    )
    parser.add_argument(
        "--fixed-heads-dir",
        type=Path,
        default=DEFAULT_CANONICAL_HEADS_DIR,
    )
    parser.add_argument("--fixed-role", action="append")
    parser.add_argument("--role", action="append")
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    parser.add_argument("--threshold-report", type=Path)
    parser.add_argument(
        "--max-similarity",
        type=float,
        default=DEFAULT_MAX_PAIR_SIMILARITY,
    )
    parser.add_argument(
        "--min-face-area",
        type=int,
        default=DEFAULT_MIN_FACE_AREA,
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--selected-contact-sheet", type=Path)
    parser.add_argument("--candidate-contact-sheet", type=Path)
    args = parser.parse_args(argv)

    try:
        roles = tuple(args.role) if args.role else REBUILD_ROLES
        fixed_roles = (
            tuple(args.fixed_role)
            if args.fixed_role
            else tuple(
                role_id
                for role_id in identity_qa.CANONICAL_HEAD_SPECS
                if role_id not in roles
            )
        )
        overlap = set(roles) & set(fixed_roles)
        if overlap:
            raise ValueError(
                "candidate and fixed roles overlap: " + ", ".join(sorted(overlap))
            )
        group_paths = {
            role_id: candidate_paths(args.candidates_dir, role_id)
            for role_id in roles
        }
        for role_id, paths in group_paths.items():
            if not paths:
                raise ValueError(f"no candidates found for {role_id}")
        fixed_paths = {
            role_id: args.fixed_heads_dir / f"{role_id}.png"
            for role_id in fixed_roles
        }
        missing_fixed = [
            str(path) for path in fixed_paths.values() if not path.is_file()
        ]
        if missing_fixed:
            raise ValueError(
                "missing fixed identity heads: " + ", ".join(missing_fixed)
            )

        thresholds = (
            identity_qa.thresholds_from_report(args.threshold_report)
            if args.threshold_report is not None
            else identity_qa.IdentityThresholds()
        )
        detector, recognizer = _load_face_sessions(args.model_dir)
        candidate_groups = {
            role_id: [
                inspect_candidate(
                    path,
                    role_id,
                    args.model_dir,
                    thresholds,
                    detector=detector,
                    recognizer=recognizer,
                    min_face_area=args.min_face_area,
                )
                for path in paths
            ]
            for role_id, paths in group_paths.items()
        }
        fixed = {
            role_id: inspect_candidate(
                path,
                role_id,
                args.model_dir,
                thresholds,
                detector=detector,
                recognizer=recognizer,
                min_face_area=args.min_face_area,
            )
            for role_id, path in fixed_paths.items()
        }
        report = select_joint_combination(
            candidate_groups,
            fixed,
            max_pair_similarity=args.max_similarity,
        )
        report["candidates_dir"] = str(args.candidates_dir)
        report["fixed_heads_dir"] = str(args.fixed_heads_dir)
        report["threshold_report"] = (
            str(args.threshold_report)
            if args.threshold_report is not None
            else None
        )
        report["models"] = {
            "yunet": str(args.model_dir / str(identity_qa.YUNET["name"])),
            "sface": str(args.model_dir / str(identity_qa.SFACE["name"])),
        }
        report["min_face_area"] = args.min_face_area
        if args.selected_contact_sheet or args.candidate_contact_sheet:
            if not args.selected_contact_sheet or not args.candidate_contact_sheet:
                raise ValueError(
                    "both --selected-contact-sheet and "
                    "--candidate-contact-sheet are required together"
                )
            selected_sheet, candidates_sheet = write_report_contact_sheets(
                report,
                selected_output=args.selected_contact_sheet,
                candidates_output=args.candidate_contact_sheet,
            )
            report["contact_sheets"] = {
                "proposed": str(selected_sheet),
                "candidates": str(candidates_sheet),
            }
        _atomic_json(args.output, report)
    except (
        OSError,
        ValueError,
        identity_qa.IdentityQaError,
    ) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    best = report.get("best_combination") or {}
    max_pair = best.get("max_pair") or {}
    print(
        json.dumps(
            {
                "status": report["status"],
                "evaluated_combinations": report["evaluated_combinations"],
                "max_pair": max_pair,
                "issues": len(report["issues"]),
                "output": str(args.output),
            },
            ensure_ascii=False,
        )
    )
    return 0 if report["status"] == "accepted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
