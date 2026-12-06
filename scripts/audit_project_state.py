from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import unquote

try:
    from scripts import identity_cards
except ImportError:  # Direct CLI execution.
    import identity_cards  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
IMAGE_SUFFIXES = {".gif", ".jpeg", ".jpg", ".png", ".webp"}
IGNORED_DOCUMENT_PARTS = {".git", "generated", "tmp"}
MARKDOWN_LINK = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")
MARKDOWN_IMAGE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _image_stems(directory: Path) -> set[str]:
    return {
        path.stem
        for path in directory.iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
    }


def _local_link_target(source: Path, raw_target: str) -> Path | None:
    target = raw_target.strip().strip("<>").split("#", 1)[0]
    if not target or "://" in target or target.startswith(("data:", "mailto:")):
        return None
    decoded = Path(unquote(target))
    if decoded.is_absolute():
        return decoded
    return (source.parent / decoded).resolve()


def _markdown_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in sorted(root.rglob("*.md")):
        relative_parts = path.relative_to(root).parts
        if IGNORED_DOCUMENT_PARTS.intersection(relative_parts):
            continue
        files.append(path)
    return files


def broken_local_document_links(root: Path) -> list[str]:
    broken: list[str] = []
    for source in _markdown_files(root):
        text = source.read_text(encoding="utf-8")
        for pattern in (MARKDOWN_LINK, MARKDOWN_IMAGE):
            for match in pattern.finditer(text):
                target = _local_link_target(source, match.group(1))
                if target is not None and not target.exists():
                    broken.append(
                        f"{source.relative_to(root)} -> {match.group(1)}"
                    )
    return sorted(broken)


def collect_project_state(root: Path = ROOT) -> dict[str, Any]:
    bible_paths = (
        root / "character_refs" / "_character_bible_1_608.json",
        root / "character_refs" / "_character_bible.json",
    )
    bibles = [_load_json(path) for path in bible_paths]
    role_sets = [set(document["roles"]) for document in bibles]
    unique_roles = set().union(*role_sets)
    merged_roles = {
        role_id: document["roles"][role_id]
        for document, role_set in zip(bibles, role_sets)
        for role_id in role_set
    }
    role_records = sum(len(role_set) for role_set in role_sets)
    stage_records = sum(
        len(role.get("stages", {}))
        for document in bibles
        for role in document["roles"].values()
    )

    current_bible = bibles[-1]
    current_stage_count = sum(
        len(role.get("stages", {})) for role in current_bible["roles"].values()
    )

    audit = _load_json(root / "character_refs" / "_reference_audit.json")
    references = audit["references"]
    verified = [record for record in references if record["status"] == "verified"]
    rejected = [record for record in references if record["status"] == "rejected"]
    verified_role_ids = {
        role_id for record in verified for role_id in record.get("role_ids", [])
    }
    rejected_role_ids = {
        role_id for record in rejected for role_id in record.get("role_ids", [])
    }

    with (
        root / "character_refs" / "人物造型参考总表.csv"
    ).open(encoding="utf-8-sig", newline="") as handle:
        table_rows = list(csv.DictReader(handle))
    table_reference_paths = {
        str(Path(row["参考图路径"]))
        for row in table_rows
        if row.get("参考图路径", "").strip()
    }
    audit_reference_paths = {
        str(Path(record["local_file"]))
        for record in verified
        if record.get("local_file")
    }

    cards_document = _load_json(root / "character_refs" / "_identity_cards.json")
    card_ids = set(cards_document.get("cards", {}))
    no_reference_role_ids = {
        role_id
        for role_set, document in zip(role_sets, bibles)
        for role_id in role_set
        if document["roles"][role_id].get("reference_status")
        in {"no-reliable-portrait", "rejected-reference"}
    }
    card_audit = identity_cards.audit_cards(
        cards_document.get("cards", {}),
        {"roles": merged_roles},
        required_roles=no_reference_role_ids,
    )

    preferred_manifest = _load_json(
        root / "character_refs" / "preferred_refs" / "_manifest.json"
    )
    web_manifest = _load_json(
        root / "character_refs" / "web_source"
        / "_character_reference_manifest.json"
    )
    web_metadata = _load_json(
        root / "character_refs" / "web_source" / "_image_metadata.json"
    )
    release_report = _load_json(
        root / "character_refs" / "_release_manifest_report.json"
    )
    character_manifest_report = _load_json(
        root / "character_refs" / "_character_manifest_report.json"
    )
    figures_manifest_report = _load_json(
        root / "character_refs" / "_character_figures_v1_report.json"
    )

    heads = _image_stems(root / "assets" / "character_heads")
    figures = _image_stems(root / "assets" / "character_figures_v1")
    complete_stages = heads & figures

    lines = broken_local_document_links(root)
    issues: list[str] = []
    metadata_entries = web_metadata.get("images", [])
    metadata_absolute_paths: list[str] = []
    metadata_missing_paths: list[str] = []
    metadata_hash_mismatches: list[str] = []
    for entry in metadata_entries:
        raw_path = str(entry.get("path") or "")
        metadata_path = Path(raw_path)
        if metadata_path.is_absolute():
            metadata_absolute_paths.append(raw_path)
            resolved = metadata_path
        else:
            resolved = root / metadata_path
        if not resolved.is_file():
            metadata_missing_paths.append(raw_path)
            continue
        if hashlib.sha256(resolved.read_bytes()).hexdigest() != entry.get("sha256"):
            metadata_hash_mismatches.append(raw_path)

    if len(rejected_role_ids) != sum(
        row.get("参考类型") == "无参考图" for row in table_rows
    ):
        issues.append("rejected role count does not match no-reference table rows")
    if table_reference_paths != audit_reference_paths:
        issues.append("table reference paths do not match verified audit paths")
    missing_cards = no_reference_role_ids - card_ids
    if missing_cards:
        issues.append(
            "no-reference roles missing identity cards: "
            + ", ".join(sorted(missing_cards))
        )
    if len(preferred_manifest.get("roles", [])) != len(
        _image_stems(root / "character_refs" / "preferred_refs")
    ):
        issues.append("preferred reference images do not match preferred manifest")
    if web_manifest.get("summary", {}).get("collected") != len(
        _image_stems(root / "character_refs" / "web_source")
    ):
        issues.append("web reference images do not match collection manifest")
    if web_metadata.get("image_count") != len(metadata_entries):
        issues.append("web image metadata count field does not match entries")
    if len(metadata_entries) != len(
        _image_stems(root / "character_refs" / "web_source")
    ):
        issues.append("web image metadata entries do not match source images")
    if metadata_absolute_paths:
        issues.append("web image metadata contains absolute paths")
    if metadata_missing_paths:
        issues.append("web image metadata contains missing paths")
    if metadata_hash_mismatches:
        issues.append("web image metadata contains hash mismatches")
    if release_report.get("approved_count", 0) + release_report.get(
        "missing_count", 0
    ) != release_report.get("expected_count"):
        issues.append("release approval and missing counts do not add up")
    if set(character_manifest_report.get("rendered_head_files", [])) != {
        f"{stem}.png" for stem in heads
    }:
        issues.append("character manifest head files do not match disk")
    if figures_manifest_report.get("rendered_figure_count") != len(figures):
        issues.append("figure manifest count does not match disk")
    if lines:
        issues.append(f"{len(lines)} broken local Markdown links")
    if card_audit.get("status") != "accepted":
        issues.append("no-reference identity-card audit did not pass")

    return {
        "schema_version": 1,
        "status": "accepted" if not issues else "rejected",
        "scope": {
            "role_records": role_records,
            "stage_records": stage_records,
            "unique_roles": len(unique_roles),
            "deduplicated_people": len(table_rows),
            "current_bible_stages": current_stage_count,
        },
        "references": {
            "audit_records": len(references),
            "verified_records": len(verified),
            "verified_role_ids": len(verified_role_ids),
            "rejected_role_ids": len(rejected_role_ids),
            "table_rows_with_reference": len(table_reference_paths),
            "preferred_images": len(
                _image_stems(root / "character_refs" / "preferred_refs")
            ),
            "web_source_images": len(
                _image_stems(root / "character_refs" / "web_source")
            ),
            "web_image_metadata_entries": len(metadata_entries),
            "web_image_metadata_absolute_paths": len(metadata_absolute_paths),
            "web_image_metadata_missing_paths": len(metadata_missing_paths),
            "web_image_metadata_hash_mismatches": len(metadata_hash_mismatches),
        },
        "identity_cards": {
            "cards": len(card_ids),
            "no_reference_roles": len(no_reference_role_ids),
            "missing_no_reference_cards": len(missing_cards),
            "no_reference_card_audit_status": card_audit.get("status"),
            "no_reference_cards_checked": card_audit.get("checked"),
            "no_reference_card_audit_issues": len(card_audit.get("issues", [])),
            "max_visual_basis_similarity": card_audit.get("basis", {}).get(
                "max_visual_basis_similarity"
            ),
        },
        "assets": {
            "heads": len(heads),
            "figures": len(figures),
            "complete_stages": len(complete_stages),
            "incomplete_or_partial_stages": current_stage_count
            - len(complete_stages),
        },
        "release": {
            "expected": release_report.get("expected_count"),
            "approved": release_report.get("approved_count"),
            "missing": release_report.get("missing_count"),
            "ready_for_release": release_report.get("ready_for_release"),
        },
        "documentation": {
            "markdown_files": len(_markdown_files(root)),
            "broken_local_links": lines,
        },
        "issues": issues,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Cross-check project manifests, assets, cards and local links."
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)

    try:
        report = collect_project_state(args.root.resolve())
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    encoded = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8", newline="\n")
    else:
        print(encoded, end="")
    return 0 if report["status"] == "accepted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
