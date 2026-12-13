from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "productions" / "pending_head_generation_20261210"
REPORTS = RUN / "reports"

sys.path.insert(0, str(ROOT / "scripts"))

from select_identity_rebuild_candidates import (  # noqa: E402
    DEFAULT_STYLE_THRESHOLDS,
    select_measured_candidates_milp,
)


def read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    measurement_paths = [
        REPORTS / "joint_gate_with_seeds.json",
        *(REPORTS / f"missing_seed_measure_{index}.json" for index in range(1, 5)),
        ROOT
        / "productions"
        / "pending_head_conflict_repair_20261210"
        / "reports"
        / "repair_measure.json",
        ROOT
        / "productions"
        / "pending_head_conflict_repair2_20261210"
        / "reports"
        / "repair2_measure.json",
        ROOT
        / "productions"
        / "pending_head_conflict_repair3_20261210"
        / "reports"
        / "repair3_measure.json",
        ROOT
        / "productions"
        / "pending_head_conflict_repair4_20261210"
        / "reports"
        / "repair4_measure.json",
        ROOT
        / "productions"
        / "pending_head_conflict_repair5_609_20261210"
        / "reports"
        / "repair5_measure.json",
        ROOT
        / "productions"
        / "pending_head_conflict_repair6_20261210"
        / "reports"
        / "repair6_measure.json",
        ROOT
        / "productions"
        / "pending_head_conflict_repair7_20261210"
        / "reports"
        / "repair7_measure.json",
        ROOT
        / "productions"
        / "pending_head_conflict_repair8_20261210"
        / "reports"
        / "repair8_measure.json",
        ROOT
        / "productions"
        / "pending_head_conflict_repair9_20261210"
        / "reports"
        / "repair9_measure.json",
        ROOT
        / "productions"
        / "pending_head_conflict_repair10_20261210"
        / "reports"
        / "repair10_measure.json",
        ROOT
        / "productions"
        / "pending_head_conflict_repair11_20261210"
        / "reports"
        / "repair11_measure.json",
        ROOT
        / "productions"
        / "pending_head_conflict_repair12_20261210"
        / "reports"
        / "repair12_measure.json",
        ROOT
        / "productions"
        / "pending_head_conflict_repair13_20261210"
        / "reports"
        / "repair13_partial_measure.json",
    ]
    records_by_path: dict[str, dict[str, object]] = {}
    for path in measurement_paths:
        rows = read_json(path)
        if not isinstance(rows, list):
            raise ValueError(f"measurement report is not a list: {path}")
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError(f"measurement row is not an object: {path}")
            candidate_path = str(row.get("path") or "")
            if not candidate_path:
                raise ValueError(f"measurement row has no path: {path}")
            key = candidate_path.casefold()
            previous = records_by_path.get(key)
            if previous is not None and previous.get("sha256") and not row.get("sha256"):
                continue
            records_by_path[key] = row

    records = list(records_by_path.values())
    (REPORTS / "joint_gate_all_seeds.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    expected_bases = tuple(sorted({str(row["base_name"]) for row in records}))
    plans = [
        read_json(
            ROOT
            / "productions"
            / "609_pending_head_candidates_20261210"
            / "plan.json"
        ),
        read_json(
            ROOT
            / "productions"
            / "1_608_pending_head_candidates_20261210"
            / "plan.json"
        ),
    ]
    evidence = read_json(
        REPORTS / "identity_optional_unmeasurable_anchor_evidence.json"
    )
    optional_bases = {
        str(value)
        for plan in plans
        for value in plan.get("identity_optional_bases", [])
    }
    optional_bases.update(
        str(item["base_name"])
        for item in evidence.get("items", [])
        if isinstance(item, dict) and item.get("base_name")
    )

    report = select_measured_candidates_milp(
        records,
        expected_bases=expected_bases,
        identity_optional_bases=tuple(sorted(optional_bases)),
        identity_floor=0.191077,
        style_thresholds=DEFAULT_STYLE_THRESHOLDS,
        cross_threshold=0.55,
        stage_threshold=0.50,
        min_face_area=4096,
        time_limit=900.0,
    )
    (REPORTS / "selection_all_seeds.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": report.get("status"),
                "measurement_count": len(records),
                "expected_bases": len(expected_bases),
                "identity_optional_bases": len(optional_bases),
                "selected_count": report.get("selected_count"),
                "unmet_bases": report.get("unmet_bases"),
                "cross_violations": report.get("cross_violations"),
                "stage_violations": report.get("stage_violations"),
                "solver_status": report.get("solver_status"),
                "solver_message": report.get("solver_message"),
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0 if report.get("accepted") else 2


if __name__ == "__main__":
    raise SystemExit(main())
