from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

try:
    from scripts import audit_cross_identity, select_identity_rebuild_candidates
except ImportError:
    import audit_cross_identity  # type: ignore[no-redef]
    import select_identity_rebuild_candidates  # type: ignore[no-redef]


def _write_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def diagnose_joint_gate_conflicts(
    measurements: Sequence[Mapping[str, Any]],
    *,
    expected_bases: Sequence[str],
    identity_optional_bases: Sequence[str] = (),
    identity_floor: float = select_identity_rebuild_candidates.DEFAULT_IDENTITY_FLOOR,
    style_thresholds: Mapping[str, float] = (
        select_identity_rebuild_candidates.DEFAULT_STYLE_THRESHOLDS
    ),
    cross_threshold: float = 0.55,
    stage_threshold: float = 0.50,
    min_face_area: int = 4096,
    time_limit: float = 120.0,
) -> dict[str, Any]:
    identity_optional = set(identity_optional_bases)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    rejected_warp = 0
    roles_by_base: dict[str, str] = {}
    for item in measurements:
        base_name = str(item.get("base_name") or "")
        role_id = str(item.get("role_id") or "")
        if not base_name or not role_id:
            continue
        roles_by_base[base_name] = role_id
        reasons = select_identity_rebuild_candidates._qualification_reasons(
            item,
            identity_floor=identity_floor,
            style_thresholds=style_thresholds,
            identity_optional=base_name in identity_optional,
            min_face_area=min_face_area,
        )
        if "geometric_warp_not_allowed" in reasons:
            rejected_warp += 1
        if not reasons:
            grouped[base_name].append(dict(item))
    bases = sorted(set(expected_bases))
    missing = [base for base in bases if not grouped.get(base)]
    if missing:
        return {
            "schema_version": 1,
            "status": "blocked_missing_candidates",
            "missing_bases": missing,
            "rejected_geometric_warp_count": rejected_warp,
        }

    flattened: list[dict[str, Any]] = []
    base_indices: dict[str, list[int]] = {}
    for base in bases:
        base_indices[base] = []
        for item in grouped[base]:
            base_indices[base].append(len(flattened))
            flattened.append(item)

    embeddings = np.asarray(
        [[float(value) for value in item.get("embedding", [])] for item in flattened],
        dtype=np.float64,
    )
    norms = np.linalg.norm(embeddings, axis=1)
    if np.any(norms == 0):
        raise ValueError("qualified candidate embedding has zero norm")
    embeddings = embeddings / norms[:, None]

    incompatibilities: list[tuple[int, int, str, float]] = []
    blood_cache: dict[tuple[str, str], bool] = {}
    for first_index, first_base in enumerate(bases):
        first = np.asarray(base_indices[first_base], dtype=np.int64)
        first_role = roles_by_base[first_base]
        for second_base in bases[first_index + 1 :]:
            second = np.asarray(base_indices[second_base], dtype=np.int64)
            second_role = roles_by_base[second_base]
            similarities = np.clip(
                embeddings[first] @ embeddings[second].T,
                -1.0,
                1.0,
            )
            if first_role == second_role:
                incompatible = similarities < stage_threshold
                reason = "stage_continuity"
            else:
                key = tuple(sorted((first_role, second_role)))
                if key not in blood_cache:
                    blood_cache[key] = audit_cross_identity.is_blood_related(
                        first_role,
                        second_role,
                    )
                if blood_cache[key]:
                    continue
                incompatible = similarities > cross_threshold
                reason = "unrelated_role_similarity"
            for first_position, second_position in np.argwhere(incompatible):
                first_item = int(first[int(first_position)])
                second_item = int(second[int(second_position)])
                incompatibilities.append(
                    (
                        first_item,
                        second_item,
                        reason,
                        float(
                            similarities[
                                int(first_position),
                                int(second_position),
                            ]
                        ),
                    )
                )

    candidate_count = len(flattened)
    slack_count = len(incompatibilities)
    rows: list[int] = []
    columns: list[int] = []
    values: list[float] = []
    lower: list[float] = []
    upper: list[float] = []
    for base in bases:
        row = len(lower)
        for index in base_indices[base]:
            rows.append(row)
            columns.append(index)
            values.append(1.0)
        lower.append(1.0)
        upper.append(1.0)
    for slack_index, (first, second, _, _) in enumerate(incompatibilities):
        row = len(lower)
        slack = candidate_count + slack_index
        rows.extend((row, row, row))
        columns.extend((first, second, slack))
        values.extend((1.0, 1.0, -1.0))
        lower.append(float("-inf"))
        upper.append(1.0)

    matrix = coo_matrix(
        (
            np.asarray(values, dtype=np.float64),
            (
                np.asarray(rows, dtype=np.int32),
                np.asarray(columns, dtype=np.int32),
            ),
        ),
        shape=(len(lower), candidate_count + slack_count),
    ).tocsr()
    identity_scores = np.asarray(
        [float(item.get("identity_similarity") or 0.0) for item in flattened],
        dtype=np.float64,
    )
    objective = np.concatenate(
        (
            -identity_scores * 1e-7,
            np.ones(slack_count, dtype=np.float64),
        )
    )
    result = milp(
        c=objective,
        integrality=np.ones(candidate_count + slack_count, dtype=np.uint8),
        bounds=Bounds(
            np.zeros(candidate_count + slack_count),
            np.ones(candidate_count + slack_count),
        ),
        constraints=LinearConstraint(matrix, np.asarray(lower), np.asarray(upper)),
        options={"time_limit": float(time_limit), "mip_rel_gap": 0.0},
    )
    if result.x is None:
        return {
            "schema_version": 1,
            "status": "diagnostic_failed",
            "solver_status": int(result.status),
            "solver_message": str(result.message or ""),
            "candidate_count": candidate_count,
            "incompatibility_count": slack_count,
            "rejected_geometric_warp_count": rejected_warp,
        }

    selected: dict[str, dict[str, Any]] = {}
    name_by_index: dict[int, str] = {
        index: str(item.get("name") or "")
        for index, item in enumerate(flattened)
    }
    for base in bases:
        chosen = [
            index
            for index in base_indices[base]
            if float(result.x[index]) > 0.5
        ]
        if len(chosen) != 1:
            raise ValueError(f"solver selected {len(chosen)} candidates for {base}")
        item = flattened[chosen[0]]
        name = name_by_index[chosen[0]]
        selected[base] = {
            "name": name,
            "path": str(item.get("path") or ""),
            "identity_similarity": item.get("identity_similarity"),
        }
    violations = []
    for slack_index, (first, second, reason, similarity) in enumerate(
        incompatibilities
    ):
        if float(result.x[candidate_count + slack_index]) <= 0.5:
            continue
        violations.append(
            {
                "reason": reason,
                "first": name_by_index[first],
                "second": name_by_index[second],
                "similarity": round(similarity, 6),
            }
        )
    return {
        "schema_version": 1,
        "status": "diagnosed",
        "candidate_count": candidate_count,
        "base_count": len(bases),
        "incompatibility_count": slack_count,
        "rejected_geometric_warp_count": rejected_warp,
        "minimum_violation_count": len(violations),
        "solver_status": int(result.status),
        "solver_message": str(result.message or ""),
        "selected": selected,
        "violations": violations,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Find the smallest set of remaining joint-gate conflicts."
    )
    parser.add_argument("--measurements", type=Path, required=True)
    parser.add_argument("--previous-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--time-limit", type=float, default=120.0)
    args = parser.parse_args(argv)
    measurements = json.loads(args.measurements.read_text(encoding="utf-8-sig"))
    previous = json.loads(args.previous_report.read_text(encoding="utf-8-sig"))
    report = diagnose_joint_gate_conflicts(
        measurements,
        expected_bases=previous["expected_bases"],
        identity_optional_bases=previous.get("identity_optional_bases", ()),
        identity_floor=float(previous["identity_floor"]),
        style_thresholds=previous["style_thresholds"],
        cross_threshold=float(previous["cross_threshold"]),
        stage_threshold=float(previous["stage_threshold"]),
        time_limit=args.time_limit,
    )
    _write_json(args.output, report)
    print(
        json.dumps(
            {
                "status": report["status"],
                "minimum_violation_count": report.get("minimum_violation_count"),
                "rejected_geometric_warp_count": report.get(
                    "rejected_geometric_warp_count"
                ),
                "output": str(args.output.resolve()),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
