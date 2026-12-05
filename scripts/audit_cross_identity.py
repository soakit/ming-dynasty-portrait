from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections import defaultdict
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
DEFAULT_MODELS = ROOT / "models"
DEFAULT_REPORT = ROOT / "character_refs" / "_cross_identity_609_882.json"

BLOOD_RELATION_GROUPS = (
    frozenset(
        {
            "zhu_yuanzhang",
            "zhu_biao",
            "zhu_di",
            "zhu_gaochi",
            "zhu_gaoxu",
            "zhu_zhanji",
            "zhu_qizhen",
            "zhu_qiyu",
            "zhu_jianshen",
            "zhu_youtang",
            "zhu_houzhao",
            "zhu_houcong",
            "longqing",
            "wanli",
            "zhu_changluo",
            "zhu_changxun",
            "zhu_youxiao",
            "zhu_youjian",
            "zhu_chenhao",
        }
    ),
    frozenset(
        {
            "giocangga",
            "taksi",
            "nurhaci",
            "hong_taiji",
            "daishan",
            "dorgon",
        }
    ),
    frozenset({"yan_song", "yan_shifan"}),
    frozenset({"li_chengliang", "li_rusong", "li_rubai"}),
    frozenset({"xu_da", "xu_huizu"}),
)


def is_blood_related(first: str, second: str) -> bool:
    return any(first in group and second in group for group in BLOOD_RELATION_GROUPS)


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


def run_audit(
    *,
    bible_path: Path = DEFAULT_BIBLE,
    heads_dir: Path = DEFAULT_HEADS,
    model_dir: Path = DEFAULT_MODELS,
    report_path: Path = DEFAULT_REPORT,
    cross_threshold: float = 0.55,
    stage_threshold: float = 0.50,
    asset_type: str = "heads",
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
    embeddings: dict[str, Any] = {}
    base_to_role: dict[str, str] = {}
    errors: list[dict[str, str]] = []
    for role_id, role in roles.items():
        if not isinstance(role, dict):
            continue
        stages = role.get("stages")
        if not isinstance(stages, dict):
            continue
        for stage_id in stages:
            base_name = f"{role_id}_{stage_id}"
            path = heads_dir / f"{base_name}.png"
            if not path.is_file():
                errors.append({"base_name": base_name, "error": "missing"})
                continue
            try:
                embeddings[base_name] = identity_qa.extract_identity_embedding(
                    path,
                    model_dir,
                    thresholds,
                    detector=detector,
                    recognizer=recognizer,
                )
                base_to_role[base_name] = role_id
            except Exception as error:
                errors.append({"base_name": base_name, "error": str(error)})
    cross_pairs: list[dict[str, Any]] = []
    for first, second in combinations(sorted(embeddings), 2):
        first_role = base_to_role[first]
        second_role = base_to_role[second]
        if first_role == second_role:
            continue
        similarity = identity_qa.cosine_similarity(
            embeddings[first]["embedding"], embeddings[second]["embedding"]
        )
        if similarity >= cross_threshold:
            cross_pairs.append(
                {
                    "first": first,
                    "second": second,
                    "similarity": similarity,
                    "blood_related": is_blood_related(first_role, second_role),
                }
            )
    cross_pairs.sort(key=lambda item: item["similarity"], reverse=True)

    by_role: dict[str, list[str]] = defaultdict(list)
    for base_name in embeddings:
        by_role[base_to_role[base_name]].append(base_name)
    stage_pairs: list[dict[str, Any]] = []
    for role_id, names in by_role.items():
        for first, second in combinations(sorted(names), 2):
            similarity = identity_qa.cosine_similarity(
                embeddings[first]["embedding"], embeddings[second]["embedding"]
            )
            if similarity < stage_threshold:
                stage_pairs.append(
                    {
                        "role_id": role_id,
                        "first": first,
                        "second": second,
                        "similarity": similarity,
                    }
                )
    stage_pairs.sort(key=lambda item: item["similarity"])
    cross_violations = sum(not item["blood_related"] for item in cross_pairs)
    blood_related_similar_pairs = sum(
        item["blood_related"] for item in cross_pairs
    )
    report = {
        "schema_version": 1,
        "asset_type": asset_type,
        "asset_dir": str(heads_dir),
        "heads_dir": str(heads_dir),
        "cross_threshold": cross_threshold,
        "stage_threshold": stage_threshold,
        "summary": {
            "embeddings": len(embeddings),
            "errors": len(errors),
            "cross_violations": cross_violations,
            "blood_related_similar_pairs": blood_related_similar_pairs,
            "stage_pairs_below_threshold": len(stage_pairs),
            "ready_for_release": (
                not errors and not cross_violations and not stage_pairs
            ),
        },
        "cross_pairs": cross_pairs,
        "stage_pairs": stage_pairs,
        "errors": errors,
    }
    _atomic_json(report_path, report)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit cross-character and within-character similarity."
    )
    parser.add_argument("--bible", type=Path, default=DEFAULT_BIBLE)
    parser.add_argument("--heads-dir", type=Path, default=DEFAULT_HEADS)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODELS)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--cross-threshold", type=float, default=0.55)
    parser.add_argument("--stage-threshold", type=float, default=0.50)
    parser.add_argument(
        "--asset-type",
        choices=("heads", "figures"),
        default="heads",
        help="Label included in the report; the directory may contain either asset type.",
    )
    args = parser.parse_args(argv)
    report = run_audit(
        bible_path=args.bible,
        heads_dir=args.heads_dir,
        model_dir=args.model_dir,
        report_path=args.report,
        cross_threshold=args.cross_threshold,
        stage_threshold=args.stage_threshold,
        asset_type=args.asset_type,
    )
    print(json.dumps(report["summary"], ensure_ascii=False))
    return 0 if report["summary"]["ready_for_release"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
