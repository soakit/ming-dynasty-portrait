from __future__ import annotations

import argparse
import csv
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
HEAD_ANCHOR_SIMILARITY_FLOOR = 0.60
HEAD_ANCHOR_MARGIN_FLOOR = 0.05
BUST_NEGATIVE = (
    "different person, identity drift, multiple people, duplicate faces, "
    "full body, legs, cropped head, modern clothing, 3D render, "
    "photorealistic, scenery, text, watermark, logo"
)
FIGURE_NEGATIVE = (
    "different person, identity drift, multiple people, duplicate faces, "
    "tiny face, bust portrait, cropped feet, chibi, modern clothing, "
    "3D render, photorealistic, scenery, text, watermark, logo"
)


@dataclass(frozen=True)
class IdentityRole:
    base_name: str
    role_id: str
    display_name: str
    identity_dna: str
    costume: str
    stage_label: str
    stage_prompt: str
    head_path: Path
    stage_id: str = ""


def _stage_index(
    bible: Mapping[str, Any],
) -> dict[str, tuple[str, str]]:
    roles = bible.get("roles")
    if not isinstance(roles, dict):
        raise ValueError("character bible has no roles object")
    result: dict[str, tuple[str, str]] = {}
    for role_id, role in roles.items():
        if not isinstance(role, dict):
            continue
        stages = role.get("stages")
        if not isinstance(stages, dict):
            continue
        for stage_id in stages:
            result[f"{role_id}_{stage_id}"] = (role_id, stage_id)
    return result


def discover_identity_roles(
    bible: Mapping[str, Any],
    head_dir: Path,
) -> dict[str, IdentityRole]:
    stage_index = _stage_index(bible)
    roles = bible["roles"]
    discovered: dict[str, IdentityRole] = {}
    for path in sorted(head_dir.glob("*.png")):
        base_name = path.stem
        mapping = stage_index.get(base_name)
        if mapping is None:
            raise ValueError(f"approved head has no bible stage mapping: {path}")
        role_id, stage_id = mapping
        role = roles[role_id]
        stage = role["stages"][stage_id]
        discovered[base_name] = IdentityRole(
            base_name=base_name,
            role_id=role_id,
            display_name=str(role.get("display_name") or role_id),
            identity_dna=str(role.get("identity_dna") or ""),
            costume=str(role.get("costume") or ""),
            stage_label=str(stage.get("label") or stage_id),
            stage_prompt=str(stage.get("prompt") or ""),
            head_path=path.resolve(),
            stage_id=stage_id,
        )
    if not discovered:
        raise ValueError(f"no approved PNG heads found in {head_dir}")
    return discovered


def _candidate_rows(
    roles: Mapping[str, IdentityRole],
    *,
    candidates: int,
    prompt_builder: Any,
    reference_builder: Any,
    size: str,
    negative_prompt: str,
    provider: str,
    model: str,
) -> list[dict[str, str]]:
    if candidates < 1:
        raise ValueError("candidates must be positive")
    rows: list[dict[str, str]] = []
    for role_index, base_name in enumerate(sorted(roles), 1):
        role = roles[base_name]
        references = reference_builder(role)
        prompt = prompt_builder(role)
        for candidate_index in range(1, candidates + 1):
            rows.append(
                {
                    "name": (
                        f"{role_index:03d}_{base_name}__c"
                        f"{candidate_index:02d}"
                    ),
                    "base_name": base_name,
                    "variant": f"c{candidate_index:02d}",
                    "prompt": prompt,
                    "size": size,
                    "negative_prompt": negative_prompt,
                    "ref_image": references[0].as_posix(),
                    "ref_images_json": json.dumps(
                        [path.as_posix() for path in references],
                        ensure_ascii=False,
                    ),
                    "provider": provider,
                    "model": model,
                }
            )
    return rows


def build_bust_rows(
    roles: Mapping[str, IdentityRole],
    *,
    candidates: int = 3,
    provider: str = "new-api-image",
    model: str = "gpt-image-2.6-flare",
) -> list[dict[str, str]]:
    def prompt(role: IdentityRole) -> str:
        return " ".join(
            [
                (
                    f"Ming historical three-quarter upper-body identity "
                    f"anchor of {role.display_name}."
                ),
                (
                    "Use [image1] as the exact same existing character "
                    "artwork. Extend the image downward into a head-through-"
                    "waist upper-body portrait."
                ),
                (
                    "Keep every facial feature, eye placement, eyebrow, nose, "
                    "mouth, moustache, facial-hair shape, cap, costume colors, "
                    "line weight and flat-gouache style unchanged. Do not "
                    "redesign or reinterpret the face."
                ),
                (
                    "One person only, full head unobscured, large readable "
                    "face, plain neutral grey background, no text."
                ),
            ]
        )

    return _candidate_rows(
        roles,
        candidates=candidates,
        prompt_builder=prompt,
        reference_builder=lambda role: [role.head_path],
        size="1312*736",
        negative_prompt=BUST_NEGATIVE,
        provider=provider,
        model=model,
    )


def select_anchor_records(
    records: Sequence[Mapping[str, Any]],
    *,
    min_similarity: float = HEAD_ANCHOR_SIMILARITY_FLOOR,
    min_margin: float = HEAD_ANCHOR_MARGIN_FLOOR,
) -> dict[str, dict[str, Any]]:
    selected: dict[str, dict[str, Any]] = {}
    for raw_record in records:
        record = dict(raw_record)
        base_name = str(record.get("base_name") or "").strip()
        identity = record.get("identity")
        if not base_name or not isinstance(identity, Mapping):
            continue
        similarity = record.get("identity_similarity")
        margin = record.get("identity_margin")
        if (
            identity.get("best_role") != base_name
            or not bool(identity.get("accepted"))
            or not isinstance(similarity, (int, float))
            or not isinstance(margin, (int, float))
            or float(similarity) < min_similarity
            or float(margin) < min_margin
        ):
            continue
        previous = selected.get(base_name)
        if previous is None or float(similarity) > float(
            previous["identity_similarity"]
        ):
            selected[base_name] = record
    return selected


def build_figure_rows(
    roles: Mapping[str, IdentityRole],
    *,
    anchors: Mapping[str, Path],
    candidates: int = 3,
    provider: str = "new-api-image",
    model: str = "gpt-image-2.6-flare",
) -> list[dict[str, str]]:
    missing = sorted(set(roles) - set(anchors))
    if missing:
        raise ValueError(
            "missing verified upper-body anchors: " + ", ".join(missing)
        )

    def references(role: IdentityRole) -> list[Path]:
        return [
            role.head_path,
            Path(anchors[role.base_name]).resolve(),
        ]

    def prompt(role: IdentityRole) -> str:
        return " ".join(
            [
                f"Ming historical full-body 2D figure: {role.display_name}.",
                (
                    "Use [image1] as the approved identity head and [image2] "
                    "as the same-person verified upper-body anchor. Treat both "
                    "references as exact existing character artwork and extend "
                    "the figure downward into a complete head-to-boots body."
                ),
                (
                    "Keep every facial feature, eye placement, eyebrow, nose, "
                    "mouth, moustache, facial-hair shape, cap, costume colors, "
                    "line weight and flat-gouache style unchanged. Do not "
                    "redesign or reinterpret the face."
                ),
                (
                    "One person only, front three-quarter, complete "
                    "head-to-boots figure, both feet visible. Adult caricature "
                    "around six-and-a-half to seven heads tall. Keep the face "
                    "unobscured and at least one eighth of total height."
                ),
                (
                    "Ink-cel tapered lines, flat-gouache 609 palette, plain "
                    "neutral grey background, no scene geometry, no text."
                ),
            ]
        )

    return _candidate_rows(
        roles,
        candidates=candidates,
        prompt_builder=prompt,
        reference_builder=references,
        size="736*1312",
        negative_prompt=FIGURE_NEGATIVE,
        provider=provider,
        model=model,
    )


def write_manifest(path: Path, rows: Sequence[Mapping[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "name",
        "base_name",
        "variant",
        "prompt",
        "size",
        "negative_prompt",
        "ref_image",
        "ref_images_json",
        "provider",
        "model",
    ]
    temporary = path.with_name(f".{path.name}.{os.getpid()}.part")
    try:
        with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Plan approved-head to verified-upper-body to full-body generation."
        )
    )
    parser.add_argument("--bible", type=Path, required=True)
    parser.add_argument("--heads-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--candidates", type=int, default=3)
    parser.add_argument("--provider", default="new-api-image")
    parser.add_argument("--model", default="gpt-image-2.6-flare")
    parser.add_argument("--anchors-dir", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    bible = json.loads(args.bible.read_text(encoding="utf-8-sig"))
    roles = discover_identity_roles(bible, args.heads_dir)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    bust_rows = build_bust_rows(
        roles,
        candidates=args.candidates,
        provider=args.provider,
        model=args.model,
    )
    write_manifest(args.output_dir / "bust_candidates.csv", bust_rows)
    result: dict[str, Any] = {
        "schema_version": 1,
        "role_count": len(roles),
        "bust_candidate_count": len(bust_rows),
        "bust_manifest": str(args.output_dir / "bust_candidates.csv"),
    }
    if args.anchors_dir is not None:
        anchors = {
            base_name: args.anchors_dir / f"{base_name}.png"
            for base_name in roles
        }
        missing = sorted(
            base_name
            for base_name, path in anchors.items()
            if not path.is_file()
        )
        if missing:
            raise ValueError(
                "verified upper-body anchors are missing: " + ", ".join(missing)
            )
        figure_rows = build_figure_rows(
            roles,
            anchors=anchors,
            candidates=args.candidates,
            provider=args.provider,
            model=args.model,
        )
        write_manifest(args.output_dir / "figure_candidates.csv", figure_rows)
        result["figure_candidate_count"] = len(figure_rows)
        result["figure_manifest"] = str(
            args.output_dir / "figure_candidates.csv"
        )
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
