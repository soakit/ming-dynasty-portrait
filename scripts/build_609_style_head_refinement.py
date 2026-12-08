from __future__ import annotations

import csv
import argparse
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from PIL import Image, ImageOps


ROOT = Path(__file__).resolve().parents[1]
MAX_COMBINED_PROMPT_CHARS = 1600
NEGATIVE_PREFIX = "\nNegative constraints (never render these): "
STYLE_BOARD_SIZE = (1792, 1024)
FINAL_609_STYLE_HEAD_NAMES = (
    "chou_luan_prime.png",
    "jiajing_prime.png",
    "lu_bing_prime.png",
    "xia_yan_elder.png",
    "yan_shifan_fall.png",
    "yan_shifan_prime.png",
    "yan_song_elder.png",
    "zeng_xian_prime.png",
    "zhang_cong_elder.png",
)
STYLE_LOCK = (
    "609 STYLE LOCK: hand-inked 2D animation cel with flat opaque gouache. "
    "Use 6-9 large color masses, one flat base tone and at most one hard shade "
    "per surface, bold tapered black-brown contours, sparse facial lines, and "
    "subtle dry-brush grain only. No gradients, airbrush, pores, fabric weave, "
    "no individual hair strands, no ornament filigree, no engraved texture, "
    "glossy highlights, 3D volume, cinematic light, or depth of field. "
    "Single centered frontal bust, full face unobscured, flat dark charcoal "
    "background, no scenery, props, text, or duplicate faces."
)
WAVE_RANGES = {
    "609_620": (609, 620),
    "621_630": (621, 630),
    "701_750": (701, 750),
    "751_810": (751, 810),
    "811_882": (811, 882),
    "631_700": (631, 700),
}
WAVE_ORDER = (
    "609_620",
    "621_630",
    "631_700",
    "701_750",
    "751_810",
    "811_882",
)
HEADS_MANIFEST = (
    ROOT
    / "productions"
    / "609_882_head_candidates_20261206"
    / "manifests"
    / "heads.csv"
)
DEFAULT_OUTPUT = (
    ROOT / "productions" / "609_882_head_style_refinement_20261207"
)
DEFAULT_STYLE_BOARD = (
    ROOT / "assets" / "style" / "609_final_style_board_no_face.png"
)
MANIFEST_FIELDS = (
    "name",
    "base_name",
    "prompt",
    "size",
    "negative_prompt",
    "ref_image",
    "ref_images_json",
    "provider",
    "model",
    "role_id",
    "display_name",
    "first_episode",
    "stage_id",
    "reference_tier",
    "reference_mode",
    "reference_source",
    "conflict_roles",
)


class StyleRefinementError(RuntimeError):
    pass


def select_final_609_style_references(root: Path) -> list[Path]:
    heads_root = root / "assets" / "character_heads"
    references = [heads_root / name for name in FINAL_609_STYLE_HEAD_NAMES]
    missing = [path for path in references if not path.is_file()]
    if missing:
        raise StyleRefinementError(
            "final 609 style heads are missing: "
            + ", ".join(path.name for path in missing)
        )
    return references


def _load_head_rows(path: Path) -> list[dict[str, str]]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    except OSError as error:
        raise StyleRefinementError(f"cannot read head manifest: {path}") from error


def _yunet_face_detector(root: Path) -> Callable[[Path], list[tuple[int, int, int, int]]]:
    import cv2
    import numpy as np

    model = root / "models" / "face_detection_yunet_2023mar.onnx"
    if not model.is_file():
        raise StyleRefinementError(f"YuNet model is missing: {model}")
    detector = cv2.FaceDetectorYN.create(
        str(model),
        "",
        (320, 320),
        0.7,
        0.3,
        5000,
    )

    def detect(path: Path) -> list[tuple[int, int, int, int]]:
        data = np.fromfile(path, dtype=np.uint8)
        image = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if image is None:
            raise StyleRefinementError(f"cannot decode style reference: {path}")
        height, width = image.shape[:2]
        detector.setInputSize((width, height))
        _, faces = detector.detect(image)
        if faces is None:
            return []
        result: list[tuple[int, int, int, int]] = []
        for face in faces:
            x, y, face_width, face_height = (int(round(value)) for value in face[:4])
            result.append(
                (
                    max(0, x),
                    max(0, y),
                    min(width, x + max(0, face_width)),
                    min(height, y + max(0, face_height)),
                )
            )
        return result

    return detect


def _compact_prompt(prompt: str, maximum: int) -> str:
    normalized = re.sub(r"\s+", " ", prompt).strip()
    if len(normalized) <= maximum:
        return normalized
    marker = " ... "
    head_length = (maximum - len(marker)) // 2
    tail_length = maximum - len(marker) - head_length
    head = normalized[:head_length].rsplit(" ", 1)[0].rstrip(" .;:")
    tail = normalized[-tail_length:].split(" ", 1)[-1].lstrip(" .;:")
    return f"{head}{marker}{tail}"


def _atomic_save(image: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        image.save(temporary, format="PNG")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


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
    finally:
        temporary.unlink(missing_ok=True)


def render_style_board(
    references: Sequence[Path],
    output: Path,
    *,
    face_detector: Callable[[Path], Sequence[tuple[int, int, int, int]]],
) -> dict[str, Any]:
    if not references:
        raise StyleRefinementError("style board requires at least one reference")
    if len(references) > 9:
        raise StyleRefinementError("style board accepts at most nine references")
    tile_width = STYLE_BOARD_SIZE[0] // 3
    tile_height = STYLE_BOARD_SIZE[1] // 3
    board = Image.new("RGB", STYLE_BOARD_SIZE, (31, 34, 38))
    masked_face_count = 0
    for index, reference in enumerate(references):
        with Image.open(reference) as source:
            source.load()
            image = ImageOps.fit(
                source.convert("RGB"),
                (tile_width, tile_height),
                method=Image.Resampling.LANCZOS,
            )
        original_width, original_height = source.size
        for box in face_detector(reference):
            left, top, right, bottom = box
            pad_x = max(4, int((right - left) * 0.22))
            pad_y = max(4, int((bottom - top) * 0.32))
            left = max(0, left - pad_x)
            top = max(0, top - pad_y)
            right = min(original_width, right + pad_x)
            bottom = min(original_height, bottom + pad_y)
            mapped = (
                round(left / original_width * tile_width),
                round(top / original_height * tile_height),
                round(right / original_width * tile_width),
                round(bottom / original_height * tile_height),
            )
            if mapped[2] <= mapped[0] or mapped[3] <= mapped[1]:
                continue
            patch = image.crop(mapped).resize((8, 8), Image.Resampling.BILINEAR)
            patch = patch.resize(
                (mapped[2] - mapped[0], mapped[3] - mapped[1]),
                Image.Resampling.NEAREST,
            )
            image.paste(patch, (mapped[0], mapped[1]))
            masked_face_count += 1
        x = (index % 3) * tile_width
        y = (index // 3) * tile_height
        board.paste(image, (x, y))
    _atomic_save(board, output)
    board.close()
    return {
        "schema_version": 1,
        "output": str(output),
        "width": STYLE_BOARD_SIZE[0],
        "height": STYLE_BOARD_SIZE[1],
        "reference_count": len(references),
        "masked_face_count": masked_face_count,
        "references": [str(path.resolve()) for path in references],
    }


def compose_refinement_prompt(row: Mapping[str, str]) -> str:
    role_id = (row.get("role_id") or "").strip()
    display_name = (row.get("display_name") or role_id).strip()
    stage_id = (row.get("stage_id") or "prime").strip()
    reference_mode = (row.get("reference_mode") or "").strip()
    if reference_mode == "description":
        reference_lock = (
            "Use [image1] only for the 609 style; do not copy a facial "
            "identity. Build this person from the identity card below. "
        )
    else:
        reference_lock = (
            "Use [image1] as the exact identity reference and preserve facial "
            "geometry. Use [image2] only for 609 style; never copy its face. "
        )
    original = re.sub(r"\s+", " ", row.get("prompt", "")).strip()
    negative = re.sub(r"\s+", " ", row.get("negative_prompt", "")).strip()
    fixed = (
        f"{display_name} / {role_id}, stage {stage_id}. "
        f"{reference_lock}{STYLE_LOCK} Identity and stage brief: "
    )
    available = (
        MAX_COMBINED_PROMPT_CHARS
        - len(fixed)
        - len(negative)
        - len(NEGATIVE_PREFIX)
    )
    if available < 240:
        raise StyleRefinementError(
            f"prompt budget is too small for {role_id}: {available}"
        )
    return fixed + _compact_prompt(original, available)


def build_refinement_plan(
    *,
    rows: Sequence[Mapping[str, str]],
    style_board: Path,
    root: Path,
) -> dict[str, Any]:
    style_board = (
        style_board.resolve()
        if style_board.is_absolute()
        else (root / style_board).resolve()
    )
    seen: set[str] = set()
    normalized_rows: dict[str, dict[str, Any]] = {}
    waves: dict[str, list[str]] = {wave: [] for wave in WAVE_ORDER}
    inventory: dict[str, dict[str, str]] = {}
    for raw in rows:
        base = (raw.get("base_name") or raw.get("name") or "").strip()
        if not base:
            raise StyleRefinementError("refinement row has no identity name")
        if base in seen:
            raise StyleRefinementError(f"duplicate refinement identity: {base}")
        seen.add(base)
        row = {str(key): str(value or "") for key, value in raw.items()}
        try:
            references = json.loads(row.get("ref_images_json") or "[]")
        except json.JSONDecodeError as error:
            raise StyleRefinementError(
                f"invalid reference list for {base}: {error}"
            ) from error
        if not isinstance(references, list):
            raise StyleRefinementError(f"references must be a list for {base}")
        references = [
            str(value).strip()
            for value in references
            if isinstance(value, str) and str(value).strip()
        ]
        references = [
            value
            for value in references
            if Path(value).resolve() != style_board
            and Path(value).name != "609_style_board_no_face.png"
        ]
        if row.get("reference_mode") == "description":
            references = []
        if row.get("reference_mode") != "description" and not references:
            raise StyleRefinementError(
                f"identity reference is missing for {base}"
            )
        references.append(str(style_board))
        references = list(dict.fromkeys(references))
        row["base_name"] = base
        row["name"] = base
        row["prompt"] = compose_refinement_prompt(row)
        row["refs"] = references
        row["ref_image"] = references[0]
        row["ref_images_json"] = json.dumps(references, ensure_ascii=False)
        row["provider"] = "new-api-image"
        row["model"] = "gpt-image-2.6-flare"
        episode = int(row.get("first_episode") or 0)
        wave = next(
            (
                name
                for name, (start, end) in WAVE_RANGES.items()
                if start <= episode <= end
            ),
            None,
        )
        if wave is None:
            raise StyleRefinementError(
                f"episode is outside refinement waves for {base}: {episode}"
            )
        waves[wave].append(base)
        normalized_rows[base] = row
        inventory[base] = {"candidate_path": f"candidates/{base}.png"}
    for names in waves.values():
        names.sort()
    pilot_historical = (
        "gao_gong_prime"
        if "gao_gong_prime" in normalized_rows
        else next(
            (
                base
                for base, row in normalized_rows.items()
                if row.get("reference_mode") != "description"
            ),
            "",
        )
    )
    pilot_description = (
        "hu_zongxian_prime"
        if "hu_zongxian_prime" in normalized_rows
        else next(
            (
                base
                for base, row in normalized_rows.items()
                if row.get("reference_mode") == "description"
            ),
            "",
        )
    )
    return {
        "schema_version": 1,
        "status": "planned",
        "style_board": str(style_board),
        "style_contract": {
            "line": "hand-inked tapered cel contours",
            "paint": "flat opaque gouache",
            "color_masses": "6-9",
            "background": "flat dark charcoal",
            "composition": "single centered frontal bust",
        },
        "provider": "new-api-image",
        "model": "gpt-image-2.6-flare",
        "row_count": len(normalized_rows),
        "wave_count": sum(bool(names) for names in waves.values()),
        "rows": normalized_rows,
        "waves": waves,
        "inventory": inventory,
        "generation_bases": sorted(normalized_rows),
        "pilot": {
            "historical_reference": pilot_historical,
            "description": pilot_description,
        },
    }


def write_refinement_outputs(
    plan: Mapping[str, Any],
    output_root: Path,
) -> dict[str, Any]:
    output_root.mkdir(parents=True, exist_ok=True)
    rows = plan.get("rows")
    waves = plan.get("waves")
    if not isinstance(rows, Mapping) or not isinstance(waves, Mapping):
        raise StyleRefinementError("refinement plan has no rows or waves")
    manifest_dir = output_root / "manifests"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for wave in WAVE_ORDER:
        names = list(waves.get(wave) or [])
        if not names:
            continue
        destination = manifest_dir / f"wave_{wave}.csv"
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=destination.parent,
        )
        temporary = Path(temporary_name)
        try:
            with os.fdopen(
                descriptor,
                "w",
                encoding="utf-8-sig",
                newline="",
            ) as handle:
                writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
                writer.writeheader()
                for name in names:
                    row = rows[name]
                    writer.writerow(
                        {field: row.get(field, "") for field in MANIFEST_FIELDS}
                    )
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
        written.append(str(destination))
    pilot = plan.get("pilot")
    if not isinstance(pilot, Mapping):
        raise StyleRefinementError("refinement plan has no pilot")
    pilot_names = [
        str(pilot.get("historical_reference") or ""),
        str(pilot.get("description") or ""),
    ]
    pilot_names = [name for name in pilot_names if name]
    pilot_path = manifest_dir / "pilot.csv"
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{pilot_path.name}.",
        suffix=".tmp",
        dir=pilot_path.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(
            descriptor,
            "w",
            encoding="utf-8-sig",
            newline="",
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
            writer.writeheader()
            for name in pilot_names:
                row = rows[name]
                writer.writerow(
                    {field: row.get(field, "") for field in MANIFEST_FIELDS}
                )
        os.replace(temporary, pilot_path)
    finally:
        temporary.unlink(missing_ok=True)
    _atomic_text(
        output_root / "plan.json",
        json.dumps(plan, ensure_ascii=False, indent=2) + "\n",
    )
    _atomic_text(
        output_root / "reports" / "style_contract.json",
        json.dumps(
            {
                "schema_version": 1,
                "style_lock": STYLE_LOCK,
                "reference_policy": (
                    "Historical identities keep their identity image first and "
                    "append the final 609 style board. Description-only "
                    "identities use only the face-masked final 609 style board."
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
    )
    return {
        "schema_version": 1,
        "status": "written",
        "output_root": str(output_root),
        "row_count": len(rows),
        "manifests": written,
        "pilot_manifest": str(pilot_path),
    }


def bootstrap_refinement(
    *,
    root: Path = ROOT,
    output_root: Path = DEFAULT_OUTPUT,
    style_board: Path = DEFAULT_STYLE_BOARD,
    rows: Sequence[Mapping[str, str]] | None = None,
    references: Sequence[Path] | None = None,
    face_detector: Callable[
        [Path], Sequence[tuple[int, int, int, int]]
    ] | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    output_root = (
        output_root.resolve()
        if output_root.is_absolute()
        else (root / output_root).resolve()
    )
    style_board = (
        style_board.resolve()
        if style_board.is_absolute()
        else (root / style_board).resolve()
    )
    row_values = list(rows) if rows is not None else _load_head_rows(
        root / HEADS_MANIFEST.relative_to(ROOT)
    )
    reference_values = list(references) if references is not None else (
        select_final_609_style_references(root)
    )
    detector = face_detector or _yunet_face_detector(root)
    board_report = render_style_board(
        reference_values,
        style_board,
        face_detector=detector,
    )
    board_faces = detector(style_board)
    if board_faces:
        raise StyleRefinementError(
            "final 609 style board still contains detectable faces: "
            f"{len(board_faces)}"
        )
    plan = build_refinement_plan(
        rows=row_values,
        style_board=style_board,
        root=root,
    )
    plan["style_board_report"] = board_report
    written = write_refinement_outputs(plan, output_root)
    return {
        "schema_version": 1,
        "status": "ready",
        "row_count": plan["row_count"],
        "wave_count": plan["wave_count"],
        "style_board": str(style_board),
        "style_board_report": board_report,
        "output_root": str(output_root),
        "manifests": written["manifests"],
        "pilot_manifest": written["pilot_manifest"],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build final-609 style head-refinement manifests."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    bootstrap = subparsers.add_parser("bootstrap")
    bootstrap.add_argument("--root", type=Path, default=ROOT)
    bootstrap.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT)
    bootstrap.add_argument("--style-board", type=Path, default=DEFAULT_STYLE_BOARD)
    bootstrap.add_argument("--heads-manifest", type=Path, default=HEADS_MANIFEST)
    args = parser.parse_args(argv)
    try:
        if args.command == "bootstrap":
            rows = _load_head_rows(args.heads_manifest)
            report = bootstrap_refinement(
                root=args.root,
                output_root=args.output_root,
                style_board=args.style_board,
                rows=rows,
            )
            print(json.dumps(report, ensure_ascii=False))
            return 0
    except (OSError, ValueError, StyleRefinementError) as error:
        print(f"error: {error}")
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
