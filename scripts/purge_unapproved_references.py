from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import math
import os
import re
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
REFERENCE_TABLE = ROOT / "character_refs" / "人物造型参考总表.csv"
REFERENCE_AUDIT = ROOT / "character_refs" / "_reference_audit.json"
IDENTITY_CARDS = ROOT / "character_refs" / "_identity_cards.json"
SOURCE_MANIFEST = (
    ROOT / "character_refs" / "web_source" / "_character_reference_manifest.json"
)
IMAGE_METADATA = ROOT / "character_refs" / "web_source" / "_image_metadata.json"
COLLECTION_REPORT = (
    ROOT / "character_refs" / "web_source" / "_character_reference_report.json"
)
DEFAULT_REPORT = (
    ROOT / "character_refs" / "_non_person_reference_cleanup_20261210.json"
)
DEFAULT_MARKDOWN = (
    ROOT / "docs" / "NON_PERSON_REFERENCE_CLEANUP_20261210.md"
)
DEFAULT_QUARANTINE_ROOT = (
    ROOT.parent
    / "ming-dynasty-portrait_quarantine"
    / "20261210_non_person_reference_cleanup"
)
BIBLE_PATHS = {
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
REJECTION_CODE = "non-person-or-unidentified-reference"
REJECTION_REASON = (
    "现存图片未通过单人物与目标身份核验，画面不能证明是该人物的可靠人物参考；"
    "已移入可恢复隔离区，并按无参考图处理。"
)
IDENTITY_READ_OVERRIDES = {
    "jiang_bin": (
        "Jiang Bin carries the swagger of a frontier officer promoted far beyond "
        "his discipline: a hard broad face, fierce black brows, bold eyes and a "
        "heavy moustache sit above dark red campaign armor. The black cloak and "
        "practical helmet make coercion look mobile, while his straight aggressive "
        "stare reads as a court favorite who mistakes fear for loyalty."
    ),
    "li_shishi": (
        "Li Shishi looks like an old scholar whose learning has turned corrosive: "
        "a long elderly face, high forehead, narrow measuring eyes and a thin white "
        "beard frame a dark purple rebel-court robe. His black cap and spare posture "
        "suggest faded patience, while the inward-set gaze makes resentment feel "
        "more consequential than physical force."
    ),
    "li_xian": (
        "Li Xian is the image of a stabilizing grand secretary: a long balanced "
        "official face, calm brows, clear eyes and a thin grey beard held inside a "
        "dark blue robe and black gauze cap. Nothing in the silhouette is flamboyant; "
        "the patient mouth and level gaze suggest an administrator who wins by "
        "remembering precedents and refusing unnecessary theatricality."
    ),
    "liang_fang": (
        "Liang Fang presents a soft round eunuch face that makes palace access look "
        "pleasant rather than threatening. Narrow eyes, smooth brows and a thin "
        "moustache sit above a gold-trimmed dark palace robe; the cushioned cheeks "
        "and ingratiating half-smile conceal an acquisitive fixer who trades secrets "
        "with delicate, persistent pressure."
    ),
    "liu_yangzheng": (
        "Liu Yangzheng has the sharp frame of a rebel ideologue possessed by his own "
        "argument: a lean face, arched brows, bright eyes and a thin black beard above "
        "a dark red adviser robe. The black scholar cap keeps him visually close to "
        "court learning, but the forward intensity and narrow jaw turn scholarship "
        "into prophecy and agitation."
    ),
    "ma_shun": (
        "Ma Shun reads as a palace enforcer with too much borrowed authority: a "
        "narrow face, thin brows, small eyes and a sparse moustache sharpen the "
        "contemptuous set of his mouth. The black guard cap and dark brocade uniform "
        "close around rigid shoulders, producing a silhouette that is always ready "
        "to punish before it has understood the political room."
    ),
    "qian_huanghou": (
        "Empress Qian is built around endurance rather than display: a gentle long "
        "palace face, soft brows, patient eyes and a composed mouth sit above a plain "
        "dark red robe with restrained gold embroidery. Her quiet vertical silhouette "
        "and self-effacing gaze make loyalty feel internal and costly, not ceremonial."
    ),
    "qian_ning": (
        "Qian Ning combines a handsome soft face with the polished menace of a secret "
        "police favorite. Narrow eyes, smooth brows and a thin moustache sit above an "
        "ornate cap and black brocade uniform; the elegant surface and faint smile "
        "suggest charm converted into corruption and personal insecurity."
    ),
    "qiu_fu": (
        "Qiu Fu looks like a veteran cavalry commander whose confidence has hardened "
        "into impatience: a square weathered face, thick brows, hard eyes and a dense "
        "grey-black beard anchor heavy northern-campaign armor and a commander helmet. "
        "The broad cloak and blunt frontal posture imply pursuit, speed and the danger "
        "of overcommitting after early success."
    ),
    "ryu_seong_ryong": (
        "Ryu Seong-ryong reads as a Korean statesman balancing diplomacy under "
        "emergency: a refined scholar-official face, high forehead, calm brows, "
        "thoughtful eyes and a thin black beard sit above a pale blue official robe "
        "with dark trim. The horsehair cap and restrained posture signal analysis, "
        "protocol and patient strategic calculation rather than battlefield swagger."
    ),
    "shang_ming": (
        "Shang Ming has the smooth broad face of a palace operator who survives by "
        "making himself useful and remembering every slight. Narrow eyes, soft brows "
        "and a thin moustache sit above a dark green embroidered robe and black eunuch "
        "cap; the mild surface and watchful stillness suggest patient, quietly "
        "vindictive intelligence."
    ),
    "sheng_yong": (
        "Sheng Yong is a defensive loyalist commander drawn for endurance: a long "
        "weathered face, level brows, steady eyes and a compact black beard sit above "
        "dark red field armor and a plain helmet. The blue military robe and organized "
        "shoulders make patience look tactical, with danger concentrated in his refusal "
        "to abandon a position."
    ),
    "shimazu_yoshihiro": (
        "Shimazu Yoshihiro is shaped as a Sengoku veteran who becomes more dangerous "
        "when the line breaks: a scarred broad face, heavy brows, fearless narrowed "
        "eyes, flattened nose and grey-black beard sit inside dark red and black armor. "
        "Wide shoulder guards and a battered helmet turn retreat into a controlled "
        "counterattack rather than a loss of nerve."
    ),
    "song_yingchang": (
        "Song Yingchang reads as a hardline war minister operating through paperwork "
        "and command: a lean rectangular face, severe straight brows, unyielding eyes "
        "and a short black beard sit above a dark blue military-administrator robe. "
        "The black gauze cap and leather belt keep the silhouette institutional, "
        "disciplined and diplomatically uncompromising."
    ),
    "sun_chuanting": (
        "Sun Chuanting looks organized to the point of severity: a square determined "
        "face, heavy brows, focused eyes and dense black beard sit above dark indigo "
        "field armor worn over crimson cloth. The practical helmet and long sword "
        "support a relentless commander whose authority comes from logistics, drill "
        "and a refusal to waste motion."
    ),
    "sun_taihou": (
        "Empress Dowager Sun is a political matriarch rather than a decorative palace "
        "figure: a strong oval face, sharp brows, forceful eyes and a controlled mouth "
        "sit beneath formal hairpins and dark crimson phoenix embroidery. The heavy "
        "ceremonial silhouette makes protection, suspicion and dynastic ruthlessness "
        "feel like parts of the same authority."
    ),
    "tang_shunzhi": (
        "Tang Shunzhi has the spare intensity of a military theorist who has stripped "
        "his life to study and reform: a broad brow, sharp eyes, hollow cheeks and a "
        "sparse pointed beard sit above a worn dark blue cotton robe. The plain cap "
        "and leather belt remove courtly display, leaving only intellectual pressure "
        "and physical austerity."
    ),
    "tang_yin": (
        "Tang Yin carries the contradiction of a brilliant artist who is also his own "
        "worst enemy: expressive brows, bright melancholy eyes and a thin moustache "
        "animate a refined handsome face. The pale blue literati robe, black cap and "
        "ink-stained sleeves turn wit, pride and self-destruction into a visible "
        "studio-and-tavern identity."
    ),
    "wang_jiabing": (
        "Wang Jiabing is drawn as an unbending grand secretary: a long upright face, "
        "thick brows, steady eyes, broad nose and dense short beard sit inside a dark "
        "green robe with a plain belt. The black gauze cap and vertical posture make "
        "principle feel structural, while the fixed gaze leaves little room for "
        "courtly compromise."
    ),
    "wang_qiong": (
        "Wang Qiong looks like a minister who spots talent and takes political risks "
        "before others are ready: a broad capable face, heavy brows, decisive eyes and "
        "a dense black beard sit above a dark red war-ministry robe. The wide belt and "
        "black gauze cap emphasize practical confidence rather than ceremonial caution."
    ),
    "wang_yue": (
        "Wang Yue is an exposed loyalist inside palace politics: an upright narrow "
        "eunuch face, straight brows, honest eyes and a thin black beard sit above an "
        "austere dark blue robe and black cap. The lean silhouette and direct bearing "
        "make forthright speech look both admirable and politically dangerous."
    ),
    "wang_zhen": (
        "Wang Zhen wears catastrophic ambition behind a deceptively soft face: pale "
        "skin, narrow eyes, plucked brows and a mild mouth sit above a dark purple "
        "ceremonial robe with gold trim. The black eunuch cap and polished costume "
        "advertise access and vanity, while the composed smile suggests insecurity "
        "capable of dragging an army into disaster."
    ),
    "xi_shu": (
        "Xi Shu is a doctrinal administrator rather than a warrior: a long scholarly "
        "face, high brow, calm eyes and a thin grey beard sit under a black gauze cap "
        "and inside a dark green ritual robe. The restrained mouth and adaptable gaze "
        "suggest learned pragmatism, procedural caution and survival through careful "
        "political reading."
    ),
    "xu_tai": (
        "Xu Tai projects privilege as military entitlement: a broad aristocratic face, "
        "bold brows, proud eyes and a thick moustache sit above ornate dark-red noble "
        "armor, a black cloak and a decorated helmet. The expensive silhouette and "
        "boastful frontal stare imply aggression protected by rank rather than proven "
        "battlefield judgment."
    ),
    "yang_hong": (
        "Yang Hong is a border defender whose authority comes from repetition and "
        "survival: a weathered broad face, heavy brows, calm eyes and dense grey-black "
        "beard sit above dark steel armor, a red commander cloak and battered helmet. "
        "The grounded stance makes stoicism look operational, with experience visible "
        "in the absence of unnecessary movement."
    ),
    "yang_pu": (
        "Yang Pu represents patient institutional power: a quiet broad face, mild "
        "brows, calm eyes and a thin grey beard sit under a black gauze cap and inside "
        "a dark green grand-secretary robe. The humane mouth and unhurried posture "
        "suggest a minister who survives purges through restraint, precedent and "
        "careful personal decency."
    ),
    "yang_xian": (
        "Yang Xian looks like an investigator who cannot stop interrogating the room: "
        "a sharp narrow face, high brows, quick suspicious eyes and a tense mouth sit "
        "above a dark blue official robe. The black censor cap and narrow belt sharpen "
        "a brittle silhouette associated with clever accusations, harsh procedure and "
        "self-destructive political aggression."
    ),
    "zhang_cai": (
        "Zhang Cai packages corruption as administrative charm: a handsome narrow "
        "face, smooth brows, calculating eyes and a neat moustache sit above expensive "
        "trim on a dark red official robe. The black gauze cap completes a polished "
        "court surface that suggests tactical intelligence and quiet self-interest."
    ),
    "zhang_fu": (
        "Zhang Fu is a seasoned expeditionary commander with aristocratic confidence: "
        "a long face, strong brows, calm eyes and a short black beard sit above ornate "
        "dark-red marshal armor and a formal helmet. The black cloak and balanced "
        "posture imply competence, political seasoning and a pride that expects "
        "obedience without raising its voice."
    ),
    "zhang_huanghou": (
        "Empress Zhang projects direct dynastic authority: a handsome strong palace "
        "face, bold brows, direct eyes and a firm mouth sit below formal hairpins and "
        "above dark red phoenix embroidery. The frontal posture makes motherhood and "
        "political force inseparable, with no attempt to soften the message through "
        "ornamental sweetness."
    ),
    "zhang_min": (
        "Zhang Min carries the fear of a palace secret-keeper rather than the swagger "
        "of a power broker: a round cautious face, soft brows, worried eyes and a faint "
        "moustache sit above a plain dark green robe. The black cap and compressed "
        "shoulders make compassion, moral burden and the anticipation of punishment "
        "read at once."
    ),
    "zhang_yong": (
        "Zhang Yong is a crisis operator in military-eunuch clothing: a broad face, "
        "heavy brows, shrewd eyes and a thick black moustache sit above a dark red "
        "robe worn over light armor. The black cap and practical layers suggest bold "
        "opportunism, negotiation and usefulness when formal authority begins to fail."
    ),
    "zhu_chenhao": (
        "Zhu Chenhao looks like a prince who has mistaken theatrical entitlement for "
        "strategy: a broad arrogant face, heavy brows, restless eyes and a thick black "
        "moustache sit beneath a plumed helmet and ornate red armor. The costly noble "
        "robe and aggressive display promise spectacle more readily than disciplined "
        "military judgment."
    ),
    "zhu_neng": (
        "Zhu Neng is built as the physical spearhead of the Yan loyalists: a broad "
        "young martial face, heavy brows, bold eyes and a short moustache sit above "
        "dark red assault armor and a plain helmet. The crimson sash and direct stance "
        "make courage feel immediate, physical and total rather than cautious or "
        "courtly."
    ),
}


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


def _normalized_path(value: object) -> str:
    return str(value or "").replace("\\", "/").lstrip("./")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def latest_reference_audit_by_role(
    audit: Mapping[str, Any],
) -> dict[str, Mapping[str, Any]]:
    index: dict[str, Mapping[str, Any]] = {}
    records = audit.get("references")
    if not isinstance(records, list):
        return index
    for record in records:
        if not isinstance(record, dict):
            continue
        rank = (
            str(record.get("reviewed_at") or ""),
            record.get("status") == "verified",
        )
        for role_id_value in record.get("role_ids", []):
            role_id = str(role_id_value or "").strip()
            if not role_id:
                continue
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


def load_reference_table(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return {
        str(row.get("角色ID") or "").strip(): row
        for row in rows
        if str(row.get("角色ID") or "").strip()
    }


@dataclass(frozen=True)
class PurgeTarget:
    role_id: str
    display_name: str
    library_id: str
    relative_path: str
    sha256: str
    reference_url: str
    role: Mapping[str, Any]
    table_row: Mapping[str, str]


def find_purge_targets(
    *,
    bibles: Mapping[str, Mapping[str, Any]],
    table_rows: Mapping[str, Mapping[str, str]],
    audit: Mapping[str, Any],
    root: Path = ROOT,
) -> dict[str, PurgeTarget]:
    audit_by_role = latest_reference_audit_by_role(audit)
    targets: dict[str, PurgeTarget] = {}
    for library_id, bible in bibles.items():
        roles = bible.get("roles")
        if not isinstance(roles, Mapping):
            continue
        for role_id_value, role_value in roles.items():
            if not isinstance(role_value, Mapping):
                continue
            role_id = str(role_id_value)
            relative_path = _normalized_path(role_value.get("reference_file"))
            if not relative_path:
                continue
            audit_record = audit_by_role.get(role_id)
            if (
                audit_record is not None
                and audit_record.get("status") == "verified"
                and audit_record.get("person_or_statue") is True
            ):
                continue
            table_row = table_rows.get(role_id)
            if table_row is None:
                continue
            if _normalized_path(table_row.get("参考图路径")):
                continue
            path = root / relative_path
            if not path.is_file():
                raise ValueError(
                    f"unapproved reference file is missing for {role_id}: {path}"
                )
            current = targets.get(role_id)
            sha256 = _sha256(path)
            if current is not None:
                if current.relative_path != relative_path:
                    raise ValueError(
                        f"role has conflicting reference paths: {role_id}"
                    )
                continue
            targets[role_id] = PurgeTarget(
                role_id=role_id,
                display_name=str(
                    role_value.get("display_name")
                    or table_row.get("人物")
                    or role_id
                ),
                library_id=str(library_id),
                relative_path=relative_path,
                sha256=sha256,
                reference_url=str(role_value.get("reference_url") or ""),
                role=role_value,
                table_row=dict(table_row),
            )
    return targets


def merge_roles(
    bibles: Mapping[str, Mapping[str, Any]],
) -> dict[str, Mapping[str, Any]]:
    merged: dict[str, Mapping[str, Any]] = {}
    for bible in bibles.values():
        roles = bible.get("roles")
        if isinstance(roles, Mapping):
            merged.update(
                {
                    str(role_id): role
                    for role_id, role in roles.items()
                    if isinstance(role, Mapping)
                }
            )
    return merged


def _tokens(value: object) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z]+", str(value or "").lower())
        if len(token) > 3
    }


def _jaccard(first: set[str], second: set[str]) -> float:
    if not first or not second:
        return 0.0
    return len(first & second) / len(first | second)


def _nearest_conflicts(
    role_id: str,
    role: Mapping[str, Any],
    roles: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, str]]:
    own = _tokens(
        " ".join(
            str(role.get(field) or "")
            for field in ("identity_dna", "costume", "archetype")
        )
    )
    ranked: list[tuple[float, str, Mapping[str, Any]]] = []
    for other_id, other in roles.items():
        if other_id == role_id:
            continue
        value = " ".join(
            str(other.get(field) or "")
            for field in ("identity_dna", "costume", "archetype")
        )
        if not value.strip():
            continue
        ranked.append((_jaccard(own, _tokens(value)), other_id, other))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    result = []
    for _, other_id, other in ranked[:3]:
        result.append(
            {
                "role_id": other_id,
                "reserved_traits": str(
                    other.get("identity_dna")
                    or other.get("archetype")
                    or other_id
                )[:180],
            }
        )
    if len(result) != 3:
        raise ValueError(f"cannot find three visual conflicts for {role_id}")
    return result


def _matching_phrase(
    phrases: Sequence[str],
    keywords: Sequence[str],
    fallback: str,
) -> str:
    for phrase in phrases:
        lowered = phrase.lower()
        if any(keyword in lowered for keyword in keywords):
            return phrase
    return fallback


def build_standard_identity_card(
    target: PurgeTarget,
    roles: Mapping[str, Mapping[str, Any]],
    conflict_roles: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    role = target.role
    display_name = target.display_name
    role_id = target.role_id
    identity_dna = str(role.get("identity_dna") or "").strip()
    costume = str(role.get("costume") or "").strip()
    archetype = str(role.get("archetype") or "").strip()
    if not identity_dna or not costume or not archetype:
        raise ValueError(f"role lacks identity inputs for card generation: {role_id}")
    phrases = [
        phrase.strip()
        for phrase in re.split(r"[,;]\s*", identity_dna)
        if phrase.strip()
    ]
    stages = role.get("stages")
    ages = []
    stage_prompts = []
    if isinstance(stages, Mapping):
        for stage in stages.values():
            if not isinstance(stage, Mapping):
                continue
            age = str(stage.get("age") or "").strip()
            prompt = str(stage.get("prompt") or "").strip()
            if age:
                ages.append(age)
            if prompt:
                stage_prompts.append(prompt)
    age_text = " / ".join(ages) or "project-defined age"
    face = {
        "silhouette_jaw": _matching_phrase(
            phrases,
            ("face", "jaw", "cheek", "chin"),
            f"{identity_dna[:90]} facial structure",
        ),
        "forehead_cheekbones": _matching_phrase(
            phrases,
            ("forehead", "cheekbone", "temple"),
            f"forehead and cheek planes shaped by the {archetype}",
        ),
        "brows": _matching_phrase(
            phrases,
            ("brow", "eyebrow"),
            f"brows matched to the {archetype}",
        ),
        "eyes": _matching_phrase(
            phrases,
            ("eye", "gaze", "lid"),
            f"eyes that carry the guarded focus of a {archetype}",
        ),
        "nose": _matching_phrase(
            phrases,
            ("nose", "bridge", "nostril"),
            f"nose proportioned for the {display_name} face",
        ),
        "mouth": _matching_phrase(
            phrases,
            ("mouth", "lip"),
            f"mouth held in the {archetype} set",
        ),
        "chin_facial_hair": _matching_phrase(
            phrases,
            ("chin", "beard", "moustache", "mustache"),
            f"chin and facial hair drawn for the {display_name} design",
        ),
        "skin_age": f"{age_text} complexion shaped by role, service and weather",
        "build_neck_posture": _matching_phrase(
            phrases,
            ("build", "neck", "shoulder", "posture", "stance"),
            f"bearing that communicates a {archetype}",
        ),
        "costume_cues": costume,
    }
    traits = []
    for phrase in phrases:
        if len(traits) >= 3:
            break
        if phrase not in traits:
            traits.append(phrase)
    for value in face.values():
        if len(traits) >= 3:
            break
        if value not in traits:
            traits.append(value)
    conflicts = _nearest_conflicts(role_id, role, conflict_roles or roles)
    conflict_ids = ", ".join(conflict["role_id"] for conflict in conflicts)
    identity_read = IDENTITY_READ_OVERRIDES.get(role_id) or (
        f"{display_name} ({role_id}) visual identity: {identity_dna}. "
        f"Costume construction: {costume}. Behavioral silhouette: {archetype}. "
        f"Stage evolution: {' '.join(stage_prompts) or age_text}. "
        f"Recognition anchors: {', '.join(traits)}. "
        f"Must remain visually distinct from {conflict_ids}."
    )
    return {
        "basis": {
            "kind": "project_inference",
            "historical_claim": False,
            "source_fields": sorted(identity_cards.REQUIRED_BASIS_FIELDS),
            "confidence": "project_design_only",
            "historical_appearance_evidence": "none_verified",
            "inference_rules": sorted(identity_cards.REQUIRED_INFERENCE_RULES),
        },
        "face": face,
        "distinctive_traits": traits,
        "visual_conflicts": conflicts,
        "identity_read": identity_read,
    }


def build_identity_cards(
    *,
    targets: Mapping[str, PurgeTarget],
    roles: Mapping[str, Mapping[str, Any]],
    role_scopes: Mapping[str, Mapping[str, Mapping[str, Any]]] | None = None,
    cards_document: Mapping[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    result = copy.deepcopy(dict(cards_document))
    cards = result.setdefault("cards", {})
    if not isinstance(cards, dict):
        raise ValueError("identity cards document has no cards object")
    generated: list[str] = []
    for role_id in sorted(targets):
        if isinstance(cards.get(role_id), dict):
            card = copy.deepcopy(cards[role_id])
        else:
            target = targets[role_id]
            conflict_scope = (
                (role_scopes or {}).get(target.library_id)
                or roles
            )
            card = build_standard_identity_card(
                target,
                roles,
                conflict_scope,
            )
            generated.append(role_id)
        for conflict in card.get("visual_conflicts", []):
            if not isinstance(conflict, dict):
                continue
            traits = str(conflict.get("reserved_traits") or "").strip()
            if len(traits) > 70:
                shortened = traits[:70].rsplit(" ", 1)[0].rstrip(" ,;")
                conflict["reserved_traits"] = shortened
        cards[role_id] = card
    required_roles = {
        role_id
        for role_id, role in roles.items()
        if role.get("reference_status")
        in {"no-reliable-portrait", "rejected-reference"}
    }
    required_roles.update(targets)
    report = identity_cards.audit_cards(
        cards,
        {"roles": roles},
        required_roles=required_roles,
    )
    if report.get("status") != "accepted":
        messages = "; ".join(
            f"{issue.get('role_id', '')}:{issue.get('code', '')}:"
            f"{issue.get('message', '')}"
            for issue in report.get("issues", [])[:12]
        )
        raise ValueError(f"identity-card audit rejected generated cards: {messages}")
    return result, generated


def _clear_reference_fields(role: dict[str, Any]) -> None:
    for field in REFERENCE_FIELDS:
        role[field] = ""


def apply_purge_to_documents(
    *,
    bibles: Mapping[str, Mapping[str, Any]],
    audit: dict[str, Any],
    source_manifest: dict[str, Any],
    cards_document: dict[str, Any],
    image_metadata: dict[str, Any],
    collection_report: dict[str, Any],
    targets: Mapping[str, PurgeTarget],
    quarantine_root: Path,
    reviewed_at: str,
    root: Path = ROOT,
) -> tuple[
    dict[str, dict[str, Any]],
    dict[str, Any],
    dict[str, Any],
    list[dict[str, str]],
]:
    updated_bibles = {
        library_id: copy.deepcopy(dict(document))
        for library_id, document in bibles.items()
    }
    quarantine_web_root = quarantine_root / "web_source"
    quarantine_paths: dict[str, Path] = {}
    for role_id, target in sorted(targets.items()):
        relative = Path(target.relative_path)
        try:
            rel_to_web = relative.relative_to("character_refs/web_source")
        except ValueError:
            rel_to_web = Path(relative.name)
        destination = quarantine_web_root / rel_to_web
        if destination.exists():
            destination = destination.with_name(
                f"{destination.stem}.{target.sha256[:12]}{destination.suffix}"
            )
        quarantine_paths[role_id] = destination

    generated_moves = []
    for role_id, target in sorted(targets.items()):
        source = root / target.relative_path
        try:
            source.resolve().relative_to(
                (root / "character_refs/web_source").resolve()
            )
        except ValueError as error:
            raise ValueError(
                f"reference is outside the managed web source root: {source}"
            ) from error
        generated_moves.append(
            {
                "role_id": role_id,
                "source": target.relative_path,
                "quarantine_path": str(quarantine_paths[role_id]),
                "sha256": target.sha256,
            }
        )

    cards = copy.deepcopy(cards_document.get("cards", {}))
    if not isinstance(cards, dict):
        raise ValueError("identity cards document has no cards object")

    for role_id, target in sorted(targets.items()):
        reason = REJECTION_REASON
        card = cards.get(role_id)
        if not isinstance(card, dict):
            raise ValueError(f"identity card is missing after generation: {role_id}")
        for bible in updated_bibles.values():
            role = bible.get("roles", {}).get(role_id)
            if not isinstance(role, dict):
                continue
            previous = {}
            existing_rejection = role.get("rejected_reference")
            if (
                isinstance(existing_rejection, Mapping)
                and isinstance(existing_rejection.get("previous"), Mapping)
            ):
                previous.update(copy.deepcopy(existing_rejection["previous"]))
            for field in REFERENCE_FIELDS:
                if role.get(field) not in ("", None):
                    previous[field] = role[field]
            role["reference_status"] = "no-reliable-portrait"
            _clear_reference_fields(role)
            role["reference_audit_reason"] = reason
            role["rejected_reference"] = {
                "role_ids": [role_id],
                "local_file": target.relative_path,
                "sha256": target.sha256,
                "source_title": str(target.table_row.get("图像/资料依据") or ""),
                "source_page": target.reference_url,
                "reason_code": REJECTION_CODE,
                "reason": reason,
                "reviewed_at": reviewed_at,
                "quarantine_path": str(quarantine_paths[role_id]),
                "previous": previous,
            }
            role["identity_card"] = copy.deepcopy(card)
            role["portrait_description"] = (
                identity_cards.face_summary(card)
                + " "
                + identity_cards.basis_note(card)
            )
            role["description_status"] = (
                "project_design_only_no_historical_likeness"
            )

    audit_by_role = latest_reference_audit_by_role(audit)
    for role_id, target in sorted(targets.items()):
        record = audit_by_role.get(role_id)
        if record is None or record.get("status") == "verified":
            record = {
                "role_ids": [role_id],
                "person": target.display_name,
            }
            audit.setdefault("references", []).append(record)
        record.update(
            {
                "role_ids": [role_id],
                "person": "",
                "local_file": target.relative_path,
                "sha256": target.sha256,
                "status": "rejected",
                "person_or_statue": False,
                "identity_confirmed": False,
                "source_confirmed": False,
                "source_kind": str(
                    target.role.get("reference_source_kind") or ""
                ),
                "source_title": str(
                    target.table_row.get("图像/资料依据") or ""
                ),
                "verified_source_page": target.reference_url,
                "verification_method": (
                    f"{reviewed_at} single-person and identity review"
                ),
                "reviewed_at": reviewed_at,
                "rejection_code": REJECTION_CODE,
                "rejection_reason": REJECTION_REASON,
                "quarantine_path": str(quarantine_paths[role_id]),
            }
        )
    update_audit_summary(audit)

    manifest_roles = source_manifest.get("roles")
    if not isinstance(manifest_roles, list):
        raise ValueError("source manifest has no roles list")
    manifest_by_role = {
        str(record.get("key") or ""): record
        for record in manifest_roles
        if isinstance(record, dict)
    }
    missing_manifest = set(targets) - set(manifest_by_role)
    if missing_manifest:
        raise ValueError(
            "source manifest roles are missing: "
            + ", ".join(sorted(missing_manifest))
        )
    for role_id, target in sorted(targets.items()):
        record = manifest_by_role[role_id]
        record["rejection"] = {
            "reason_code": REJECTION_CODE,
            "reason": REJECTION_REASON,
            "reviewed_at": reviewed_at,
            "previous_local_file": record.get("local_file")
            or target.relative_path,
            "previous_image_url": record.get("image_url") or "",
            "previous_thumbnail_url": record.get("thumbnail_url") or "",
            "previous_bytes": int(record.get("bytes") or 0),
            "previous_sha256": record.get("sha256") or target.sha256,
            "previous_source_page": record.get("source_page") or "",
            "previous_source_title": record.get("title") or "",
            "quarantine_path": str(quarantine_paths[role_id]),
        }
        record["local_file"] = ""
        record["image_url"] = ""
        record["thumbnail_url"] = ""
        record["bytes"] = 0
        record["sha256"] = ""
        record["confidence"] = "rejected-reference"
        record["match_scope"] = "not-a-reference"
    update_manifest_and_collection_summaries(source_manifest, collection_report)

    removed_paths = {
        _normalized_path(target.relative_path) for target in targets.values()
    }
    images = image_metadata.get("images")
    if isinstance(images, list):
        image_metadata["images"] = [
            item
            for item in images
            if not (
                isinstance(item, dict)
                and _normalized_path(item.get("path")) in removed_paths
            )
        ]
    image_metadata["image_count"] = len(image_metadata.get("images", []))

    return (
        updated_bibles,
        audit,
        source_manifest,
        generated_moves,
    )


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


def update_manifest_and_collection_summaries(
    manifest: dict[str, Any],
    report: dict[str, Any],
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
    source_counts: dict[str, int] = {}
    for record in downloaded:
        source = str(record.get("source_kind") or "unresolved")
        source_counts[source] = source_counts.get(source, 0) + 1
    missing = sorted(
        str(record.get("key") or "")
        for record in records
        if not record.get("local_file") and record.get("key")
    )
    manifest["summary"] = {
        "collected": len(downloaded),
        "missing": len(records) - len(downloaded),
        "by_source": dict(sorted(source_counts.items())),
    }
    report["summary"] = {
        "collected": len(downloaded),
        "missing": len(records) - len(downloaded),
        "by_source": dict(sorted(source_counts.items())),
    }
    report["missing"] = missing
    report["ready"] = not missing
    report["policy"] = (
        "Generation must not start from an unverified or non-person reference. "
        "Rejected files are quarantined, roles use project-designed identity cards."
    )


def execute_file_moves(
    moves: Sequence[Mapping[str, str]],
    *,
    root: Path = ROOT,
) -> None:
    for move in moves:
        source = root / str(move["source"])
        destination = Path(str(move["quarantine_path"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not source.is_file():
            raise ValueError(f"reference disappeared before quarantine: {source}")
        shutil.move(str(source), str(destination))


def _write_csv_atomic(
    path: Path,
    fieldnames: Sequence[str],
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
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def update_generation_manifests(
    *,
    role_ids: set[str],
    root: Path = ROOT,
) -> dict[str, int]:
    style_reference = root / "assets" / "style" / "609_style_board_no_face.png"
    if not style_reference.is_file():
        raise ValueError(f"style reference is missing: {style_reference}")
    style_text = style_reference.resolve().as_posix()
    cleared = 0
    description_mode = 0
    for path in sorted((root / "ai_manifests").rglob("*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = list(reader.fieldnames or ())
            rows = list(reader)
        if "name" not in fields:
            continue
        changed = False
        for row in rows:
            role_id = next(
                (
                    candidate
                    for candidate in role_ids
                    if str(row.get("name") or "").startswith(f"{candidate}_")
                ),
                "",
            )
            if not role_id:
                continue
            if "ref_image" in fields and row.get("ref_image"):
                row["ref_image"] = ""
                changed = True
                cleared += 1
            if "ref_images_json" in fields and row.get("ref_images_json") not in {
                "",
                "[]",
            }:
                row["ref_images_json"] = "[]"
                changed = True
        if changed:
            _write_csv_atomic(path, fields, rows)

    active_manifest_paths = sorted(
        (
            root
            / "productions"
            / "non_609_head_rebuild"
            / "planned"
            / "manifests"
        ).glob("*.csv")
    )
    enriched = (
        root
        / "productions"
        / "non_609_identity_cards"
        / "enriched"
        / "manifests"
        / "description_enriched.csv"
    )
    if enriched.is_file():
        active_manifest_paths.append(enriched)
    for path in active_manifest_paths:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = list(reader.fieldnames or ())
            rows = list(reader)
        changed = False
        for row in rows:
            role_id = str(row.get("role_id") or "")
            if not role_id:
                role_id = next(
                    (
                        candidate
                        for candidate in role_ids
                        if str(row.get("name") or "").startswith(f"{candidate}_")
                    ),
                    "",
                )
            if role_id not in role_ids:
                continue
            if "ref_image" in fields:
                row["ref_image"] = style_text
            if "ref_images_json" in fields:
                row["ref_images_json"] = json.dumps(
                    [style_text],
                    ensure_ascii=False,
                )
            if "reference_mode" in fields:
                row["reference_mode"] = "description"
            if "reference_tier" in fields:
                row["reference_tier"] = "E"
            if "reference_source" in fields:
                row["reference_source"] = style_text
            changed = True
            description_mode += 1
        if changed:
            _write_csv_atomic(path, fields, rows)
    return {
        "ai_manifest_rows_cleared": cleared,
        "description_manifest_rows_rewritten": description_mode,
    }


def render_markdown(
    *,
    reviewed_at: str,
    targets: Mapping[str, PurgeTarget],
    quarantine_root: Path,
) -> str:
    lines = [
        "# 非人物与不可识别参考图清理（2026-12-10）",
        "",
        f"复核日期：`{reviewed_at}`",
        "",
        (
            f"本轮清理 {len(targets)} 个角色及其 {len(targets)} 个残留参考文件。"
            "这些文件未被参考图总表和单人物身份审计接受，继续留在角色圣经会让网页"
            "把非人物、错人物或无法证明身份的图片误当成人物参考。"
        ),
        "",
        f"隔离区：`{quarantine_root}`",
        "",
        "| 角色 | 角色 ID | 原文件 | SHA-256 |",
        "| --- | --- | --- | --- |",
    ]
    for target in sorted(targets.values(), key=lambda item: item.display_name):
        lines.append(
            "| "
            + " | ".join(
                [
                    target.display_name,
                    target.role_id,
                    f"`{target.relative_path}`",
                    f"`{target.sha256[:16]}…`",
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "## 结果",
            "",
            "- 角色统一标记为 `no-reliable-portrait`；",
            "- `reference_file`、`reference_url`、图片 URL、哈希和采集字段全部清空；",
            "- 原图和来源信息保存在 `rejected_reference` 中；",
            "- 参考审计记录改为 `rejected`，`person_or_statue=false`；",
            "- 缺少身份卡的角色补齐项目化标准身份卡；",
            "- 清理结果可通过隔离区按原相对路径恢复。",
            "",
        ]
    )
    return "\n".join(lines)


def build_report(
    *,
    reviewed_at: str,
    targets: Mapping[str, PurgeTarget],
    generated_cards: Sequence[str],
    moves: Sequence[Mapping[str, str]],
    quarantine_root: Path,
    manifest_updates: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    manifest_updates = dict(manifest_updates or {})
    return {
        "schema_version": 1,
        "reviewed_at": reviewed_at,
        "status": "accepted",
        "policy": (
            "Only verified single-person/target-identity references may remain "
            "active. All other locally stored references are quarantined."
        ),
        "summary": {
            "roles": len(targets),
            "files": len(moves),
            "generated_identity_cards": len(generated_cards),
            "quarantine_root": str(quarantine_root),
            **manifest_updates,
        },
        "generated_identity_cards": sorted(generated_cards),
        "roles": {
            role_id: {
                "display_name": target.display_name,
                "original_path": target.relative_path,
                "sha256": target.sha256,
                "reason_code": REJECTION_CODE,
                "reason": REJECTION_REASON,
                "quarantine_path": str(
                    next(
                        move["quarantine_path"]
                        for move in moves
                        if move["role_id"] == role_id
                    )
                ),
            }
            for role_id, target in sorted(targets.items())
        },
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Quarantine active references that are not approved by the reference "
            "table and audit, then mark their roles as no-reference."
        )
    )
    parser.add_argument("--table", type=Path, default=REFERENCE_TABLE)
    parser.add_argument("--audit", type=Path, default=REFERENCE_AUDIT)
    parser.add_argument("--cards", type=Path, default=IDENTITY_CARDS)
    parser.add_argument("--manifest", type=Path, default=SOURCE_MANIFEST)
    parser.add_argument("--image-metadata", type=Path, default=IMAGE_METADATA)
    parser.add_argument("--collection-report", type=Path, default=COLLECTION_REPORT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN)
    parser.add_argument("--quarantine-root", type=Path, default=DEFAULT_QUARANTINE_ROOT)
    parser.add_argument("--reviewed-at", default=date.today().isoformat())
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)

    try:
        bibles = {
            library_id: _load_json(path)
            for library_id, path in BIBLE_PATHS.items()
        }
        table_rows = load_reference_table(args.table)
        audit = _load_json(args.audit)
        targets = find_purge_targets(
            bibles=bibles,
            table_rows=table_rows,
            audit=audit,
        )
        if not targets:
            raise ValueError("no unapproved active references were found")
        roles = merge_roles(bibles)
        cards_document = _load_json(args.cards)
        updated_cards, generated_cards = build_identity_cards(
            targets=targets,
            roles=roles,
            role_scopes={
                library_id: bible.get("roles", {})
                for library_id, bible in bibles.items()
            },
            cards_document=cards_document,
        )
        source_manifest = _load_json(args.manifest)
        image_metadata = _load_json(args.image_metadata)
        collection_report = _load_json(args.collection_report)
        updated_bibles, audit, source_manifest, moves = apply_purge_to_documents(
            bibles=bibles,
            audit=audit,
            source_manifest=source_manifest,
            cards_document=updated_cards,
            image_metadata=image_metadata,
            collection_report=collection_report,
            targets=targets,
            quarantine_root=args.quarantine_root,
            reviewed_at=args.reviewed_at,
        )
        manifest_updates: dict[str, int] = {}
        if args.execute:
            execute_file_moves(moves, root=ROOT)
            manifest_updates = update_generation_manifests(
                role_ids=set(targets),
                root=ROOT,
            )
        report = build_report(
            reviewed_at=args.reviewed_at,
            targets=targets,
            generated_cards=generated_cards,
            moves=moves,
            quarantine_root=args.quarantine_root,
            manifest_updates=manifest_updates,
        )
        if args.execute:
            for library_id, path in BIBLE_PATHS.items():
                _atomic_json(path, updated_bibles[library_id])
            _atomic_json(args.cards, updated_cards)
            _atomic_json(args.audit, audit)
            _atomic_json(args.manifest, source_manifest)
            _atomic_json(args.image_metadata, image_metadata)
            _atomic_json(args.collection_report, collection_report)
            _atomic_json(args.report, report)
            args.markdown.parent.mkdir(parents=True, exist_ok=True)
            args.markdown.write_text(
                render_markdown(
                    reviewed_at=args.reviewed_at,
                    targets=targets,
                    quarantine_root=args.quarantine_root,
                ),
                encoding="utf-8",
                newline="\n",
            )
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "status": report["status"],
                "mode": "execute" if args.execute else "dry-run",
                "roles": report["summary"]["roles"],
                "files": report["summary"]["files"],
                "generated_identity_cards": report["summary"][
                    "generated_identity_cards"
                ],
                "report": str(args.report),
                "markdown": str(args.markdown),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
