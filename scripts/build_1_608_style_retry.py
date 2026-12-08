from __future__ import annotations

import argparse
import csv
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
BIBLE = ROOT / "character_refs" / "_character_bible_1_608.json"
SOURCE_MASTERS = (
    ROOT / "productions" / "609_style_heads_1_608_20261207" / "masters_1344x768"
)
APPROVED_DIR = (
    ROOT / "productions" / "609_style_heads_1_608_pilot_20261207" / "selected"
)
FIRST_ROUND_AUDIT = (
    ROOT
    / "productions"
    / "609_style_heads_1_608_pilot_20261207"
    / "reports"
    / "pilot_audit.json"
)
STYLE_BOARD = ROOT / "assets" / "style" / "609_final_style_board_no_face.png"
DEFAULT_OUTPUT = ROOT / "productions" / "609_style_heads_1_608_retry_20261207"
DEFAULT_ROUND3_OUTPUT = (
    ROOT / "productions" / "609_style_heads_1_608_round3_20261207"
)
DEFAULT_ROUND4_OUTPUT = (
    ROOT / "productions" / "609_style_heads_1_608_round4_20261207"
)
DEFAULT_ROUND5_OUTPUT = (
    ROOT / "productions" / "609_style_heads_1_608_round5_20261207"
)
DEFAULT_ROUND6_OUTPUT = (
    ROOT / "productions" / "609_style_heads_1_608_round6_20261207"
)
NEGATIVE_PREFIX = "\nNegative constraints (never render these): "
NEGATIVE_PROMPT = (
    "generic shared handsome face, same template face, different person, copied "
    "style-board face, extra people, duplicate faces, collage, text, watermark, "
    "logo, 3D render, photorealistic, plastic skin, modern anime, chibi, "
    "gradients, airbrush, pores, individual hair strands, fabric weave, "
    "microtexture, glossy highlights, cinematic lighting, depth of field, "
    "scenery, props, cropped face"
)
TARGETS = (
    {
        "role_id": "zhu_yuanzhang",
        "stage_id": "monk",
        "unique_structure": (
            "very lean shaved-head ascetic face with long hollow cheeks, high "
            "temples, broad flat nose, prominent heavy lower jaw, severe narrow "
            "eyes and no facial hair"
        ),
        "conflict_bases": (),
        "stage_anchor": (
            "early 20s and clean-shaven; stage difference from the emperor form "
            "comes from age, shaved head, gaunt cheeks and monk robe"
        ),
    },
    {
        "role_id": "zhu_yuanzhang",
        "stage_id": "emperor",
        "unique_structure": (
            "gaunt long imperial face with high cheekbones, heavy lower jaw, "
            "broad flat nose, hooded narrow eyes and sparse chin beard rather "
            "than a full generic imperial beard"
        ),
        "conflict_bases": (
            "zhu_di_emperor",
            "zhang_fu_prime",
            "zhang_jing_prime",
        ),
        "stage_anchor": (
            "the same Zhu Yuanzhang identity aged into his early 40s; preserve "
            "the monk-stage high temples and heavy lower jaw"
        ),
    },
    {
        "role_id": "zhu_di",
        "stage_id": "emperor",
        "unique_structure": (
            "broad square lower face, short strong chin, thick straight brow "
            "ridge, wide-set piercing eyes, shorter broad nose and dense full "
            "beard; never a long gaunt face"
        ),
        "conflict_bases": (
            "zhu_yuanzhang_emperor",
            "zhang_fu_prime",
            "zhang_jing_prime",
        ),
        "stage_anchor": "early 40s with sovereign severity and a compact heavy silhouette",
    },
    {
        "role_id": "zhu_zhanji",
        "stage_id": "prince",
        "unique_structure": (
            "youthful square face with wide cheekbones, blunt chin, thick "
            "straight eyebrows, short broad nose and only a faint moustache"
        ),
        "conflict_bases": (
            "tang_yin_prime",
            "wang_shouren_general",
        ),
        "stage_anchor": "late teens, alert and unweathered, clearly younger than every mature bearded role",
    },
    {
        "role_id": "yu_qian",
        "stage_id": "prime",
        "unique_structure": (
            "tall forehead above a narrow vertical face, straight nose, hollow "
            "cheeks, thin straight mouth and sparse chin beard; angular and "
            "austere rather than broad or martial"
        ),
        "conflict_bases": (
            "wang_shouren_philosopher",
            "tang_yin_prime",
        ),
        "stage_anchor": "late 40s, unbending defensive minister, controlled and unsmiling",
    },
    {
        "role_id": "zhang_fu",
        "stage_id": "prime",
        "unique_structure": (
            "broad wedge face with a heavy armored neck, wide short nose, strong "
            "square jaw, clipped moustache and short dense beard; martial bulk, "
            "not a narrow scholar"
        ),
        "conflict_bases": (
            "zhu_yuanzhang_emperor",
            "zhu_di_emperor",
            "wang_shouren_general",
            "wang_shouren_philosopher",
            "zhang_jing_prime",
        ),
        "stage_anchor": "mid 40s, veteran marshal with a compact powerful head and ceremonial armor",
    },
    {
        "role_id": "wang_shouren",
        "stage_id": "general",
        "unique_structure": (
            "domed forehead over an oval face with wide calm eyes, broad soft "
            "nose, pointed chin, thin moustache and narrow goatee; an alert "
            "scholar-strategist rather than a severe aristocrat"
        ),
        "conflict_bases": (
            "zhang_fu_prime",
            "zhang_jing_prime",
            "wang_shouren_philosopher",
        ),
        "stage_anchor": "late 40s in light field armor, firm but analytical gaze",
    },
    {
        "role_id": "wang_shouren",
        "stage_id": "philosopher",
        "unique_structure": (
            "the same domed forehead, broad soft nose and pointed Wang Shouren "
            "chin, with clearer rounded cheeks, thinner beard and serene rather "
            "than martial eyes"
        ),
        "conflict_bases": (
            "yu_qian_prime",
            "zhang_fu_prime",
            "zhang_jing_prime",
            "wang_shouren_general",
        ),
        "stage_anchor": "mid 30s, travel-worn philosopher robe, serene penetrating gaze",
    },
    {
        "role_id": "zhang_jing",
        "stage_id": "prime",
        "unique_structure": (
            "weathered rectangular face with very deep-set eyes, heavy cheekbones, "
            "longer nose, gaunt cheeks, grey-streaked moustache and older "
            "sun-lined severity; not a broad martial face"
        ),
        "conflict_bases": (
            "zhu_yuanzhang_emperor",
            "zhu_di_emperor",
            "zhang_fu_prime",
            "wang_shouren_general",
            "wang_shouren_philosopher",
        ),
        "stage_anchor": "late 50s, provincial governor, visible weathering and grey in the moustache",
    },
    {
        "role_id": "tang_yin",
        "stage_id": "prime",
        "unique_structure": (
            "refined heart-shaped face with high rounded forehead, almond eyes, "
            "soft narrow jaw, long philtrum and thin downturned moustache; a "
            "sensitive literati face, not a hard commander or emperor"
        ),
        "conflict_bases": (
            "zhu_zhanji_prince",
            "wang_shouren_general",
            "wang_shouren_philosopher",
        ),
        "stage_anchor": "early 30s, proud melancholy gaze, elegant scholar dress",
    },
)
ROUND3_TARGETS = (
    {
        "role_id": "zhang_fu",
        "stage_id": "prime",
        "unique_structure": (
            "broad low rectangular face, flat wide cheekbones, small deep-set "
            "eyes, wide humped nose and short heavy jaw; use a clipped moustache "
            "and very short dense beard, never a long imperial beard"
        ),
        "conflict_bases": (
            "zhu_di_emperor",
            "zhu_yuanzhang_emperor",
            "zhang_jing_prime",
        ),
        "stage_anchor": (
            "mid 40s veteran marshal; keep a compact powerful head and clearly "
            "heavier armored neck"
        ),
    },
    {
        "role_id": "yu_qian",
        "stage_id": "prime",
        "unique_structure": (
            "very tall forehead above a narrow tapering jaw, straight thin nose, "
            "sharply hollow cheeks, thin straight mouth and sparse narrow goatee; "
            "clearly narrower and less imperial than the Zhu faces"
        ),
        "conflict_bases": (
            "zhu_yuanzhang_emperor",
            "zhang_fu_prime",
            "wang_shouren_philosopher",
        ),
        "stage_anchor": (
            "late 40s defensive minister with ascetic bearing and an unwavering "
            "straight gaze"
        ),
    },
)
ROUND4_TARGETS = (
    {
        "role_id": "zhang_jing",
        "stage_id": "prime",
        "unique_structure": (
            "extremely narrow weathered rectangular face, sunken cheeks, long "
            "straight narrow nose, small deep-set eyes and a grey-streaked "
            "moustache with no heavy imperial jaw or broad high-temple mass"
        ),
        "conflict_bases": (
            "zhu_yuanzhang_emperor",
            "zhu_di_emperor",
            "zhang_fu_prime",
            "wang_shouren_general",
        ),
        "stage_anchor": (
            "late 50s provincial governor, visibly older and more sun-lined than "
            "every other mature role"
        ),
    },
)
ROUND5_TARGETS = (
    {
        "role_id": "zhang_fu",
        "stage_id": "prime",
        "unique_structure": (
            "short broad trapezoid face with a compact wide forehead, massive "
            "flat cheekbones, small hooded eyes, broad crushed nose, thick square "
            "jaw and heavy jowls; the face is deliberately short, never long, "
            "with a clipped moustache and compact square beard"
        ),
        "conflict_bases": (
            "zhu_di_emperor",
            "zhu_yuanzhang_emperor",
            "zhang_jing_prime",
        ),
        "stage_anchor": (
            "mid 40s veteran marshal; powerful compact head, armored neck and "
            "ceremonial helmet silhouette"
        ),
    },
)
ROUND6_TARGETS = (
    {
        "role_id": "zhang_fu",
        "stage_id": "prime",
        "unique_structure": (
            "keep the same Zhang Fu person, eye spacing, nose shape and ear "
            "placement; use only a controlled differential deformation that "
            "compresses face height by roughly fifteen percent and widens the "
            "lower jaw moderately, with a compact moustache and short beard"
        ),
        "conflict_bases": (
            "zhu_di_emperor",
            "zhu_yuanzhang_emperor",
        ),
        "stage_anchor": (
            "mid 40s veteran marshal, still recognizable as the same man and "
            "clearly heavier through the armored neck and shoulders"
        ),
    },
)
VARIANTS = (
    {
        "variant": "geometry",
        "model": "gpt-image-2.6-sunburst",
        "instruction": (
            "Exaggerate the unique bone structure by one controlled step and use "
            "5-7 large graphic masses; keep the person recognizable."
        ),
    },
    {
        "variant": "balanced",
        "model": "gpt-image-2.6-flare",
        "instruction": (
            "Preserve exact geometry while enforcing differences through face "
            "length, jaw width, brow ridge, nose shape and beard silhouette."
        ),
    },
    {
        "variant": "stylized",
        "model": "gpt-image-2.6",
        "instruction": (
            "Prioritize exact identity; simplify the surface only and never "
            "genericize the face into a shared handsome template."
        ),
    },
)
CONFLICT_DESCRIPTIONS = {
    "zhu_yuanzhang_emperor": "Zhu Yuanzhang's gaunt long imperial face",
    "zhu_di_emperor": "Zhu Di's broad square dense-bearded face",
    "zhu_zhanji_prince": "Zhu Zhanji's youthful square prince face",
    "yu_qian_prime": "Yu Qian's narrow ascetic high-forehead face",
    "zhang_fu_prime": "Zhang Fu's broad wedge-shaped armored face",
    "wang_shouren_general": "Wang Shouren's domed oval strategist face",
    "wang_shouren_philosopher": "Wang Shouren's domed oval serene scholar face",
    "zhang_jing_prime": "Zhang Jing's weathered rectangular older face",
    "tang_yin_prime": "Tang Yin's refined heart-shaped literati face",
}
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
    "stage_label",
    "variant",
    "source_reference",
    "approved_reference",
    "style_reference",
    "conflict_bases",
    "unique_structure",
)


def _conflict_text(conflict_bases: Sequence[str]) -> str:
    descriptions = [
        CONFLICT_DESCRIPTIONS.get(base, base)
        for base in conflict_bases
    ]
    if not descriptions:
        return "no unrelated face template; preserve the stage-specific identity"
    return "; ".join(descriptions)


def _build_plan(
    targets: Sequence[Mapping[str, Any]],
    *,
    round_number: int,
) -> dict[str, Any]:
    bible = json.loads(BIBLE.read_text(encoding="utf-8"))
    roles = bible.get("roles")
    if not isinstance(roles, Mapping):
        raise ValueError("1-608 bible has no roles")
    rows: list[dict[str, str]] = []
    subjects: list[dict[str, Any]] = []
    for target in targets:
        role_id = str(target["role_id"])
        stage_id = str(target["stage_id"])
        role = roles.get(role_id)
        if not isinstance(role, Mapping):
            raise ValueError(f"missing role in bible: {role_id}")
        stages = role.get("stages")
        if not isinstance(stages, Mapping) or not isinstance(
            stages.get(stage_id), Mapping
        ):
            raise ValueError(f"missing stage in bible: {role_id}_{stage_id}")
        stage = stages[stage_id]
        base = f"{role_id}_{stage_id}"
        identity_reference = SOURCE_MASTERS / f"{base}.png"
        approved_reference = APPROVED_DIR / f"{base}.png"
        for path in (identity_reference, approved_reference, STYLE_BOARD):
            if not path.is_file():
                raise ValueError(f"retry reference is missing: {path}")
        conflict_bases = list(target["conflict_bases"])
        separation_lock = _conflict_text(conflict_bases)
        subject = {
            "base_name": base,
            "role_id": role_id,
            "display_name": str(role.get("display_name") or role_id),
            "first_episode": int(role.get("first_episode") or 0),
            "stage_id": stage_id,
            "stage_label": str(stage.get("label") or stage_id),
            "identity_dna": str(role.get("identity_dna") or ""),
            "costume": str(role.get("costume") or ""),
            "stage_prompt": str(stage.get("prompt") or ""),
            "identity_reference": str(identity_reference.resolve()),
            "approved_reference": str(approved_reference.resolve()),
            "style_reference": str(STYLE_BOARD.resolve()),
            "unique_structure": str(target["unique_structure"]),
            "stage_anchor": str(target["stage_anchor"]),
            "conflict_bases": conflict_bases,
            "conflict_text": separation_lock,
        }
        subjects.append(subject)
        for variant in VARIANTS:
            style_contract = (
                "Create a corrected 609-style character bust, not a new person. "
                "[image1] is the canonical original identity and stage geometry. "
                "[image2] is the approved same-person 609 treatment and must "
                "anchor identity and stage continuity. [image3] supplies only "
                "hand-inked flat style; never copy its masked face. "
                "Unique structure lock: "
                f"{subject['unique_structure']}. "
                f"Stage continuity lock: {subject['stage_anchor']}. "
                "Identity separation lock: do not resemble "
                f"{subject['conflict_text']}; the unique structure must remain "
                "visible at a glance. "
                "Render one centered frontal bust with full face unobscured, "
                "flat opaque gouache, 6-9 large color masses, one hard shade per "
                "surface, bold tapered black-brown contours, sparse facial lines, "
                "subtle dry-brush grain and a flat dark charcoal background. "
                f"{variant['instruction']} "
                f"Subject: {subject['display_name']} / {role_id}, stage "
                f"{subject['stage_label']}. Costume: {subject['costume']}. "
                f"Stage detail: {subject['stage_prompt']}."
            )
            if (
                len(style_contract)
                + len(NEGATIVE_PROMPT)
                + len(NEGATIVE_PREFIX)
                > 1600
            ):
                available = 1600 - len(NEGATIVE_PROMPT) - len(NEGATIVE_PREFIX)
                style_contract = style_contract[:available].rsplit(" ", 1)[0]
            references = [
                subject["identity_reference"],
                subject["approved_reference"],
                subject["style_reference"],
            ]
            rows.append(
                {
                    "name": f"{base}__{variant['variant']}",
                    "base_name": base,
                    "prompt": style_contract,
                    "size": "1792*1024",
                    "negative_prompt": NEGATIVE_PROMPT,
                    "ref_image": references[0],
                    "ref_images_json": json.dumps(references, ensure_ascii=False),
                    "provider": "new-api-image",
                    "model": str(variant["model"]),
                    "role_id": role_id,
                    "display_name": subject["display_name"],
                    "first_episode": str(subject["first_episode"]),
                    "stage_id": stage_id,
                    "stage_label": subject["stage_label"],
                    "variant": str(variant["variant"]),
                    "source_reference": references[0],
                    "approved_reference": references[1],
                    "style_reference": references[2],
                    "conflict_bases": json.dumps(conflict_bases),
                    "unique_structure": subject["unique_structure"],
                }
            )
        subject["prompt"] = next(
            row["prompt"] for row in rows if row["base_name"] == base
        )
    audit = json.loads(FIRST_ROUND_AUDIT.read_text(encoding="utf-8"))
    best = audit.get("selection", {}).get("best_infeasible") or {}
    return {
        "schema_version": 1,
        "round": round_number,
        "row_count": len(rows),
        "subjects": subjects,
        "variants": [dict(item) for item in VARIANTS],
        "style_board": str(STYLE_BOARD.resolve()),
        "source_masters": str(SOURCE_MASTERS.resolve()),
        "approved_positive_root": str(APPROVED_DIR.resolve()),
        "first_round_status": audit.get("status"),
        "conflict_evidence": best.get("cross_pairs", []),
        "rows": rows,
    }


def build_retry_plan() -> dict[str, Any]:
    return _build_plan(TARGETS, round_number=2)


def build_round3_plan() -> dict[str, Any]:
    return _build_plan(ROUND3_TARGETS, round_number=3)


def build_round4_plan() -> dict[str, Any]:
    return _build_plan(ROUND4_TARGETS, round_number=4)


def build_round5_plan() -> dict[str, Any]:
    return _build_plan(ROUND5_TARGETS, round_number=5)


def build_round6_plan() -> dict[str, Any]:
    return _build_plan(ROUND6_TARGETS, round_number=6)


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


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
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
            writer.writerows(rows)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def write_retry_outputs(
    plan: Mapping[str, Any],
    output_root: Path,
) -> dict[str, Any]:
    rows = plan.get("rows")
    if not isinstance(rows, list):
        raise ValueError("retry plan has no rows")
    output_root.mkdir(parents=True, exist_ok=True)
    manifest = output_root / "manifests" / f"retry_{len(rows)}.csv"
    _write_csv(manifest, rows)
    for variant in ("geometry", "balanced", "stylized"):
        _write_csv(
            output_root / "manifests" / f"retry_{variant}.csv",
            [row for row in rows if row.get("variant") == variant],
        )
    _atomic_text(
        output_root / "plan.json",
        json.dumps(plan, ensure_ascii=False, indent=2) + "\n",
    )
    return {
        "schema_version": 1,
        "row_count": len(rows),
        "manifest": str(manifest),
        "output_root": str(output_root),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the targeted retry for the 10-role 1-608 pilot."
    )
    parser.add_argument("--round", type=int, choices=(2, 3, 4, 5, 6), default=2)
    parser.add_argument("--output-root", type=Path)
    args = parser.parse_args(argv)
    try:
        plan = (
            build_round6_plan()
            if args.round == 6
            else build_round5_plan()
            if args.round == 5
            else build_round4_plan()
            if args.round == 4
            else build_round3_plan()
            if args.round == 3
            else build_retry_plan()
        )
        output_root = args.output_root or (
            DEFAULT_ROUND6_OUTPUT
            if args.round == 6
            else DEFAULT_ROUND5_OUTPUT
            if args.round == 5
            else DEFAULT_ROUND4_OUTPUT
            if args.round == 4
            else DEFAULT_ROUND3_OUTPUT
            if args.round == 3
            else DEFAULT_OUTPUT
        )
        report = write_retry_outputs(plan, output_root)
    except Exception as error:
        print(f"error: {error}")
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
