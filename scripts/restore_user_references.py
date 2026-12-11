from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SPEC = ROOT / "character_refs" / "_user_reference_restore_20261210.json"
DEFAULT_AUDIT = ROOT / "character_refs" / "_reference_audit.json"
DEFAULT_CARDS = ROOT / "character_refs" / "_identity_cards.json"
DEFAULT_MANIFEST = (
    ROOT / "character_refs" / "web_source" / "_character_reference_manifest.json"
)
DEFAULT_IMAGE_METADATA = (
    ROOT / "character_refs" / "web_source" / "_image_metadata.json"
)
DEFAULT_COLLECTION_REPORT = (
    ROOT / "character_refs" / "web_source" / "_character_reference_report.json"
)
DEFAULT_REPORT = (
    ROOT / "character_refs" / "_user_reference_restore_report_20261210.json"
)
DEFAULT_MARKDOWN = ROOT / "docs" / "USER_REFERENCE_RESTORE_20261210.md"
DEFAULT_SUPERSEDED_ROOT = (
    ROOT.parent
    / "ming-dynasty-portrait_quarantine"
    / "20261210_user_reference_superseded"
)
DEFAULT_BIBLES = {
    "609_882": ROOT / "character_refs" / "_character_bible.json",
    "1_608": ROOT / "character_refs" / "_character_bible_1_608.json",
}
REFERENCE_FIELDS = (
    "reference_file",
    "reference_url",
    "reference_image_url",
    "reference_license",
    "reference_source_kind",
    "reference_scope",
    "reference_sha256",
    "reference_collected_at",
)


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".part",
        dir=path.parent,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    finally:
        Path(temporary_name).unlink(missing_ok=True)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _relative(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as error:
        raise ValueError(f"path is outside project root: {path}") from error


def _read_source(source_url: str, local_source: Path) -> bytes:
    if local_source.is_file():
        return local_source.read_bytes()
    request = urllib.request.Request(
        source_url,
        headers={"User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = response.read()
    if not payload:
        raise ValueError(f"downloaded reference is empty: {source_url}")
    return payload


def materialize_reference(
    *,
    role_id: str,
    entry: Mapping[str, Any],
    root: Path,
) -> dict[str, Any]:
    source_url = str(entry.get("source_url") or "").strip()
    local_source = Path(str(entry.get("local_source") or ""))
    if not local_source.is_absolute():
        local_source = root / local_source
    archive = Path(str(entry.get("source_archive") or ""))
    canonical = Path(str(entry.get("reference_file") or ""))
    if not source_url or not str(archive) or not str(canonical):
        raise ValueError(f"reference spec is incomplete: {role_id}")
    if not archive.is_absolute():
        archive = root / archive
    if not canonical.is_absolute():
        canonical = root / canonical
    payload = _read_source(source_url, local_source)
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_bytes(payload)
    with Image.open(io.BytesIO(payload)) as image:
        image.load()
        rgb = image.convert("RGB")
        crop = entry.get("crop")
        canonical.parent.mkdir(parents=True, exist_ok=True)
        if crop is None:
            canonical.write_bytes(payload)
            width, height = rgb.size
        else:
            if (
                not isinstance(crop, list)
                or len(crop) != 4
                or any(not isinstance(value, int) for value in crop)
            ):
                raise ValueError(f"invalid crop box for {role_id}")
            left, top, right, bottom = crop
            if not (0 <= left < right <= rgb.width and 0 <= top < bottom <= rgb.height):
                raise ValueError(f"crop box outside source image for {role_id}")
            rgb = rgb.crop((left, top, right, bottom))
            rgb.save(canonical, format="JPEG", quality=95)
            width, height = rgb.size
    return {
        "role_id": role_id,
        "source_url": source_url,
        "archive_path": _relative(root, archive),
        "reference_file": _relative(root, canonical),
        "sha256": _sha256(canonical),
        "bytes": canonical.stat().st_size,
        "width": width,
        "height": height,
        "format": "JPEG",
        "mode": "RGB",
        "verification_note": str(entry.get("verification_note") or "").strip(),
    }


def _latest_audit_by_role(
    audit: Mapping[str, Any],
) -> dict[str, Mapping[str, Any]]:
    index: dict[str, Mapping[str, Any]] = {}
    for record in audit.get("references", []):
        if not isinstance(record, dict):
            continue
        rank = (
            str(record.get("reviewed_at") or ""),
            record.get("status") == "verified",
        )
        for role_id in record.get("role_ids", []):
            role_id = str(role_id)
            current = index.get(role_id)
            current_rank = (
                (
                    str(current.get("reviewed_at") or ""),
                    current.get("status") == "verified",
                )
                if current
                else ("", False)
            )
            if current is None or rank >= current_rank:
                index[role_id] = record
    return index


def apply_restoration(
    *,
    spec: Mapping[str, Any],
    materials: Mapping[str, Mapping[str, Any]],
    bibles: Mapping[str, Mapping[str, Any]],
    audit: dict[str, Any],
    manifest: dict[str, Any],
    image_metadata: dict[str, Any],
    collection_report: dict[str, Any],
    root: Path = ROOT,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any], dict[str, Any]]:
    reviewed_at = str(spec.get("reviewed_at") or "")
    collected_at = datetime.now(timezone.utc).isoformat()
    updated_bibles = {
        library_id: copy.deepcopy(dict(document))
        for library_id, document in bibles.items()
    }
    roles_found: set[str] = set()
    role_specs = spec.get("roles")
    if not isinstance(role_specs, Mapping):
        raise ValueError("reference spec has no roles object")
    for role_id, material in materials.items():
        spec_entry = role_specs.get(role_id)
        if not isinstance(spec_entry, Mapping):
            raise ValueError(f"missing role spec: {role_id}")
        found = False
        for bible in updated_bibles.values():
            role = bible.get("roles", {}).get(role_id)
            if not isinstance(role, dict):
                continue
            found = True
            role["reference_status"] = "verified-name-matched-reference"
            role["reference_file"] = material["reference_file"]
            role["reference_url"] = material["source_url"]
            role["reference_image_url"] = material["source_url"]
            role["reference_license"] = "Unknown; user-provided reference only"
            role["reference_source_kind"] = "user-provided-direct-image"
            role["reference_scope"] = "identity"
            role["reference_sha256"] = material["sha256"]
            role["reference_collected_at"] = collected_at
            role["reference_audit_reason"] = ""
            role.pop("rejected_reference", None)
        if not found:
            raise ValueError(f"role is absent from both character bibles: {role_id}")
        roles_found.add(role_id)

    audit_by_role = _latest_audit_by_role(audit)
    for role_id, material in materials.items():
        record = audit_by_role.get(role_id)
        if record is None:
            record = {"role_ids": [role_id]}
            audit.setdefault("references", []).append(record)
        record.update(
            {
                "role_ids": [role_id],
                "person": "",
                "local_file": material["reference_file"],
                "sha256": material["sha256"],
                "status": "verified",
                "person_or_statue": True,
                "identity_confirmed": True,
                "source_confirmed": True,
                "source_kind": "user-provided-direct-image",
                "source_title": "User-provided direct reference",
                "verified_source_page": material["source_url"],
                "verification_method": (
                    f"{reviewed_at} user-designated reference; single-person "
                    "visual and face-count review"
                ),
                "reviewed_at": reviewed_at,
                "rejection_code": "",
                "rejection_reason": "",
                "quarantine_path": "",
                "verification_note": material["verification_note"],
            }
        )
    update_audit_summary(audit)

    manifest_roles = manifest.get("roles")
    if not isinstance(manifest_roles, list):
        raise ValueError("source manifest has no roles list")
    manifest_by_role = {
        str(record.get("key") or ""): record
        for record in manifest_roles
        if isinstance(record, dict)
    }
    for role_id, material in materials.items():
        record = manifest_by_role.get(role_id)
        if record is None:
            raise ValueError(f"source manifest role is missing: {role_id}")
        record.update(
            {
                "local_file": material["reference_file"],
                "image_url": material["source_url"],
                "thumbnail_url": "",
                "bytes": material["bytes"],
                "sha256": material["sha256"],
                "source_page": material["source_url"],
                "source_kind": "user-provided-direct-image",
                "confidence": "verified-name-matched-reference",
                "match_scope": "identity",
            }
        )
        record.pop("rejection", None)
    update_manifest_summaries(manifest, collection_report)

    images = image_metadata.get("images")
    if not isinstance(images, list):
        raise ValueError("image metadata has no images list")
    role_specs = spec.get("roles")
    if not isinstance(role_specs, Mapping):
        raise ValueError("reference spec has no roles object")
    superseded_paths = {
        str(path).replace("\\", "/")
        for entry in role_specs.values()
        if isinstance(entry, Mapping)
        for path in entry.get("superseded_files", [])
    }
    material_paths = {
        material["reference_file"] for material in materials.values()
    } | superseded_paths
    images[:] = [
        item
        for item in images
        if not (
            isinstance(item, dict)
            and str(item.get("path") or "").replace("\\", "/")
            in material_paths
        )
    ]
    for material in materials.values():
        images.append(
            {
                "path": material["reference_file"],
                "bytes": material["bytes"],
                "sha256": material["sha256"],
                "format": material["format"],
                "mode": material["mode"],
                "width": material["width"],
                "height": material["height"],
                "aspect_ratio": round(
                    material["width"] / material["height"],
                    6,
                ),
            }
        )
    image_metadata["image_count"] = len(images)
    return updated_bibles, audit, manifest


def update_audit_summary(audit: dict[str, Any]) -> None:
    records = [
        record
        for record in audit.get("references", [])
        if isinstance(record, dict)
    ]
    verified = [record for record in records if record.get("status") == "verified"]
    rejected = [record for record in records if record.get("status") == "rejected"]
    source_counts: dict[str, int] = {}
    for record in verified:
        source = str(record.get("source_kind") or "unresolved")
        source_counts[source] = source_counts.get(source, 0) + 1
    audit["summary"] = {
        "available_reference_rows": len(verified),
        "verified_references": len(verified),
        "rejected_references": len(rejected),
        "person_or_statue_confirmed": sum(
            record.get("person_or_statue") is True for record in verified
        ),
        "source_confirmed": sum(
            record.get("source_confirmed") is True for record in verified
        ),
        "source_kind_counts": dict(sorted(source_counts.items())),
    }


def update_manifest_summaries(
    manifest: dict[str, Any],
    collection_report: dict[str, Any],
) -> None:
    records = [
        record
        for record in manifest.get("roles", [])
        if isinstance(record, dict)
    ]
    downloaded = [
        record
        for record in records
        if record.get("local_file") and record.get("sha256")
    ]
    missing = sorted(
        str(record.get("key") or "")
        for record in records
        if not record.get("local_file") and record.get("key")
    )
    counts: dict[str, int] = {}
    for record in downloaded:
        source = str(record.get("source_kind") or "unresolved")
        counts[source] = counts.get(source, 0) + 1
    summary = {
        "collected": len(downloaded),
        "missing": len(records) - len(downloaded),
        "by_source": dict(sorted(counts.items())),
    }
    manifest["summary"] = summary
    collection_report["summary"] = copy.deepcopy(summary)
    collection_report["missing"] = missing
    collection_report["ready"] = not missing


def _write_csv_atomic(
    path: Path,
    fields: Sequence[str],
    rows: Sequence[Mapping[str, Any]],
) -> None:
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".part",
        dir=path.parent,
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def update_generation_manifests(
    *,
    materials: Mapping[str, Mapping[str, Any]],
    root: Path = ROOT,
) -> int:
    by_role = {
        role_id: (root / material["reference_file"]).resolve().as_posix()
        for role_id, material in materials.items()
    }
    changed_rows = 0
    for path in sorted((root / "ai_manifests").rglob("*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = list(reader.fieldnames or ())
            rows = list(reader)
        if "name" not in fields or "ref_image" not in fields:
            continue
        changed = False
        for row in rows:
            role_id = next(
                (
                    candidate
                    for candidate in by_role
                    if str(row.get("name") or "").startswith(f"{candidate}_")
                ),
                "",
            )
            if not role_id:
                continue
            row["ref_image"] = by_role[role_id]
            if "ref_images_json" in fields:
                row["ref_images_json"] = json.dumps(
                    [by_role[role_id]],
                    ensure_ascii=False,
                )
            changed = True
            changed_rows += 1
        if changed:
            _write_csv_atomic(path, fields, rows)
    return changed_rows


def quarantine_superseded_files(
    *,
    spec: Mapping[str, Any],
    root: Path = ROOT,
    quarantine_root: Path = DEFAULT_SUPERSEDED_ROOT,
) -> list[dict[str, str]]:
    roles = spec.get("roles")
    if not isinstance(roles, Mapping):
        raise ValueError("reference spec has no roles object")
    moved = []
    web_root = (root / "character_refs/web_source").resolve()
    for role_id, entry in roles.items():
        if not isinstance(entry, Mapping):
            continue
        for relative_value in entry.get("superseded_files", []):
            relative = str(relative_value).replace("\\", "/")
            source = root / relative
            try:
                source.resolve().relative_to(web_root)
            except ValueError as error:
                raise ValueError(
                    f"superseded file is outside web source: {source}"
                ) from error
            if not source.is_file():
                continue
            destination = quarantine_root / "web_source" / source.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                destination = destination.with_name(
                    f"{destination.stem}.{_sha256(source)[:12]}{destination.suffix}"
                )
            shutil.move(str(source), str(destination))
            moved.append(
                {
                    "role_id": str(role_id),
                    "source": relative,
                    "quarantine_path": str(destination),
                }
            )
    return moved


def render_markdown(
    *,
    spec: Mapping[str, Any],
    materials: Mapping[str, Mapping[str, Any]],
) -> str:
    lines = [
        "# 用户补充参考图恢复（2026-12-10）",
        "",
        f"复核日期：`{spec.get('reviewed_at', '')}`",
        "",
        "| 角色 | 原图 | 入库文件 | 尺寸 | SHA-256 | 核验处理 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    roles = spec.get("roles")
    if not isinstance(roles, Mapping):
        raise ValueError("reference spec has no roles object")
    for role_id, material in sorted(materials.items()):
        lines.append(
            "| "
            + " | ".join(
                [
                    role_id,
                    f"[来源]({material['source_url']})",
                    f"`{material['reference_file']}`",
                    f"{material['width']}×{material['height']}",
                    f"`{material['sha256'][:16]}…`",
                    str(material["verification_note"]),
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "郭子兴采用用户最后指定的替代来源；李善长采用用户指定单人物画像，",
            "旧 `li_shanzhang_reference.webp` 已移入可恢复隔离区。",
            "陈友谅原图用户确认为单人雕像，完整原图直接入库；",
            "YuNet 对雕像建筑细节的额外面框不作为多人证据。",
            "徐寿辉原图为单人物肖像，直接入库。",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Restore verified user-supplied reference images."
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC)
    parser.add_argument("--audit", type=Path, default=DEFAULT_AUDIT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--image-metadata", type=Path, default=DEFAULT_IMAGE_METADATA)
    parser.add_argument("--collection-report", type=Path, default=DEFAULT_COLLECTION_REPORT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    try:
        spec = _load_json(args.spec)
        roles = spec.get("roles")
        if not isinstance(roles, Mapping):
            raise ValueError("reference spec has no roles object")
        materials = {
            str(role_id): materialize_reference(
                role_id=str(role_id),
                entry=entry,
                root=ROOT,
            )
            for role_id, entry in roles.items()
            if isinstance(entry, Mapping)
        }
        bibles = {
            library_id: _load_json(path)
            for library_id, path in DEFAULT_BIBLES.items()
        }
        audit = _load_json(args.audit)
        manifest = _load_json(args.manifest)
        image_metadata = _load_json(args.image_metadata)
        collection_report = _load_json(args.collection_report)
        updated_bibles, audit, manifest = apply_restoration(
            spec=spec,
            materials=materials,
            bibles=bibles,
            audit=audit,
            manifest=manifest,
            image_metadata=image_metadata,
            collection_report=collection_report,
            root=ROOT,
        )
        report = {
            "schema_version": 1,
            "reviewed_at": spec.get("reviewed_at"),
            "status": "accepted",
            "summary": {
                "roles": len(materials),
                "reference_files": len(materials),
            },
            "roles": materials,
        }
        if args.execute:
            for library_id, path in DEFAULT_BIBLES.items():
                _atomic_json(path, updated_bibles[library_id])
            _atomic_json(args.audit, audit)
            _atomic_json(args.manifest, manifest)
            _atomic_json(args.image_metadata, image_metadata)
            _atomic_json(args.collection_report, collection_report)
            moved = quarantine_superseded_files(spec=spec, root=ROOT)
            report["summary"]["superseded_files_quarantined"] = len(moved)
            report["superseded_files"] = moved
            report["summary"]["generation_manifest_rows_updated"] = (
                update_generation_manifests(materials=materials, root=ROOT)
            )
            _atomic_json(args.report, report)
            args.markdown.parent.mkdir(parents=True, exist_ok=True)
            args.markdown.write_text(
                render_markdown(spec=spec, materials=materials),
                encoding="utf-8",
                newline="\n",
            )
    except (OSError, ValueError, urllib.error.URLError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "status": report["status"],
                "mode": "execute" if args.execute else "dry-run",
                **report["summary"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
