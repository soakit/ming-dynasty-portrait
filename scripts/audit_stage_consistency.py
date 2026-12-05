from __future__ import annotations

import argparse
import json
import re
import tempfile
from itertools import combinations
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
DEFAULT_BIBLE = ROOT / "character_refs" / "_character_bible.json"
DEFAULT_HEADS = ROOT / "assets" / "character_heads"
DEFAULT_FIGURES = ROOT / "assets" / "character_figures_v1"
DEFAULT_MODELS = ROOT / "models"
DEFAULT_REPORT = ROOT / "character_refs" / "_stage_consistency_609.json"
DEFAULT_STAGE_THRESHOLD = 0.50
DEFAULT_SAME_STAGE_THRESHOLD = 0.50

AGE_PATTERN = re.compile(
    r"\b(?P<period>early|mid|late)?\s*(?P<decade>\d{1,3})s?\b",
    re.IGNORECASE,
)
PERIOD_OFFSET = {
    "early": 0,
    "mid": 5,
    "late": 9,
}


def age_rank(age: str) -> int | None:
    match = AGE_PATTERN.search(age or "")
    if match is None:
        return None
    decade = int(match.group("decade"))
    period = (match.group("period") or "mid").lower()
    return decade + PERIOD_OFFSET[period]


def stage_metadata_issues(
    role_id: str,
    stages: Mapping[str, Any],
) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    previous_age: int | None = None
    previous_stage = ""
    for stage_id, raw_stage in stages.items():
        if not isinstance(raw_stage, dict):
            issues.append(
                {
                    "role_id": role_id,
                    "stage_id": stage_id,
                    "code": "invalid_stage",
                }
            )
            continue
        for field, code in (
            ("label", "missing_label"),
            ("age", "missing_age"),
            ("prompt", "missing_prompt"),
        ):
            if not str(raw_stage.get(field) or "").strip():
                issues.append(
                    {
                        "role_id": role_id,
                        "stage_id": stage_id,
                        "code": code,
                    }
                )
        current_age = age_rank(str(raw_stage.get("age") or ""))
        if current_age is None:
            issues.append(
                {
                    "role_id": role_id,
                    "stage_id": stage_id,
                    "code": "unparseable_age",
                }
            )
            continue
        if previous_age is not None and current_age < previous_age:
            issues.append(
                {
                    "role_id": role_id,
                    "stage_id": stage_id,
                    "code": "age_regression",
                    "previous_stage": previous_stage,
                }
            )
        previous_age = current_age
        previous_stage = stage_id
    return issues


def build_similarity_records(
    role_id: str,
    stages: Mapping[str, Any],
    embeddings: Mapping[str, Mapping[str, Any]],
    *,
    stage_threshold: float,
    same_stage_threshold: float,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    ordered_stage_ids = tuple(sorted(stages))
    head_embeddings = embeddings.get("head", {})
    figure_embeddings = embeddings.get("figure", {})
    for first, second in combinations(ordered_stage_ids, 2):
        for asset_type, values in (
            ("head", head_embeddings),
            ("figure", figure_embeddings),
        ):
            if first not in values or second not in values:
                continue
            similarity = float(
                identity_qa.cosine_similarity(
                    values[first]["embedding"],
                    values[second]["embedding"],
                )
            )
            records.append(
                {
                    "role_id": role_id,
                    "comparison": f"{asset_type}_cross_stage",
                    "asset_type": asset_type,
                    "first": first,
                    "second": second,
                    "similarity": similarity,
                    "threshold": stage_threshold,
                    "passed": similarity >= stage_threshold,
                }
            )
    for stage_id in ordered_stage_ids:
        if stage_id not in head_embeddings or stage_id not in figure_embeddings:
            continue
        similarity = float(
            identity_qa.cosine_similarity(
                head_embeddings[stage_id]["embedding"],
                figure_embeddings[stage_id]["embedding"],
            )
        )
        records.append(
            {
                "role_id": role_id,
                "comparison": "same_stage_head_figure",
                "stage_id": stage_id,
                "similarity": similarity,
                "threshold": same_stage_threshold,
                "passed": similarity >= same_stage_threshold,
            }
        )
    records.sort(
        key=lambda record: (
            record["comparison"],
            str(record.get("first") or record.get("stage_id") or ""),
            str(record.get("second") or ""),
        )
    )
    return records


def classify_role_status(
    *,
    complete_stage_count: int,
    missing_assets: Sequence[Mapping[str, Any]],
    errors: Sequence[Mapping[str, Any]],
    metadata_issues: Sequence[Mapping[str, Any]],
    failed_comparisons: int,
) -> str:
    if complete_stage_count == 0:
        return "incomplete"
    if complete_stage_count == 1:
        return "single_complete_stage"
    if missing_assets:
        return "incomplete"
    if errors or metadata_issues or failed_comparisons:
        return "review_required"
    return "passed"


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".part",
        dir=path.parent,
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


def run_audit(
    *,
    bible_path: Path = DEFAULT_BIBLE,
    heads_dir: Path = DEFAULT_HEADS,
    figures_dir: Path = DEFAULT_FIGURES,
    model_dir: Path = DEFAULT_MODELS,
    report_path: Path = DEFAULT_REPORT,
    stage_threshold: float = DEFAULT_STAGE_THRESHOLD,
    same_stage_threshold: float = DEFAULT_SAME_STAGE_THRESHOLD,
) -> dict[str, Any]:
    bible = json.loads(bible_path.read_text(encoding="utf-8-sig"))
    roles = bible.get("roles")
    if not isinstance(roles, dict):
        raise ValueError(f"{bible_path} has no roles object")
    if not 0 <= stage_threshold <= 1:
        raise ValueError("stage_threshold must be between 0 and 1")
    if not 0 <= same_stage_threshold <= 1:
        raise ValueError("same_stage_threshold must be between 0 and 1")

    thresholds = identity_qa.IdentityThresholds(
        min_cosine=0.40,
        min_margin=0.05,
        min_face_pixels=40,
        detector_score=0.85,
    )
    detector = identity_qa._onnx_session(model_dir / identity_qa.YUNET["name"])
    recognizer = identity_qa._onnx_session(model_dir / identity_qa.SFACE["name"])
    role_reports: list[dict[str, Any]] = []
    all_records: list[dict[str, Any]] = []
    metadata_issues: list[dict[str, str]] = []
    for role_id, role in roles.items():
        if not isinstance(role, dict):
            continue
        stages = role.get("stages")
        if not isinstance(stages, dict) or not stages:
            continue
        role_metadata_issues = stage_metadata_issues(role_id, stages)
        metadata_issues.extend(role_metadata_issues)
        complete_stages: list[str] = []
        missing_assets: list[dict[str, str]] = []
        errors: list[dict[str, str]] = []
        embeddings: dict[str, dict[str, Any]] = {
            "head": {},
            "figure": {},
        }
        for stage_id in stages:
            base_name = f"{role_id}_{stage_id}"
            head_path = heads_dir / f"{base_name}.png"
            figure_path = figures_dir / f"{base_name}.png"
            missing = [
                asset_type
                for asset_type, path in (
                    ("head", head_path),
                    ("figure", figure_path),
                )
                if not path.is_file()
            ]
            if missing:
                missing_assets.append(
                    {
                        "stage_id": stage_id,
                        "missing": ",".join(missing),
                    }
                )
                continue
            complete_stages.append(stage_id)
            for asset_type, path in (
                ("head", head_path),
                ("figure", figure_path),
            ):
                try:
                    embeddings[asset_type][stage_id] = (
                        identity_qa.extract_identity_embedding(
                            path,
                            model_dir,
                            thresholds,
                            detector=detector,
                            recognizer=recognizer,
                        )
                    )
                except Exception as error:
                    errors.append(
                        {
                            "stage_id": stage_id,
                            "asset_type": asset_type,
                            "error": str(error),
                        }
                    )

        records = build_similarity_records(
            role_id,
            {stage_id: stages[stage_id] for stage_id in complete_stages},
            embeddings,
            stage_threshold=stage_threshold,
            same_stage_threshold=same_stage_threshold,
        )
        all_records.extend(records)
        failed_records = [record for record in records if not record["passed"]]
        status = classify_role_status(
            complete_stage_count=len(complete_stages),
            missing_assets=missing_assets,
            errors=errors,
            metadata_issues=role_metadata_issues,
            failed_comparisons=len(failed_records),
        )
        role_reports.append(
            {
                "role_id": role_id,
                "display_name": role.get("display_name") or role_id,
                "stage_count": len(stages),
                "complete_stage_count": len(complete_stages),
                "complete_stages": complete_stages,
                "missing_assets": missing_assets,
                "metadata_issues": role_metadata_issues,
                "errors": errors,
                "similarity_records": records,
                "failed_comparisons": len(failed_records),
                "status": status,
            }
        )

    multi_stage = [
        role
        for role in role_reports
        if int(role["stage_count"]) >= 2
    ]
    complete_roles = sum(
        int(role["complete_stage_count"]) == int(role["stage_count"])
        and not role["missing_assets"]
        and not role["errors"]
        for role in role_reports
    )
    missing_asset_entries = sum(
        len(role["missing_assets"]) for role in role_reports
    )
    role_errors = sum(len(role["errors"]) for role in role_reports)
    failed_comparisons = sum(
        int(role["failed_comparisons"]) for role in multi_stage
    )
    ready_for_release = (
        complete_roles == len(role_reports)
        and not metadata_issues
        and role_errors == 0
        and failed_comparisons == 0
    )
    report = {
        "schema_version": 1,
        "bible": str(bible_path),
        "heads_dir": str(heads_dir),
        "figures_dir": str(figures_dir),
        "stage_threshold": stage_threshold,
        "same_stage_threshold": same_stage_threshold,
        "summary": {
            "roles": len(role_reports),
            "complete_roles": complete_roles,
            "incomplete_roles": len(role_reports) - complete_roles,
            "multi_stage_roles": len(multi_stage),
            "passed_multi_stage_roles": sum(
                role["status"] == "passed" for role in multi_stage
            ),
            "incomplete_multi_stage_roles": sum(
                role["status"] in {"incomplete", "single_complete_stage"}
                for role in multi_stage
            ),
            "review_required_multi_stage_roles": sum(
                role["status"] == "review_required" for role in multi_stage
            ),
            "metadata_issues": len(metadata_issues),
            "missing_asset_entries": missing_asset_entries,
            "errors": role_errors,
            "similarity_records": len(all_records),
            "failed_comparisons": failed_comparisons,
            "ready_for_release": ready_for_release,
        },
        "metadata_issues": metadata_issues,
        "roles": role_reports,
    }
    _atomic_json(report_path, report)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Audit stage metadata and identity consistency for characters "
            "with multiple age or occupation stages."
        )
    )
    parser.add_argument("--bible", type=Path, default=DEFAULT_BIBLE)
    parser.add_argument("--heads-dir", type=Path, default=DEFAULT_HEADS)
    parser.add_argument("--figures-dir", type=Path, default=DEFAULT_FIGURES)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODELS)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument(
        "--stage-threshold",
        type=float,
        default=DEFAULT_STAGE_THRESHOLD,
    )
    parser.add_argument(
        "--same-stage-threshold",
        type=float,
        default=DEFAULT_SAME_STAGE_THRESHOLD,
    )
    args = parser.parse_args(argv)
    report = run_audit(
        bible_path=args.bible,
        heads_dir=args.heads_dir,
        figures_dir=args.figures_dir,
        model_dir=args.model_dir,
        report_path=args.report,
        stage_threshold=args.stage_threshold,
        same_stage_threshold=args.same_stage_threshold,
    )
    print(json.dumps(report["summary"], ensure_ascii=False))
    return 0 if report["summary"]["ready_for_release"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
