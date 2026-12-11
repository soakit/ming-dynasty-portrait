from __future__ import annotations

import csv
import html
import json
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "productions" / "pending_head_generation_20261210"
POOL = RUN / "manifests" / "all_candidate_pool.csv"
STAGES_PER_PAGE = 10
CANVAS_WIDTH = 1792
PAGE_HEIGHT = 1580
MARGIN = 20
LABEL_HEIGHT = 38
CELL_HEADER_HEIGHT = 22
GAP = 4

LIBRARIES = {
    "609_882": {
        "plan": ROOT
        / "productions"
        / "609_pending_head_candidates_20261210"
        / "plan.json",
        "review": ROOT
        / "productions"
        / "609_pending_head_candidates_20261210"
        / "review",
    },
    "1_608": {
        "plan": ROOT
        / "productions"
        / "1_608_pending_head_candidates_20261210"
        / "plan.json",
        "review": ROOT
        / "productions"
        / "1_608_pending_head_candidates_20261210"
        / "review",
    },
}

VARIANT_ORDER = {"geometry": 0, "balanced": 1, "stylized": 2}
VARIANT_LABEL = {"geometry": "G", "balanced": "B", "stylized": "S"}


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (
        Path("C:/Windows/Fonts/msyh.ttc"),
        Path("C:/Windows/Fonts/simhei.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
    ):
        if candidate.is_file():
            return ImageFont.truetype(str(candidate), size)
    return ImageFont.load_default()


def parse_name(name: str) -> tuple[int, str]:
    prefix, base_and_variant = name.split("__", 1)
    round_number = int(prefix.removeprefix("r"))
    variant = base_and_variant.rsplit("__", 1)[1]
    return round_number, variant


def build_library_package(library_id: str, config: dict[str, Path]) -> dict[str, object]:
    plan = json.loads(config["plan"].read_text(encoding="utf-8"))
    targets = plan["targets"]
    all_rows = list(
        csv.DictReader(POOL.open(encoding="utf-8-sig", newline=""))
    )
    rows_by_base: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in all_rows:
        base_name = row["base_name"]
        if base_name not in targets:
            continue
        rows_by_base[base_name].append(row)

    bases = sorted(rows_by_base)
    expected_bases = sorted(targets)
    if bases != expected_bases:
        raise ValueError(
            f"{library_id}: expected {len(expected_bases)} bases, found {len(bases)}"
        )
    for base_name in bases:
        if len(rows_by_base[base_name]) != 9:
            raise ValueError(
                f"{library_id}: {base_name} has "
                f"{len(rows_by_base[base_name])} candidates, expected 9"
            )
        rows_by_base[base_name].sort(
            key=lambda row: (
                VARIANT_ORDER[parse_name(row["name"])[1]],
                parse_name(row["name"])[0],
            )
        )

    review_dir = config["review"]
    review_dir.mkdir(parents=True, exist_ok=True)
    font_small = load_font(15)
    font_cell = load_font(16)
    font_stage = load_font(18)
    font_title = load_font(25)

    cell_width = (CANVAS_WIDTH - 2 * MARGIN - 8 * GAP) / 9
    cell_width_int = int(cell_width)
    image_height = int(cell_width_int * 1024 / 1792)
    row_height = LABEL_HEIGHT + CELL_HEADER_HEIGHT + image_height + GAP

    index_pages: list[tuple[str, list[str]]] = []
    page_paths: list[Path] = []
    for page_index, offset in enumerate(range(0, len(bases), STAGES_PER_PAGE), start=1):
        page_bases = bases[offset : offset + STAGES_PER_PAGE]
        page = Image.new("RGB", (CANVAS_WIDTH, PAGE_HEIGHT), "#171717")
        draw = ImageDraw.Draw(page)
        draw.text(
            (MARGIN, 12),
            f"{library_id} pending heads | page {page_index} | "
            f"{offset + 1}-{offset + len(page_bases)} / {len(bases)}",
            fill="#f5efe4",
            font=font_title,
        )
        top = 52
        columns = [
            f"{VARIANT_LABEL[variant]}{round_number}"
            for variant in ("geometry", "balanced", "stylized")
            for round_number in (1, 2, 3)
        ]
        for column, label in enumerate(columns):
            x = MARGIN + column * (cell_width_int + GAP)
            draw.text((x + 4, top), label, fill="#d5c7ad", font=font_cell)
        top += CELL_HEADER_HEIGHT

        for base_name in page_bases:
            target = targets[base_name]
            draw.rounded_rectangle(
                (MARGIN, top, CANVAS_WIDTH - MARGIN, top + LABEL_HEIGHT - 4),
                radius=5,
                fill="#302a24",
            )
            draw.text(
                (MARGIN + 8, top + 6),
                f"{target['display_name']} · {target['stage_label']} · "
                f"{base_name}",
                fill="#fff6e8",
                font=font_stage,
            )
            image_top = top + LABEL_HEIGHT
            for column, row in enumerate(rows_by_base[base_name]):
                x = MARGIN + column * (cell_width_int + GAP)
                source = Image.open(row["path"]).convert("RGB")
                thumb = ImageOps.contain(
                    source,
                    (cell_width_int, image_height),
                    method=Image.Resampling.LANCZOS,
                )
                cell = Image.new("RGB", (cell_width_int, image_height), "#0e0e0e")
                cell.paste(
                    thumb,
                    (
                        (cell_width_int - thumb.width) // 2,
                        (image_height - thumb.height) // 2,
                    ),
                )
                page.paste(cell, (x, image_top))
                round_number, variant = parse_name(row["name"])
                draw.text(
                    (x + 4, image_top + image_height - 20),
                    f"{VARIANT_LABEL[variant]}{round_number}",
                    fill="#fff6e8",
                    font=font_cell,
                    stroke_width=2,
                    stroke_fill="#000000",
                )
            top += row_height

        page_path = review_dir / f"all_candidates_{page_index:02d}.jpg"
        page.save(page_path, quality=91, subsampling=0)
        page_paths.append(page_path)
        index_pages.append((page_path.name, page_bases))

    index = [
        "<!doctype html><meta charset='utf-8'>",
        f"<title>{html.escape(library_id)} pending head candidates</title>",
        "<style>body{background:#171717;color:#f5efe4;font:16px system-ui;"
        "margin:24px}img{width:100%;height:auto;border:1px solid #514638}"
        "section{margin:30px 0}a{color:#e8c98b}</style>",
        f"<h1>{html.escape(library_id)} 未定稿头图九候选审片表</h1>",
        f"<p>{len(bases)} 个阶段，每阶段 9 张：geometry / balanced / stylized "
        "各 3 轮。点击缩略图可查看原尺寸。</p>",
    ]
    for page_name, page_bases in index_pages:
        index.append("<section>")
        index.append(f"<h2>{html.escape(page_name)}</h2>")
        index.append(
            f"<a href='{html.escape(page_name)}'>"
            f"<img src='{html.escape(page_name)}' loading='lazy'></a>"
        )
        index.append("<p>" + "<br>".join(html.escape(name) for name in page_bases) + "</p>")
        index.append("</section>")
    (review_dir / "index.html").write_text("\n".join(index) + "\n", encoding="utf-8")

    index_csv = review_dir / "stage_candidates.csv"
    with index_csv.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "base_name",
                "display_name",
                "stage_label",
                "geometry_rounds",
                "balanced_rounds",
                "stylized_rounds",
            ]
        )
        for base_name in bases:
            target = targets[base_name]
            by_variant: dict[str, list[str]] = defaultdict(list)
            for row in rows_by_base[base_name]:
                _, variant = parse_name(row["name"])
                by_variant[variant].append(row["path"])
            writer.writerow(
                [
                    base_name,
                    target["display_name"],
                    target["stage_label"],
                    " | ".join(by_variant["geometry"]),
                    " | ".join(by_variant["balanced"]),
                    " | ".join(by_variant["stylized"]),
                ]
            )

    return {
        "library_id": library_id,
        "base_count": len(bases),
        "candidate_count": sum(len(rows_by_base[base]) for base in bases),
        "contact_sheet_count": len(page_paths),
        "review_index": str((review_dir / "index.html").resolve()),
        "stage_candidates": str(index_csv.resolve()),
    }


def main() -> int:
    summary = {
        "schema_version": 1,
        "libraries": {
            library_id: build_library_package(library_id, config)
            for library_id, config in LIBRARIES.items()
        },
    }
    (RUN / "reports" / "review_package_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
