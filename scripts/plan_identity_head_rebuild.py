from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any, Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = (
    ROOT / "productions" / "609_quality_v3" / "identity_rebuild"
)
STYLE_HEAD_DIR = ROOT / "assets" / "character_heads"
STYLE_HEAD_FILES = {
    "yan_song": "yan_song_elder.png",
    "zhang_cong": "zhang_cong_elder.png",
    "jiajing": "jiajing_prime.png",
    "xia_yan": "xia_yan_elder.png",
    "zeng_xian": "zeng_xian_prime.png",
    "lu_bing": "lu_bing_prime.png",
    "chou_luan": "chou_luan_prime.png",
    "yan_shifan": "yan_shifan_prime.png",
}
DEFAULT_REBUILD_ROLES = (
    "yan_song",
    "zhang_cong",
    "jiajing",
    "xia_yan",
    "zeng_xian",
    "lu_bing",
)
NEGATIVE_SUFFIX = (
    "multiple people, duplicate faces, collage, text, watermark, logo, "
    "modern clothing, photorealistic"
)
ROLE_SPECS: dict[str, dict[str, str]] = {
    "yan_song": {
        "prompt": (
            "Ming historical 2D animation identity bust portrait. Use [image1] "
            "only for the historical anatomy of Yan Song: extremely long gaunt "
            "face, hollow temples, narrow pointed jaw, high thin brows, long "
            "narrow calculating eyes, long straight nose, thin downturned mouth, "
            "sparse long grey moustache and stringy grey beard, pale yellowed "
            "skin, high black-and-gold ceremonial cap, cinnabar-red "
            "grand-secretary robe. Centered front bust, one person, plain dark "
            "neutral background. Ink-cel tapered lines and flat gouache, adult "
            "caricature, no text."
        ),
        "negative": (
            "young, round face, broad jaw, thick brows, heavy beard, "
            "yellow robe, armor"
        ),
        "source": "character_refs/yan_song_portrait.jpg",
        "reference": "character_refs/yan_song_headref.jpg",
    },
    "zhang_cong": {
        "prompt": (
            "Ming historical 2D animation identity bust portrait. Use [image1] "
            "only for Zhang Cong historical facial anatomy: high broad forehead, "
            "long face but compact square chin, thick straight brows, wider-set "
            "narrow eyes, full cheekbones, straight medium nose, thin firm mouth, "
            "short neat grey moustache, no long beard, black gauze cap and "
            "deep-blue senior-official robe. Centered front bust, one person, "
            "plain dark neutral background. Ink-cel tapered lines and flat "
            "gouache, adult caricature, no text."
        ),
        "negative": (
            "gaunt cheeks, pointed chin, long beard, red robe, "
            "imperial robe, armor"
        ),
        "source": "character_refs/zhang_cong_portrait.jpg",
        "reference": "character_refs/zhang_cong_headref.jpg",
    },
    "jiajing": {
        "prompt": (
            "Ming historical 2D animation identity bust portrait. Use [image1] "
            "only for Emperor Jiajing's historical facial anatomy: narrow oval "
            "face, high forehead, softly tapered lower face, level narrow eyes, "
            "straight medium nose, thin moustache and short pointed goatee, "
            "remote reserved gaze, formal black imperial cap and "
            "imperial-yellow robe with dark trim. Centered front bust, one "
            "person, plain dark neutral background. Ink-cel tapered lines and "
            "flat gouache, adult caricature, no text."
        ),
        "negative": (
            "square jaw, thick brows, full beard, official robe, armor"
        ),
        "source": "character_refs/jiajing_portrait.jpg",
        "reference": "character_refs/jiajing_headref.jpg",
    },
    "xia_yan": {
        "prompt": (
            "Ming historical 2D animation identity bust portrait of Xia Yan. "
            "Distinctive face: long rectangular face with pronounced cheekbones "
            "and a square chin, thick iron-grey brows, deep-set direct eyes, "
            "large straight nose with a slightly broad tip, full short grey "
            "beard, rigid upright neck, black gauze cap and dark-red "
            "grand-secretary robe. Centered front bust, one person, plain dark "
            "neutral background. Ink-cel tapered lines and flat gouache, adult "
            "caricature, no text."
        ),
        "negative": (
            "hollow temples, pointed chin, narrow slanted eyes, "
            "thin moustache, blue robe, imperial robe"
        ),
        "reference": "",
    },
    "zeng_xian": {
        "prompt": (
            "Ming historical 2D animation identity bust portrait of Zeng Xian. "
            "Distinctive face: lean diamond-shaped face, high sharp cheekbones, "
            "wide-set narrow eyes, straight thin brows, straight narrow nose, "
            "tightly closed mouth, short cropped black moustache and compact "
            "goatee, sun-weathered tan skin, black gauze cap and dark-blue "
            "official-military robe with plain leather belt. Centered front "
            "bust, one person, plain dark neutral background. Ink-cel tapered "
            "lines and flat gouache, adult caricature, no text."
        ),
        "negative": (
            "broad square face, heavy brows, small eyes, thick moustache, "
            "brocade, imperial robe, red robe"
        ),
        "reference": "",
    },
    "lu_bing": {
        "prompt": (
            "Ming historical 2D animation identity bust portrait of Lu Bing. "
            "Distinctive face: broad square face, wide heavy jaw, flat wide "
            "cheekbones, thick horizontal brows, deep-set small watchful eyes, "
            "broad flat nose, thick drooping black moustache, clean shaven chin, "
            "disciplined dangerous expression, black embroidered Jinyiwei guard "
            "cap and dark brocade uniform with narrow metal belt. Centered front "
            "bust, one person, plain dark neutral background. Ink-cel tapered "
            "lines and flat gouache, adult caricature, no text."
        ),
        "negative": (
            "lean diamond face, sharp cheekbones, narrow eyes, long beard, "
            "official robe, imperial robe"
        ),
        "reference": "",
    },
    "chou_luan": {
        "prompt": (
            "Ming historical 2D animation identity bust portrait of Chou Luan. "
            "Redesign the facial identity rather than copying the reference face: "
            "tall lean hard-edged face, long rectangular skull, angular broad "
            "cheekbones, stern high brow, wide-set small unyielding eyes, long "
            "straight nose, thin clipped black moustache and clean shaven chin, "
            "rigid neck, black gauze cap and dark-red military official robe "
            "with a broad leather belt. Centered front bust, one person, plain "
            "dark neutral background. Ink-cel tapered lines and flat gouache, "
            "adult caricature, no text."
        ),
        "negative": (
            "round fleshy face, obese neck, goatee, blind eye, gold robe, "
            "Jinyiwei brocade"
        ),
        "reference": "",
    },
    "yan_shifan": {
        "prompt": (
            "Ming historical 2D animation identity bust portrait of Yan Shifan. "
            "Redesign the facial identity rather than copying the reference face: "
            "extremely broad corpulent round face, short thick neck, heavy fleshy "
            "cheeks, one clouded blind eye and one narrow cunning eye, short thick "
            "brows, broad flat nose, small hard mouth, sparse black moustache, "
            "black gauze cap and dark gold-trimmed robe with a jade belt. Centered "
            "front bust, one person, plain dark neutral background. Ink-cel "
            "tapered lines and flat gouache, adult caricature, no text."
        ),
        "negative": (
            "lean angular face, long face, long nose, symmetrical clear eyes, "
            "red official robe, imperial yellow robe, armor"
        ),
        "reference": "",
    },
}


def _manifest_reference(relative: str) -> str:
    if not relative:
        return ""
    path = ROOT / relative
    if not path.is_file():
        raise FileNotFoundError(f"historical reference is missing: {path}")
    return str(path.resolve())


def write_plan(
    output_dir: Path,
    *,
    count: int = 4,
    roles: Sequence[str] | None = None,
    provider: str = "new-api-muse",
    model: str = "",
    size: str = "16*9",
) -> dict[str, Any]:
    if count < 1:
        raise ValueError("count must be positive")
    selected_roles = tuple(roles) if roles else DEFAULT_REBUILD_ROLES
    unknown_roles = [role_id for role_id in selected_roles if role_id not in ROLE_SPECS]
    if unknown_roles:
        raise ValueError(
            "unknown identity rebuild roles: " + ", ".join(unknown_roles)
        )
    if not selected_roles:
        raise ValueError("at least one identity rebuild role is required")
    output_dir.mkdir(parents=True, exist_ok=True)
    fields = [
        "name",
        "prompt",
        "size",
        "negative_prompt",
        "ref_image",
        "ref_images_json",
        "provider",
        "model",
    ]
    rows: list[dict[str, str]] = []
    sources: dict[str, dict[str, Any]] = {}
    for role_id in selected_roles:
        spec = ROLE_SPECS[role_id]
        historical_reference = _manifest_reference(spec["reference"])
        style_reference = _manifest_reference(
            str((STYLE_HEAD_DIR / STYLE_HEAD_FILES[role_id]).relative_to(ROOT))
        )
        reference_paths = (
            [historical_reference, style_reference]
            if historical_reference
            else [style_reference]
        )
        style_image_index = 2 if historical_reference else 1
        prompt = (
            spec["prompt"].rstrip()
            + f" Use [image{style_image_index}] only for the established 609 "
            "ink-cel line weight, flat-gouache texture, restrained palette, "
            "and bust composition; do not copy its facial identity."
        )
        sources[role_id] = {
            "historical_source": spec.get("source") or None,
            "reference_crop": spec["reference"] or None,
            "style_reference": style_reference,
            "provider": provider,
            "model": model or None,
            "mode": (
                "historical_reference"
                if historical_reference
                else "imaginative_distinctive_design"
            ),
        }
        for index in range(1, count + 1):
            rows.append(
                {
                    "name": f"{role_id}_c{index:02d}",
                    "prompt": prompt,
                    "size": size,
                    "negative_prompt": (
                        spec["negative"] + ", " + NEGATIVE_SUFFIX
                    ),
                    "ref_image": reference_paths[0],
                    "ref_images_json": json.dumps(reference_paths),
                    "provider": provider,
                    "model": model,
                }
            )
    manifest = output_dir / "heads_manifest.csv"
    with manifest.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    (output_dir / "sources.json").write_text(
        json.dumps(sources, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {
        "output_dir": str(output_dir),
        "manifest": str(manifest),
        "roles": len(selected_roles),
        "candidates": len(rows),
        "count_per_role": count,
        "sources": sources,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Plan six differentiated canonical identity-head candidates."
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--count", type=int, default=4)
    parser.add_argument("--role", action="append")
    parser.add_argument("--provider", default="new-api-muse")
    parser.add_argument("--model", default="")
    parser.add_argument("--size", default="16*9")
    args = parser.parse_args()
    print(
        json.dumps(
            write_plan(
                args.output_dir,
                count=args.count,
                roles=tuple(args.role) if args.role else None,
                provider=args.provider,
                model=args.model,
                size=args.size,
            ),
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
