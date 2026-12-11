from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image, ImageOps

try:
    from scripts import flatten_pre609_style
except ImportError:
    import flatten_pre609_style  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = (
    ROOT
    / "productions"
    / "621_882_head_candidates_20261209"
    / "reference_style_masters"
)
DEFAULT_REPORT = (
    ROOT
    / "productions"
    / "621_882_head_candidates_20261209"
    / "reports"
    / "reference_style_masters.json"
)
OUTPUT_SIZE = (1792, 1024)
BACKGROUND = (32, 32, 34)


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _write_json_atomic(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(
            json.dumps(value, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_reference_master(
    source: Path,
    destination: Path,
    *,
    face_box: tuple[int, int, int, int] | None,
    size: tuple[int, int] = OUTPUT_SIZE,
    background: tuple[int, int, int] = BACKGROUND,
) -> dict[str, Any]:
    if face_box is None:
        with Image.open(source) as input_image:
            input_image.load()
            image = input_image.convert("RGB")
        contained = ImageOps.contain(image, size, Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", size, background)
        offset = (
            (size[0] - contained.width) // 2,
            (size[1] - contained.height) // 2,
        )
        canvas.paste(contained, offset)
        crop_box = None
    else:
        with Image.open(source) as input_image:
            input_image.load()
            image = input_image.convert("RGB")
        width, height = image.size
        left, top, right, bottom = face_box
        face_width = max(1, right - left)
        face_height = max(1, bottom - top)
        face_cx = (left + right) / 2.0
        face_cy = (top + bottom) / 2.0
        target_aspect = size[0] / size[1]
        crop_height = max(face_height * 3.35, face_width * 2.25)
        crop_width = crop_height * target_aspect
        crop_left = int(round(face_cx - crop_width / 2.0))
        crop_top = int(round(face_cy - crop_height * 0.43))
        crop_right = int(round(crop_left + crop_width))
        crop_bottom = int(round(crop_top + crop_height))
        pad_left = max(0, -crop_left)
        pad_top = max(0, -crop_top)
        pad_right = max(0, crop_right - width)
        pad_bottom = max(0, crop_bottom - height)
        if pad_left or pad_top or pad_right or pad_bottom:
            padded = Image.new(
                "RGB",
                (width + pad_left + pad_right, height + pad_top + pad_bottom),
                background,
            )
            padded.paste(image, (pad_left, pad_top))
            image = padded
            crop_left += pad_left
            crop_right += pad_left
            crop_top += pad_top
            crop_bottom += pad_top
        crop_box = (crop_left, crop_top, crop_right, crop_bottom)
        canvas = image.crop(crop_box).resize(size, Image.Resampling.LANCZOS)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=destination.parent,
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        canvas.save(temporary, format="PNG")
        os.replace(temporary, destination)
    finally:
        canvas.close()
        temporary.unlink(missing_ok=True)
    return {
        "source": str(source),
        "output": str(destination),
        "source_face_box": list(face_box) if face_box is not None else None,
        "crop_box": list(crop_box) if crop_box is not None else None,
        "width": size[0],
        "height": size[1],
        "source_sha256": _sha256(source),
        "output_sha256": _sha256(destination),
    }


def build_reference_masters(
    *,
    source_map_path: Path,
    output_dir: Path = DEFAULT_OUTPUT,
    report_path: Path = DEFAULT_REPORT,
    root: Path = ROOT,
    detector: Any | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    source_map = _load_json(source_map_path).get("sources")
    if not isinstance(source_map, Mapping):
        raise ValueError("source map must contain a sources object")
    detect = detector or flatten_pre609_style.yunet_detector(root)
    output_dir = output_dir.resolve()
    records: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for base_name, raw_path in source_map.items():
        if not isinstance(raw_path, str) or not raw_path:
            skipped.append({"base_name": base_name, "reason": "invalid_source"})
            continue
        source = (root / raw_path).resolve()
        try:
            source.relative_to(root)
        except ValueError:
            skipped.append({"base_name": base_name, "reason": "outside_project"})
            continue
        if not source.is_file():
            skipped.append({"base_name": base_name, "reason": "missing"})
            continue
        destination = output_dir / f"{base_name}.png"
        result = normalize_reference_master(
            source,
            destination,
            face_box=detect(source),
        )
        records.append(
            {
                "base_name": base_name,
                "source_path": source.relative_to(root).as_posix(),
                "relative_path": destination.relative_to(root).as_posix(),
                **result,
            }
        )
    report = {
        "schema_version": 1,
        "status": "generated",
        "record_count": len(records),
        "skipped": skipped,
        "records": records,
    }
    _write_json_atomic(report_path, report)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Normalize identity references into 1792x1024 style masters."
    )
    parser.add_argument("--source-map", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args(argv)
    try:
        result = build_reference_masters(
            source_map_path=args.source_map,
            output_dir=args.output_dir,
            report_path=args.report,
        )
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(
        json.dumps(
            {
                "status": result["status"],
                "record_count": result["record_count"],
                "report": str(args.report.resolve()),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
