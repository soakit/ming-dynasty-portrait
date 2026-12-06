from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

try:
    from scripts import identity_qa
    from scripts import plan_missing_stage_assets
except ImportError:
    import identity_qa  # type: ignore[no-redef]
    import plan_missing_stage_assets  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "productions" / "609_882_head_candidates_20261206"
DEFAULT_BIBLE = ROOT / "character_refs" / "_character_bible.json"
DEFAULT_MODEL_DIR = ROOT / "tmp" / "identity_models"
STYLE_HEAD = ROOT / "assets" / "style" / "609_style_board_no_face.png"
CROSS_ROLE_MAX = 0.55
ADJACENT_STAGE_MIN = 0.60
DISTANT_STAGE_MIN = 0.50
MIN_FACE_PIXELS = 4096
MIN_FACE_EDGE_PIXELS = 64
WAVE_ORDER = ("609_620", "621_630", "631_700", "701_750", "751_810", "811_882")
SUCCESS_GENERATION_STATUSES = {"success", "replaced"}


class CandidateAuditError(RuntimeError):
    pass


def _load_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise CandidateAuditError(f"{label} cannot be decoded: {path}: {error}") from error
    if not isinstance(value, dict):
        raise CandidateAuditError(f"{label} must be a JSON object: {path}")
    return value


def _write_json(path: Path, value: Any) -> None:
    _atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def _atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _cosine(first: Sequence[float], second: Sequence[float]) -> float:
    if len(first) != len(second):
        raise CandidateAuditError("embedding dimensions do not match")
    dot = sum(float(a) * float(b) for a, b in zip(first, second))
    first_norm = math.sqrt(sum(float(value) ** 2 for value in first))
    second_norm = math.sqrt(sum(float(value) ** 2 for value in second))
    if first_norm == 0 or second_norm == 0:
        return 0.0
    return dot / (first_norm * second_norm)


def _image_metadata(path: Path) -> dict[str, Any]:
    try:
        with Image.open(path) as image:
            image.load()
            return {
                "width": image.width,
                "height": image.height,
                "format": image.format,
            }
    except (OSError, UnidentifiedImageError, ValueError) as error:
        raise CandidateAuditError(f"candidate cannot be decoded: {path}: {error}") from error


def _stage_orders(bible_path: Path) -> dict[str, dict[str, int]]:
    bible = _load_json(bible_path, "character bible")
    roles = bible.get("roles")
    if not isinstance(roles, Mapping):
        raise CandidateAuditError("character bible has no roles object")
    orders: dict[str, dict[str, int]] = {}
    for role_id, role in roles.items():
        if not isinstance(role, Mapping):
            continue
        stages = role.get("stages")
        if isinstance(stages, Mapping):
            orders[str(role_id)] = {
                str(stage_id): index
                for index, stage_id in enumerate(stages)
            }
    return orders


def _default_extractor() -> Callable[[Path], dict[str, Any]]:
    thresholds = identity_qa.IdentityThresholds(
        min_face_pixels=MIN_FACE_EDGE_PIXELS
    )
    for spec in (identity_qa.YUNET, identity_qa.SFACE):
        identity_qa.ensure_model(
            DEFAULT_MODEL_DIR / str(spec["name"]),
            url=str(spec["url"]),
            expected_bytes=int(spec["bytes"]),
            expected_sha256=str(spec["sha256"]),
        )
    detector = identity_qa._onnx_session(
        DEFAULT_MODEL_DIR / str(identity_qa.YUNET["name"])
    )
    recognizer = identity_qa._onnx_session(
        DEFAULT_MODEL_DIR / str(identity_qa.SFACE["name"])
    )

    def extract(path: Path) -> dict[str, Any]:
        return identity_qa.extract_identity_embedding(
            path,
            DEFAULT_MODEL_DIR,
            thresholds,
            detector=detector,
            recognizer=recognizer,
        )

    return extract


def audit_candidate_pass(
    plan: Mapping[str, Any],
    root: Path,
    *,
    extractor: Callable[[Path], Mapping[str, Any]] | None = None,
    bible_path: Path = DEFAULT_BIBLE,
    cross_role_max: float = CROSS_ROLE_MAX,
    adjacent_stage_min: float = ADJACENT_STAGE_MIN,
    distant_stage_min: float = DISTANT_STAGE_MIN,
) -> dict[str, Any]:
    root = root.resolve()
    rows = plan.get("rows")
    inventory = plan.get("inventory")
    generation_bases = plan.get("generation_bases")
    if not isinstance(rows, Mapping) or not isinstance(inventory, Mapping):
        raise CandidateAuditError("plan is missing rows or inventory")
    if not isinstance(generation_bases, list):
        raise CandidateAuditError("plan is missing generation_bases")
    extract = extractor or _default_extractor()
    orders = _stage_orders(bible_path)
    candidates: dict[str, dict[str, Any]] = {}
    violations: list[dict[str, Any]] = []
    hashes: dict[str, list[str]] = {}
    for base in generation_bases:
        row = rows.get(base)
        entry = inventory.get(base)
        if not isinstance(row, Mapping) or not isinstance(entry, Mapping):
            raise CandidateAuditError(f"plan has no candidate record for {base}")
        relative = entry.get("candidate_path")
        if not isinstance(relative, str) or not relative:
            raise CandidateAuditError(f"candidate path is missing for {base}")
        path = (root / relative).resolve()
        item: dict[str, Any] = {
            "base_name": base,
            "role_id": row.get("role_id"),
            "stage_id": row.get("stage_id"),
            "path": relative,
            "status": "accepted_for_review",
        }
        try:
            metadata = _image_metadata(path)
            item.update(metadata)
            item["sha256"] = _sha256(path)
            hashes.setdefault(item["sha256"], []).append(base)
            extracted = extract(path)
            item["face_count"] = int(extracted.get("face_count") or 0)
            detection = extracted.get("detection")
            if isinstance(detection, Mapping):
                bbox = detection.get("bbox")
                if isinstance(bbox, list) and len(bbox) == 4:
                    item["face_area"] = int(
                        max(0.0, float(bbox[2]) - float(bbox[0]))
                        * max(0.0, float(bbox[3]) - float(bbox[1]))
                    )
            item["_embedding"] = list(extracted["embedding"])
            if item["face_count"] != 1:
                item["status"] = "rejected"
                violations.append(
                    {
                        "severity": "rejected",
                        "code": "face_count",
                        "base_name": base,
                        "value": item["face_count"],
                    }
                )
            if int(item.get("face_area") or 0) < MIN_FACE_PIXELS:
                item["status"] = "rejected"
                violations.append(
                    {
                        "severity": "rejected",
                        "code": "face_area",
                        "base_name": base,
                        "value": item.get("face_area"),
                    }
                )
        except Exception as error:
            item["status"] = "rejected"
            item["error"] = str(error)
            violations.append(
                {
                    "severity": "rejected",
                    "code": "candidate_unavailable",
                    "base_name": base,
                    "message": str(error),
                }
            )
        candidates[base] = item

    for sha256, bases in sorted(hashes.items()):
        if len(bases) < 2:
            continue
        for base in bases:
            candidates[base]["status"] = "rejected"
        violations.append(
            {
                "severity": "rejected",
                "code": "duplicate_candidate",
                "base_names": sorted(bases),
                "sha256": sha256,
            }
        )

    cross_pairs: list[dict[str, Any]] = []
    same_role_pairs: list[dict[str, Any]] = []
    bases = sorted(candidates)
    for index, first in enumerate(bases):
        first_item = candidates[first]
        if "_embedding" not in first_item:
            continue
        for second in bases[index + 1 :]:
            second_item = candidates[second]
            if "_embedding" not in second_item:
                continue
            similarity = _cosine(first_item["_embedding"], second_item["_embedding"])
            pair = {
                "base_names": [first, second],
                "roles": [first_item["role_id"], second_item["role_id"]],
                "similarity": round(similarity, 6),
            }
            if first_item["role_id"] == second_item["role_id"]:
                first_stage = str(first_item["stage_id"])
                second_stage = str(second_item["stage_id"])
                role_order = orders.get(str(first_item["role_id"]), {})
                distance = abs(
                    role_order.get(first_stage, 0)
                    - role_order.get(second_stage, 0)
                )
                minimum = (
                    adjacent_stage_min
                    if distance == 1
                    else distant_stage_min
                )
                pair["minimum"] = minimum
                same_role_pairs.append(pair)
                if similarity < minimum:
                    for base in (first, second):
                        if candidates[base]["status"] == "accepted_for_review":
                            candidates[base]["status"] = "review_required"
                    violations.append(
                        {
                            "severity": "review_required",
                            "code": "stage_continuity",
                            **pair,
                        }
                    )
            else:
                cross_pairs.append(pair)
                if similarity > cross_role_max:
                    for base in (first, second):
                        candidates[base]["status"] = "rejected"
                    violations.append(
                        {
                            "severity": "rejected",
                            "code": "cross_role_similarity",
                            **pair,
                        }
                    )
    cross_pairs.sort(key=lambda item: float(item["similarity"]), reverse=True)
    same_role_pairs.sort(key=lambda item: float(item["similarity"]))
    severities = {str(item["severity"]) for item in violations}
    status = (
        "rejected"
        if "rejected" in severities
        else "review_required"
        if "review_required" in severities
        else "accepted_for_review"
    )
    for item in candidates.values():
        item.pop("_embedding", None)
    return {
        "schema_version": 1,
        "status": status,
        "checked": len(candidates),
        "candidates": candidates,
        "violations": violations,
        "max_cross_role": cross_pairs[0] if cross_pairs else None,
        "min_same_role": same_role_pairs[0] if same_role_pairs else None,
        "thresholds": {
            "cross_role_max": cross_role_max,
            "adjacent_stage_min": adjacent_stage_min,
            "distant_stage_min": distant_stage_min,
            "min_face_pixels": MIN_FACE_PIXELS,
        },
    }


def _font(size: int) -> ImageFont.ImageFont:
    path = Path("C:/Windows/Fonts/msyh.ttc")
    if path.is_file():
        return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def render_contact_sheets(
    plan: Mapping[str, Any],
    root: Path,
    qa: Mapping[str, Any],
    *,
    output_dir: Path,
    image_loader: Callable[[Path], Image.Image] | None = None,
) -> list[dict[str, Any]]:
    rows = plan.get("rows")
    inventory = plan.get("inventory")
    waves = plan.get("waves")
    if not isinstance(rows, Mapping) or not isinstance(inventory, Mapping):
        raise CandidateAuditError("plan is missing rows or inventory")
    if not isinstance(waves, Mapping):
        raise CandidateAuditError("plan is missing waves")
    qa_candidates = qa.get("candidates")
    if not isinstance(qa_candidates, Mapping):
        raise CandidateAuditError("QA report has no candidates")
    output_dir.mkdir(parents=True, exist_ok=True)
    loader = image_loader or (lambda path: Image.open(path).convert("RGB"))
    results: list[dict[str, Any]] = []
    for wave in WAVE_ORDER:
        names = list(waves.get(wave) or [])
        if not names:
            continue
        columns = 6
        tile_width = 230
        tile_height = 270
        row_count = math.ceil(len(names) / columns)
        sheet = Image.new(
            "RGB",
            (columns * tile_width, row_count * tile_height + 52),
            (233, 229, 220),
        )
        draw = ImageDraw.Draw(sheet)
        title_font = _font(24)
        label_font = _font(16)
        small_font = _font(14)
        draw.text((18, 12), f"609-882 HEAD CANDIDATES  {wave}", fill=(30, 30, 30), font=title_font)
        for index, base in enumerate(names):
            row = rows[base]
            entry = inventory[base]
            path = (root / str(entry["candidate_path"])).resolve()
            left = (index % columns) * tile_width
            top = 52 + (index // columns) * tile_height
            try:
                source = loader(path)
            except Exception:
                source = Image.new("RGB", (160, 100), (90, 90, 90))
            try:
                preview = ImageOps.fit(source, (200, 150), method=Image.Resampling.LANCZOS)
            finally:
                source.close()
            sheet.paste(preview, (left + 15, top + 8))
            display = str(row.get("display_name") or row.get("role_id") or base)
            stage = str(row.get("stage_id") or "")
            status = str(qa_candidates.get(base, {}).get("status", "unknown"))
            draw.text((left + 14, top + 164), display[:13], fill=(20, 20, 20), font=label_font)
            draw.text((left + 14, top + 188), f"{row.get('role_id')} / {stage}", fill=(55, 55, 55), font=small_font)
            draw.text(
                (left + 14, top + 210),
                f"EP {row.get('first_episode')}  Tier {row.get('reference_tier', '')}",
                fill=(70, 70, 70),
                font=small_font,
            )
            draw.text((left + 14, top + 232), status, fill=(110, 35, 25), font=small_font)
        path = output_dir / f"{wave}.jpg"
        sheet.save(path, quality=92, optimize=True)
        sheet.close()
        results.append({"wave": wave, "path": str(path), "names": names})
    return results


def write_figure_plan(
    plan: Mapping[str, Any],
    root: Path,
    *,
    output_path: Path,
    bible_path: Path = DEFAULT_BIBLE,
) -> dict[str, Any]:
    rows = plan.get("rows")
    inventory = plan.get("inventory")
    generation_bases = plan.get("generation_bases")
    presentation_reuse = plan.get("presentation_reuse")
    if not isinstance(rows, Mapping) or not isinstance(inventory, Mapping):
        raise CandidateAuditError("plan is missing rows or inventory")
    if not isinstance(generation_bases, list) or not isinstance(
        presentation_reuse, Mapping
    ):
        raise CandidateAuditError("plan is missing generation or reuse mappings")
    bible = _load_json(bible_path, "character bible")
    records: list[dict[str, Any]] = []
    for base in generation_bases:
        row = rows[base]
        prompt = plan_missing_stage_assets.compose_figure_prompt(
            bible,
            base,
            reference_count=2,
        )
        records.append(
            {
                "role_id": row["role_id"],
                "display_name": row.get("display_name", ""),
                "stage_id": row["stage_id"],
                "first_episode": int(row["first_episode"]),
                "head_candidate": str(inventory[base]["candidate_path"]),
                "figure_output": f"figures/{base}.png",
                "prompt": prompt,
                "negative_prompt": plan_missing_stage_assets.FIGURE_NEGATIVE,
                "status": "awaiting_head_review",
                "requires_human_head_review": True,
            }
        )
    for source, target in presentation_reuse.items():
        target_row = rows.get(target)
        source_role, source_stage = str(source).rsplit("_", 1)
        records.append(
            {
                "role_id": source_role,
                "display_name": (
                    target_row.get("display_name", "")
                    if isinstance(target_row, Mapping)
                    else ""
                ),
                "stage_id": source_stage,
                "first_episode": (
                    int(target_row["first_episode"])
                    if isinstance(target_row, Mapping)
                    else 0
                ),
                "head_candidate": "",
                "figure_output": "",
                "reuse_target": str(target),
                "status": "reuse_canonical_identity",
                "requires_human_head_review": False,
            }
        )
    records.sort(
        key=lambda item: (
            int(item.get("first_episode") or 0),
            str(item["role_id"]),
            str(item["stage_id"]),
        )
    )
    result = {
        "schema_version": 1,
        "library_id": plan.get("library_id", "609_882"),
        "generation_requests": 0,
        "records": records,
    }
    _write_json(output_path, result)
    return result


def run_audit(
    output_dir: Path,
    *,
    extractor: Callable[[Path], Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    plan = _load_json(output_dir / "plan.json", "candidate plan")
    generation = summarize_generation(output_dir)
    _write_json(output_dir / "reports" / "generation_failures.json", generation)
    qa = audit_candidate_pass(plan, output_dir, extractor=extractor)
    contacts = render_contact_sheets(
        plan,
        output_dir,
        qa,
        output_dir=output_dir / "contacts",
    )
    qa["contact_sheets"] = contacts
    _write_json(output_dir / "reports" / "qa.json", qa)
    refresh_candidate_inventory(
        plan,
        qa,
        output_dir / "reports" / "candidate_inventory.json",
    )
    figures = write_figure_plan(
        plan,
        output_dir,
        output_path=output_dir / "reports" / "figure_plan.json",
    )
    summary = {
        "status": "rejected" if qa["status"] == "rejected" else "accepted",
        "qa_status": qa["status"],
        "checked": qa["checked"],
        "contact_sheets": len(contacts),
        "figure_records": len(figures["records"]),
        "figure_requests": figures["generation_requests"],
    }
    _write_json(output_dir / "reports" / "summary.json", summary)
    _atomic_text(
        output_dir / "reports" / "summary.md",
        render_summary_markdown(summary),
    )
    return summary


def refresh_candidate_inventory(
    plan: Mapping[str, Any],
    qa: Mapping[str, Any],
    path: Path,
) -> dict[str, Any]:
    inventory = plan.get("inventory")
    qa_candidates = qa.get("candidates")
    if not isinstance(inventory, Mapping) or not isinstance(
        qa_candidates, Mapping
    ):
        raise CandidateAuditError("inventory refresh requires plan and QA candidates")
    material: dict[str, Any] = {}
    for base, raw in sorted(inventory.items()):
        record = dict(raw)
        qa_item = qa_candidates.get(base)
        if isinstance(qa_item, Mapping):
            for field in ("status", "sha256", "width", "height", "face_count", "error"):
                if field in qa_item:
                    record[field] = qa_item[field]
        material[base] = record
    value = {
        "schema_version": 1,
        "library_id": plan.get("library_id", "609_882"),
        "material": material,
        "presentation_reuse": plan.get("presentation_reuse", {}),
    }
    _write_json(path, value)
    return value


def summarize_generation(root: Path) -> dict[str, Any]:
    root = root.resolve()
    expected: set[str] = set()
    manifests = sorted((root / "manifests").glob("wave_*.csv"))
    if not manifests:
        raise CandidateAuditError("no wave manifests were found")
    for manifest in manifests:
        with manifest.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                name = str(row.get("name") or "").strip()
                if not name:
                    raise CandidateAuditError(f"manifest row has no name: {manifest}")
                if name in expected:
                    raise CandidateAuditError(f"duplicate generation name: {name}")
                expected.add(name)
    success: dict[str, dict[str, Any]] = {}
    last: dict[str, dict[str, Any]] = {}
    for state_path in sorted((root / "generation").glob("wave_*.jsonl")):
        for line in state_path.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "")
            if not name:
                continue
            last[name] = item
            if item.get("status") in SUCCESS_GENERATION_STATUSES:
                success[name] = item
    failures: list[dict[str, Any]] = []
    for name in sorted(expected):
        item = success.get(name)
        if item is None:
            failures.append(
                {
                    "name": name,
                    "issue": "no successful generation record",
                    "last_status": last.get(name, {}).get("status"),
                }
            )
            continue
        output = Path(str(item.get("output") or ""))
        if not output.is_absolute():
            output = ROOT / output
        try:
            metadata = _image_metadata(output)
        except Exception as error:
            failures.append({"name": name, "issue": str(error)})
            continue
        expected_hash = item.get("sha256")
        if isinstance(expected_hash, str) and expected_hash:
            actual_hash = _sha256(output)
            if actual_hash != expected_hash:
                failures.append(
                    {
                        "name": name,
                        "issue": "generation state SHA-256 mismatch",
                        "expected": expected_hash,
                        "actual": actual_hash,
                    }
                )
                continue
        success[name]["validated_width"] = metadata["width"]
        success[name]["validated_height"] = metadata["height"]
    return {
        "schema_version": 1,
        "status": "accepted" if not failures else "rejected",
        "expected_count": len(expected),
        "generated_count": len(expected) - len(failures),
        "wave_count": len(manifests),
        "failures": failures,
    }


def render_summary_markdown(summary: Mapping[str, Any]) -> str:
    return (
        "# 609-882 Head Candidate Summary\n\n"
        f"- QA status: {summary.get('qa_status', 'unknown')}\n"
        f"- Material head candidates checked: {summary.get('checked', 0)}\n"
        f"- Contact sheets: {summary.get('contact_sheets', 0)}\n"
        f"- Figure/reuse records: {summary.get('figure_records', 0)}\n"
        f"- Figure generation requests: {summary.get('figure_requests', 0)}\n"
        "- Canonical installs and release approvals: 0\n"
    )


def verify_audit(output_dir: Path) -> dict[str, Any]:
    plan = _load_json(output_dir / "plan.json", "candidate plan")
    qa = _load_json(output_dir / "reports" / "qa.json", "QA report")
    figures = _load_json(output_dir / "reports" / "figure_plan.json", "figure plan")
    expected = set(plan["generation_bases"])
    checked = set(qa.get("candidates", {}))
    issues = verify_candidate_hashes(plan, output_dir, qa)
    if expected != checked:
        issues.append(
            f"candidate coverage mismatch: missing={sorted(expected - checked)}, "
            f"extra={sorted(checked - expected)}"
        )
    contact_names = [
        name
        for sheet in qa.get("contact_sheets", [])
        for name in sheet.get("names", [])
    ]
    if sorted(contact_names) != sorted(expected):
        issues.append("contact sheets do not cover each candidate exactly once")
    statuses = [record.get("status") for record in figures.get("records", [])]
    if len(statuses) != 141:
        issues.append(f"expected 141 figure/reuse records, got {len(statuses)}")
    if statuses.count("awaiting_head_review") != 138:
        issues.append("expected 138 awaiting_head_review records")
    if statuses.count("reuse_canonical_identity") != 3:
        issues.append("expected 3 reuse_canonical_identity records")
    if figures.get("generation_requests") != 0:
        issues.append("figure plan must not contain generation requests")
    return {
        "status": "accepted" if not issues else "rejected",
        "issues": issues,
        "checked": len(checked),
        "figure_records": len(statuses),
    }


def verify_candidate_hashes(
    plan: Mapping[str, Any],
    root: Path,
    qa: Mapping[str, Any],
) -> list[str]:
    inventory = plan.get("inventory")
    qa_candidates = qa.get("candidates")
    if not isinstance(inventory, Mapping) or not isinstance(
        qa_candidates, Mapping
    ):
        return ["plan inventory or QA candidates are missing"]
    issues: list[str] = []
    for base, entry in sorted(inventory.items()):
        candidate = qa_candidates.get(base)
        if not isinstance(candidate, Mapping):
            issues.append(f"candidate QA record is missing: {base}")
            continue
        expected_hash = candidate.get("sha256")
        if not isinstance(expected_hash, str) or not expected_hash:
            issues.append(f"candidate QA hash is missing: {base}")
            continue
        relative = entry.get("candidate_path")
        if not isinstance(relative, str) or not relative:
            issues.append(f"candidate path is missing: {base}")
            continue
        path = (root.resolve() / relative).resolve()
        if not path.is_file():
            issues.append(f"candidate file is missing: {base}")
            continue
        actual = _sha256(path)
        if actual != expected_hash:
            issues.append(
                f"candidate SHA-256 mismatch: {base} "
                f"(expected {expected_hash}, got {actual})"
            )
    return issues


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit and package the 609-882 head candidate pass."
    )
    parser.add_argument("command", choices=("audit", "verify"))
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    try:
        result = (
            run_audit(args.output_dir)
            if args.command == "audit"
            else verify_audit(args.output_dir)
        )
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("status", "accepted") in {"accepted", "accepted_for_review"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
