from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping


MAX_PROMPT_CHARS = 2200
MAX_NEGATIVE_PROMPT_CHARS = 420
MIN_IDENTITY_READ_CHARS = 180
MIN_IDENTITY_READ_WORDS = 28
MIN_REVIEW_ZH_CHARS = 100
MIN_RATIONALE_ZH_CHARS = 80
MAX_IDENTITY_READ_SIMILARITY = 0.42
MAX_REVIEW_ZH_SIMILARITY = 0.20
FACE_FIELDS = (
    "silhouette_jaw",
    "forehead_cheekbones",
    "brows",
    "eyes",
    "nose",
    "mouth",
    "chin_facial_hair",
    "skin_age",
    "build_neck_posture",
    "costume_cues",
)
DIFFERENTIATION_AXES = ("structure", "surface", "bearing")
VISUAL_BASIS_AXES = (
    "identity_pressure",
    "social_silhouette",
    "age_and_weathering",
    "costume_construction",
    "habitual_motion",
    "non_generic_detail",
)
NO_REFERENCE_REVIEW_POLICY = "no_reference_project_design"
MIN_VISUAL_CONFLICTS = 3
MIN_VISUAL_BASIS_WORDS = 5
MAX_VISUAL_BASIS_SIMILARITY = 0.30
REQUIRED_BASIS_FIELDS = {
    "identity_dna",
    "stage_prompts",
    "costume",
    "archetype",
}
REQUIRED_INFERENCE_RULES = {
    "function_shapes_build_and_posture",
    "climate_and_service_shape_skin_and_weathering",
    "stage_age_controls_soft_tissue_and_grooming",
    "costume_silhouette_supports_recognition",
    "avoid_ethnic_religious_and_moral_physiognomy",
    "avoid_actor_and_film_likeness",
}
BASIS_ZH_CATEGORY_TERMS = {
    "role": ("身份", "职业", "职能", "职位", "处境"),
    "age": ("年龄", "阶段", "青年", "壮年", "中年", "老年"),
    "costume": ("服饰", "衣", "服", "冠", "甲", "发", "妆"),
    "temperament": ("性格", "气质", "经历", "心理", "行为"),
}
DESCRIPTION_NEGATIVE_PROMPT = (
    "different person, duplicated identity, generic face, identical faces, "
    "extra people, duplicate faces, text, watermark, logo, modern clothing, "
    "modern anime, chibi, 3D render, photorealistic"
)
IDENTITY_READ_STOPWORDS = {
    "about",
    "after",
    "again",
    "also",
    "among",
    "around",
    "because",
    "before",
    "beneath",
    "between",
    "both",
    "does",
    "even",
    "from",
    "have",
    "into",
    "more",
    "nearly",
    "only",
    "over",
    "rather",
    "reads",
    "same",
    "than",
    "that",
    "their",
    "then",
    "there",
    "these",
    "this",
    "through",
    "under",
    "while",
    "with",
    "without",
}


def _string(value: Any) -> str:
    return str(value or "").strip()


def _requires_no_reference_review(card: Mapping[str, Any]) -> bool:
    return card.get("review_policy") == NO_REFERENCE_REVIEW_POLICY


def _validate_visual_basis(card: Mapping[str, Any]) -> dict[str, str]:
    if not _requires_no_reference_review(card):
        return {}
    visual_basis = card.get("visual_basis")
    if not isinstance(visual_basis, Mapping):
        raise ValueError("visual_basis must be an object")
    result: dict[str, str] = {}
    for axis in VISUAL_BASIS_AXES:
        value = _string(visual_basis.get(axis))
        if not value:
            raise ValueError(f"visual_basis.{axis} is required")
        if len(value.split()) < MIN_VISUAL_BASIS_WORDS:
            raise ValueError(
                f"visual_basis.{axis} must contain at least "
                f"{MIN_VISUAL_BASIS_WORDS} words"
            )
        result[axis] = value
    return result


def load_document(path: Path) -> dict[str, Mapping[str, Any]]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"cannot read identity cards {path}: {error}") from error
    if not isinstance(value, dict) or value.get("schema_version") != 1:
        raise ValueError("identity-card schema_version must be 1")
    cards = value.get("cards")
    if not isinstance(cards, dict):
        raise ValueError("identity-card document has no cards object")
    result: dict[str, Mapping[str, Any]] = {}
    for role_id, card in cards.items():
        if not isinstance(card, dict):
            raise ValueError(f"identity card for {role_id} must be an object")
        result[str(role_id)] = card
    return result


def attach_to_bible(
    bible: dict[str, Any],
    cards: Mapping[str, Mapping[str, Any]],
) -> None:
    roles = bible.get("roles")
    if not isinstance(roles, dict):
        raise ValueError("character bible has no roles object")
    for role_id, card in cards.items():
        role = roles.get(role_id)
        if isinstance(role, dict):
            role["identity_card"] = card


def _validate_basis(card: Mapping[str, Any]) -> None:
    basis = card.get("basis")
    if not isinstance(basis, Mapping):
        raise ValueError("basis must be an object")
    if basis.get("kind") != "project_inference":
        raise ValueError("basis.kind must be project_inference")
    if basis.get("historical_claim") is not False:
        raise ValueError("basis.historical_claim must be false")
    source_fields = basis.get("source_fields")
    if (
        not isinstance(source_fields, list)
        or not source_fields
        or any(not _string(value) for value in source_fields)
    ):
        raise ValueError("basis.source_fields must be a non-empty list")
    missing_fields = REQUIRED_BASIS_FIELDS - {
        _string(value) for value in source_fields
    }
    if missing_fields:
        raise ValueError(
            "basis.source_fields missing: " + ", ".join(sorted(missing_fields))
        )
    inference_rules = basis.get("inference_rules")
    if (
        not isinstance(inference_rules, list)
        or not inference_rules
        or any(not _string(value) for value in inference_rules)
    ):
        raise ValueError("basis.inference_rules must be a non-empty list")
    missing_rules = REQUIRED_INFERENCE_RULES - {
        _string(value) for value in inference_rules
    }
    if missing_rules:
        raise ValueError(
            "basis.inference_rules missing: " + ", ".join(sorted(missing_rules))
        )
    if basis.get("confidence") != "project_design_only":
        raise ValueError("basis.confidence must be project_design_only")
    if basis.get("historical_appearance_evidence") != "none_verified":
        raise ValueError(
            "basis.historical_appearance_evidence must be none_verified"
        )
    if _requires_no_reference_review(card):
        _validate_visual_basis(card)
        rationale_zh = _string(basis.get("rationale_zh"))
        if len(rationale_zh) < MIN_RATIONALE_ZH_CHARS:
            raise ValueError(
                f"basis.rationale_zh must contain at least "
                f"{MIN_RATIONALE_ZH_CHARS} characters"
            )
        missing_categories = [
            category
            for category, terms in BASIS_ZH_CATEGORY_TERMS.items()
            if not any(term in rationale_zh for term in terms)
        ]
        if missing_categories:
            raise ValueError(
                "basis.rationale_zh must explain role, age, costume and "
                "temperament; missing: "
                + ", ".join(missing_categories)
            )


def _validate_identity_read(card: Mapping[str, Any]) -> str:
    identity_read = _string(card.get("identity_read"))
    words = identity_read.split()
    if (
        len(identity_read) < MIN_IDENTITY_READ_CHARS
        or len(words) < MIN_IDENTITY_READ_WORDS
    ):
        raise ValueError(
            "identity_read must be a specific 28-plus-word visual character "
            "description"
        )
    return identity_read


def _validate_review_zh(card: Mapping[str, Any]) -> str:
    if not _requires_no_reference_review(card):
        return ""
    review_zh = _string(card.get("review_zh"))
    if len(review_zh) < MIN_REVIEW_ZH_CHARS:
        raise ValueError(
            f"review_zh must contain at least {MIN_REVIEW_ZH_CHARS} characters"
        )
    return review_zh


def _validate_differentiation(card: Mapping[str, Any]) -> dict[str, str]:
    if not _requires_no_reference_review(card):
        return {}
    differentiation = card.get("differentiation")
    if not isinstance(differentiation, Mapping):
        raise ValueError("differentiation must be an object")
    anchors = differentiation.get("anchors")
    if not isinstance(anchors, Mapping):
        raise ValueError("differentiation.anchors must be an object")
    result: dict[str, str] = {}
    for axis in DIFFERENTIATION_AXES:
        value = _string(anchors.get(axis))
        if not value:
            raise ValueError(f"differentiation.anchors.{axis} is required")
        result[axis] = value
    normalized = [value.casefold() for value in result.values()]
    if len(set(normalized)) != len(normalized):
        raise ValueError("differentiation anchors must be distinct")
    return result


def _identity_read_tokens(card: Mapping[str, Any]) -> set[str]:
    words = re.findall(r"[a-z]+", _string(card.get("identity_read")).lower())
    return {
        word
        for word in words
        if len(word) > 3 and word not in IDENTITY_READ_STOPWORDS
    }


def _review_zh_tokens(card: Mapping[str, Any]) -> set[str]:
    compact = re.sub(r"\s+", "", _string(card.get("review_zh")).casefold())
    return {
        compact[index : index + 3]
        for index in range(max(0, len(compact) - 2))
    }


def _visual_basis_tokens(card: Mapping[str, Any]) -> set[str]:
    text = " ".join(_validate_visual_basis(card).values())
    words = re.findall(r"[a-z]+", text.lower())
    return {
        word
        for word in words
        if len(word) > 3 and word not in IDENTITY_READ_STOPWORDS
    }


def _jaccard_similarity(first: set[str], second: set[str]) -> float:
    if not first or not second:
        return 0.0
    return len(first & second) / len(first | second)


def face_summary(card: Mapping[str, Any]) -> str:
    face = card.get("face")
    if not isinstance(face, Mapping):
        raise ValueError("face must be an object")
    missing = [field for field in FACE_FIELDS if not _string(face.get(field))]
    if missing:
        raise ValueError(
            "missing identity card fields: " + ", ".join(missing)
        )
    traits = [
        _string(value)
        for value in card.get("distinctive_traits", [])
        if _string(value)
    ]
    if not traits:
        raise ValueError("distinctive_traits must not be empty")
    identity_read = _validate_identity_read(card)
    differentiation = _validate_differentiation(card)
    visual_basis = _validate_visual_basis(card)
    identity_read = identity_read.rstrip(" .;:") + "."
    summary = (
        f"Identity read: {identity_read} "
        + "; ".join(_string(face[field]) for field in FACE_FIELDS)
        + "; key traits: "
        + ", ".join(traits)
    )
    if differentiation:
        summary += (
            "; differentiation: structure="
            + differentiation["structure"]
            + ", surface="
            + differentiation["surface"]
            + ", bearing="
            + differentiation["bearing"]
        )
    if visual_basis:
        summary += (
            "; visual basis: identity pressure="
            + visual_basis["identity_pressure"]
            + ", social silhouette="
            + visual_basis["social_silhouette"]
            + ", age and weathering="
            + visual_basis["age_and_weathering"]
            + ", costume construction="
            + visual_basis["costume_construction"]
            + ", habitual motion="
            + visual_basis["habitual_motion"]
            + ", non-generic detail="
            + visual_basis["non_generic_detail"]
        )
    return summary


def basis_note(card: Mapping[str, Any]) -> str:
    _validate_basis(card)
    note = (
        "视觉依据：根据人物身份、阶段年龄、服饰轮廓、职业功能与性格气质"
        "做项目化推断；面部结构为原创设计，不主张历史真人长相。"
    )
    if _requires_no_reference_review(card):
        note += f" 造型理由：{_string(card['basis'].get('rationale_zh'))}"
    return note


def review_note_zh(card: Mapping[str, Any]) -> str:
    if not _requires_no_reference_review(card):
        raise ValueError("review note requires a no-reference project-design card")
    review_zh = _validate_review_zh(card)
    anchors = _validate_differentiation(card)
    return (
        f"中文审阅：{review_zh} "
        f"差异锚点：结构={anchors['structure']}；"
        f"皮相={anchors['surface']}；"
        f"举止={anchors['bearing']}。"
    )


def _conflict_constraints(
    card: Mapping[str, Any],
    *,
    current_role_id: str,
) -> list[tuple[str, str]]:
    conflicts = card.get("visual_conflicts")
    if not isinstance(conflicts, list):
        conflicts = []
    result: list[tuple[str, str]] = []
    seen: set[str] = set()
    for conflict in conflicts:
        if not isinstance(conflict, Mapping):
            continue
        role_id = _string(conflict.get("role_id"))
        reserved = _string(conflict.get("reserved_traits"))
        if (
            role_id
            and reserved
            and role_id != current_role_id
            and role_id not in seen
        ):
            seen.add(role_id)
            result.append((role_id, reserved))
    if len(result) < MIN_VISUAL_CONFLICTS:
        raise ValueError(
            f"requires at least three distinct ({MIN_VISUAL_CONFLICTS}) visual "
            "conflicts with "
            "reserved traits"
        )
    return result


def validate_card(
    role_id: str,
    card: Mapping[str, Any],
) -> tuple[str, list[tuple[str, str]]]:
    _validate_basis(card)
    _validate_review_zh(card)
    _validate_differentiation(card)
    return (
        face_summary(card),
        _conflict_constraints(card, current_role_id=role_id),
    )


def audit_cards(
    cards: Mapping[str, Mapping[str, Any]],
    bible: Mapping[str, Any],
    *,
    required_roles: set[str],
) -> dict[str, Any]:
    roles = bible.get("roles")
    if not isinstance(roles, Mapping):
        raise ValueError("character bible has no roles object")
    issues: list[dict[str, str]] = []
    summaries: dict[str, str] = {}
    identity_reads: list[tuple[str, set[str]]] = []
    max_identity_read_similarity = 0.0
    review_reads: list[tuple[str, set[str]]] = []
    max_review_zh_similarity = 0.0
    visual_basis_reads: list[tuple[str, set[str]]] = []
    max_visual_basis_similarity = 0.0
    checked = 0
    no_reference_checked = 0
    anchor_owners: dict[tuple[str, str], str] = {}
    for role_id in sorted(required_roles):
        if role_id not in roles:
            issues.append(
                {"code": "unknown_required_role", "role_id": role_id}
            )
            continue
        card = cards.get(role_id)
        if not isinstance(card, Mapping):
            issues.append(
                {"code": "missing_identity_card", "role_id": role_id}
            )
            continue
        try:
            summary, conflicts = validate_card(role_id, card)
        except ValueError as error:
            issues.append(
                {
                    "code": "invalid_identity_card",
                    "role_id": role_id,
                    "message": str(error),
                }
            )
            continue
        missing_conflicts = [
            conflict_id
            for conflict_id, _ in conflicts
            if conflict_id not in roles
        ]
        if missing_conflicts:
            issues.append(
                {
                    "code": "unknown_visual_conflict",
                    "role_id": role_id,
                    "message": ", ".join(missing_conflicts),
                }
            )
            continue
        anchors = _validate_differentiation(card)
        duplicate_anchor: tuple[str, str, str] | None = None
        for axis, anchor in anchors.items():
            normalized_anchor = " ".join(anchor.casefold().split())
            owner = anchor_owners.get((axis, normalized_anchor))
            if owner:
                duplicate_anchor = (axis, normalized_anchor, owner)
                break
        if duplicate_anchor is not None:
            axis, _, owner = duplicate_anchor
            issues.append(
                {
                    "code": "duplicate_differentiation_anchor",
                    "role_id": role_id,
                    "message": f"{axis} anchor duplicates {owner}: {anchors[axis]}",
                }
            )
            continue
        visual_basis = _validate_visual_basis(card)
        duplicate_visual_axis: tuple[str, str, str] | None = None
        for axis, value in visual_basis.items():
            normalized_value = " ".join(value.casefold().split())
            owner = anchor_owners.get((f"visual_basis.{axis}", normalized_value))
            if owner:
                duplicate_visual_axis = (axis, normalized_value, owner)
                break
        if duplicate_visual_axis is not None:
            axis, _, owner = duplicate_visual_axis
            issues.append(
                {
                    "code": "duplicate_visual_basis_axis",
                    "role_id": role_id,
                    "message": (
                        f"visual_basis.{axis} duplicates {owner}: "
                        f"{visual_basis[axis]}"
                    ),
                }
            )
            continue
        visual_tokens = _visual_basis_tokens(card)
        closest_visual_role = ""
        closest_visual_similarity = 0.0
        for other_role_id, other_tokens in visual_basis_reads:
            similarity = _jaccard_similarity(visual_tokens, other_tokens)
            if similarity > closest_visual_similarity:
                closest_visual_role = other_role_id
                closest_visual_similarity = similarity
        max_visual_basis_similarity = max(
            max_visual_basis_similarity,
            closest_visual_similarity,
        )
        if closest_visual_similarity > MAX_VISUAL_BASIS_SIMILARITY:
            issues.append(
                {
                    "code": "near_duplicate_visual_basis",
                    "role_id": role_id,
                    "message": (
                        f"{closest_visual_role} "
                        f"({closest_visual_similarity:.3f}) exceeds "
                        f"{MAX_VISUAL_BASIS_SIMILARITY:.2f}"
                    ),
                }
            )
            continue
        review_tokens = _review_zh_tokens(card)
        closest_review_role = ""
        closest_review_similarity = 0.0
        for other_role_id, other_tokens in review_reads:
            similarity = _jaccard_similarity(review_tokens, other_tokens)
            if similarity > closest_review_similarity:
                closest_review_role = other_role_id
                closest_review_similarity = similarity
        max_review_zh_similarity = max(
            max_review_zh_similarity,
            closest_review_similarity,
        )
        if closest_review_similarity > MAX_REVIEW_ZH_SIMILARITY:
            issues.append(
                {
                    "code": "near_duplicate_review_zh",
                    "role_id": role_id,
                    "message": (
                        f"{closest_review_role} "
                        f"({closest_review_similarity:.3f}) exceeds "
                        f"{MAX_REVIEW_ZH_SIMILARITY:.2f}"
                    ),
                }
            )
            continue
        normalized = " ".join(summary.lower().split())
        if normalized in summaries:
            issues.append(
                {
                    "code": "duplicate_identity_card",
                    "role_id": role_id,
                    "message": summaries[normalized],
                }
            )
            continue
        read_tokens = _identity_read_tokens(card)
        closest_role = ""
        closest_similarity = 0.0
        for other_role_id, other_tokens in identity_reads:
            similarity = _jaccard_similarity(read_tokens, other_tokens)
            if similarity > closest_similarity:
                closest_role = other_role_id
                closest_similarity = similarity
        max_identity_read_similarity = max(
            max_identity_read_similarity,
            closest_similarity,
        )
        if closest_similarity > MAX_IDENTITY_READ_SIMILARITY:
            issues.append(
                {
                    "code": "near_duplicate_identity_read",
                    "role_id": role_id,
                    "message": (
                        f"{closest_role} ({closest_similarity:.3f}) exceeds "
                        f"{MAX_IDENTITY_READ_SIMILARITY:.2f}"
                    ),
                }
            )
            continue
        identity_reads.append((role_id, read_tokens))
        summaries[normalized] = role_id
        for axis, anchor in anchors.items():
            anchor_owners[(axis, " ".join(anchor.casefold().split()))] = role_id
        for axis, value in visual_basis.items():
            anchor_owners[
                (f"visual_basis.{axis}", " ".join(value.casefold().split()))
            ] = role_id
        if visual_tokens:
            visual_basis_reads.append((role_id, visual_tokens))
        if review_tokens:
            review_reads.append((role_id, review_tokens))
        no_reference_checked += int(_requires_no_reference_review(card))
        checked += 1
    return {
        "status": "accepted" if not issues else "rejected",
        "checked": checked,
        "required": len(required_roles),
        "basis": {
            "required_source_fields": sorted(REQUIRED_BASIS_FIELDS),
            "required_inference_rules": sorted(REQUIRED_INFERENCE_RULES),
            "identity_read_min_chars": MIN_IDENTITY_READ_CHARS,
            "identity_read_min_words": MIN_IDENTITY_READ_WORDS,
            "identity_read_similarity_threshold": MAX_IDENTITY_READ_SIMILARITY,
            "review_zh_similarity_threshold": MAX_REVIEW_ZH_SIMILARITY,
            "review_zh_min_chars": MIN_REVIEW_ZH_CHARS,
            "rationale_zh_min_chars": MIN_RATIONALE_ZH_CHARS,
            "required_differentiation_axes": list(DIFFERENTIATION_AXES),
            "visual_conflict_min_roles": MIN_VISUAL_CONFLICTS,
            "required_visual_basis_axes": list(VISUAL_BASIS_AXES),
            "visual_basis_min_words": MIN_VISUAL_BASIS_WORDS,
            "visual_basis_similarity_threshold": MAX_VISUAL_BASIS_SIMILARITY,
            "no_reference_review_policy": NO_REFERENCE_REVIEW_POLICY,
            "max_identity_read_similarity": round(
                max_identity_read_similarity,
                4,
            ),
            "max_review_zh_similarity": round(
                max_review_zh_similarity,
                4,
            ),
            "max_visual_basis_similarity": round(
                max_visual_basis_similarity,
                4,
            ),
        },
        "no_reference_cards_checked": no_reference_checked,
        "issues": issues,
    }


def conflict_role_ids(role: Mapping[str, Any], *, role_id: str) -> list[str]:
    card = role.get("identity_card")
    if not isinstance(card, Mapping):
        raise ValueError(f"role {role_id} requires a structured identity card")
    _, conflicts = validate_card(role_id, card)
    return [conflict_id for conflict_id, _ in conflicts]


def build_description_prompt(
    *,
    display_name: str,
    role_id: str,
    role: Mapping[str, Any],
    stage_id: str,
) -> str:
    card = role.get("identity_card")
    if not isinstance(card, Mapping):
        raise ValueError(f"role {role_id} requires a structured identity card")
    summary, conflicts = validate_card(role_id, card)
    stages = role.get("stages")
    if not isinstance(stages, Mapping):
        raise ValueError(f"role {role_id} has no stages")
    stage = stages.get(stage_id)
    if not isinstance(stage, Mapping):
        raise ValueError(f"role {role_id} has no stage {stage_id}")
    excluded = [
        _string(value)
        for value in role.get("do_not_resemble", [])
        if _string(value)
    ]
    constraints = "; ".join(
        excluded
        + ["nearest conflicts: " + ", ".join(role for role, _ in conflicts)]
    )
    prompt = " ".join(
        [
            f"Ming ink-cel identity bust {display_name} / {role_id}.",
            (
                "Use [image1] only for ink-cel, gouache, dark neutral "
                "background and bust style; do not copy its face."
            ),
            f"Card: {summary}.",
            "Basis: project-designed, not a historical likeness.",
            (
                f"Stage: {_string(stage.get('age'))}. "
                f"{_string(stage.get('prompt'))}."
            ),
            f"Reserve: {constraints}.",
            "Single centered bust, full face unobscured, one person, no text "
            "or duplicate faces.",
        ]
    )
    if len(prompt) > MAX_PROMPT_CHARS:
        raise ValueError(
            f"description prompt exceeds {MAX_PROMPT_CHARS} characters: "
            f"{role_id}_{stage_id} ({len(prompt)})"
        )
    return prompt


def build_description_negative_prompt(role: Mapping[str, Any]) -> str:
    card = role.get("identity_card")
    if not isinstance(card, Mapping):
        raise ValueError("description-mode generation requires a card")
    conflicts = card.get("visual_conflicts")
    if not isinstance(conflicts, list):
        conflicts = []
    reserved = [
        _string(conflict.get("reserved_traits"))
        for conflict in conflicts
        if isinstance(conflict, Mapping)
    ]
    values = [value for value in reserved if value]
    values.append(DESCRIPTION_NEGATIVE_PROMPT)
    negative = ", ".join(values)
    if len(negative) > MAX_NEGATIVE_PROMPT_CHARS:
        raise ValueError(
            f"description negative prompt exceeds "
            f"{MAX_NEGATIVE_PROMPT_CHARS} characters ({len(negative)})"
        )
    return negative
