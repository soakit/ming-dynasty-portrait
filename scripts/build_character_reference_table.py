from __future__ import annotations

import argparse
import csv
import json
import os
import tempfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import cv2
from openpyxl import Workbook
from openpyxl.drawing.image import Image as WorkbookImage
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from PIL import Image, ImageOps, UnidentifiedImageError

try:
    from scripts import identity_cards as identity_card_module
except ImportError:  # Direct CLI execution.
    import identity_cards as identity_card_module  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BIBLES = (
    ROOT / "character_refs" / "_character_bible_1_608.json",
    ROOT / "character_refs" / "_character_bible.json",
)
DEFAULT_MANIFEST = (
    ROOT / "character_refs" / "web_source" / "_character_reference_manifest.json"
)
DEFAULT_PREFERRED_MANIFEST = (
    ROOT / "character_refs" / "preferred_refs" / "_manifest.json"
)
DEFAULT_REFERENCE_AUDIT = ROOT / "character_refs" / "_reference_audit.json"
DEFAULT_IDENTITY_CARDS = ROOT / "character_refs" / "_identity_cards.json"
DEFAULT_CSV = ROOT / "character_refs" / "人物造型参考总表.csv"
DEFAULT_XLSX = ROOT / "character_refs" / "人物造型参考总表.xlsx"
DEFAULT_THUMB_DIR = ROOT / "character_refs" / "web_source" / "_table_thumbs"
DEFAULT_STAGE_CONSISTENCY_REPORT = (
    ROOT / "character_refs" / "_stage_consistency_609.json"
)
DEFAULT_GENERATED_SOURCES = (
    (
        "1-608",
        ROOT / "assets" / "character_heads_1_608",
        ROOT / "assets" / "character_figures_v1_1_608",
    ),
    (
        "609-882",
        ROOT / "assets" / "character_heads",
        ROOT / "assets" / "character_figures_v1",
    ),
)
FACE_MODEL = ROOT / "models" / "face_detection_yunet_2023mar.onnx"

if hasattr(cv2, "utils") and hasattr(cv2.utils, "logging"):
    cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_SILENT)

IDENTITY_GROUPS: tuple[tuple[str, ...], ...] = (
    ("jiajing", "zhu_houcong"),
)
DISPLAY_LABELS = {
    "jiajing": "朱厚熜（嘉靖帝）",
    "wang_zhi_eunuch": "汪直（西厂宦官）",
    "wang_zhi": "汪直（徽商／海盗）",
}
EXPLICIT_PORTRAIT_TERMS = (
    "画像",
    "肖像",
    "塑像",
    "雕像",
    "坐像",
    "立像",
    "铜像",
    "像轴",
    "写真",
)
FORBIDDEN_MEDIA_TERMS = (
    "电视剧",
    "电影",
    "影视",
    "剧照",
    "饰演",
    "演员",
    "大明王朝1566",
    "女医明妃传",
    "锦衣之下",
    "回到明朝当王爷",
    "大明风华",
)
PUBLIC_SOURCE_KINDS = {
    "wikidata-p18",
    "commons-search",
    "zhwiki-page-image",
    "existing-reference",
}
HISTORICAL_APPEARANCE: dict[str, dict[str, str]] = {
    "zhu_yuanzhang": {
        "description": "姿貌雄杰，奇骨贯顶；志意廓然，人莫能测。",
        "source": "《明史·卷一·太祖本纪》",
        "url": "https://zh.wikisource.org/wiki/明史/卷1",
    },
    "zhu_di": {
        "description": "貌奇伟，美髭髯；智勇有大略，能推诚任人。",
        "source": "《明史·卷五·成祖本纪》",
        "url": "https://zh.wikisource.org/wiki/明史/卷5",
    },
    "zhu_gaochi": {
        "description": "体肥重，且有足疾，行走需两名中使扶持。",
        "source": "《明史·卷一百十八·诸王传》",
        "url": "https://zh.wikisource.org/wiki/明史/卷118",
    },
    "zhu_gaoxu": {
        "description": "身长七尺余，轻捷善骑射，两腋有数片似龙鳞的异相。",
        "source": "《明史·卷一百十八·诸王传》",
        "url": "https://zh.wikisource.org/wiki/明史/卷118",
    },
    "xu_da": {
        "description": "长身高颧，刚毅英武。",
        "source": "《明史·徐达传》（《古今图书集成·人事典》引）",
        "url": (
            "https://zh.wikisource.org/wiki/"
            "欽定古今圖書集成/明倫彙編/人事典/第027卷"
        ),
    },
    "li_jinglong": {
        "description": "长身，秀眉明目，顾盼伟然；朝会时进止雍容。",
        "source": "《明史·李景隆传》（《古今图书集成·人事典》引）",
        "url": (
            "https://zh.wikisource.org/wiki/"
            "欽定古今圖書集成/明倫彙編/人事典/第027卷"
        ),
    },
    "chang_yuchun": {
        "description": "貌奇伟，勇力绝人，猿臂善射。",
        "source": "《明史·卷一百二十五·常遇春传》",
        "url": "https://zh.wikisource.org/wiki/明史/卷125",
    },
    "zhang_juzheng": {
        "description": "颀面秀眉目，须长至腹；沉深有城府。",
        "source": "《明史·卷二百十三·张居正传》",
        "url": "https://zh.wikisource.org/wiki/明史/卷213",
    },
    "li_zicheng": {
        "description": "高颧深䫜，鸱目曷鼻。",
        "source": "《明史·卷三百九·李自成传》",
        "url": "https://zh.wikisource.org/wiki/明史/卷309",
    },
    "zhang_xianzhong": {
        "description": "面黄，长身，虎颔，人号“黄虎”。",
        "source": "《明史·卷三百九·张献忠传》",
        "url": "https://zh.wikisource.org/wiki/明史/卷309",
    },
}
TABLE_COLUMNS = (
    ("number", "序号"),
    ("preview", "图像预览"),
    ("reference_file_link", "参考图文件"),
    ("person", "人物"),
    ("role_ids", "角色ID"),
    ("first_episode", "首登场"),
    ("reference_type", "参考类型"),
    ("appearance", "长相描述"),
    ("costume", "服饰与年龄"),
    ("historical_basis", "史书依据"),
    ("source", "图像/资料依据"),
    ("source_url", "来源链接"),
    ("confidence", "可信等级"),
    ("is_imagined", "是否含想象"),
    ("notes", "备注"),
)


@dataclass(frozen=True)
class PersonRow:
    values: dict[str, str]
    reference_path: Path | None


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _merge_role_maps(
    bibles: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    merged: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for bible in bibles:
        roles = bible.get("roles")
        if not isinstance(roles, dict):
            continue
        for key, raw in roles.items():
            if not isinstance(raw, dict):
                continue
            if key not in merged:
                merged[key] = dict(raw)
                merged[key]["aliases"] = list(raw.get("aliases") or [])
                merged[key]["stages"] = dict(raw.get("stages") or {})
                order.append(key)
                continue
            target = merged[key]
            target["first_episode"] = min(
                int(target.get("first_episode") or 10**9),
                int(raw.get("first_episode") or 10**9),
            )
            target["aliases"] = sorted(
                set(target.get("aliases") or []) | set(raw.get("aliases") or [])
            )
            target_stages = target.setdefault("stages", {})
            if isinstance(target_stages, dict) and isinstance(
                raw.get("stages"), dict
            ):
                target_stages.update(raw["stages"])
    return merged, order


def _identity_groups(order: Sequence[str]) -> list[tuple[str, ...]]:
    groups: list[tuple[str, ...]] = []
    assigned: set[str] = set()
    for group in IDENTITY_GROUPS:
        present = tuple(key for key in group if key in order)
        if present:
            groups.append(present)
            assigned.update(present)
    groups.extend((key,) for key in order if key not in assigned)
    return groups


def _unique(values: Iterable[Any]) -> list[str]:
    return list(dict.fromkeys(str(value) for value in values if str(value).strip()))


def _role_stage_summary(role: Mapping[str, Any]) -> str:
    stages = role.get("stages") or {}
    if not isinstance(stages, dict):
        return ""
    values = []
    for stage in stages.values():
        if not isinstance(stage, dict):
            continue
        label = str(stage.get("label") or "").strip()
        age = str(stage.get("age") or "").strip()
        values.append(" / ".join(part for part in (label, age) if part))
    return "；".join(_unique(values))


def _media_forbidden(text: str) -> bool:
    lowered = text.lower()
    return any(term.lower() in lowered for term in FORBIDDEN_MEDIA_TERMS)


def _explicit_person_portrait(
    record: Mapping[str, Any],
    display_names: Sequence[str],
) -> bool:
    if record.get("match_scope") == "contextual":
        return False
    title = str(record.get("title") or "")
    page = str(record.get("source_page") or "")
    text = f"{title} {page}"
    if _media_forbidden(text):
        return False
    if not any(term in title for term in EXPLICIT_PORTRAIT_TERMS):
        return False
    return any(name and name in text for name in display_names)


def _single_face_portrait(path: Path) -> bool:
    image = cv2.imread(str(path))
    if image is None:
        return False
    longest = max(image.shape[:2])
    if longest > 1200:
        scale = 1200.0 / longest
        image = cv2.resize(
            image,
            (
                max(1, round(image.shape[1] * scale)),
                max(1, round(image.shape[0] * scale)),
            ),
            interpolation=cv2.INTER_AREA,
        )
    detector = cv2.FaceDetectorYN.create(
        str(FACE_MODEL),
        "",
        (image.shape[1], image.shape[0]),
        0.25,
        0.3,
        5000,
    )
    _, faces = detector.detect(image)
    return faces is not None and len(faces) == 1


def _normalized_local_path(value: Any) -> str:
    return str(value or "").replace("\\", "/")


def _reference_audit_index(
    reference_audit: Mapping[str, Any] | None,
) -> dict[tuple[str, ...], Mapping[str, Any]]:
    if not reference_audit:
        return {}
    result: dict[tuple[str, ...], Mapping[str, Any]] = {}
    for record in reference_audit.get("references", []):
        if not isinstance(record, dict):
            continue
        role_ids = tuple(str(value) for value in record.get("role_ids") or [])
        if not role_ids:
            continue
        result[role_ids] = record
    return result


def _audit_allows_record(
    audit_record: Mapping[str, Any] | None,
    manifest_record: Mapping[str, Any],
) -> bool:
    if audit_record is None:
        return False
    if str(audit_record.get("status") or "") != "verified":
        return False
    if audit_record.get("person_or_statue") is not True:
        return False
    expected = _normalized_local_path(audit_record.get("local_file"))
    actual = _normalized_local_path(manifest_record.get("local_file"))
    return bool(expected) and expected == actual


def _approved_image(
    record: Mapping[str, Any] | None,
    display_names: Sequence[str],
) -> tuple[str, str, str, str]:
    if not record or not record.get("local_file"):
        return "", "人物想象", "E-想象设定", "否"
    source_kind = str(record.get("source_kind") or "")
    if source_kind in PUBLIC_SOURCE_KINDS:
        return (
            str(record["local_file"]),
            "历史画像／雕塑",
            "A-公开历史图像",
            "部分",
        )
    if source_kind == "baidu-baike":
        text = " ".join(
            str(record.get(key) or "")
            for key in ("title", "description", "source_page")
        )
        if _media_forbidden(text):
            return "", "人物想象", "E-想象设定", "否"
        path = _resolve_local(str(record["local_file"]))
        if path is not None and not _single_face_portrait(path):
            return "", "人物想象", "E-想象设定", "否"
        return (
            str(record["local_file"]),
            "历史人物词条图",
            "C-历史词条图",
            "部分",
        )
    if source_kind == "360-image-search" and _explicit_person_portrait(
        record, display_names
    ):
        path = _resolve_local(str(record["local_file"]))
        if path is not None and not _single_face_portrait(path):
            return "", "人物想象", "E-想象设定", "否"
        return (
            str(record["local_file"]),
            "历史画像／雕塑",
            "B-历史画像或雕塑",
            "部分",
        )
    if source_kind == "user-provided-direct-image":
        return (
            str(record["local_file"]),
            "历史画像／雕塑",
            "B-用户提供人物参考",
            "部分",
        )
    return "", "人物想象", "E-想象设定", "否"


def _display_labels(groups: Sequence[tuple[str, ...]], roles: Mapping[str, dict[str, Any]]) -> dict[tuple[str, ...], str]:
    names: dict[tuple[str, ...], list[str]] = {}
    for group in groups:
        labels = [str(roles[key].get("display_name") or key) for key in group]
        names[group] = _unique(labels)
    display_counts = Counter(names[group][0] for group in groups)
    result: dict[tuple[str, ...], str] = {}
    for group in groups:
        primary = DISPLAY_LABELS.get(group[0])
        if primary is None and group == IDENTITY_GROUPS[0]:
            personal = next(
                (
                    str(roles[key].get("display_name") or "")
                    for key in group
                    if key in {"zhu_houcong", "zhu_youjian"}
                ),
                "",
            )
            alternate = next(
                (
                    str(roles[key].get("display_name") or "")
                    for key in group
                    if key != "zhu_houcong" and key != "zhu_youjian"
                ),
                "",
            )
            primary = (
                f"{personal}（{alternate}）"
                if personal and alternate
                else names[group][0]
            )
        if primary is None:
            primary = names[group][0]
            if display_counts[primary] > 1:
                primary = f"{primary}（{group[0]}）"
        result[group] = primary
    return result


def build_table_rows(
    bibles: Sequence[Mapping[str, Any]],
    manifest: Mapping[str, Any],
    *,
    preferred_manifest: Mapping[str, Any] | None = None,
    reference_audit: Mapping[str, Any] | None = None,
    identity_cards: Mapping[str, Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    roles, order = _merge_role_maps(bibles)
    records = {
        str(record.get("key")): record
        for record in manifest.get("roles", [])
        if isinstance(record, dict) and record.get("key")
    }
    preferred_records = {
        str(record.get("key")): record
        for record in (preferred_manifest or {}).get("roles", [])
        if isinstance(record, dict) and record.get("key")
    }
    audit_records = _reference_audit_index(reference_audit)
    groups = _identity_groups(order)
    labels = _display_labels(groups, roles)
    rows: list[dict[str, Any]] = []
    for group in groups:
        group_roles = [roles[key] for key in group]
        display_names = _unique(
            [
                *(str(role.get("display_name") or "") for role in group_roles),
                *(
                    alias
                    for role in group_roles
                    for alias in (role.get("aliases") or [])
                ),
            ]
        )
        primary_key = next(
            (key for key in group if key in HISTORICAL_APPEARANCE),
            group[0],
        )
        history = HISTORICAL_APPEARANCE.get(primary_key)
        record_candidates = [
            *[preferred_records[key] for key in group if key in preferred_records],
            *[records[key] for key in group if key in records],
        ]
        approved: tuple[Mapping[str, Any] | None, str, str, str, str] = (
            None,
            "",
            "人物想象",
            "E-想象设定",
            "否",
        )
        audit_record = audit_records.get(group)
        rejected_reason = ""
        if audit_record is not None and str(audit_record.get("status") or "") != "verified":
            rejected_reason = str(
                audit_record.get("rejection_reason")
                or audit_record.get("reason")
                or ""
            ).strip()
        for record in record_candidates:
            if reference_audit is not None and not _audit_allows_record(
                audit_record, record
            ):
                continue
            image, ref_type, confidence, is_imagined = _approved_image(
                record, display_names
            )
            if image:
                approved = (
                    record,
                    image,
                    ref_type,
                    confidence,
                    is_imagined,
                )
                break
        record, image, ref_type, confidence, is_imagined = approved
        identity_descriptions: list[str] = []
        for role_id, group_role in zip(group, group_roles):
            card = (identity_cards or {}).get(role_id)
            if isinstance(card, Mapping):
                identity_descriptions.append(
                    identity_card_module.face_summary(card)
                )
            else:
                identity_descriptions.append(
                    str(group_role.get("identity_dna") or "")
                )
        identity = "；".join(_unique(identity_descriptions))
        costume = "；".join(_unique(role.get("costume") for role in group_roles))
        stages = "；".join(
            _unique(_role_stage_summary(role) for role in group_roles)
        )
        if history and image:
            reference_type = f"{ref_type} + 史书描述"
            appearance = (
                f"史载：{history['description']} "
                "造型补充：以核准历史图像为面部与服饰基准，细节按剧情年龄调整；"
                f"项目身份卡补充：{identity}"
            )
            is_imagined = "部分"
        elif history:
            reference_type = (
                "史书描述" if not rejected_reason else "史书描述（无参考图）"
            )
            appearance = (
                f"史载：{history['description']} "
                f"未见可用于本项目的可靠单人画像；以下项目身份卡仅补充史载未覆盖的"
                f"骨相、体态、风化和服饰细节：{identity}"
            )
            confidence = "D-史书文字"
            is_imagined = "部分"
        elif image:
            reference_type = ref_type
            appearance = (
                "以核准历史图像为面部与服饰基准。"
                f"项目造型提示：{identity}"
            )
        else:
            reference_type = "无参考图" if rejected_reason else "人物想象"
            conflict_notes: list[str] = []
            for role_id in group:
                card = (identity_cards or {}).get(role_id)
                if not isinstance(card, Mapping):
                    continue
                for conflict in card.get("visual_conflicts", []):
                    if not isinstance(conflict, Mapping):
                        continue
                    conflict_role = str(
                        conflict.get("role_id") or ""
                    ).strip()
                    reserved = str(
                        conflict.get("reserved_traits") or ""
                    ).strip()
                    if conflict_role and reserved:
                        conflict_notes.append(f"{conflict_role}：{reserved}")
            appearance = (
                "未见可靠单人画像或可核实正史外貌记载。"
                f"以下为根据人物身份、性格、年龄和服饰特点设计的想象形象：{identity}"
            )
            review_notes = [
                identity_card_module.review_note_zh(card)
                for role_id in group
                if isinstance(
                    card := (identity_cards or {}).get(role_id),
                    Mapping,
                )
                and card.get("review_policy")
                == identity_card_module.NO_REFERENCE_REVIEW_POLICY
            ]
            if review_notes:
                appearance += "。" + "；".join(_unique(review_notes))
            if conflict_notes:
                appearance += "；差异化约束：" + "；".join(
                    _unique(conflict_notes)
                )
            confidence = "E-想象设定"
            is_imagined = "是"
        source = ""
        source_url = ""
        if record:
            source = str(record.get("title") or record.get("source_kind") or "")
            source_url = str(record.get("source_page") or "")
            if audit_record is not None:
                source_url = str(
                    audit_record.get("verified_source_page") or source_url
                )
        historical_basis = ""
        if history:
            historical_basis = f"{history['source']}：{history['description']}"
            if not source_url:
                source = history["source"]
                source_url = history["url"]
        notes = "不得参考影视剧形象；百科/搜索图仅作内部研究。"
        basis_notes: list[str] = []
        for role_id in group:
            card = (identity_cards or {}).get(role_id)
            if isinstance(card, Mapping):
                basis_notes.append(identity_card_module.basis_note(card))
        if not image:
            notes = (
                "无可靠画像；想象部分已在长相描述中明确标注。"
                if not rejected_reason
                else (
                    f"参考图核验未通过：{rejected_reason}；"
                    "已按无参考图处理，想象部分已在长相描述中明确标注。"
                )
            )
        if basis_notes:
            notes += "；" + "；".join(_unique(basis_notes))
        row = {
            "person": labels[group],
            "role_ids": group,
            "first_episode": str(
                min(int(role.get("first_episode") or 10**9) for role in group_roles)
            ),
            "reference_type": reference_type,
            "reference_image": image,
            "source": source,
            "source_url": source_url,
            "appearance": appearance,
            "costume": f"{costume}；年龄：{stages}" if stages else costume,
            "historical_basis": historical_basis,
            "confidence": confidence,
            "is_imagined": is_imagined,
            "notes": notes,
        }
        rows.append(row)
    rows.sort(
        key=lambda row: (int(row["first_episode"]), row["person"], row["role_ids"])
    )
    for index, row in enumerate(rows, 1):
        row["number"] = index
    return rows


def build_generated_stage_rows(
    bibles: Sequence[Mapping[str, Any]],
    *,
    sources: Sequence[tuple[str, Path, Path]] | None = None,
) -> list[dict[str, Any]]:
    source_list = tuple(sources or DEFAULT_GENERATED_SOURCES)
    rows: list[dict[str, Any]] = []
    for bible_index, bible in enumerate(bibles):
        roles = bible.get("roles")
        if not isinstance(roles, dict):
            continue
        source = source_list[min(bible_index, len(source_list) - 1)]
        batch_label, heads_dir, figures_dir = source
        for role_id, role in roles.items():
            if not isinstance(role, dict):
                continue
            stages = role.get("stages")
            if not isinstance(stages, dict):
                continue
            for stage_id, stage in stages.items():
                if not isinstance(stage, dict):
                    continue
                name = f"{role_id}_{stage_id}"
                head_path = heads_dir / f"{name}.png"
                figure_path = figures_dir / f"{name}.png"
                rows.append(
                    {
                        "batch": batch_label,
                        "person": str(role.get("display_name") or role_id),
                        "role_id": str(role_id),
                        "stage_id": str(stage_id),
                        "stage": str(stage.get("label") or stage_id),
                        "occupation": str(
                            stage.get("occupation")
                            or stage.get("role")
                            or stage.get("label")
                            or stage_id
                        ),
                        "age": str(stage.get("age") or ""),
                        "first_episode": str(role.get("first_episode") or ""),
                        "head_image": str(head_path.resolve()),
                        "figure_image": str(figure_path.resolve()),
                        "head_exists": head_path.is_file(),
                        "figure_exists": figure_path.is_file(),
                    }
                )
    rows.sort(
        key=lambda row: (
            row["batch"],
            int(row["first_episode"] or 10**9),
            row["person"],
            row["stage_id"],
        )
    )
    return rows


def annotate_stage_consistency(
    rows: Sequence[dict[str, Any]],
    report: Mapping[str, Any],
) -> None:
    roles = {
        str(role.get("role_id") or ""): role
        for role in report.get("roles", [])
        if isinstance(role, dict)
    }
    for row in rows:
        role = roles.get(str(row.get("role_id") or ""))
        if role is None:
            row["stage_identity_status"] = "未审计"
            row["stage_similarity_status"] = "未审计"
            row["same_stage_similarity"] = ""
            continue
        metadata_issues = role.get("metadata_issues") or []
        row["stage_identity_status"] = (
            "元数据完整" if not metadata_issues else "需修正元数据"
        )
        records = [
            record
            for record in role.get("similarity_records", [])
            if isinstance(record, dict)
        ]
        cross_stage = [
            record
            for record in records
            if record.get("comparison")
            in {"head_cross_stage", "figure_cross_stage"}
        ]
        if int(role.get("complete_stage_count") or 0) < 2:
            row["stage_similarity_status"] = "单阶段"
        elif cross_stage:
            minimum = min(float(record["similarity"]) for record in cross_stage)
            passed = all(bool(record.get("passed")) for record in cross_stage)
            row["stage_similarity_status"] = (
                f"{'通过' if passed else '待复核'}（最低 {minimum:.3f}）"
            )
        else:
            row["stage_similarity_status"] = "待审计"
        same_stage = next(
            (
                record
                for record in records
                if record.get("comparison") == "same_stage_head_figure"
                and record.get("stage_id") == row.get("stage_id")
            ),
            None,
        )
        if same_stage is None:
            row["same_stage_similarity"] = (
                "资产缺失"
                if not row.get("head_exists") or not row.get("figure_exists")
                else "人脸未检出"
            )
        else:
            row["same_stage_similarity"] = (
                f"{float(same_stage['similarity']):.3f}"
                f"（{'通过' if same_stage.get('passed') else '待复核'}）"
            )


def _resolve_local(path_text: str) -> Path | None:
    if not path_text:
        return None
    path = Path(path_text)
    if not path.is_absolute():
        path = ROOT / path
    return path if path.is_file() else None


def write_csv(rows: Sequence[Mapping[str, Any]], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "序号",
                "人物",
                "角色ID",
                "首登场",
                "参考类型",
                "参考图路径",
                "长相描述",
                "服饰与年龄",
                "史书依据",
                "图像/资料依据",
                "来源链接",
                "可信等级",
                "是否含想象",
                "备注",
            ],
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "序号": row["number"],
                    "人物": row["person"],
                    "角色ID": " / ".join(row["role_ids"]),
                    "首登场": row["first_episode"],
                    "参考类型": row["reference_type"],
                    "参考图路径": row["reference_image"],
                    "长相描述": row["appearance"],
                    "服饰与年龄": row["costume"],
                    "史书依据": row["historical_basis"],
                    "图像/资料依据": row["source"],
                    "来源链接": row["source_url"],
                    "可信等级": row["confidence"],
                    "是否含想象": row["is_imagined"],
                    "备注": row["notes"],
                }
            )


def _thumbnail(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as image:
        image.seek(0)
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((72, 86), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (76, 90), (232, 226, 210))
        x = (canvas.width - image.width) // 2
        y = (canvas.height - image.height) // 2
        canvas.paste(image, (x, y))
        canvas.save(destination, format="JPEG", quality=82)


def _write_summary_sheet(
    workbook: Workbook, rows: Sequence[Mapping[str, Any]]
) -> None:
    sheet = workbook["来源统计"]
    sheet.append(["参考类型", "数量"])
    counts = Counter(str(row["reference_type"]) for row in rows)
    for reference_type, count in sorted(counts.items()):
        sheet.append([reference_type, count])
    sheet.append(["合计", len(rows)])
    sheet.append([])
    sheet.append(["可信等级", "数量"])
    confidence_counts = Counter(str(row["confidence"]) for row in rows)
    for confidence, count in sorted(confidence_counts.items()):
        sheet.append([confidence, count])
    sheet.freeze_panes = "A2"
    sheet.column_dimensions["A"].width = 32
    sheet.column_dimensions["B"].width = 12
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="8B3A2E")


def _write_notes_sheet(workbook: Workbook) -> None:
    sheet = workbook["说明"]
    notes = (
        "1. 本表禁止采用影视剧、电影、演员饰演照或剧照作为形象依据。",
        "2. 高质量画像首选大型博物馆数字馆藏和 Wikimedia Commons，列为 A 级。",
        "3. 百度百科历史词条图只作补缺，列为 C 级并提示发布前核验。",
        "4. 无画像但有可信史书外貌记载者，引文写入“史书依据”。",
        "5. 既无画像也无史载者，使用身份、性格、年龄和服饰特点生成想象设定，并标记“是”。",
        "6. “嘉靖帝”和“朱厚熜”已合并为同一人物；两位同名的汪直分别标注为西厂宦官与徽商／海盗。",
        "7. 百科和搜索来源权利可能不明确，仅供内部研究；发行前需复核。",
        "8. 有图记录均须通过人物/雕像和来源核验；未通过或未核验的图片不会进入本表。",
        "9. 本次核验移除 4 张错误图片，相关人物已明确标记为“无参考图”，详见参考图核验记录。",
    )
    for index, note in enumerate(notes, 1):
        sheet.cell(index, 1, note)
        sheet.cell(index, 1).alignment = Alignment(wrap_text=True, vertical="top")
    sheet.column_dimensions["A"].width = 120


def write_xlsx(
    rows: Sequence[Mapping[str, Any]],
    output: Path,
    *,
    thumbnail_dir: Path | None = None,
    generated_rows: Sequence[Mapping[str, Any]] = (),
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "人物造型总表"
    headers = [label for _, label in TABLE_COLUMNS]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="8B3A2E")
        cell.alignment = Alignment(horizontal="center", vertical="center")
    sheet.freeze_panes = "A2"
    sheet.row_dimensions[1].height = 28
    stage_sheet = workbook.create_sheet("AI生成阶段图")
    workbook.create_sheet("来源统计")
    workbook.create_sheet("说明")
    _write_summary_sheet(workbook, rows)
    _write_notes_sheet(workbook)
    output_thumb_dir = thumbnail_dir or output.with_name(f"{output.stem}_预览图")
    for index, row in enumerate(rows, 2):
        sheet.cell(index, 1, row["number"])
        sheet.cell(index, 2, "无可靠画像")
        reference_file = str(row["reference_image"] or "")
        reference_cell = sheet.cell(index, 3, reference_file)
        reference_path = _resolve_local(reference_file)
        if reference_path is not None:
            reference_cell.hyperlink = reference_path.resolve().as_uri()
            reference_cell.value = "打开参考图"
            reference_cell.style = "Hyperlink"
        sheet.cell(index, 4, row["person"])
        sheet.cell(index, 5, " / ".join(row["role_ids"]))
        sheet.cell(index, 6, row["first_episode"])
        sheet.cell(index, 7, row["reference_type"])
        sheet.cell(index, 8, row["appearance"])
        sheet.cell(index, 9, row["costume"])
        sheet.cell(index, 10, row["historical_basis"])
        sheet.cell(index, 11, row["source"])
        source_url = str(row["source_url"] or "")
        source_cell = sheet.cell(index, 12, source_url)
        if source_url:
            source_cell.hyperlink = source_url
            source_cell.style = "Hyperlink"
        sheet.cell(index, 13, row["confidence"])
        sheet.cell(index, 14, row["is_imagined"])
        sheet.cell(index, 15, row["notes"])
        sheet.row_dimensions[index].height = 68
        for column in range(1, len(headers) + 1):
            sheet.cell(index, column).alignment = Alignment(
                wrap_text=True, vertical="top"
            )
        source = _resolve_local(str(row["reference_image"] or ""))
        if source is None:
            continue
        try:
            thumb = output_thumb_dir / f"{row['number']:03d}.jpg"
            _thumbnail(source, thumb)
            image = WorkbookImage(thumb)
            image.width = 48
            image.height = 57
            sheet.add_image(image, f"B{index}")
            sheet.cell(index, 2, "")
        except (OSError, UnidentifiedImageError):
            sheet.cell(index, 2, "图像读取失败")
    widths = {
        "A": 7,
        "B": 11,
        "C": 16,
        "D": 20,
        "E": 24,
        "F": 10,
        "G": 24,
        "H": 55,
        "I": 42,
        "J": 50,
        "K": 42,
        "L": 45,
        "M": 18,
        "N": 14,
        "O": 38,
    }
    for column, width in widths.items():
        sheet.column_dimensions[column].width = width
    table = Table(displayName="CharacterReferenceTable", ref=f"A1:O{len(rows)+1}")
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    sheet.add_table(table)
    sheet.auto_filter.ref = f"A1:O{len(rows)+1}"
    stage_headers = [
        "批次",
        "人物",
        "角色ID",
        "阶段ID",
        "阶段/职业身份",
        "年龄",
        "首登场",
        "头像预览",
        "头像文件",
        "全身预览",
        "全身文件",
        "状态",
        "阶段身份校验",
        "同人物跨阶段",
        "头像-全身同阶段",
    ]
    stage_sheet.append(stage_headers)
    for cell in stage_sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="355C4A")
        cell.alignment = Alignment(horizontal="center", vertical="center")
    stage_sheet.freeze_panes = "A2"
    stage_sheet.row_dimensions[1].height = 28
    stage_thumb_dir = output_thumb_dir / "stage"
    for index, row in enumerate(generated_rows, 2):
        stage_sheet.cell(index, 1, row["batch"])
        stage_sheet.cell(index, 2, row["person"])
        stage_sheet.cell(index, 3, row["role_id"])
        stage_sheet.cell(index, 4, row["stage_id"])
        stage_sheet.cell(index, 5, row["occupation"])
        stage_sheet.cell(index, 6, row["age"])
        stage_sheet.cell(index, 7, row["first_episode"])
        stage_sheet.cell(index, 8, "缺少头像" if not row["head_exists"] else "")
        stage_sheet.cell(index, 10, "缺少全身图" if not row["figure_exists"] else "")
        status = (
            "完整"
            if row["head_exists"] and row["figure_exists"]
            else "部分缺失"
        )
        stage_sheet.cell(index, 12, status)
        stage_sheet.cell(
            index,
            13,
            row.get("stage_identity_status") or "未审计",
        )
        stage_sheet.cell(
            index,
            14,
            row.get("stage_similarity_status") or "未审计",
        )
        stage_sheet.cell(
            index,
            15,
            row.get("same_stage_similarity") or "",
        )
        for preview_col, file_col, path_key, exists_key, label, suffix in (
            (8, 9, "head_image", "head_exists", "打开头像", "head"),
            (10, 11, "figure_image", "figure_exists", "打开全身图", "figure"),
        ):
            path = Path(str(row[path_key]))
            if row[exists_key] and path.is_file():
                link = stage_sheet.cell(index, file_col, label)
                link.hyperlink = path.resolve().as_uri()
                link.style = "Hyperlink"
                try:
                    thumb = (
                        stage_thumb_dir
                        / row["batch"]
                        / f"{row['role_id']}_{row['stage_id']}_{suffix}.jpg"
                    )
                    _thumbnail(path, thumb)
                    image = WorkbookImage(thumb)
                    image.width = 48
                    image.height = 57
                    stage_sheet.add_image(
                        image,
                        f"{get_column_letter(preview_col)}{index}",
                    )
                    stage_sheet.cell(index, preview_col, "")
                except (OSError, UnidentifiedImageError):
                    stage_sheet.cell(index, preview_col, "读取失败")
        stage_sheet.row_dimensions[index].height = 68
        for column in range(1, len(stage_headers) + 1):
            stage_sheet.cell(index, column).alignment = Alignment(
                wrap_text=True, vertical="top"
            )
    for column, width in {
        "A": 12,
        "B": 18,
        "C": 24,
        "D": 24,
        "E": 22,
        "F": 18,
        "G": 10,
        "H": 11,
        "I": 16,
        "J": 11,
        "K": 16,
        "L": 12,
        "M": 18,
        "N": 24,
        "O": 22,
    }.items():
        stage_sheet.column_dimensions[column].width = width
    if generated_rows:
        stage_sheet.auto_filter.ref = f"A1:O{len(generated_rows)+1}"
    workbook.save(output)


def build_character_reference_table(
    *,
    bible_paths: Sequence[Path] = DEFAULT_BIBLES,
    manifest_path: Path = DEFAULT_MANIFEST,
    preferred_manifest_path: Path = DEFAULT_PREFERRED_MANIFEST,
    reference_audit_path: Path = DEFAULT_REFERENCE_AUDIT,
    identity_cards_path: Path = DEFAULT_IDENTITY_CARDS,
    csv_path: Path = DEFAULT_CSV,
    xlsx_path: Path = DEFAULT_XLSX,
    thumbnail_dir: Path = DEFAULT_THUMB_DIR,
    generated_sources: Sequence[tuple[str, Path, Path]] = DEFAULT_GENERATED_SOURCES,
) -> dict[str, Any]:
    bibles = [_load_json(path) for path in bible_paths]
    manifest = _load_json(manifest_path)
    preferred = (
        _load_json(preferred_manifest_path)
        if preferred_manifest_path.is_file()
        else None
    )
    if not reference_audit_path.is_file():
        raise FileNotFoundError(
            f"reference audit manifest is required: {reference_audit_path}"
        )
    reference_audit = _load_json(reference_audit_path)
    identity_card_map = (
        identity_card_module.load_document(identity_cards_path)
        if identity_cards_path.is_file()
        else {}
    )
    rows = build_table_rows(
        bibles,
        manifest,
        preferred_manifest=preferred,
        reference_audit=reference_audit,
        identity_cards=identity_card_map,
    )
    generated_rows = build_generated_stage_rows(
        bibles, sources=generated_sources
    )
    if DEFAULT_STAGE_CONSISTENCY_REPORT.is_file():
        annotate_stage_consistency(
            generated_rows,
            _load_json(DEFAULT_STAGE_CONSISTENCY_REPORT),
        )
    write_csv(rows, csv_path)
    write_xlsx(
        rows,
        xlsx_path,
        thumbnail_dir=thumbnail_dir,
        generated_rows=generated_rows,
    )
    counts = Counter(str(row["reference_type"]) for row in rows)
    return {
        "rows": len(rows),
        "input_role_records": len(manifest.get("roles", [])),
        "csv": str(csv_path),
        "xlsx": str(xlsx_path),
        "preferred_manifest_used": preferred_manifest_path.is_file(),
        "reference_audit_used": True,
        "reference_audit_excluded": (
            sum(
                1
                for record in (reference_audit or {}).get("references", [])
                if isinstance(record, dict)
                and record.get("status") == "rejected"
            )
            if reference_audit
            else 0
        ),
        "generated_stage_rows": len(generated_rows),
        "generated_head_images": sum(
            bool(row["head_exists"]) for row in generated_rows
        ),
        "generated_figure_images": sum(
            bool(row["figure_exists"]) for row in generated_rows
        ),
        "with_approved_image": sum(bool(row["reference_image"]) for row in rows),
        "historical_text_rows": sum(
            bool(row["historical_basis"]) for row in rows
        ),
        "imagined_rows": sum(row["is_imagined"] == "是" for row in rows),
        "type_counts": dict(sorted(counts.items())),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the non-film character appearance reference table."
    )
    parser.add_argument("--bible", action="append", type=Path, dest="bibles")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument(
        "--preferred-manifest", type=Path, default=DEFAULT_PREFERRED_MANIFEST
    )
    parser.add_argument(
        "--reference-audit", type=Path, default=DEFAULT_REFERENCE_AUDIT
    )
    parser.add_argument(
        "--identity-cards", type=Path, default=DEFAULT_IDENTITY_CARDS
    )
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--xlsx", type=Path, default=DEFAULT_XLSX)
    parser.add_argument("--thumbnail-dir", type=Path, default=DEFAULT_THUMB_DIR)
    args = parser.parse_args(argv)
    report = build_character_reference_table(
        bible_paths=tuple(args.bibles or DEFAULT_BIBLES),
        manifest_path=args.manifest,
        preferred_manifest_path=args.preferred_manifest,
        reference_audit_path=args.reference_audit,
        identity_cards_path=args.identity_cards,
        csv_path=args.csv,
        xlsx_path=args.xlsx,
        thumbnail_dir=args.thumbnail_dir,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
