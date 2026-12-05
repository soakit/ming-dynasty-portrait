from __future__ import annotations

import argparse
import csv
import json
import os
import re
from pathlib import Path
from typing import Any, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BIBLE = ROOT / "character_refs" / "_character_bible.json"
DEFAULT_HEAD_SOURCE_MANIFEST = ROOT / "ai_manifests" / "character_reference_heads.csv"
DEFAULT_HEAD_DIR = ROOT / "assets" / "character_heads"
DEFAULT_FIGURE_DIR = ROOT / "assets" / "character_figures_v1"
DEFAULT_OUTPUT_DIR = ROOT / "generated" / "stage_completion"
DEFAULT_STYLE_HEAD = ROOT / "assets" / "character_heads" / "hu_zongxian_prime.png"
DEFAULT_STYLE_FIGURE = (
    ROOT / "assets" / "character_figures_v1" / "hu_zongxian_prime.png"
)
HEAD_NEGATIVE = (
    "different person, identity drift, multiple people, duplicate faces, "
    "collage, text, watermark, logo, modern clothing, photorealistic, "
    "copied reference background, aged paper texture, sepia cast"
)
HEAD_STYLE_SUFFIX = (
    "Style: ink-cel tapered lines and flat gouache, adult caricature, "
    "restrained 609 palette, plain dark neutral background, no text."
)
FIGURE_NEGATIVE = (
    "bust portrait, cropped body, chibi, modern anime, modern clothing, "
    "3D render, photorealistic, scenery, white background, text, watermark, "
    "logo, extra people, duplicate faces, malformed hands, hidden feet"
)
MAX_HEAD_PROMPT_CHARS = 1800
MAX_FIGURE_PROMPT_CHARS = 1800


class StagePlanningError(RuntimeError):
    pass


def _atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.part")
    try:
        temporary.write_text(text, encoding="utf-8", newline="\n")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _write_csv(path: Path, rows: Sequence[Mapping[str, str]]) -> None:
    fields = [
        "name",
        "base_name",
        "prompt",
        "size",
        "negative_prompt",
        "ref_image",
        "ref_images_json",
        "provider",
        "model",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.part")
    try:
        with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [
            {
                str(key): (value or "").strip()
                for key, value in row.items()
                if key is not None
            }
            for row in csv.DictReader(handle)
        ]


def role_stage_index(
    bible: Mapping[str, Any],
) -> tuple[dict[str, tuple[str, str]], dict[str, list[str]]]:
    roles = bible.get("roles")
    if not isinstance(roles, dict):
        raise StagePlanningError("character bible has no roles object")
    base_to_stage: dict[str, tuple[str, str]] = {}
    role_bases: dict[str, list[str]] = {}
    for role_id, role in roles.items():
        if not isinstance(role, dict):
            continue
        stages = role.get("stages")
        if not isinstance(stages, dict):
            continue
        for stage_id in stages:
            base_name = f"{role_id}_{stage_id}"
            base_to_stage[base_name] = (role_id, stage_id)
            role_bases.setdefault(role_id, []).append(base_name)
    return base_to_stage, role_bases


def missing_bases(
    base_to_stage: Mapping[str, tuple[str, str]],
    asset_dir: Path,
) -> list[str]:
    existing = {path.stem for path in asset_dir.glob("*.png") if path.is_file()}
    return sorted(set(base_to_stage) - existing)


def _identity_anchor(
    role_id: str,
    role_bases: Mapping[str, Sequence[str]],
    head_dir: Path,
) -> Path | None:
    existing = [
        head_dir / f"{base_name}.png"
        for base_name in role_bases.get(role_id, [])
        if (head_dir / f"{base_name}.png").is_file()
    ]
    if not existing:
        return None
    existing.sort(
        key=lambda path: (
            0 if path.stem.endswith("_prime") else 1,
            0 if path.stem.endswith("_elder") else 1,
            path.name,
        )
    )
    return existing[0]


def _reference_paths(
    *,
    identity_reference: Path | None,
    style_reference: Path,
) -> list[Path]:
    paths: list[Path] = []
    for path in (identity_reference, style_reference):
        if path is not None and path.is_file() and path not in paths:
            paths.append(path.resolve())
    if not paths:
        raise StagePlanningError(
            f"no usable identity or style reference exists: {style_reference}"
        )
    return paths


def compose_head_prompt(
    source_prompt: str,
    *,
    reference_count: int,
    anchor_is_existing_head: bool,
) -> str:
    normalized = " ".join(source_prompt.split())
    if normalized.lower().startswith("style:"):
        normalized = ""
    style_at = normalized.lower().find(" style:")
    if style_at >= 0:
        normalized = normalized[:style_at].rstrip()
    normalized = re.sub(
        r"\b(?:aged paper|sepia|very dark cinnabar ground)\b",
        "",
        normalized,
        flags=re.IGNORECASE,
    )
    normalized = " ".join(normalized.split())
    instructions: list[str] = []
    if reference_count >= 2:
        if anchor_is_existing_head:
            instructions.append(
                "Use [image1] as the sole identity anchor and preserve the exact "
                "same person: skull shape, eye spacing, brows, nose, mouth, facial "
                "hair pattern and costume colors. Do not copy its background."
            )
            instructions.append(
                "Use [image2] only for the established 609 ink-cel line weight, "
                "flat-gouache texture, restrained palette and bust composition; "
                "do not copy its facial identity."
            )
        else:
            instructions.append(
                "Use [image1] only for the subject's historical facial anatomy and "
                "age; do not copy its background, photo texture or exact pose."
            )
            instructions.append(
                "Use [image2] only for the established 609 ink-cel line weight, "
                "flat-gouache texture, restrained palette and bust composition; "
                "do not copy its facial identity."
            )
    else:
        instructions.append(
            f"Use [image1] only for the established 609 ink-cel line weight, "
            "flat-gouache texture, restrained palette and bust composition; "
            "design a distinct face from the named identity DNA and do not copy "
            "image1's facial identity."
        )
    instructions.append(
        "Centered front bust, one person, plain dark neutral background. "
        "Preserve age accuracy while keeping the same underlying skull and "
        "facial geometry as the role's canonical stage."
    )
    prompt = " ".join((normalized, *instructions, HEAD_STYLE_SUFFIX))
    if len(prompt) > MAX_HEAD_PROMPT_CHARS:
        raise StagePlanningError(
            f"head prompt exceeds {MAX_HEAD_PROMPT_CHARS} characters: {len(prompt)}"
        )
    return prompt


def compose_figure_prompt(
    bible: Mapping[str, Any],
    base_name: str,
    *,
    reference_count: int,
) -> str:
    base_to_stage, _ = role_stage_index(bible)
    if base_name not in base_to_stage:
        raise StagePlanningError(f"unknown stage asset: {base_name}")
    role_id, stage_id = base_to_stage[base_name]
    role = bible["roles"][role_id]
    stage = role["stages"][stage_id]
    latin_name = " ".join(part.capitalize() for part in role_id.split("_"))
    prompt = " ".join(
        [
            f"Ming historical full-body 2D figure: {latin_name}.",
            f"Face: {role.get('identity_dna', '')}.",
            f"Stage: {stage.get('label', '')}; {stage.get('prompt', '')}.",
            f"Wear: {role.get('costume', '')}.",
            "one person, front 3/4, head-to-boots, feet visible.",
            "Ink-cel flat-gouache caricature, restrained 609 palette.",
            "Flat neutral grey background; no scene geometry, no text.",
        ]
    )
    if reference_count >= 2:
        prompt += (
            " Use [image1] as the sole identity anchor and preserve the exact same "
            "face, skull shape, facial hair and costume colors. Use [image2] only "
            "for the established 609 full-body scale, body proportions, line "
            "weight, flat-gouache texture and restrained palette; do not copy "
            "image2's face or costume."
        )
    else:
        prompt += (
            " Use [image1] only for the established 609 full-body scale, body "
            "proportions and rendering language; do not copy its identity."
        )
    prompt += (
        " One person only, head-to-boots visible, both feet visible, no scene, "
        "no text."
    )
    if len(prompt) > MAX_FIGURE_PROMPT_CHARS:
        raise StagePlanningError(
            f"figure prompt exceeds {MAX_FIGURE_PROMPT_CHARS} characters: "
            f"{base_name} ({len(prompt)})"
        )
    return prompt


def build_head_rows(
    *,
    bible: Mapping[str, Any],
    source_rows: Sequence[Mapping[str, str]],
    head_dir: Path,
    style_head: Path,
    candidates: int = 4,
    provider: str = "new-api-image",
    model: str = "gpt-image-2.6-flare",
    size: str = "1312*736",
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    if candidates < 1:
        raise ValueError("candidates must be positive")
    base_to_stage, role_bases = role_stage_index(bible)
    source_by_name = {row["name"]: row for row in source_rows if row.get("name")}
    missing = missing_bases(base_to_stage, head_dir)
    rows: list[dict[str, str]] = []
    references: dict[str, Any] = {}
    for base_name in missing:
        role_id, stage_id = base_to_stage[base_name]
        source = source_by_name.get(base_name)
        if source is None:
            raise StagePlanningError(
                f"source head manifest has no prompt for missing stage {base_name}"
            )
        anchor = _identity_anchor(role_id, role_bases, head_dir)
        anchor_is_existing_head = anchor is not None
        source_reference_text = source.get("ref_image", "")
        source_reference = Path(source_reference_text) if source_reference_text else None
        identity_reference = anchor or source_reference
        paths = _reference_paths(
            identity_reference=identity_reference,
            style_reference=style_head,
        )
        prompt = compose_head_prompt(
            source.get("prompt", ""),
            reference_count=len(paths),
            anchor_is_existing_head=anchor_is_existing_head,
        )
        references[base_name] = {
            "role_id": role_id,
            "stage_id": stage_id,
            "identity_reference": str(identity_reference) if identity_reference else "",
            "identity_reference_kind": (
                "canonical_stage_head"
                if anchor_is_existing_head
                else "historical_or_concept_reference"
            ),
            "style_reference": str(style_head.resolve()),
            "references": [str(path) for path in paths],
        }
        for index in range(1, candidates + 1):
            rows.append(
                {
                    "name": f"{base_name}_c{index:02d}",
                    "base_name": base_name,
                    "prompt": prompt,
                    "size": size,
                    "negative_prompt": HEAD_NEGATIVE,
                    "ref_image": str(paths[0]),
                    "ref_images_json": json.dumps(
                        [str(path) for path in paths],
                        ensure_ascii=False,
                    ),
                    "provider": provider,
                    "model": model,
                }
            )
    return rows, {
        "candidate_count": len(rows),
        "stage_count": len(missing),
        "candidates_per_stage": candidates,
        "stages": missing,
        "references": references,
    }


def build_figure_rows(
    *,
    bible: Mapping[str, Any],
    figure_dir: Path,
    head_dir: Path,
    style_figure: Path,
    provider: str = "new-api-image",
    model: str = "gpt-image-2.6-flare",
    size: str = "736*1312",
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    base_to_stage, _ = role_stage_index(bible)
    missing = missing_bases(base_to_stage, figure_dir)
    rows: list[dict[str, str]] = []
    references: dict[str, Any] = {}
    missing_heads: list[str] = []
    for base_name in missing:
        identity_head = head_dir / f"{base_name}.png"
        if not identity_head.is_file():
            missing_heads.append(base_name)
            continue
        paths = _reference_paths(
            identity_reference=identity_head,
            style_reference=style_figure,
        )
        prompt = compose_figure_prompt(
            bible,
            base_name,
            reference_count=len(paths),
        )
        rows.append(
            {
                "name": base_name,
                "base_name": base_name,
                "prompt": prompt,
                "size": size,
                "negative_prompt": FIGURE_NEGATIVE,
                "ref_image": str(paths[0]),
                "ref_images_json": json.dumps(
                    [str(path) for path in paths],
                    ensure_ascii=False,
                ),
                "provider": provider,
                "model": model,
            }
        )
        references[base_name] = {
            "identity_reference": str(identity_head.resolve()),
            "style_reference": str(style_figure.resolve()),
            "references": [str(path) for path in paths],
        }
    if missing_heads:
        raise StagePlanningError(
            "figure planning requires completed stage heads: "
            + ", ".join(sorted(missing_heads))
        )
    return rows, {
        "stage_count": len(missing),
        "ready_stage_count": len(rows),
        "stages": missing,
        "references": references,
    }


def write_plan(
    *,
    bible_path: Path = DEFAULT_BIBLE,
    source_manifest: Path = DEFAULT_HEAD_SOURCE_MANIFEST,
    head_dir: Path = DEFAULT_HEAD_DIR,
    figure_dir: Path = DEFAULT_FIGURE_DIR,
    style_head: Path = DEFAULT_STYLE_HEAD,
    style_figure: Path = DEFAULT_STYLE_FIGURE,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    kind: str = "both",
    candidates: int = 4,
    provider: str = "new-api-image",
    model: str = "gpt-image-2.6-flare",
) -> dict[str, Any]:
    bible = json.loads(bible_path.read_text(encoding="utf-8-sig"))
    result: dict[str, Any] = {
        "schema_version": 1,
        "style_contract": "609",
        "bible": str(bible_path),
        "head_dir": str(head_dir),
        "figure_dir": str(figure_dir),
        "provider": provider,
        "model": model,
    }
    if kind in {"heads", "both"}:
        head_rows, head_summary = build_head_rows(
            bible=bible,
            source_rows=read_csv(source_manifest),
            head_dir=head_dir,
            style_head=style_head,
            candidates=candidates,
            provider=provider,
            model=model,
        )
        head_manifest = output_dir / "missing_stage_heads.csv"
        _write_csv(head_manifest, head_rows)
        result["heads"] = {
            **head_summary,
            "manifest": str(head_manifest),
        }
    if kind in {"figures", "both"}:
        figure_rows, figure_summary = build_figure_rows(
            bible=bible,
            figure_dir=figure_dir,
            head_dir=head_dir,
            style_figure=style_figure,
            provider=provider,
            model=model,
        )
        figure_manifest = output_dir / "missing_stage_figures.csv"
        _write_csv(figure_manifest, figure_rows)
        result["figures"] = {
            **figure_summary,
            "manifest": str(figure_manifest),
        }
    plan_path = output_dir / "plan.json"
    _atomic_text(
        plan_path,
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
    )
    result["plan"] = str(plan_path)
    return result


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Plan missing 609-style stage heads and figures from the character "
            "bible while keeping references and prompts reproducible."
        )
    )
    parser.add_argument("--bible", type=Path, default=DEFAULT_BIBLE)
    parser.add_argument(
        "--source-manifest",
        type=Path,
        default=DEFAULT_HEAD_SOURCE_MANIFEST,
    )
    parser.add_argument("--head-dir", type=Path, default=DEFAULT_HEAD_DIR)
    parser.add_argument("--figure-dir", type=Path, default=DEFAULT_FIGURE_DIR)
    parser.add_argument("--style-head", type=Path, default=DEFAULT_STYLE_HEAD)
    parser.add_argument("--style-figure", type=Path, default=DEFAULT_STYLE_FIGURE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--kind", choices=("heads", "figures", "both"), default="both")
    parser.add_argument("--candidates", type=int, default=4)
    parser.add_argument("--provider", default="new-api-image")
    parser.add_argument("--model", default="gpt-image-2.6-flare")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    result = write_plan(
        bible_path=args.bible,
        source_manifest=args.source_manifest,
        head_dir=args.head_dir,
        figure_dir=args.figure_dir,
        style_head=args.style_head,
        style_figure=args.style_figure,
        output_dir=args.output_dir,
        kind=args.kind,
        candidates=args.candidates,
        provider=args.provider,
        model=args.model,
    )
    print(
        json.dumps(
            {
                "plan": result["plan"],
                "head_stages": result.get("heads", {}).get("stage_count", 0),
                "head_candidates": result.get("heads", {}).get("candidate_count", 0),
                "figure_stages": result.get("figures", {}).get("stage_count", 0),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
