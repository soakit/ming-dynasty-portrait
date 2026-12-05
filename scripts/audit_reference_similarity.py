from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence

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
DEFAULT_BIBLE = ROOT / "character_refs" / "_character_bible_1_608.json"
DEFAULT_HEADS = ROOT / "assets" / "character_heads_1_608"
DEFAULT_FIGURES = ROOT / "assets" / "character_figures_v1_1_608"
DEFAULT_MODELS = ROOT / "models"
DEFAULT_REPORT = ROOT / "character_refs" / "_asset_quarantine_1_608.json"


def classify_candidate(
    similarity: float | None,
    face_count: int,
    *,
    threshold: float,
) -> list[str]:
    reasons: list[str] = []
    if face_count != 1:
        reasons.append(f"face_count_{face_count}")
    if similarity is not None and similarity < threshold:
        reasons.append("identity_similarity_below_threshold")
    return reasons


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".part", dir=path.parent
    )
    try:
        with open(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
        Path(temporary_name).replace(path)
    finally:
        temporary = Path(temporary_name)
        if temporary.exists():
            temporary.unlink()


def _move_to_quarantine(
    source: Path,
    quarantine_root: Path,
    kind: str,
) -> Path:
    destination = quarantine_root / kind / source.name
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        destination = destination.with_name(
            f"{destination.stem}.{source.stat().st_mtime_ns}{destination.suffix}"
        )
    shutil.move(str(source), str(destination))
    return destination


def run_audit(
    *,
    bible_path: Path = DEFAULT_BIBLE,
    heads_dir: Path = DEFAULT_HEADS,
    figures_dir: Path = DEFAULT_FIGURES,
    model_dir: Path = DEFAULT_MODELS,
    report_path: Path = DEFAULT_REPORT,
    head_similarity_threshold: float = 0.05,
    figure_similarity_threshold: float = 0.65,
    quarantine_root: Path | None = None,
) -> dict[str, Any]:
    bible = json.loads(bible_path.read_text(encoding="utf-8-sig"))
    roles = bible.get("roles")
    if not isinstance(roles, dict):
        raise ValueError(f"{bible_path} has no roles object")
    thresholds = identity_qa.IdentityThresholds(
        min_cosine=0.40,
        min_margin=0.05,
        min_face_pixels=40,
        detector_score=0.85,
    )
    detector = identity_qa._onnx_session(model_dir / identity_qa.YUNET["name"])
    recognizer = identity_qa._onnx_session(model_dir / identity_qa.SFACE["name"])
    reference_cache: dict[Path, Any] = {}
    results: list[dict[str, Any]] = []
    quarantined = 0
    for role_id, role in roles.items():
        if not isinstance(role, dict):
            continue
        reference_text = str(role.get("reference_file") or "")
        reference = ROOT / reference_text if reference_text else None
        if reference is None or not reference.is_file():
            results.append(
                {
                    "role_id": role_id,
                    "status": "skipped_missing_reference",
                    "reference": reference_text,
                }
            )
            continue
        reference = reference.resolve()
        reference_embedding = None
        reference_error = ""
        try:
            reference_embedding = reference_cache.get(reference)
            if reference_embedding is None:
                reference_embedding = identity_qa.extract_identity_embedding(
                    reference,
                    model_dir,
                    thresholds,
                    detector=detector,
                    recognizer=recognizer,
                )
                reference_cache[reference] = reference_embedding
        except Exception as error:
            reference_error = str(error)
        stages = role.get("stages")
        if not isinstance(stages, dict):
            continue
        for stage_id in stages:
            base_name = f"{role_id}_{stage_id}"
            head_path = heads_dir / f"{base_name}.png"
            figure_path = figures_dir / f"{base_name}.png"
            head_embedding = None
            if head_path.is_file():
                try:
                    head_embedding = identity_qa.extract_identity_embedding(
                        head_path,
                        model_dir,
                        thresholds,
                        detector=detector,
                        recognizer=recognizer,
                    )
                except Exception:
                    head_embedding = None

            for kind, candidate, basis, basis_embedding, threshold in (
                (
                    "head",
                    head_path,
                    "historical_reference",
                    reference_embedding,
                    head_similarity_threshold,
                ),
                (
                    "figure",
                    figure_path,
                    "generated_head",
                    head_embedding,
                    figure_similarity_threshold,
                ),
            ):
                if not candidate.is_file():
                    results.append(
                        {
                            "role_id": role_id,
                            "stage_id": stage_id,
                            "base_name": base_name,
                            "asset_type": kind,
                            "status": "missing",
                            "path": str(candidate),
                        }
                    )
                    continue
                try:
                    candidate_embedding = identity_qa.extract_identity_embedding(
                        candidate,
                        model_dir,
                        thresholds,
                        detector=detector,
                        recognizer=recognizer,
                    )
                    similarity = (
                        identity_qa.cosine_similarity(
                            basis_embedding["embedding"],
                            candidate_embedding["embedding"],
                        )
                        if basis_embedding is not None
                        else None
                    )
                    face_count = int(candidate_embedding.get("face_count") or 0)
                    reasons = classify_candidate(
                        similarity, face_count, threshold=threshold
                    )
                except Exception as error:
                    similarity = None
                    face_count = 0
                    reasons = ["face_embedding_error"]
                    candidate_embedding = {"error": str(error)}
                record = {
                    "role_id": role_id,
                    "stage_id": stage_id,
                    "base_name": base_name,
                    "asset_type": kind,
                    "path": str(candidate),
                    "reference": str(reference),
                    "similarity_basis": basis,
                    "similarity_threshold": threshold,
                    "similarity": similarity,
                    "face_count": face_count,
                    "reference_error": reference_error,
                    "reasons": reasons,
                    "status": "quarantined" if reasons else "accepted",
                    "detection": candidate_embedding.get("detection"),
                }
                if reasons and quarantine_root is not None:
                    record["quarantine_path"] = str(
                        _move_to_quarantine(candidate, quarantine_root, kind)
                    )
                    quarantined += 1
                results.append(record)
    accepted = sum(record.get("status") == "accepted" for record in results)
    failed = sum(record.get("status") == "quarantined" for record in results)
    report = {
        "schema_version": 1,
        "bible": str(bible_path),
        "heads_dir": str(heads_dir),
        "figures_dir": str(figures_dir),
        "head_similarity_threshold": head_similarity_threshold,
        "figure_similarity_threshold": figure_similarity_threshold,
        "quarantine_root": str(quarantine_root) if quarantine_root else "",
        "summary": {
            "accepted": accepted,
            "quarantine_candidates": sum(
                record.get("status") == "quarantined" for record in results
            ),
            "quarantined_now": quarantined,
            "skipped": sum(
                str(record.get("status", "")).startswith("skipped")
                for record in results
            ),
            "missing": sum(record.get("status") == "missing" for record in results),
        },
        "records": results,
    }
    _atomic_json(report_path, report)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Quarantine generated assets dissimilar to their references."
    )
    parser.add_argument("--bible", type=Path, default=DEFAULT_BIBLE)
    parser.add_argument("--heads-dir", type=Path, default=DEFAULT_HEADS)
    parser.add_argument("--figures-dir", type=Path, default=DEFAULT_FIGURES)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODELS)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--head-threshold", type=float, default=0.05)
    parser.add_argument("--figure-threshold", type=float, default=0.65)
    parser.add_argument("--quarantine", type=Path)
    args = parser.parse_args(argv)
    report = run_audit(
        bible_path=args.bible,
        heads_dir=args.heads_dir,
        figures_dir=args.figures_dir,
        model_dir=args.model_dir,
        report_path=args.report,
        head_similarity_threshold=args.head_threshold,
        figure_similarity_threshold=args.figure_threshold,
        quarantine_root=args.quarantine,
    )
    print(json.dumps(report["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
