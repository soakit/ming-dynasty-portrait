from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

try:
    from scripts.flatten_pre609_style import flatten_head, yunet_detector
except ImportError:
    from flatten_pre609_style import (  # type: ignore[no-redef]
        flatten_head,
        yunet_detector,
    )
try:
    from scripts.audit_609_style_head_refinement import classify_style_metrics
except ImportError:
    from audit_609_style_head_refinement import classify_style_metrics  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_METADATA = ROOT / "character_refs" / "_character_heads_1_608_metadata.json"
DEFAULT_OUTPUT = ROOT / "productions" / "609_style_heads_1_608_20261207"
DEFAULT_SEARCH_ROOTS = (
    ROOT / "assets" / "character_heads",
    ROOT.parent / "ming-dynasty-portrait_quarantine",
)
WAVE_RANGES = {
    "1_74": (1, 74),
    "75_190": (75, 190),
    "191_338": (191, 338),
    "339_518": (339, 518),
    "519_608": (519, 608),
}
LOCAL_VARIANTS = (
    {
        "variant": "balanced",
        "strength": 1,
        "colors": 8,
        "mask_scale": 0.65,
        "spatial": 10.0,
        "color": 32.0,
        "soften": 0.8,
    },
    {
        "variant": "flat_a",
        "strength": 2,
        "colors": 6,
        "mask_scale": 0.55,
        "spatial": 14.0,
        "color": 40.0,
        "soften": 1.5,
    },
    {
        "variant": "flat_b",
        "strength": 3,
        "colors": 4,
        "mask_scale": 0.50,
        "spatial": 18.0,
        "color": 48.0,
        "soften": 2.0,
    },
)


class OneToSixOhEightPostpassError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json(path: Path, value: Mapping[str, Any]) -> None:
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


def choose_variant(
    candidates: Sequence[Mapping[str, Any]],
    *,
    min_identity: float,
) -> Mapping[str, Any] | None:
    safe = [
        item
        for item in candidates
        if int(item.get("face_count") or 0) == 1
        and item.get("identity_similarity") is not None
        and float(item["identity_similarity"]) >= min_identity
    ]
    if not safe:
        return None
    return max(
        safe,
        key=lambda item: (
            item.get("style_status") == "accepted_for_review",
            int(item.get("strength") or 0),
            float(item.get("identity_similarity") or 0.0),
        ),
    )


def _cosine(first: Sequence[float], second: Sequence[float]) -> float:
    a = np.asarray(first, dtype=np.float32)
    b = np.asarray(second, dtype=np.float32)
    if not len(a) or not len(b):
        return 0.0
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def postprocess_adaptive_masters(
    source_dir: Path,
    output_dir: Path,
    *,
    model_dir: Path,
    min_identity: float = 0.65,
) -> dict[str, Any]:
    try:
        from scripts import identity_qa
        from scripts.audit_609_style_head_refinement import (
            classify_style_metrics,
            compute_style_metrics,
        )
        from scripts.flatten_pre609_style import yunet_detector
    except ImportError:
        import identity_qa  # type: ignore[no-redef]
        from audit_609_style_head_refinement import (  # type: ignore[no-redef]
            classify_style_metrics,
            compute_style_metrics,
        )
        from flatten_pre609_style import yunet_detector  # type: ignore[no-redef]
    output_dir.mkdir(parents=True, exist_ok=True)
    detect_face_box = yunet_detector()
    thresholds = identity_qa.IdentityThresholds(min_face_pixels=64)
    detector = identity_qa._onnx_session(model_dir / str(identity_qa.YUNET["name"]))
    recognizer = identity_qa._onnx_session(model_dir / str(identity_qa.SFACE["name"]))
    records: list[dict[str, Any]] = []
    for source in sorted(source_dir.glob("*.png")):
        destination = output_dir / source.name
        try:
            baseline = identity_qa.extract_identity_embedding(
                source,
                model_dir,
                thresholds,
                detector=detector,
                recognizer=recognizer,
            )
        except identity_qa.IdentityQaError as error:
            with Image.open(source) as image:
                fallback = image.convert("RGB").resize(
                    (1792, 1024),
                    Image.Resampling.LANCZOS,
                )
            fallback.save(destination)
            fallback.close()
            records.append(
                {
                    "base_name": source.stem,
                    "selected_variant": "source_fallback",
                    "status": "identity_unverifiable",
                    "error": str(error),
                    "output": str(destination),
                    "output_sha256": _sha256(destination),
                }
            )
            continue
        detection = baseline.get("detection")
        detection_mapping = detection if isinstance(detection, Mapping) else {}
        raw_face_box = detection_mapping.get("bbox")
        identity_face_box: tuple[int, int, int, int] | None = None
        if isinstance(raw_face_box, Sequence) and len(raw_face_box) == 4:
            identity_face_box = tuple(
                int(round(float(value))) for value in raw_face_box
            )
        fallback_face_box = (
            detect_face_box(source) if identity_face_box is None else None
        )
        with tempfile.TemporaryDirectory(prefix=".ming-adaptive.") as temporary_dir:
            temporary = Path(temporary_dir)
            candidates: list[dict[str, Any]] = []
            candidate_paths: dict[str, Path] = {}
            for variant in LOCAL_VARIANTS:
                name = str(variant["variant"])
                flattened = temporary / f"{name}_source.png"
                candidate_path = temporary / f"{name}.png"
                flatten_head(
                    source,
                    flattened,
                    face_box=identity_face_box or fallback_face_box,
                    face_original_weight=0.5,
                    colors=int(variant["colors"]),
                    face_mask_scale=float(variant["mask_scale"]),
                    median_kernel=3,
                    edge_soften=float(variant["soften"]),
                    mean_shift_spatial=float(variant["spatial"]),
                    mean_shift_color=float(variant["color"]),
                )
                with Image.open(flattened) as image:
                    normalized = image.convert("RGB").resize(
                        (1792, 1024),
                        Image.Resampling.LANCZOS,
                    )
                normalized.save(candidate_path)
                normalized.close()
                try:
                    trial = identity_qa.extract_identity_embedding(
                        candidate_path,
                        model_dir,
                        thresholds,
                        detector=detector,
                        recognizer=recognizer,
                    )
                    identity_similarity = _cosine(
                        baseline["embedding"],
                        trial["embedding"],
                    )
                    face_count = int(trial["face_count"])
                except identity_qa.IdentityQaError:
                    identity_similarity = None
                    face_count = 0
                metrics = compute_style_metrics(candidate_path)
                style_assessment = classify_style_metrics(metrics)
                candidates.append(
                    {
                        **variant,
                        "face_count": face_count,
                        "identity_similarity": identity_similarity,
                        "style_status": style_assessment["status"],
                        "style_reasons": style_assessment["reasons"],
                        "metrics": metrics,
                    }
                )
                candidate_paths[name] = candidate_path
            selected = choose_variant(candidates, min_identity=min_identity)
            if selected is None:
                with Image.open(source) as image:
                    fallback = image.convert("RGB").resize(
                        (1792, 1024),
                        Image.Resampling.LANCZOS,
                    )
                fallback.save(destination)
                fallback.close()
                selected_variant = "source_fallback"
                status = "identity_guard_fallback"
                selected_metrics = None
                selected_identity = None
            else:
                selected_variant = str(selected["variant"])
                shutil.copy2(candidate_paths[selected_variant], destination)
                status = "selected"
                selected_metrics = selected["metrics"]
                selected_identity = selected["identity_similarity"]
        records.append(
            {
                "base_name": source.stem,
                "selected_variant": selected_variant,
                "status": status,
                "identity_similarity": selected_identity,
                "style_metrics": selected_metrics,
                "candidates": candidates,
                "output": str(destination),
                "output_sha256": _sha256(destination),
            }
        )
        print(f"[{len(records)}/{len(list(source_dir.glob('*.png')))}] {source.stem} -> {selected_variant}")
    return {
        "schema_version": 1,
        "count": len(records),
        "min_identity": min_identity,
        "source_dir": str(source_dir),
        "output_dir": str(output_dir),
        "records": records,
    }


def collect_masters(
    metadata: Mapping[str, Any],
    *,
    search_roots: Sequence[Path],
    output_dir: Path,
) -> dict[str, Any]:
    images = metadata.get("images")
    if not isinstance(images, list) or not images:
        raise OneToSixOhEightPostpassError("metadata has no images list")
    expected: dict[str, str] = {}
    for item in images:
        if not isinstance(item, Mapping):
            raise OneToSixOhEightPostpassError("metadata image entry is invalid")
        path_value = item.get("path")
        hash_value = item.get("sha256")
        if not isinstance(path_value, str) or not isinstance(hash_value, str):
            raise OneToSixOhEightPostpassError("metadata path or sha256 is missing")
        name = Path(path_value).name
        if name in expected:
            raise OneToSixOhEightPostpassError(
                f"duplicate metadata head name: {name}"
            )
        expected[name] = hash_value
    by_hash: dict[str, list[Path]] = {}
    for root in search_roots:
        if not root.is_dir():
            continue
        for path in root.rglob("*.png"):
            if path.name not in expected:
                continue
            by_hash.setdefault(_sha256(path), []).append(path)
    missing = sorted(
        name
        for name, digest in expected.items()
        if not by_hash.get(digest)
    )
    if missing:
        raise OneToSixOhEightPostpassError(
            "missing official head hashes: " + ", ".join(missing)
        )
    output_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for name, digest in sorted(expected.items()):
        matches = sorted(by_hash[digest])
        source = matches[0]
        destination = output_dir / name
        shutil.copy2(source, destination)
        if _sha256(destination) != digest:
            raise OneToSixOhEightPostpassError(
                f"copied master hash mismatch: {name}"
            )
        records.append(
            {
                "base_name": Path(name).stem,
                "path": str(destination),
                "source": str(source),
                "sha256": digest,
                "duplicate_source_count": len(matches),
            }
        )
    return {
        "schema_version": 1,
        "count": len(records),
        "output_dir": str(output_dir),
        "missing": [],
        "records": records,
    }


def postprocess_masters(
    source_dir: Path,
    output_dir: Path,
    *,
    detector: Callable[[Path], tuple[int, int, int, int] | None],
    face_original_weight: float,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for source in sorted(source_dir.glob("*.png")):
        destination = output_dir / source.name
        with tempfile.TemporaryDirectory(
            prefix=".postpass.",
            dir=output_dir,
        ) as directory:
            flattened = Path(directory) / source.name
            flatten_head(
                source,
                flattened,
                face_box=detector(source),
                face_original_weight=face_original_weight,
                colors=12,
                face_mask_scale=1.0,
                median_kernel=3,
            )
            with Image.open(flattened) as image:
                normalized = image.convert("RGB").resize(
                    (1792, 1024),
                    Image.Resampling.LANCZOS,
                )
            descriptor, temporary_name = tempfile.mkstemp(
                prefix=f".{destination.name}.",
                suffix=".tmp",
                dir=output_dir,
            )
            os.close(descriptor)
            temporary = Path(temporary_name)
            try:
                normalized.save(temporary, format="PNG")
                os.replace(temporary, destination)
            finally:
                normalized.close()
                temporary.unlink(missing_ok=True)
        records.append(
            {
                "base_name": source.stem,
                "source": str(source),
                "source_sha256": _sha256(source),
                "output": str(destination),
                "output_sha256": _sha256(destination),
                "output_size": [1792, 1024],
            }
        )
    return {
        "schema_version": 1,
        "count": len(records),
        "source_dir": str(source_dir),
        "output_dir": str(output_dir),
        "face_original_weight": face_original_weight,
        "records": records,
    }


def build_delivery_plan(
    bible: Mapping[str, Any],
    *,
    style_report: Mapping[str, Any],
    cross_report: Mapping[str, Any],
) -> dict[str, Any]:
    roles = bible.get("roles")
    metrics = style_report.get("metrics")
    if not isinstance(roles, Mapping) or not isinstance(metrics, Mapping):
        raise OneToSixOhEightPostpassError(
            "bible roles or style metrics are missing"
        )
    rejected: set[str] = set()
    for key in ("cross_pairs", "stage_pairs"):
        values = cross_report.get(key, [])
        if not isinstance(values, list):
            raise OneToSixOhEightPostpassError(f"cross report {key} is invalid")
        for pair in values:
            if isinstance(pair, Mapping):
                for field in ("first", "second"):
                    value = pair.get(field)
                    if isinstance(value, str):
                        rejected.add(value)
    errors = {
        str(item.get("base_name"))
        for item in cross_report.get("errors", [])
        if isinstance(item, Mapping) and item.get("base_name")
    }
    rows: dict[str, dict[str, Any]] = {}
    waves: dict[str, list[str]] = {wave: [] for wave in WAVE_RANGES}
    for role_id, role in roles.items():
        if not isinstance(role, Mapping):
            continue
        stages = role.get("stages")
        if not isinstance(stages, Mapping):
            continue
        episode = int(role.get("first_episode") or 0)
        wave = next(
            (
                name
                for name, (start, end) in WAVE_RANGES.items()
                if start <= episode <= end
            ),
            None,
        )
        if wave is None:
            raise OneToSixOhEightPostpassError(
                f"first episode outside 1-608 waves: {role_id} {episode}"
            )
        for stage_id in stages:
            base = f"{role_id}_{stage_id}"
            stage_metrics = metrics.get(base)
            if not isinstance(stage_metrics, Mapping):
                raise OneToSixOhEightPostpassError(
                    f"style metrics missing for {base}"
                )
            style_status = str(
                classify_style_metrics(stage_metrics)["status"]
            )
            identity_status = (
                "rejected"
                if base in rejected
                else "review_required"
                if base in errors
                else "accepted_for_review"
            )
            rows[base] = {
                "base_name": base,
                "role_id": str(role_id),
                "display_name": str(role.get("display_name") or role_id),
                "stage_id": str(stage_id),
                "first_episode": episode,
                "wave": wave,
                "style_status": style_status,
                "identity_status": identity_status,
            }
            waves[wave].append(base)
    for names in waves.values():
        names.sort(key=lambda base: (rows[base]["first_episode"], base))
    return {
        "schema_version": 1,
        "rows": rows,
        "waves": waves,
    }


def _font(size: int) -> ImageFont.ImageFont:
    path = Path("C:/Windows/Fonts/msyh.ttc")
    if path.is_file():
        return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def render_contact_sheets(
    plan: Mapping[str, Any],
    *,
    output_dir: Path,
    image_loader: Callable[[str], Image.Image],
) -> list[dict[str, Any]]:
    rows = plan.get("rows")
    waves = plan.get("waves")
    if not isinstance(rows, Mapping) or not isinstance(waves, Mapping):
        raise OneToSixOhEightPostpassError("delivery plan has no rows or waves")
    output_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    title_font = _font(15)
    label_font = _font(13)
    for wave in WAVE_RANGES:
        names = list(waves.get(wave) or [])
        if not names:
            continue
        columns = 6
        tile_width = 240
        tile_height = 286
        image_height = 198
        row_count = (len(names) + columns - 1) // columns
        sheet = Image.new(
            "RGB",
            (columns * tile_width, row_count * tile_height + 48),
            (31, 34, 38),
        )
        draw = ImageDraw.Draw(sheet)
        draw.text(
            (16, 12),
            f"1-608 HEAD STYLE REVIEW  {wave.replace('_', '-')}",
            fill=(232, 225, 208),
            font=title_font,
        )
        for index, base in enumerate(names):
            row = rows.get(base)
            if not isinstance(row, Mapping):
                raise OneToSixOhEightPostpassError(f"delivery row missing: {base}")
            x = (index % columns) * tile_width
            y = 48 + (index // columns) * tile_height
            loaded = image_loader(base)
            tile = ImageOps.fit(
                loaded.convert("RGB"),
                (tile_width - 12, image_height),
                method=Image.Resampling.LANCZOS,
            )
            loaded.close()
            sheet.paste(tile, (x + 6, y))
            tile.close()
            label = (
                f"{row['display_name']} / {row['stage_id']} / 第{row['first_episode']}集\n"
                f"style={row['style_status']}  identity={row['identity_status']}"
            )
            draw.multiline_text(
                (x + 8, y + image_height + 8),
                label,
                fill=(225, 220, 205),
                font=label_font,
                spacing=4,
            )
        destination = output_dir / f"contact_{wave}.jpg"
        sheet.save(destination, format="JPEG", quality=90)
        sheet.close()
        results.append({"path": str(destination), "wave": wave, "names": names})
    return results


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Reconstruct and restyle official 1-608 character heads."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in ("collect", "build"):
        command = subparsers.add_parser(name)
        command.add_argument("--metadata", type=Path, default=DEFAULT_METADATA)
        command.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
        command.add_argument(
            "--search-root",
            type=Path,
            action="append",
            dest="search_roots",
        )
    subparsers.choices["build"].add_argument(
        "--face-original-weight",
        type=float,
        default=0.5,
    )
    finalize = subparsers.add_parser("finalize")
    finalize.add_argument(
        "--bible",
        type=Path,
        default=ROOT / "character_refs" / "_character_bible_1_608.json",
    )
    finalize.add_argument(
        "--heads-dir",
        type=Path,
        default=DEFAULT_OUTPUT / "heads_final_1792x1024",
    )
    finalize.add_argument(
        "--style-report",
        type=Path,
        default=DEFAULT_OUTPUT / "reports" / "style_final.json",
    )
    finalize.add_argument(
        "--cross-report",
        type=Path,
        default=DEFAULT_OUTPUT / "reports" / "cross_identity_final.json",
    )
    finalize.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
    adaptive = subparsers.add_parser("adaptive")
    adaptive.add_argument(
        "--source-dir",
        type=Path,
        default=DEFAULT_OUTPUT / "masters_1344x768",
    )
    adaptive.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT / "heads_local_adaptive_1792x1024",
    )
    adaptive.add_argument(
        "--model-dir",
        type=Path,
        default=ROOT / "tmp" / "identity_models",
    )
    adaptive.add_argument("--min-identity", type=float, default=0.65)
    adaptive.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "finalize":
            bible = json.loads(args.bible.read_text(encoding="utf-8"))
            style = json.loads(args.style_report.read_text(encoding="utf-8"))
            cross = json.loads(args.cross_report.read_text(encoding="utf-8"))
            plan = build_delivery_plan(
                bible,
                style_report=style,
                cross_report=cross,
            )
            contacts = render_contact_sheets(
                plan,
                output_dir=args.output_root / "contacts",
                image_loader=lambda base: Image.open(
                    args.heads_dir / f"{base}.png"
                ).convert("RGB"),
            )
            plan["candidate_dir"] = str(args.heads_dir)
            plan["contact_sheets"] = contacts
            plan["summary"] = {
                "head_count": len(plan["rows"]),
                "style_review_required": style.get("style_review_required"),
                "identity_summary": cross.get("summary"),
            }
            _write_json(args.output_root / "delivery_plan.json", plan)
            print(
                json.dumps(
                    {
                        "heads": len(plan["rows"]),
                        "contacts": len(contacts),
                        "style_review_required": style.get(
                            "style_review_required"
                        ),
                    },
                    ensure_ascii=False,
                )
            )
            return 0
        if args.command == "adaptive":
            report = postprocess_adaptive_masters(
                args.source_dir,
                args.output_dir,
                model_dir=args.model_dir,
                min_identity=args.min_identity,
            )
            if args.report:
                _write_json(args.report, report)
            counts: dict[str, int] = {}
            for item in report["records"]:
                key = str(item["selected_variant"])
                counts[key] = counts.get(key, 0) + 1
            print(
                json.dumps(
                    {
                        "count": report["count"],
                        "variants": counts,
                        "output_dir": str(args.output_dir),
                    },
                    ensure_ascii=False,
                )
            )
            return 0
        metadata = json.loads(args.metadata.read_text(encoding="utf-8"))
        search_roots = args.search_roots or list(DEFAULT_SEARCH_ROOTS)
        masters_dir = args.output_root / "masters_1344x768"
        collect_report = collect_masters(
            metadata,
            search_roots=search_roots,
            output_dir=masters_dir,
        )
        _write_json(
            args.output_root / "reports" / "master_collection.json",
            collect_report,
        )
        if args.command == "collect":
            print(
                json.dumps(
                    {
                        "count": collect_report["count"],
                        "output_dir": str(masters_dir),
                    },
                    ensure_ascii=False,
                )
            )
            return 0
        postprocess_report = postprocess_masters(
            masters_dir,
            args.output_root / "heads_1792x1024",
            detector=yunet_detector(),
            face_original_weight=args.face_original_weight,
        )
        _write_json(
            args.output_root / "reports" / "postprocess.json",
            postprocess_report,
        )
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(
        json.dumps(
            {
                "master_count": collect_report["count"],
                "processed_count": postprocess_report["count"],
                "output_dir": str(args.output_root / "heads_1792x1024"),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
