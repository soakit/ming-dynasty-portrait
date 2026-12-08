from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import math
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

try:
    from scripts import audit_cross_identity, identity_qa
except ImportError:
    import audit_cross_identity  # type: ignore[no-redef]
    import identity_qa  # type: ignore[no-redef]

try:
    import onnxruntime as ort

    ort.set_default_logger_severity(3)
except Exception:
    pass


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BIBLE = ROOT / "character_refs" / "_character_bible.json"
DEFAULT_MODEL_DIR = ROOT / "models"
DYNAMIC_CANDIDATE_PATTERN = re.compile(r"^(?P<base>.+?)(?:__|_)c(?P<index>\d+)$")


class CandidateSelectionError(RuntimeError):
    pass


@dataclass(frozen=True)
class CandidateMeasurement:
    role_id: str
    base_name: str
    name: str
    path: Path
    embedding: np.ndarray | None
    face_count: int
    face_area: int
    detection_score: float
    issues: tuple[str, ...]
    sha256: str

    @property
    def valid(self) -> bool:
        return self.embedding is not None and not self.issues

    @property
    def quality(self) -> float:
        area_score = min(1.0, self.face_area / 16_000)
        return float(self.detection_score + 0.15 * area_score)

    def payload(self) -> dict[str, Any]:
        return {
            "role_id": self.role_id,
            "base_name": self.base_name,
            "name": self.name,
            "path": str(self.path),
            "sha256": self.sha256,
            "face_count": self.face_count,
            "face_area": self.face_area,
            "detection_score": self.detection_score,
            "quality": self.quality,
            "issues": list(self.issues),
        }


@dataclass
class BeamState:
    selected: dict[str, CandidateMeasurement]
    cross_max: float
    cross_violations: int
    stage_min: float
    quality_min: float

    def score(self) -> tuple[float, float, float, float]:
        return (
            float(self.cross_violations),
            self.cross_max,
            -self.stage_min,
            -self.quality_min,
        )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def role_stage_index(
    bible: Mapping[str, Any],
) -> dict[str, tuple[str, str]]:
    roles = bible.get("roles")
    if not isinstance(roles, dict):
        raise CandidateSelectionError("character bible has no roles object")
    result: dict[str, tuple[str, str]] = {}
    for role_id, role in roles.items():
        if not isinstance(role, dict):
            continue
        stages = role.get("stages")
        if not isinstance(stages, dict):
            continue
        for stage_id in stages:
            result[f"{role_id}_{stage_id}"] = (role_id, stage_id)
    return result


def role_for_base(base_name: str, stage_index: Mapping[str, tuple[str, str]]) -> str:
    if base_name in stage_index:
        return stage_index[base_name][0]
    candidates = [
        role_id
        for role_id in {role for role, _ in stage_index.values()}
        if base_name.startswith(f"{role_id}_")
    ]
    if not candidates:
        raise CandidateSelectionError(f"cannot resolve role for {base_name}")
    return max(candidates, key=len)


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
        if temporary.exists():
            temporary.unlink()


def _copy_atomic(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{os.getpid()}.part")
    try:
        shutil.copyfile(source, temporary)
        if _sha256(source) != _sha256(temporary):
            raise CandidateSelectionError(
                f"copy verification failed: {source} -> {destination}"
            )
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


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


def measure_candidate(
    *,
    path: Path,
    base_name: str,
    role_id: str,
    model_dir: Path,
    thresholds: identity_qa.IdentityThresholds,
    detector: Any,
    recognizer: Any,
    min_face_area: int,
) -> CandidateMeasurement:
    try:
        extracted = identity_qa.extract_identity_embedding(
            path,
            model_dir,
            thresholds,
            detector=detector,
            recognizer=recognizer,
        )
    except Exception as error:
        return CandidateMeasurement(
            role_id=role_id,
            base_name=base_name,
            name=path.stem,
            path=path.resolve(),
            embedding=None,
            face_count=0,
            face_area=0,
            detection_score=0.0,
            issues=(str(error),),
            sha256=_sha256(path),
        )
    detection = extracted["detection"]
    bbox = detection["bbox"]
    face_area = max(0, int(round((bbox[2] - bbox[0]) * (bbox[3] - bbox[1]))))
    face_count = int(extracted["face_count"])
    issues: list[str] = []
    if face_count != 1:
        issues.append(f"face_count:{face_count}")
    if face_area < min_face_area:
        issues.append(f"face_area:{face_area}<{min_face_area}")
    return CandidateMeasurement(
        role_id=role_id,
        base_name=base_name,
        name=path.stem,
        path=path.resolve(),
        embedding=np.asarray(extracted["embedding"], dtype=np.float32),
        face_count=face_count,
        face_area=face_area,
        detection_score=float(detection["score"]),
        issues=tuple(issues),
        sha256=_sha256(path),
    )


def _cosine(first: CandidateMeasurement, second: CandidateMeasurement) -> float:
    if first.embedding is None or second.embedding is None:
        raise CandidateSelectionError("cosine similarity needs valid embeddings")
    return float(identity_qa.cosine_similarity(first.embedding, second.embedding))


def select_beam(
    candidate_groups: Mapping[str, Sequence[CandidateMeasurement]],
    fixed: Sequence[CandidateMeasurement],
    *,
    cross_threshold: float = 0.55,
    stage_threshold: float = 0.50,
    beam_width: int = 4096,
) -> dict[str, Any]:
    if not candidate_groups:
        raise CandidateSelectionError("no candidate groups were supplied")
    if beam_width < 1:
        raise ValueError("beam_width must be positive")
    if not 0 <= cross_threshold <= 1 or not 0 <= stage_threshold <= 1:
        raise ValueError("similarity thresholds must be between 0 and 1")
    similarity_cache: dict[tuple[str, str], float] = {}

    def pair_similarity(
        first: CandidateMeasurement,
        second: CandidateMeasurement,
    ) -> float:
        key = tuple(sorted((first.name, second.name)))
        cached = similarity_cache.get(key)
        if cached is None:
            cached = _cosine(first, second)
            similarity_cache[key] = cached
        return cached

    groups = sorted(
        candidate_groups,
        key=lambda base: (
            role_for_base(base, {
                item.base_name: (item.role_id, "")
                for group in candidate_groups.values()
                for item in group
            }),
            base,
        ),
    )
    valid_groups: dict[str, list[CandidateMeasurement]] = {}
    group_issues: list[dict[str, Any]] = []
    for base_name in groups:
        candidates = list(candidate_groups[base_name])
        valid = [candidate for candidate in candidates if candidate.valid]
        if valid:
            valid_groups[base_name] = valid
        else:
            group_issues.append(
                {
                    "base_name": base_name,
                    "issue": "all candidates failed face checks",
                    "candidates": [candidate.payload() for candidate in candidates],
                }
            )

    states = [
        BeamState(
            selected={},
            cross_max=0.0,
            cross_violations=0,
            stage_min=1.0,
            quality_min=math.inf,
        )
    ]
    for base_name in groups:
        if base_name not in valid_groups:
            continue
        expanded: list[BeamState] = []
        for state in states:
            for candidate in valid_groups[base_name]:
                cross_max = state.cross_max
                cross_violations = state.cross_violations
                stage_min = state.stage_min
                quality_min = min(state.quality_min, candidate.quality)

                def compare(other: CandidateMeasurement) -> None:
                    nonlocal cross_max, cross_violations, stage_min
                    if other.base_name == candidate.base_name:
                        return
                    similarity = pair_similarity(second=candidate, first=other)
                    if candidate.role_id == other.role_id:
                        stage_min = min(stage_min, similarity)
                        return
                    if audit_cross_identity.is_blood_related(
                        candidate.role_id,
                        other.role_id,
                    ):
                        return
                    cross_max = max(cross_max, similarity)
                    if similarity > cross_threshold:
                        cross_violations += 1

                for other in fixed:
                    compare(other)
                for other in state.selected.values():
                    compare(other)
                expanded.append(
                    BeamState(
                        selected={**state.selected, base_name: candidate},
                        cross_max=cross_max,
                        cross_violations=cross_violations,
                        stage_min=stage_min,
                        quality_min=quality_min,
                    )
                )
        if not expanded:
            break
        unique: dict[tuple[str, ...], BeamState] = {}
        for state in expanded:
            key = tuple(
                state.selected[base].name
                for base in sorted(state.selected)
            )
            previous = unique.get(key)
            if previous is None or state.score() < previous.score():
                unique[key] = state
        states = heapq.nsmallest(
            min(beam_width, len(unique)),
            unique.values(),
            key=lambda state: state.score(),
        )

    if not states:
        raise CandidateSelectionError("beam search produced no viable state")
    best = min(states, key=lambda state: state.score())
    complete = len(best.selected) == len(candidate_groups)
    accepted = (
        complete
        and not group_issues
        and best.cross_violations == 0
        and best.cross_max <= cross_threshold
        and best.stage_min >= stage_threshold
    )

    selected_pairs: list[dict[str, Any]] = []
    selected_values = list(best.selected.values())
    for index, first in enumerate(selected_values):
        for second in selected_values[index + 1 :]:
            if first.role_id == second.role_id:
                relation = "same_role"
                similarity_value = pair_similarity(first, second)
                allowed = similarity_value >= stage_threshold
            else:
                blood = audit_cross_identity.is_blood_related(
                    first.role_id,
                    second.role_id,
                )
                relation = "blood_related" if blood else "different_roles"
                similarity_value = pair_similarity(first, second)
                allowed = blood or similarity_value <= cross_threshold
            selected_pairs.append(
                {
                    "first": first.base_name,
                    "second": second.base_name,
                    "similarity": similarity_value,
                    "relation": relation,
                    "passed": allowed,
                }
            )
    selected_pairs.sort(key=lambda item: item["similarity"], reverse=True)
    return {
        "schema_version": 1,
        "status": "accepted" if accepted else "rejected",
        "cross_threshold": cross_threshold,
        "stage_threshold": stage_threshold,
        "beam_width": beam_width,
        "group_count": len(candidate_groups),
        "selected_count": len(best.selected),
        "accepted": accepted,
        "selected": {
            base: candidate.payload()
            for base, candidate in sorted(best.selected.items())
        },
        "selected_pairs": selected_pairs,
        "cross_max": best.cross_max,
        "cross_violations": best.cross_violations,
        "stage_min": best.stage_min,
        "quality_min": best.quality_min,
        "fixed_embeddings": len(fixed),
        "group_issues": group_issues,
    }


def resolve_candidate_path(
    manifest_name: str,
    candidates_dir: Path,
) -> Path | None:
    direct = candidates_dir / f"{manifest_name}.png"
    if direct.is_file():
        return direct
    matches = sorted(candidates_dir.rglob(f"{manifest_name}.png"))
    return matches[0] if len(matches) == 1 else None


def resolve_manifest_candidate_path(
    row: Mapping[str, str],
    candidates_dir: Path,
) -> Path | None:
    explicit = str(row.get("path") or "").strip()
    if explicit:
        path = Path(explicit).resolve()
        return path if path.is_file() else None
    return resolve_candidate_path(row["name"], candidates_dir)


def run_selection(
    *,
    manifest: Path,
    candidates_dir: Path,
    fixed_dir: Path,
    bible_path: Path,
    model_dir: Path,
    report_path: Path,
    output_dir: Path | None,
    install: bool,
    cross_threshold: float,
    stage_threshold: float,
    beam_width: int,
    min_face_area: int,
) -> dict[str, Any]:
    bible = json.loads(bible_path.read_text(encoding="utf-8-sig"))
    stage_index = role_stage_index(bible)
    manifest_rows = read_candidate_manifest(manifest)
    target_bases = sorted({row["base_name"] for row in manifest_rows})
    target_set = set(target_bases)
    thresholds = identity_qa.IdentityThresholds(
        min_cosine=0.40,
        min_margin=0.05,
        min_face_pixels=40,
        detector_score=0.85,
    )
    detector, recognizer = _load_face_sessions(model_dir)
    candidate_groups: dict[str, list[CandidateMeasurement]] = {
        base: [] for base in target_bases
    }
    missing_candidates: list[str] = []
    for row in manifest_rows:
        name = row["name"]
        base_name = row["base_name"]
        role_id = role_for_base(base_name, stage_index)
        path = resolve_manifest_candidate_path(row, candidates_dir)
        if path is None:
            missing_candidates.append(name)
            continue
        candidate_groups[base_name].append(
            measure_candidate(
                path=path,
                base_name=base_name,
                role_id=role_id,
                model_dir=model_dir,
                thresholds=thresholds,
                detector=detector,
                recognizer=recognizer,
                min_face_area=min_face_area,
            )
        )
    if missing_candidates:
        raise CandidateSelectionError(
            "candidate images are missing: " + ", ".join(missing_candidates)
        )

    fixed: list[CandidateMeasurement] = []
    for path in sorted(fixed_dir.glob("*.png")):
        if path.stem in target_set:
            continue
        role_id = role_for_base(path.stem, stage_index)
        fixed.append(
            measure_candidate(
                path=path,
                base_name=path.stem,
                role_id=role_id,
                model_dir=model_dir,
                thresholds=thresholds,
                detector=detector,
                recognizer=recognizer,
                min_face_area=min_face_area,
            )
        )
    report = select_beam(
        candidate_groups,
        fixed,
        cross_threshold=cross_threshold,
        stage_threshold=stage_threshold,
        beam_width=beam_width,
    )
    report.update(
        {
            "manifest": str(manifest),
            "candidates_dir": str(candidates_dir),
            "fixed_dir": str(fixed_dir),
            "bible": str(bible_path),
            "model_dir": str(model_dir),
            "min_face_area": min_face_area,
            "installed": False,
        }
    )
    if install:
        if output_dir is None:
            raise CandidateSelectionError("--output-dir is required with --install")
        if report["status"] != "accepted":
            raise CandidateSelectionError(
                "refusing to install candidates that failed the hard gates"
            )
        installed: dict[str, str] = {}
        for base_name, payload in report["selected"].items():
            source = Path(payload["path"])
            destination = output_dir / f"{base_name}.png"
            if destination.exists() and _sha256(destination) != payload["sha256"]:
                raise CandidateSelectionError(
                    f"refusing to overwrite a different canonical asset: {destination}"
                )
            _copy_atomic(source, destination)
            installed[base_name] = str(destination)
        report["installed"] = True
        report["installed_paths"] = installed
    _atomic_json(report_path, report)
    return report


def read_candidate_manifest(path: Path) -> list[dict[str, str]]:
    import csv

    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    result: list[dict[str, str]] = []
    for row in rows:
        name = str(row.get("name") or "").strip()
        if not name:
            continue
        base_name = str(row.get("base_name") or "").strip()
        if not base_name:
            match = DYNAMIC_CANDIDATE_PATTERN.fullmatch(name)
            if match is None:
                raise CandidateSelectionError(
                    f"candidate name has no base_name and cannot be parsed: {name}"
                )
            base_name = match.group("base")
            base_name = re.sub(r"^\d+_", "", base_name)
        result_row = {"name": name, "base_name": base_name}
        explicit_path = str(row.get("path") or "").strip()
        if explicit_path:
            result_row["path"] = explicit_path
        result.append(result_row)
    if not result:
        raise CandidateSelectionError(f"candidate manifest has no rows: {path}")
    return result


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Select one best candidate per missing stage under full-cast "
            "cross-identity and same-role stage-consistency gates."
        )
    )
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--candidates-dir", type=Path, required=True)
    parser.add_argument("--fixed-dir", type=Path, required=True)
    parser.add_argument("--bible", type=Path, default=DEFAULT_BIBLE)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--cross-threshold", type=float, default=0.55)
    parser.add_argument("--stage-threshold", type=float, default=0.50)
    parser.add_argument("--beam-width", type=int, default=4096)
    parser.add_argument("--min-face-area", type=int, default=4096)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    report = run_selection(
        manifest=args.manifest,
        candidates_dir=args.candidates_dir,
        fixed_dir=args.fixed_dir,
        bible_path=args.bible,
        model_dir=args.model_dir,
        report_path=args.report,
        output_dir=args.output_dir,
        install=args.install,
        cross_threshold=args.cross_threshold,
        stage_threshold=args.stage_threshold,
        beam_width=args.beam_width,
        min_face_area=args.min_face_area,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "selected": report["selected_count"],
                "cross_max": report["cross_max"],
                "cross_violations": report["cross_violations"],
                "stage_min": report["stage_min"],
                "installed": report["installed"],
                "report": args.report,
            },
            ensure_ascii=False,
        )
    )
    return 0 if report["status"] == "accepted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
