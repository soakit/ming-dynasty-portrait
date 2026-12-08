from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import os
import shutil
import sys
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Mapping, Sequence

try:
    from scripts import identity_cards
except ImportError:
    import identity_cards  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CURATION = ROOT / "character_refs" / "_no_reference_portrait_curation.json"
DEFAULT_ENRICHMENT = (
    ROOT / "character_refs" / "_no_reference_identity_enrichment.json"
)
DEFAULT_CARDS = ROOT / "character_refs" / "_identity_cards.json"
DEFAULT_AUDIT = ROOT / "character_refs" / "_reference_audit.json"
DEFAULT_MANIFEST = ROOT / "character_refs" / "web_source" / "_character_reference_manifest.json"
DEFAULT_IMAGE_METADATA = ROOT / "character_refs" / "web_source" / "_image_metadata.json"
DEFAULT_COLLECTION_REPORT = (
    ROOT / "character_refs" / "web_source" / "_character_reference_report.json"
)
DEFAULT_REPORT = ROOT / "character_refs" / "_no_reference_portrait_curation_report.json"
DEFAULT_MARKDOWN = ROOT / "docs" / "NO_REFERENCE_PORTRAIT_DESCRIPTIONS_2026-12-06.md"
DEFAULT_HEAD_PLAN_DIR = (
    ROOT / "productions" / "non_609_head_rebuild" / "planned" / "manifests"
)
DEFAULT_HEAD_PLAN = ROOT / "productions" / "non_609_head_rebuild" / "planned" / "plan.json"
DEFAULT_REFERENCE_CROP_DIR = (
    ROOT / "productions" / "non_609_head_rebuild" / "planned" / "reference_heads"
)
DEFAULT_ENRICHED_MANIFEST = (
    ROOT
    / "productions"
    / "non_609_identity_cards"
    / "enriched"
    / "manifests"
    / "description_enriched.csv"
)
DEFAULT_STYLE_REFERENCE = ROOT / "assets" / "style" / "609_style_board_no_face.png"
DEFAULT_QUARANTINE_ROOT = (
    ROOT.parent
    / "ming-dynasty-portrait_quarantine"
    / "20261206_reference_quality_rejection"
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

HIGH_RISK_ROLE_IDS = (
    "ma_ye",
    "wang_cuiqiao",
    "xia_zheng",
    "wang_furen",
    "xu_hai",
    "chen_dong",
    "mao_haifeng",
    "zhao_wenhua",
    "xu_weixue",
    "lin_run",
    "zhao_quan",
    "li_taihou",
    "wang_dachen",
    "shi_xing",
    "zu_chengxun",
    "ma_gui",
    "deng_zilong",
    "jiao_shengguang",
    "zheng_guotai",
    "zhang_cha",
    "wang_gao",
    "atai",
    "nikan_wailan",
    "yang_hao",
    "du_song",
    "li_xuanshi",
    "wang_an",
    "wang_huazhen",
    "cui_chengxiu",
    "zhou_yanru",
    "jingwen",
    "wang_bengu",
    "zheng_guifei",
    "jiang_taihou",
    "zhang_zhong",
    "ma_lin",
    "shao_daxia",
    "chou_luan",
)


@dataclass(frozen=True)
class AppliedDocuments:
    curation: dict[str, Any]
    bibles: dict[str, dict[str, Any]]
    reference_audit: dict[str, Any]
    source_manifest: dict[str, Any]
    identity_cards: dict[str, Any]


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def load_enrichment(path: Path = DEFAULT_ENRICHMENT) -> dict[str, dict[str, Any]]:
    document = _load_json(path)
    if document.get("schema_version") != 1:
        raise ValueError("identity enrichment schema_version must be 1")
    roles = document.get("roles")
    if not isinstance(roles, dict):
        raise ValueError("identity enrichment has no roles object")
    result: dict[str, dict[str, Any]] = {}
    for role_id, entry in roles.items():
        if not isinstance(entry, dict):
            raise ValueError(f"identity enrichment entry must be an object: {role_id}")
        result[str(role_id)] = entry
    return result


def apply_identity_enrichment(
    card: dict[str, Any],
    enrichment: Mapping[str, Any],
    *,
    role_id: str,
) -> dict[str, Any]:
    result = copy.deepcopy(card)
    result["review_policy"] = identity_cards.NO_REFERENCE_REVIEW_POLICY
    review_zh = str(enrichment.get("review_zh") or "").strip()
    rationale_zh = str(enrichment.get("rationale_zh") or "").strip()
    anchors = enrichment.get("anchors")
    visual_basis = enrichment.get("visual_basis")
    if (
        not review_zh
        or not rationale_zh
        or not isinstance(anchors, Mapping)
        or not isinstance(visual_basis, Mapping)
    ):
        raise ValueError(f"identity enrichment is incomplete: {role_id}")
    basis = result.get("basis")
    if not isinstance(basis, dict):
        raise ValueError(f"identity card has no basis object: {role_id}")
    basis["rationale_zh"] = rationale_zh
    result["review_zh"] = review_zh
    result["differentiation"] = {
        "anchors": {
            axis: str(anchors.get(axis) or "").strip()
            for axis in ("structure", "surface", "bearing")
        }
    }
    result["visual_basis"] = {
        axis: str(visual_basis.get(axis) or "").strip()
        for axis in identity_cards.VISUAL_BASIS_AXES
    }
    return result


def load_curation(
    path: Path = DEFAULT_CURATION,
    *,
    enrichment_path: Path = DEFAULT_ENRICHMENT,
) -> dict[str, Any]:
    document = _load_json(path)
    roles = document.get("roles")
    if not isinstance(roles, dict):
        raise ValueError("curation document has no roles object")
    existing_cards = load_identity_cards(DEFAULT_CARDS).get("cards", {})
    enrichment = load_enrichment(enrichment_path)
    missing_enrichment = set(roles) - set(enrichment)
    extra_enrichment = set(enrichment) - set(roles)
    if missing_enrichment or extra_enrichment:
        raise ValueError(
            "identity enrichment role mismatch; missing: "
            + ", ".join(sorted(missing_enrichment))
            + "; extra: "
            + ", ".join(sorted(extra_enrichment))
        )
    display_names: dict[str, str] = {}
    source_roles: dict[str, dict[str, Any]] = {}
    for bible_path in DEFAULT_BIBLES.values():
        if not bible_path.is_file():
            continue
        bible = _load_json(bible_path)
        for role_id, role in bible.get("roles", {}).items():
            if isinstance(role, dict):
                role_id = str(role_id)
                display_names[role_id] = str(role.get("display_name") or role_id)
                source_roles.setdefault(role_id, role)
    for role_id, entry in roles.items():
        if not isinstance(entry, dict):
            raise ValueError(f"curation entry must be an object: {role_id}")
        if not str(entry.get("reason_code") or "").strip():
            raise ValueError(f"curation reason_code is missing: {role_id}")
        card = entry.get("identity_card") or existing_cards.get(role_id)
        if not isinstance(card, dict):
            raise ValueError(f"curation identity card is missing: {role_id}")
        entry["identity_card"] = apply_identity_enrichment(
            card,
            enrichment[role_id],
            role_id=role_id,
        )
        entry["display_name"] = display_names.get(role_id, role_id)
        source_role = source_roles.get(role_id, {})
        for field in ("identity_dna", "costume", "archetype"):
            if not str(entry.get(field) or "").strip():
                entry[field] = copy.deepcopy(source_role.get(field, ""))
        if not isinstance(entry.get("stage_prompts"), dict):
            stages = source_role.get("stages")
            entry["stage_prompts"] = {
                str(stage_id): str(stage.get("prompt") or "")
                for stage_id, stage in stages.items()
                if isinstance(stage, dict)
            } if isinstance(stages, dict) else {}
    return document


def load_identity_cards(path: Path = DEFAULT_CARDS) -> dict[str, Any]:
    return _load_json(path)


def _reference_previous(role: Mapping[str, Any]) -> dict[str, Any]:
    rejected = role.get("rejected_reference")
    previous = (
        copy.deepcopy(rejected.get("previous"))
        if isinstance(rejected, Mapping) and isinstance(rejected.get("previous"), dict)
        else {}
    )
    for field in REFERENCE_FIELDS:
        current = role.get(field, "")
        if current not in ("", None):
            previous[field] = copy.deepcopy(current)
    return previous


def _clear_reference_fields(role: dict[str, Any]) -> None:
    for field in REFERENCE_FIELDS:
        role[field] = ""


def _apply_role_description(
    role: dict[str, Any],
    entry: Mapping[str, Any],
) -> None:
    for field in ("identity_dna", "costume", "archetype"):
        if str(entry.get(field) or "").strip():
            role[field] = str(entry[field]).strip()
    stage_prompts = entry.get("stage_prompts")
    if isinstance(stage_prompts, Mapping):
        stages = role.get("stages")
        if not isinstance(stages, dict):
            raise ValueError("role has no stages object")
        for stage_id, prompt in stage_prompts.items():
            stage = stages.get(stage_id)
            if not isinstance(stage, dict):
                continue
            stage["prompt"] = str(prompt)
    card = entry.get("identity_card")
    if not isinstance(card, dict):
        raise ValueError("curation entry has no identity card")
    role["identity_card"] = copy.deepcopy(card)
    role["portrait_description"] = (
        identity_cards.face_summary(card)
        + " "
        + identity_cards.basis_note(card)
        + " "
        + identity_cards.review_note_zh(card)
    )
    role["description_status"] = "project_design_only_no_historical_likeness"


def _update_reference_audit(
    audit: dict[str, Any],
    curation_doc: Mapping[str, Any],
) -> None:
    default_reviewed_at = str(
        curation_doc.get("reviewed_at") or date.today().isoformat()
    )
    roles = curation_doc.get("roles")
    if not isinstance(roles, Mapping):
        raise ValueError("curation roles must be an object")
    matched: set[str] = set()
    records = audit.get("references")
    if not isinstance(records, list):
        raise ValueError("reference audit has no references list")
    for record in records:
        if not isinstance(record, dict):
            continue
        role_ids = [
            str(role_id)
            for role_id in record.get("role_ids", [])
            if str(role_id) in roles
        ]
        if not role_ids:
            continue
        role_id = role_ids[0]
        entry = roles[role_id]
        reviewed_at = str(entry.get("reviewed_at") or default_reviewed_at)
        matched.update(role_ids)
        record["status"] = "rejected"
        record["person_or_statue"] = False
        record["identity_confirmed"] = False
        record["source_confirmed"] = False
        record["reviewed_at"] = reviewed_at
        record["rejection_code"] = str(entry["reason_code"])
        record["rejection_reason"] = str(entry["reason"])
    missing = set(roles) - matched
    if missing:
        for role_id in sorted(missing):
            entry = roles[role_id]
            reviewed_at = str(entry.get("reviewed_at") or default_reviewed_at)
            records.append(
                {
                    "role_ids": [role_id],
                    "person": "",
                    "local_file": "",
                    "sha256": "",
                    "status": "rejected",
                    "person_or_statue": False,
                    "identity_confirmed": False,
                    "source_confirmed": False,
                    "source_kind": "",
                    "source_title": "",
                    "verified_source_page": "",
                    "verification_method": f"{reviewed_at} visual and source-content review",
                    "reviewed_at": reviewed_at,
                    "rejection_code": str(entry["reason_code"]),
                    "rejection_reason": str(entry["reason"]),
                }
            )
    _update_audit_summary(audit)


def _update_audit_summary(audit: dict[str, Any]) -> None:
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


def _update_source_manifest(
    manifest: dict[str, Any],
    curation_doc: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    roles = curation_doc.get("roles")
    if not isinstance(roles, Mapping):
        raise ValueError("curation roles must be an object")
    records = manifest.get("roles")
    if not isinstance(records, list):
        raise ValueError("source manifest has no roles list")
    previous_paths: dict[str, dict[str, Any]] = {}
    found: set[str] = set()
    for record in records:
        if not isinstance(record, dict):
            continue
        role_id = str(record.get("key") or "")
        if role_id not in roles:
            continue
        entry = roles[role_id]
        found.add(role_id)
        existing_rejection = record.get("rejection")
        existing_rejection = (
            existing_rejection if isinstance(existing_rejection, Mapping) else {}
        )
        previous_paths[role_id] = {
            "local_file": str(
                record.get("local_file")
                or record.get("rejection", {}).get("previous_local_file", "")
            ),
            "image_url": str(
                record.get("image_url")
                or record.get("rejection", {}).get("previous_image_url", "")
            ),
            "thumbnail_url": str(
                record.get("thumbnail_url")
                or record.get("rejection", {}).get("previous_thumbnail_url", "")
            ),
            "bytes": int(
                record.get("bytes")
                or record.get("rejection", {}).get("previous_bytes", 0)
            ),
            "sha256": str(
                record.get("sha256")
                or record.get("rejection", {}).get("previous_sha256", "")
            ),
        }
        record["rejection"] = {
            "reason_code": str(entry["reason_code"]),
            "reason": str(entry["reason"]),
            "reviewed_at": str(
                entry.get("reviewed_at") or curation_doc.get("reviewed_at") or ""
            ),
            "previous_local_file": previous_paths[role_id]["local_file"],
            "previous_image_url": previous_paths[role_id]["image_url"],
            "previous_thumbnail_url": previous_paths[role_id]["thumbnail_url"],
            "previous_bytes": previous_paths[role_id]["bytes"],
            "previous_sha256": previous_paths[role_id]["sha256"],
            "previous_source_page": str(record.get("source_page") or ""),
            "previous_source_title": str(record.get("title") or ""),
            "quarantine_path": str(
                existing_rejection.get("quarantine_path") or ""
            ),
        }
        record["local_file"] = ""
        record["image_url"] = ""
        record["thumbnail_url"] = ""
        record["bytes"] = 0
        record["sha256"] = ""
        record["confidence"] = "rejected-reference"
        record["match_scope"] = "not-a-reference"
    missing = set(roles) - found
    if missing:
        raise ValueError(
            "source manifest records are missing for: " + ", ".join(sorted(missing))
        )
    _update_manifest_summary(manifest)
    return previous_paths


def _update_manifest_summary(manifest: dict[str, Any]) -> None:
    records = [
        record
        for record in manifest.get("roles", [])
        if isinstance(record, dict)
    ]
    downloaded = [
        record for record in records if record.get("local_file") and record.get("sha256")
    ]
    source_counts: dict[str, int] = {}
    for record in downloaded:
        source = str(record.get("source_kind") or "unresolved")
        source_counts[source] = source_counts.get(source, 0) + 1
    manifest["summary"] = {
        "collected": len(downloaded),
        "missing": len(records) - len(downloaded),
        "by_source": dict(sorted(source_counts.items())),
    }


def _update_collection_report(
    report: dict[str, Any],
    manifest: Mapping[str, Any],
) -> None:
    records = [
        record
        for record in manifest.get("roles", [])
        if isinstance(record, dict)
    ]
    missing = [
        str(record.get("key") or "")
        for record in records
        if not record.get("local_file") and record.get("key")
    ]
    summary = manifest.get("summary")
    if not isinstance(summary, Mapping):
        downloaded = [
            record
            for record in records
            if record.get("local_file") and record.get("sha256")
        ]
        summary = {
            "collected": len(downloaded),
            "missing": len(records) - len(downloaded),
            "by_source": {},
        }
    report["summary"] = {
        "collected": int(summary.get("collected") or 0),
        "missing": int(summary.get("missing") or len(missing)),
        "by_source": copy.deepcopy(summary.get("by_source") or {}),
    }
    report["missing"] = sorted(missing)
    report["ready"] = not missing
    report["policy"] = (
        "Generation must not start from prompt DNA alone. Each role needs one "
        "locally stored and identity-verified reference image; rejected images "
        "are recorded as missing and use project-designed identity cards."
    )


def apply_curation_to_documents(
    curation_doc: Mapping[str, Any],
    *,
    bibles: Mapping[str, dict[str, Any]],
    reference_audit: dict[str, Any],
    source_manifest: dict[str, Any],
    cards_document: dict[str, Any],
) -> AppliedDocuments:
    curation = copy.deepcopy(dict(curation_doc))
    roles = curation.get("roles")
    if not isinstance(roles, dict):
        raise ValueError("curation roles must be an object")
    updated_bibles = {
        library_id: copy.deepcopy(document)
        for library_id, document in bibles.items()
    }
    cards = copy.deepcopy(cards_document)
    card_map = cards.setdefault("cards", {})
    if not isinstance(card_map, dict):
        raise ValueError("identity cards document has no cards object")
    for role_id, entry in roles.items():
        if not isinstance(entry, dict):
            raise ValueError(f"curation entry must be an object: {role_id}")
        seen = False
        for bible in updated_bibles.values():
            role = bible.get("roles", {}).get(role_id)
            if not isinstance(role, dict):
                continue
            seen = True
            previous = _reference_previous(role)
            existing_rejection = role.get("rejected_reference")
            existing_rejection = (
                existing_rejection
                if isinstance(existing_rejection, Mapping)
                else {}
            )
            role["reference_status"] = "no-reliable-portrait"
            _clear_reference_fields(role)
            role["reference_audit_reason"] = str(entry["reason"])
            role["rejected_reference"] = {
                "role_ids": [role_id],
                "local_file": str(
                    next(
                        (
                            record.get("rejection", {}).get(
                                "previous_local_file",
                                "",
                            )
                            or record.get("local_file", "")
                            or previous.get("reference_file", "")
                            for record in source_manifest.get("roles", [])
                            if isinstance(record, dict) and record.get("key") == role_id
                        ),
                        "",
                    )
                    or existing_rejection.get("local_file", "")
                ),
                "source_title": next(
                    (
                        str(record.get("title") or "")
                        for record in source_manifest.get("roles", [])
                        if isinstance(record, dict) and record.get("key") == role_id
                    ),
                    str(existing_rejection.get("source_title") or ""),
                ),
                "source_page": previous.get(
                    "reference_url",
                    existing_rejection.get("source_page", ""),
                ),
                "reason_code": str(entry["reason_code"]),
                "reason": str(entry["reason"]),
                "reviewed_at": str(
                    entry.get("reviewed_at")
                    or curation.get("reviewed_at")
                    or date.today().isoformat()
                ),
                "quarantine_path": str(
                    existing_rejection.get("quarantine_path") or ""
                ),
                "previous": previous,
            }
            _apply_role_description(role, entry)
        if not seen:
            raise ValueError(f"curated role does not exist in any bible: {role_id}")
        card = entry.get("identity_card")
        if not isinstance(card, dict):
            raise ValueError(f"curated role has no identity card: {role_id}")
        identity_cards.validate_card(role_id, card)
        card_map[role_id] = copy.deepcopy(card)
    _update_reference_audit(reference_audit, curation)
    _update_source_manifest(source_manifest, curation)
    return AppliedDocuments(
        curation=curation,
        bibles=updated_bibles,
        reference_audit=reference_audit,
        source_manifest=source_manifest,
        identity_cards=cards,
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def move_reference_to_quarantine(
    source: Path,
    *,
    source_root: Path,
    quarantine_root: Path,
) -> Path:
    source = source.resolve()
    source_root = source_root.resolve()
    quarantine_root = quarantine_root.resolve()
    try:
        relative = source.relative_to(source_root)
    except ValueError as error:
        raise ValueError(
            f"reference is outside source root: {source} not under {source_root}"
        ) from error
    destination = quarantine_root / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        destination = destination.with_name(
            f"{destination.stem}.{_sha256(source)[:12]}{destination.suffix}"
        )
    shutil.move(str(source), str(destination))
    return destination


def quarantine_reference_crops(
    role_ids: Sequence[str],
    *,
    crop_root: Path,
    quarantine_root: Path,
) -> dict[str, Path]:
    moved: dict[str, Path] = {}
    destination_root = quarantine_root / "reference_heads"
    for role_id in role_ids:
        source = next(
            (
                candidate
                for suffix in (".png", ".jpg", ".jpeg", ".webp")
                if (candidate := crop_root / f"{role_id}{suffix}").is_file()
            ),
            None,
        )
        destination = destination_root / f"{role_id}.png"
        if source is None:
            recovered = next(
                (
                    candidate
                    for candidate in destination_root.glob(f"{role_id}.*")
                    if candidate.is_file()
                ),
                None,
            )
            if recovered is not None:
                moved[role_id] = recovered
            continue
        destination = destination_root / source.name
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            destination = destination.with_name(
                f"{destination.stem}.{_sha256(source)[:12]}{destination.suffix}"
            )
        shutil.move(str(source), str(destination))
        moved[role_id] = destination
    return moved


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


def render_curation_markdown(curation_doc: Mapping[str, Any]) -> str:
    roles = curation_doc.get("roles")
    if not isinstance(roles, Mapping):
        raise ValueError("curation roles must be an object")
    lines = [
        "# 无可靠参考图人物描述",
        "",
        f"复核日期：`{curation_doc.get('reviewed_at', '')}`",
        "",
        (
            "本轮移除的高风险参考图均不再作为身份依据。下列人物统一标记为"
            "“无可靠参考图”，人物图描述属于项目想象，不主张历史真人长相。"
        ),
        "",
        "| 角色 | 状态 | 移除原因 | 中文审阅 | 造型依据 | 差异锚点 | 六维视觉依据 | 英文身份摘要 | 服饰与轮廓 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for role_id, entry in roles.items():
        reason_code = str(entry.get("reason_code") or "")
        reason_label = {
            "modern-media-image": "现代影视/演员图",
            "wrong-person-source": "错误人物",
            "wrong-semantic-match": "同名异物",
            "non-portrait-reference": "非人物肖像",
            "contextual-non-portrait-photo": "环境照片",
            "generic-unverified-reference": "通用未核验图",
            "unverified-modern-illustration": "现代插画",
            "wrong-context-reference": "错误语境",
        }.get(reason_code, reason_code)
        card = entry.get("identity_card")
        if not isinstance(card, Mapping):
            raise ValueError(f"curation role has no identity card: {role_id}")
        basis = card.get("basis")
        anchors = card.get("differentiation", {}).get("anchors", {})
        visual_basis = card.get("visual_basis")
        if (
            not isinstance(basis, Mapping)
            or not isinstance(anchors, Mapping)
            or not isinstance(visual_basis, Mapping)
        ):
            raise ValueError(f"curation role has incomplete identity card: {role_id}")
        anchor_text = "；".join(
            [
                f"结构锚点={str(anchors.get('structure') or '').strip()}",
                f"皮相锚点={str(anchors.get('surface') or '').strip()}",
                f"举止锚点={str(anchors.get('bearing') or '').strip()}",
            ]
        )
        visual_basis_text = "；".join(
            [
                f"身份压力={str(visual_basis.get('identity_pressure') or '').strip()}",
                f"社会剪影={str(visual_basis.get('social_silhouette') or '').strip()}",
                f"年龄风化={str(visual_basis.get('age_and_weathering') or '').strip()}",
                f"服饰构造={str(visual_basis.get('costume_construction') or '').strip()}",
                f"习惯动作={str(visual_basis.get('habitual_motion') or '').strip()}",
                f"专属细节={str(visual_basis.get('non_generic_detail') or '').strip()}",
            ]
        )
        lines.append(
            "| "
            + " | ".join(
                [
                    str(entry.get("display_name") or role_id),
                    "无可靠参考图",
                    reason_label,
                    str(card.get("review_zh") or ""),
                    str(basis.get("rationale_zh") or ""),
                    anchor_text,
                    visual_basis_text,
                    str(entry.get("identity_dna") or ""),
                    str(entry.get("costume") or ""),
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "## 使用规则",
            "",
            "- 不得从上述旧图、同名搜索结果、演员照或影视剧截图恢复身份参考。",
            "- 生成时只提交 `assets/style/609_style_board_no_face.png`。",
            "- 身份结构使用角色圣经中的 `identity_card` 与 `portrait_description`。",
            "- 中文审阅用于人工核查造型依据；六维视觉依据、英文身份摘要和三类差异锚点继续驱动生图。",
            "- 描述中的面部差异来自职业、年龄、服饰、行为和冲突约束，不用于推断族裔、宗教或道德。",
            "",
        ]
    )
    return "\n".join(lines)


def _filter_image_metadata(
    metadata: dict[str, Any],
    *,
    removed_paths: set[Path],
) -> None:
    images = metadata.get("images")
    if not isinstance(images, list):
        return
    kept = []
    resolved_removed = {path.resolve() for path in removed_paths}
    removed_names = {path.name for path in removed_paths}
    for item in images:
        if not isinstance(item, dict):
            continue
        path = Path(str(item.get("path") or ""))
        if path.resolve() in resolved_removed or path.name in removed_names:
            continue
        kept.append(item)
    metadata["images"] = kept
    metadata["image_count"] = len(kept)


def write_documents(
    applied: AppliedDocuments,
    *,
    bible_paths: Mapping[str, Path],
    audit_path: Path,
    manifest_path: Path,
    cards_path: Path,
    report_path: Path,
    markdown_path: Path,
) -> None:
    for library_id, path in bible_paths.items():
        _atomic_json(path, applied.bibles[library_id])
    _atomic_json(audit_path, applied.reference_audit)
    _atomic_json(manifest_path, applied.source_manifest)
    _atomic_json(cards_path, applied.identity_cards)
    report = {
        "schema_version": 1,
        "reviewed_at": applied.curation.get("reviewed_at"),
        "roles": sorted(applied.curation.get("roles", {})),
        "summary": {
            "roles": len(applied.curation.get("roles", {})),
            "identity_cards": len(applied.curation.get("roles", {})),
            "reference_audit_rejected": applied.reference_audit.get("summary", {}).get(
                "rejected_references", 0
            ),
            "source_manifest_missing": applied.source_manifest.get("summary", {}).get(
                "missing", 0
            ),
        },
    }
    _atomic_json(report_path, report)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(
        render_curation_markdown(applied.curation),
        encoding="utf-8",
        newline="\n",
    )


def apply_quarantine_locations(
    applied: AppliedDocuments,
    *,
    paths: Mapping[str, Mapping[str, str]],
    quarantine_root: Path,
) -> dict[str, Path]:
    moved: dict[str, Path] = {}
    for role_id, values in paths.items():
        relative = str(values.get("local_file") or "")
        if not relative:
            continue
        source = ROOT / relative
        if source.is_file():
            destination = move_reference_to_quarantine(
                source,
                source_root=ROOT / "character_refs" / "web_source",
                quarantine_root=quarantine_root,
            )
        else:
            recovered = quarantine_root / source.name
            if not recovered.is_file():
                continue
            destination = recovered
        moved[role_id] = destination
        for bible in applied.bibles.values():
            role = bible.get("roles", {}).get(role_id)
            if isinstance(role, dict) and isinstance(role.get("rejected_reference"), dict):
                role["rejected_reference"]["quarantine_path"] = str(destination)
        for record in applied.source_manifest.get("roles", []):
            if isinstance(record, dict) and record.get("key") == role_id:
                rejection = record.setdefault("rejection", {})
                if isinstance(rejection, dict):
                    rejection["quarantine_path"] = str(destination)
        for record in applied.reference_audit.get("references", []):
            if (
                isinstance(record, dict)
                and role_id in [str(value) for value in record.get("role_ids", [])]
            ):
                record["quarantine_path"] = str(destination)
    return moved


def update_head_plan_manifests(
    manifest_paths: Sequence[Path],
    *,
    roles: Mapping[str, Mapping[str, Any]],
    curation_doc: Mapping[str, Any],
    style_reference: Path,
) -> None:
    curated = curation_doc.get("roles")
    if not isinstance(curated, Mapping):
        raise ValueError("curation roles must be an object")
    reference_text = style_reference.resolve().as_posix()
    for path in manifest_paths:
        if not path.is_file():
            continue
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = list(reader.fieldnames or ())
            rows = list(reader)
        if not fields:
            continue
        changed = False
        for row in rows:
            role_id = str(row.get("role_id") or "")
            role = roles.get(role_id)
            if role_id not in curated or not isinstance(role, Mapping):
                continue
            stage_id = str(row.get("stage_id") or "prime")
            row["prompt"] = identity_cards.build_description_prompt(
                display_name=str(row.get("display_name") or role.get("display_name") or role_id),
                role_id=role_id,
                role=role,
                stage_id=stage_id,
            )
            row["negative_prompt"] = identity_cards.build_description_negative_prompt(role)
            row["ref_image"] = reference_text
            row["ref_images_json"] = json.dumps([reference_text], ensure_ascii=False)
            row["reference_tier"] = "E"
            row["reference_mode"] = "description"
            row["reference_source"] = reference_text
            row["conflict_roles"] = json.dumps(
                identity_cards.conflict_role_ids(role, role_id=role_id),
                ensure_ascii=False,
            )
            changed = True
        if not changed:
            continue
        temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        try:
            with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def update_head_plan_document(
    plan: dict[str, Any],
    *,
    curation_doc: Mapping[str, Any],
    style_reference: Path,
    roles: Mapping[str, Any] | None = None,
) -> None:
    curated = curation_doc.get("roles")
    if not isinstance(curated, Mapping):
        raise ValueError("curation roles must be an object")
    crops = plan.get("reference_crops")
    relevant_roles = (
        set(curated) & set(roles or {})
        if roles is not None
        else set(curated) & set(crops)
        if isinstance(crops, dict)
        else set()
    )
    if isinstance(crops, dict):
        for role_id in set(curated) - relevant_roles:
            crops.pop(role_id, None)
        for role_id in sorted(relevant_roles):
            entry = curated[role_id]
            crops[role_id] = {
                "status": "rejected-reference",
                "reason_code": str(entry.get("reason_code") or ""),
                "reason": str(entry.get("reason") or ""),
                "replacement_reference": style_reference.resolve().as_posix(),
            }
    plan["no_reference_curation"] = {
        "reviewed_at": curation_doc.get("reviewed_at"),
        "roles": sorted(relevant_roles),
        "style_reference": style_reference.resolve().as_posix(),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Reject high-risk reference images, mark roles as having no reliable "
            "portrait, and attach complete project-designed identity cards."
        )
    )
    parser.add_argument("--curation", type=Path, default=DEFAULT_CURATION)
    parser.add_argument("--enrichment", type=Path, default=DEFAULT_ENRICHMENT)
    parser.add_argument("--cards", type=Path, default=DEFAULT_CARDS)
    parser.add_argument("--audit", type=Path, default=DEFAULT_AUDIT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--image-metadata", type=Path, default=DEFAULT_IMAGE_METADATA)
    parser.add_argument(
        "--collection-report",
        type=Path,
        default=DEFAULT_COLLECTION_REPORT,
    )
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    parser.add_argument("--quarantine-root", type=Path, default=DEFAULT_QUARANTINE_ROOT)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)

    try:
        curation_doc = load_curation(
            args.curation,
            enrichment_path=args.enrichment,
        )
        bibles = {key: _load_json(path) for key, path in DEFAULT_BIBLES.items()}
        audit = _load_json(args.audit)
        manifest = _load_json(args.manifest)
        cards = load_identity_cards(args.cards)
        applied = apply_curation_to_documents(
            curation_doc,
            bibles=bibles,
            reference_audit=audit,
            source_manifest=manifest,
            cards_document=cards,
        )
        previous_paths = {
            role_id: {
                "local_file": str(
                    next(
                        (
                            record.get("rejection", {}).get("previous_local_file", "")
                            for record in applied.source_manifest.get("roles", [])
                            if isinstance(record, dict) and record.get("key") == role_id
                        ),
                        "",
                    )
                )
            }
            for role_id in applied.curation.get("roles", {})
        }
        if args.execute:
            apply_quarantine_locations(
                applied,
                paths=previous_paths,
                quarantine_root=args.quarantine_root,
            )
            crop_paths = quarantine_reference_crops(
                sorted(applied.curation.get("roles", {})),
                crop_root=DEFAULT_REFERENCE_CROP_DIR,
                quarantine_root=args.quarantine_root,
            )
        else:
            crop_paths = {}
        write_documents(
            applied,
            bible_paths=DEFAULT_BIBLES,
            audit_path=args.audit,
            manifest_path=args.manifest,
            cards_path=args.cards,
            report_path=args.report,
            markdown_path=args.markdown,
        )
        roles = applied.bibles["609_882"].get("roles", {})
        manifest_paths = sorted(DEFAULT_HEAD_PLAN_DIR.glob("*.csv"))
        if DEFAULT_ENRICHED_MANIFEST.is_file():
            manifest_paths.append(DEFAULT_ENRICHED_MANIFEST)
        update_head_plan_manifests(
            manifest_paths,
            roles=roles,
            curation_doc=applied.curation,
            style_reference=DEFAULT_STYLE_REFERENCE,
        )
        if DEFAULT_HEAD_PLAN.is_file():
            plan = _load_json(DEFAULT_HEAD_PLAN)
            update_head_plan_document(
                plan,
                curation_doc=applied.curation,
                style_reference=DEFAULT_STYLE_REFERENCE,
                roles=roles,
            )
            crops = plan.get("reference_crops")
            if isinstance(crops, dict):
                for role_id, destination in crop_paths.items():
                    entry = crops.get(role_id)
                    if isinstance(entry, dict):
                        entry["quarantine_path"] = str(destination)
            _atomic_json(DEFAULT_HEAD_PLAN, plan)
        metadata = _load_json(args.image_metadata)
        removed_paths = {
            ROOT / values["local_file"]
            for values in previous_paths.values()
            if values["local_file"]
        }
        _filter_image_metadata(metadata, removed_paths=removed_paths)
        _atomic_json(args.image_metadata, metadata)
        collection_report = _load_json(args.collection_report)
        _update_collection_report(collection_report, applied.source_manifest)
        _atomic_json(args.collection_report, collection_report)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "roles": len(applied.curation.get("roles", {})),
                "mode": "execute" if args.execute else "dry-run",
                "report": str(args.report),
                "markdown": str(args.markdown),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
