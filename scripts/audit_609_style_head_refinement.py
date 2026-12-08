from __future__ import annotations

import argparse
import json
import statistics
import hashlib
import os
import tempfile
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import cv2
import numpy as np
from PIL import Image

try:
    from scripts.audit_609_882_head_candidate_pass import (
        audit_candidate_pass,
        render_contact_sheets,
    )
except ImportError:
    from audit_609_882_head_candidate_pass import (  # type: ignore[no-redef]
        audit_candidate_pass,
        render_contact_sheets,
    )


STYLE_THRESHOLDS = {
    "min_flat_ratio": 0.70,
    "max_palette_80": 10,
    "max_edge_density": 0.055,
}
NORMALIZED_SIZE = (1792, 1024)


def compute_style_metrics(path: Path) -> dict[str, Any]:
    with Image.open(path) as source:
        source.load()
        original_size = source.size
        image = source.convert("RGB")
    sample = image.resize((256, 144), Image.Resampling.BILINEAR)
    rgb = np.asarray(sample, dtype=np.uint8)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    luminance = gray.astype(np.float32)
    high = rgb.max(axis=2).astype(np.float32)
    low = rgb.min(axis=2).astype(np.float32)
    saturation = np.divide(
        high - low,
        high,
        out=np.zeros_like(high),
        where=high > 0,
    )
    band = 12
    border = np.concatenate(
        [
            rgb[:band].reshape(-1, 3),
            rgb[-band:].reshape(-1, 3),
            rgb[:, :band].reshape(-1, 3),
            rgb[:, -band:].reshape(-1, 3),
        ]
    )
    border_median = np.median(border, axis=0)
    border_abs = np.mean(
        np.abs(border.astype(np.float32) - border_median).mean(axis=1)
    )
    edges = cv2.Canny(gray, 60, 140)
    laplacian = cv2.Laplacian(gray, cv2.CV_32F, ksize=3)
    local_min = cv2.erode(gray, np.ones((3, 3), dtype=np.uint8))
    local_max = cv2.dilate(gray, np.ones((3, 3), dtype=np.uint8))
    local_range = local_max.astype(np.int16) - local_min.astype(np.int16)
    quantized = (rgb // 8).astype(np.int32)
    color_index = (
        quantized[:, :, 0] * 1024
        + quantized[:, :, 1] * 32
        + quantized[:, :, 2]
    )
    counts = np.bincount(color_index.ravel(), minlength=32768)
    counts = counts[counts > 0]
    ordered_counts = np.sort(counts)[::-1]
    cumulative = np.cumsum(ordered_counts) / float(ordered_counts.sum())
    return {
        "width": original_size[0],
        "height": original_size[1],
        "border_rgb": [round(float(value), 2) for value in border_median],
        "border_abs_rgb": round(float(border_abs), 4),
        "mean_luma": round(float(luminance.mean()), 4),
        "median_luma": round(float(np.median(luminance)), 4),
        "mean_saturation": round(float(saturation.mean()), 4),
        "edge_density": round(float((edges > 0).mean()), 4),
        "laplacian_energy": round(float(np.var(laplacian)), 4),
        "flat_ratio": round(float((local_range <= 4).mean()), 4),
        "palette_80": int(np.searchsorted(cumulative, 0.8) + 1),
        "distinct_colors": int(len(counts)),
    }


def classify_style_metrics(metrics: Mapping[str, Any]) -> dict[str, Any]:
    reasons: list[str] = []
    if float(metrics.get("flat_ratio", 0.0)) < STYLE_THRESHOLDS["min_flat_ratio"]:
        reasons.append("flat_ratio_below_609")
    if int(metrics.get("palette_80", 0)) > STYLE_THRESHOLDS["max_palette_80"]:
        reasons.append("palette_80_above_609")
    if float(metrics.get("edge_density", 0.0)) > STYLE_THRESHOLDS["max_edge_density"]:
        reasons.append("edge_density_above_609")
    return {
        "status": "review_required" if reasons else "accepted_for_review",
        "reasons": reasons,
        "thresholds": dict(STYLE_THRESHOLDS),
    }


def audit_refinement(
    root: Path,
    *,
    plan: Mapping[str, Any],
    identity_extractor: Callable[[Path], Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    inventory = plan.get("inventory")
    generation_bases = plan.get("generation_bases")
    if not isinstance(inventory, Mapping) or not isinstance(generation_bases, list):
        raise ValueError("refinement plan has no inventory or generation bases")
    identity = audit_candidate_pass(
        plan,
        root,
        extractor=identity_extractor,
    )
    candidates: dict[str, dict[str, Any]] = {}
    style_statuses: set[str] = set()
    for base in generation_bases:
        entry = inventory.get(base)
        if not isinstance(entry, Mapping):
            raise ValueError(f"refinement inventory has no entry for {base}")
        relative = entry.get("candidate_path")
        if not isinstance(relative, str) or not relative:
            raise ValueError(f"refinement candidate path is missing for {base}")
        path = root / relative
        metrics = compute_style_metrics(path)
        assessment = classify_style_metrics(metrics)
        style_statuses.add(str(assessment["status"]))
        candidates[base] = {
            "path": relative,
            "metrics": metrics,
            **assessment,
        }
    style_status = (
        "rejected"
        if "rejected" in style_statuses
        else "review_required"
        if "review_required" in style_statuses
        else "accepted_for_review"
    )
    identity_status = str(identity.get("status"))
    statuses = {style_status, identity_status}
    status = (
        "rejected"
        if "rejected" in statuses
        else "review_required"
        if "review_required" in statuses
        else "accepted_for_review"
    )
    return {
        "schema_version": 1,
        "status": status,
        "checked": len(candidates),
        "style_status": style_status,
        "identity_status": identity_status,
        "style_thresholds": dict(STYLE_THRESHOLDS),
        "style_candidates": candidates,
        "identity": identity,
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_heads(
    root: Path,
    plan: Mapping[str, Any],
    *,
    output_dir: Path,
) -> dict[str, Any]:
    inventory = plan.get("inventory")
    generation_bases = plan.get("generation_bases")
    if not isinstance(inventory, Mapping) or not isinstance(generation_bases, list):
        raise ValueError("refinement plan has no inventory or generation bases")
    output_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for base in generation_bases:
        entry = inventory.get(base)
        if not isinstance(entry, Mapping):
            raise ValueError(f"refinement inventory has no entry for {base}")
        relative = entry.get("candidate_path")
        if not isinstance(relative, str) or not relative:
            raise ValueError(f"refinement candidate path is missing for {base}")
        source_path = root / relative
        with Image.open(source_path) as source:
            source.load()
            source_size = source.size
            image = source.convert("RGB").resize(
                NORMALIZED_SIZE,
                Image.Resampling.LANCZOS,
            )
        destination = output_dir / f"{base}.png"
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=output_dir,
        )
        os.close(descriptor)
        temporary = Path(temporary_name)
        try:
            image.save(temporary, format="PNG")
            os.replace(temporary, destination)
        finally:
            image.close()
            temporary.unlink(missing_ok=True)
        records.append(
            {
                "base_name": base,
                "source_path": relative,
                "source_size": list(source_size),
                "source_sha256": _sha256(source_path),
                "output_path": str(destination.relative_to(root)),
                "output_size": list(NORMALIZED_SIZE),
                "output_sha256": _sha256(destination),
            }
        )
    return {
        "schema_version": 1,
        "count": len(records),
        "target_size": list(NORMALIZED_SIZE),
        "records": records,
    }


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def finalize_refinement(root: Path) -> dict[str, Any]:
    root = root.resolve()
    plan = json.loads((root / "plan.json").read_text(encoding="utf-8"))
    audit = audit_refinement(root, plan=plan)
    contacts = render_contact_sheets(
        plan,
        root,
        audit["identity"],
        output_dir=root / "contacts",
    )
    normalization = normalize_heads(
        root,
        plan,
        output_dir=root / "heads_1792x1024",
    )
    result = {
        **audit,
        "contacts": contacts,
        "normalization": {
            "count": normalization["count"],
            "target_size": normalization["target_size"],
            "report": "reports/normalization.json",
        },
    }
    _write_json(root / "reports" / "final_audit.json", result)
    _write_json(root / "reports" / "normalization.json", normalization)
    summary = (
        "# 609 Final Style Head Refinement\n\n"
        f"- Overall status: {result['status']}\n"
        f"- Identity status: {result['identity_status']}\n"
        f"- Style status: {result['style_status']}\n"
        f"- Checked heads: {result['checked']}\n"
        f"- Contact sheets: {len(contacts)}\n"
        f"- Normalized heads: {normalization['count']}\n"
    )
    (root / "reports").mkdir(parents=True, exist_ok=True)
    (root / "reports" / "summary.md").write_text(summary, encoding="utf-8")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit final-609 style head refinements."
    )
    parser.add_argument("command", choices=("finalize",))
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(
            "productions/609_882_head_style_refinement_20261207"
        ),
    )
    args = parser.parse_args(argv)
    try:
        result = finalize_refinement(args.root)
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(
        json.dumps(
            {
                "status": result["status"],
                "identity_status": result["identity_status"],
                "style_status": result["style_status"],
                "checked": result["checked"],
                "contacts": len(result["contacts"]),
                "normalized": result["normalization"]["count"],
            },
            ensure_ascii=False,
        )
    )
    return 0 if result["status"] in {"accepted_for_review", "review_required"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
