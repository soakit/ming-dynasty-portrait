from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Callable, Sequence

import cv2
import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = (
    ROOT / "productions" / "non_609_head_rebuild" / "planned" / "heads_1792x1024"
)
DEFAULT_OUTPUT = (
    ROOT / "productions" / "609_882_head_style_postpass_20261207" / "heads_1792x1024"
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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


def build_face_mask(
    size: tuple[int, int],
    face_box: tuple[int, int, int, int],
    *,
    feather: float,
    original_weight: float = 0.5,
    mask_scale: float = 1.0,
) -> np.ndarray:
    if not 0.0 <= original_weight <= 1.0:
        raise ValueError("face_original_weight must be between 0 and 1")
    if not 0.0 < feather < 1.0:
        raise ValueError("feather must be between 0 and 1")
    if not 0.0 < mask_scale <= 1.0:
        raise ValueError("mask_scale must be greater than 0 and at most 1")
    width, height = size
    left, top, right, bottom = face_box
    cx = (left + right) / 2.0
    cy = (top + bottom) / 2.0
    rx = max(1.0, (right - left) * mask_scale / 2.0)
    ry = max(1.0, (bottom - top) * mask_scale / 2.0)
    yy, xx = np.mgrid[0:height, 0:width]
    distance = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
    return np.clip((1.0 - distance) / feather, 0.0, 1.0).astype(np.float32)


def flatten_head(
    source: Path,
    destination: Path,
    *,
    face_box: tuple[int, int, int, int] | None,
    face_original_weight: float,
    colors: int = 12,
    face_mask_scale: float = 1.0,
    median_kernel: int = 3,
    edge_soften: float = 0.0,
    mean_shift_spatial: float = 6.0,
    mean_shift_color: float = 16.0,
) -> dict[str, object]:
    if not 0.0 <= face_original_weight <= 1.0:
        raise ValueError("face_original_weight must be between 0 and 1")
    if not 2 <= colors <= 64:
        raise ValueError("colors must be between 2 and 64")
    if median_kernel < 1 or median_kernel > 15 or median_kernel % 2 == 0:
        raise ValueError("median_kernel must be an odd integer from 1 to 15")
    if not 0.0 <= edge_soften <= 3.0:
        raise ValueError("edge_soften must be between 0 and 3")
    if not 1.0 <= mean_shift_spatial <= 20.0:
        raise ValueError("mean_shift_spatial must be between 1 and 20")
    if not 1.0 <= mean_shift_color <= 64.0:
        raise ValueError("mean_shift_color must be between 1 and 64")
    with Image.open(source) as input_image:
        input_image.load()
        original = input_image.convert("RGB")
    source_width, source_height = original.size
    rgb = np.asarray(original)
    styled = cv2.bilateralFilter(rgb, 9, 55, 11)
    styled = cv2.pyrMeanShiftFiltering(
        styled,
        sp=mean_shift_spatial,
        sr=mean_shift_color,
        maxLevel=1,
    )
    if median_kernel > 1:
        styled = cv2.medianBlur(styled, median_kernel)
    quantized = Image.fromarray(styled).quantize(
        colors=colors,
        method=Image.Quantize.MEDIANCUT,
        dither=Image.Dither.NONE,
    ).convert("RGB")
    output = np.asarray(quantized, dtype=np.float32)
    if edge_soften > 0:
        output = cv2.GaussianBlur(output, (7, 7), edge_soften)
    if face_box is not None and face_original_weight > 0:
        mask = build_face_mask(
            (source_width, source_height),
            face_box,
            feather=0.35,
            original_weight=face_original_weight,
            mask_scale=face_mask_scale,
        )
        mask *= face_original_weight
        output = output * (1.0 - mask[:, :, None]) + rgb * mask[:, :, None]
    result = Image.fromarray(
        np.clip(output, 0, 255).astype(np.uint8),
        mode="RGB",
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=destination.parent,
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        result.save(temporary, format="PNG")
        os.replace(temporary, destination)
    finally:
        result.close()
        original.close()
        temporary.unlink(missing_ok=True)
    return {
        "source": str(source),
        "output": str(destination),
        "width": source_width,
        "height": source_height,
        "face_original_weight": face_original_weight,
        "colors": colors,
        "face_mask_scale": face_mask_scale,
        "median_kernel": median_kernel,
        "edge_soften": edge_soften,
        "mean_shift_spatial": mean_shift_spatial,
        "mean_shift_color": mean_shift_color,
        "face_box": list(face_box) if face_box is not None else None,
    }


def yunet_detector(root: Path = ROOT) -> Callable[[Path], tuple[int, int, int, int] | None]:
    model = root / "models" / "face_detection_yunet_2023mar.onnx"
    detector = cv2.FaceDetectorYN.create(
        str(model),
        "",
        (320, 320),
        0.7,
        0.3,
        5000,
    )

    def detect(path: Path) -> tuple[int, int, int, int] | None:
        data = np.fromfile(path, dtype=np.uint8)
        image = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if image is None:
            return None
        height, width = image.shape[:2]
        detector.setInputSize((width, height))
        _, faces = detector.detect(image)
        if faces is None or not len(faces):
            return None
        best = max(faces, key=lambda face: float(face[2] * face[3]))
        x, y, face_width, face_height = (int(round(value)) for value in best[:4])
        return (
            max(0, x),
            max(0, y),
            min(width, x + max(0, face_width)),
            min(height, y + max(0, face_height)),
        )

    return detect


def run_postprocess(
    source_dir: Path = DEFAULT_SOURCE,
    output_dir: Path = DEFAULT_OUTPUT,
    *,
    detector: Callable[[Path], tuple[int, int, int, int] | None] | None = None,
    face_original_weight: float = 0.5,
    colors: int = 12,
    face_mask_scale: float = 1.0,
    median_kernel: int = 3,
    edge_soften: float = 0.0,
    mean_shift_spatial: float = 6.0,
    mean_shift_color: float = 16.0,
) -> dict[str, Any]:
    source_dir = source_dir.resolve()
    output_dir = output_dir.resolve()
    detect = detector or yunet_detector()
    records: list[dict[str, Any]] = []
    for source in sorted(source_dir.glob("*.png")):
        destination = output_dir / source.name
        records.append(
            flatten_head(
                source,
                destination,
                face_box=detect(source),
                face_original_weight=face_original_weight,
                colors=colors,
                face_mask_scale=face_mask_scale,
                median_kernel=median_kernel,
                edge_soften=edge_soften,
                mean_shift_spatial=mean_shift_spatial,
                mean_shift_color=mean_shift_color,
            )
            | {
                "source_sha256": _sha256(source),
                "output_sha256": _sha256(destination),
            }
        )
    return {
        "schema_version": 1,
        "source_dir": str(source_dir),
        "output_dir": str(output_dir),
        "count": len(records),
        "face_original_weight": face_original_weight,
        "colors": colors,
        "face_mask_scale": face_mask_scale,
        "median_kernel": median_kernel,
        "edge_soften": edge_soften,
        "mean_shift_spatial": mean_shift_spatial,
        "mean_shift_color": mean_shift_color,
        "records": records,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Post-process pre-609 heads into a flatter 609 style surface."
    )
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--face-original-weight", type=float, default=0.5)
    parser.add_argument("--colors", type=int, default=12)
    parser.add_argument("--face-mask-scale", type=float, default=1.0)
    parser.add_argument("--median-kernel", type=int, default=3)
    parser.add_argument("--edge-soften", type=float, default=0.0)
    parser.add_argument("--mean-shift-spatial", type=float, default=6.0)
    parser.add_argument("--mean-shift-color", type=float, default=16.0)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        report = run_postprocess(
            args.source_dir,
            args.output_dir,
            face_original_weight=args.face_original_weight,
            colors=args.colors,
            face_mask_scale=args.face_mask_scale,
            median_kernel=args.median_kernel,
            edge_soften=args.edge_soften,
            mean_shift_spatial=args.mean_shift_spatial,
            mean_shift_color=args.mean_shift_color,
        )
        if args.report:
            _write_json(args.report, report)
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(
        json.dumps(
            {
                "count": report["count"],
                "output_dir": report["output_dir"],
                "face_original_weight": report["face_original_weight"],
                "colors": report["colors"],
                "face_mask_scale": report["face_mask_scale"],
                "median_kernel": report["median_kernel"],
                "edge_soften": report["edge_soften"],
                "mean_shift_spatial": report["mean_shift_spatial"],
                "mean_shift_color": report["mean_shift_color"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
