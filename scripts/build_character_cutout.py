from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Callable

from PIL import Image, ImageChops, UnidentifiedImageError

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = (
    ROOT
    / "productions"
    / "609_quality_v2"
    / "tmp"
    / "matte_models"
    / "BiRefNet-general-bb_swin_v1_tiny-epoch_232.onnx"
)
OUTPUT_SIZE = (736, 1312)
BACKGROUND = (157, 156, 150)


def compose_cutout(cutout: Image.Image) -> Image.Image:
    rgba = cutout.convert("RGBA")
    alpha = rgba.getchannel("A")
    background = Image.new("RGBA", rgba.size, (*BACKGROUND, 255))
    try:
        flattened = Image.alpha_composite(background, rgba).convert("RGB")
        result = flattened.convert("RGBA")
        result.putalpha(alpha)
        return result
    finally:
        background.close()
        if "flattened" in locals():
            flattened.close()
        rgba.close()
        alpha.close()


def _atomic_save(image: Image.Image, output: Path, *, format: str) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(f".{output.name}.{os.getpid()}.part")
    try:
        image.save(temporary, format=format)
        os.replace(temporary, output)
    finally:
        if temporary.exists():
            temporary.unlink()


def _default_remove() -> Callable[..., Image.Image]:
    try:
        from rembg import remove
    except ImportError as error:
        raise RuntimeError("rembg is required for BiRefNet human cutouts") from error
    return remove


def build_session(model_path: Path = DEFAULT_MODEL):
    if not model_path.is_file():
        raise FileNotFoundError(f"BiRefNet model not found: {model_path}")
    try:
        import onnxruntime as ort
        from rembg.sessions.birefnet_general import BiRefNetSessionGeneral
    except ImportError as error:
        raise RuntimeError("rembg and onnxruntime are required") from error

    class LocalBiRefNet(BiRefNetSessionGeneral):
        @classmethod
        def download_models(cls, *args, **kwargs):
            return str(model_path)

    return LocalBiRefNet(
        "local-birefnet",
        ort.SessionOptions(),
        providers=["CPUExecutionProvider"],
    )


def cutout_file(
    source_path: Path,
    output_path: Path,
    mask_path: Path,
    *,
    remove_fn: Callable[..., Image.Image] | None = None,
    session: object,
) -> None:
    if remove_fn is None:
        remove_fn = _default_remove()
    try:
        with Image.open(source_path) as source:
            source.load()
            image = source.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as error:
        raise ValueError(f"invalid figure image {source_path}: {error}") from error
    try:
        removed = remove_fn(
            image,
            session=session,
            decontaminate=True,
            post_process_mask=True,
        )
        rgba = removed.convert("RGBA")
        try:
            mask = rgba.getchannel("A")
            final = compose_cutout(rgba)
            try:
                _atomic_save(final, output_path, format="PNG")
                _atomic_save(mask, mask_path, format="PNG")
            finally:
                final.close()
                mask.close()
        finally:
            rgba.close()
    finally:
        image.close()


def _valid_pair(output: Path, mask: Path) -> bool:
    try:
        with Image.open(output) as image, Image.open(mask) as mask_image:
            return (
                image.size == OUTPUT_SIZE
                and image.mode == "RGBA"
                and mask_image.size == OUTPUT_SIZE
            )
    except (UnidentifiedImageError, OSError, ValueError):
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Convert reference-generated figures to BiRefNet RGBA cutouts."
    )
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--mask-dir", type=Path, required=True)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args(argv)

    session = build_session(args.model)
    sources = sorted(args.source_dir.glob("*.png"))
    if not sources:
        raise ValueError(f"no PNG figures found in {args.source_dir}")
    for index, source in enumerate(sources, 1):
        output = args.output_dir / source.name
        mask = args.mask_dir / source.name
        if not args.overwrite and _valid_pair(output, mask):
            print(f"[{index}/{len(sources)}] skip existing {output}", flush=True)
            continue
        print(f"[{index}/{len(sources)}] cutout {source.name}", flush=True)
        cutout_file(source, output, mask, session=session)
        print(f"[{index}/{len(sources)}] saved {output}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
