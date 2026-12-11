from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import html
import io
import json
import math
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

try:
    from scripts import identity_qa
except ImportError:  # Direct script execution places scripts/ on sys.path.
    import identity_qa  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BIBLE = ROOT / "character_refs" / "_character_bible.json"
DEFAULT_PLAN = (
    ROOT
    / "productions"
    / "621_882_head_candidates_20261209"
    / "plan.json"
)
DEFAULT_OUTPUT_DIR = (
    ROOT
    / "character_refs"
    / "_review_candidates"
    / "2026-12-10_baike_com"
)
DEFAULT_FACE_MODEL = ROOT / "models" / "face_detection_yunet_2023mar.onnx"
BAIKE_HOST = "https://www.baike.com"
USER_AGENT = (
    "MingCharacterReferenceCollector/1.0 "
    "(local historical-animation reference research)"
)
MAX_PAGE_BYTES = 12 * 1024 * 1024
MAX_IMAGE_BYTES = 30 * 1024 * 1024
MEDIA_REJECT_TERMS = (
    "饰",
    "主演",
    "演员",
    "电视剧",
    "电影",
    "影视",
    "剧照",
    "剧集",
    "纪录片",
    "综艺",
    "动画",
    "漫画",
    "游戏",
    "cosplay",
)
GROUP_REJECT_TERMS = (
    "合影",
    "合照",
    "群像",
    "多人",
    "起义",
    "战役",
    "战场",
    "路线图",
    "地图",
    "行军图",
)
PORTRAIT_BONUS_TERMS = (
    "画像",
    "肖像",
    "坐像",
    "立像",
    "半身像",
    "全身像",
    "塑像",
    "铜像",
    "雕像",
    "真像",
)
HISTORICAL_CONTEXT_TERMS = (
    "明朝",
    "明代",
    "明初",
    "明末",
    "嘉靖",
    "隆庆",
    "万历",
    "泰昌",
    "天启",
    "崇祯",
    "抗倭",
    "海寇",
    "辽东",
    "建州",
    "女真",
    "皇帝",
    "皇后",
    "将领",
    "官员",
    "起义",
)

# Generic names are easy to resolve to a modern person, a title, or another
# historical figure. These role-specific terms must appear on the page.
ROLE_CONTEXT_TERMS: dict[str, tuple[str, ...]] = {
    "atai": ("建州", "女真", "王杲"),
    "chen_dong": ("明朝", "矿工", "民变", "起义"),
    "jiao_shengguang": ("明朝", "妖书案", "万历"),
    "jingwen": ("明朝", "徐霞客", "僧人"),
    "ke_shi": ("明朝", "明熹宗", "天启"),
    "li_taihou": ("明朝", "明神宗", "李贵妃"),
    "li_xuanshi": ("明朝", "明光宗", "李选侍"),
    "ma_ye": ("明朝", "海寇", "倭"),
    "shao_daxia": ("明朝", "邵大侠", "嘉靖"),
    "shi_xing": ("明朝", "援朝", "东征", "兵部尚书"),
    "wang_an": ("明朝", "宦官", "万历"),
    "wang_furen": ("明朝", "王夫人", "抗倭"),
    "wang_gao": ("建州", "女真", "王杲"),
    "wang_zhi": ("明朝", "海商", "海寇", "五峰"),
    "xu_hong": ("明朝", "海寇", "倭"),
    "zheng_guifei": ("明朝", "明神宗", "郑贵妃"),
    "zheng_guotai": ("明朝", "万历", "郑贵妃"),
    "zhang_jing": ("明朝", "抗倭", "总督", "将领"),
    "zhao_quan": ("明朝", "白莲教", "赵全"),
}


class BaikeCollectionError(RuntimeError):
    pass


@dataclass(frozen=True)
class RoleTarget:
    role_id: str
    display_name: str
    aliases: tuple[str, ...]
    first_episode: int
    base_names: tuple[str, ...]
    identity_dna: str = ""
    costume: str = ""
    archetype: str = ""


@dataclass(frozen=True)
class ImageCandidate:
    image_url: str
    source_page: str
    page_title: str
    caption: str
    image_id: str
    image_name: str
    image_kind: str
    declared_width: int
    declared_height: int


@dataclass
class CandidateMeasurement:
    candidate: ImageCandidate
    width: int
    height: int
    mime: str
    extension: str
    sha256: str
    bytes: int
    source_sha256: str
    source_bytes: int
    source_width: int
    source_height: int
    crop_box: list[int] | None
    source_local_file: str
    face_count: int
    face_area: int
    face_area_ratio: float
    detector_score: float
    frontal_score: float
    candidate_score: float
    local_file: str
    status: str
    reasons: list[str] = field(default_factory=list)

    def manifest_record(self) -> dict[str, Any]:
        record = asdict(self)
        record["candidate"] = asdict(self.candidate)
        record.pop("image_url", None)
        return record


@dataclass
class RoleResult:
    role: RoleTarget
    page_url: str
    final_page_url: str
    page_title: str
    page_status: str
    page_reasons: list[str]
    candidates: list[CandidateMeasurement]
    selected: CandidateMeasurement | None
    errors: list[str]
    pages: list[dict[str, Any]] = field(default_factory=list)


class HttpClient:
    def __init__(self, *, timeout: float = 30.0, retries: int = 3) -> None:
        self.timeout = timeout
        self.retries = max(1, retries)

    def get(
        self,
        url: str,
        *,
        referer: str = "",
        accept: str = "*/*",
        max_bytes: int = MAX_PAGE_BYTES,
    ) -> tuple[bytes, str, str]:
        last_error: BaseException | None = None
        for attempt in range(self.retries):
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": accept,
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
                    **({"Referer": referer} if referer else {}),
                },
            )
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    payload = response.read(max_bytes + 1)
                    if len(payload) > max_bytes:
                        raise BaikeCollectionError(
                            f"response exceeds {max_bytes} bytes: {url}"
                        )
                    content_type = str(response.headers.get("Content-Type") or "")
                    return payload, content_type, response.geturl()
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                last_error = error
                if attempt + 1 < self.retries:
                    time.sleep(min(4.0, 0.8 * (attempt + 1)))
        raise BaikeCollectionError(f"request failed: {url}: {last_error}")


def normalize_text(value: Any) -> str:
    text = html.unescape(str(value or ""))
    return re.sub(r"\s+", " ", text).strip()


def strip_html(value: Any) -> str:
    return normalize_text(re.sub(r"<[^>]+>", " ", str(value or "")))


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def atomic_write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def role_targets_from_plan(
    *,
    bible_path: Path = DEFAULT_BIBLE,
    plan_path: Path = DEFAULT_PLAN,
    episode_start: int | None = None,
    episode_end: int | None = None,
    only: Sequence[str] = (),
) -> list[RoleTarget]:
    bible = load_json(bible_path)
    roles = bible.get("roles") if isinstance(bible, dict) else None
    if not isinstance(roles, dict):
        raise BaikeCollectionError(f"{bible_path} has no roles object")

    plan = load_json(plan_path)
    rows = plan.get("rows") if isinstance(plan, dict) else None
    if not isinstance(rows, list):
        raise BaikeCollectionError(f"{plan_path} has no rows array")

    allowed = set(only)
    merged: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        if str(row.get("reference_mode") or "") != "description":
            continue
        first_episode = int(row.get("first_episode") or 10**9)
        if episode_start is not None and first_episode < episode_start:
            continue
        if episode_end is not None and first_episode > episode_end:
            continue
        role_id = str(row.get("role_id") or "").strip()
        if not role_id or (allowed and role_id not in allowed):
            continue
        display_name = str(row.get("display_name") or "").strip()
        entry = merged.setdefault(
            role_id,
            {
                "display_name": display_name,
                "first_episode": first_episode,
                "base_names": set(),
            },
        )
        entry["base_names"].add(str(row.get("base_name") or "").strip())
        entry["first_episode"] = min(entry["first_episode"], first_episode)

    if allowed:
        unknown = allowed - set(merged)
        if unknown:
            raise BaikeCollectionError(
                "roles are outside the description-mode scope: "
                + ", ".join(sorted(unknown))
            )

    targets: list[RoleTarget] = []
    for role_id, entry in sorted(
        merged.items(), key=lambda item: (item[1]["first_episode"], item[0])
    ):
        raw = roles.get(role_id)
        if not isinstance(raw, dict):
            raw = {}
        display_name = str(raw.get("display_name") or entry["display_name"]).strip()
        aliases = tuple(
            dict.fromkeys(
                value
                for value in (
                    display_name,
                    *(normalize_text(alias) for alias in raw.get("aliases", [])),
                )
                if value
            )
        )
        targets.append(
            RoleTarget(
                role_id=role_id,
                display_name=display_name,
                aliases=aliases,
                first_episode=int(raw.get("first_episode") or entry["first_episode"]),
                base_names=tuple(sorted(entry["base_names"])),
                identity_dna=str(raw.get("identity_dna") or ""),
                costume=str(raw.get("costume") or ""),
                archetype=str(raw.get("archetype") or ""),
            )
        )
    return targets


def extract_prefetch_data(page: str) -> dict[str, Any]:
    marker = "var __prefetch_doc_data__ = "
    start = page.find(marker)
    if start < 0:
        raise BaikeCollectionError("page has no __prefetch_doc_data__ payload")
    start += len(marker)
    end = page.find(";var ", start)
    if end < 0:
        raise BaikeCollectionError("page prefetch payload has no terminator")
    try:
        value = json.loads(page[start:end])
    except json.JSONDecodeError as error:
        raise BaikeCollectionError(f"invalid prefetch payload: {error}") from error
    if not isinstance(value, dict):
        raise BaikeCollectionError("prefetch payload is not an object")
    return value


def rich_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith(("[", "{")):
            try:
                return rich_text(json.loads(stripped))
            except json.JSONDecodeError:
                return normalize_text(value)
        return normalize_text(value)
    if isinstance(value, list):
        return "".join(rich_text(item) for item in value)
    if isinstance(value, dict):
        if value.get("type") == "text":
            return str(value.get("text") or "")
        return rich_text(value.get("children"))
    return normalize_text(value)


def walk_content_nodes(value: Any) -> Iterable[Mapping[str, Any]]:
    if isinstance(value, list):
        for item in value:
            yield from walk_content_nodes(item)
        return
    if not isinstance(value, dict):
        return
    yield value
    children = value.get("children")
    if children:
        yield from walk_content_nodes(children)


def content_text(value: Any, *, limit: int = 120_000) -> str:
    parts: list[str] = []
    length = 0
    for node in walk_content_nodes(value):
        if node.get("type") == "text":
            text = normalize_text(node.get("text"))
            if not text:
                continue
            parts.append(text)
            length += len(text)
            if length >= limit:
                break
    return " ".join(parts)[:limit]


def normalize_image_url(url: str) -> str:
    value = normalize_text(url)
    if value.startswith("//"):
        return "https:" + value
    return value


def extract_candidates(
    data: Mapping[str, Any],
    *,
    source_page: str,
) -> tuple[str, str, list[ImageCandidate]]:
    version = data.get("VersionContent")
    if not isinstance(version, dict):
        raise BaikeCollectionError("prefetch payload has no VersionContent")
    title = normalize_text(version.get("Title"))
    if not title:
        meta = data.get("DocMeta")
        if isinstance(meta, dict):
            title = normalize_text(meta.get("Title"))
    description = normalize_text(version.get("Subtitle"))
    image_map: dict[str, Mapping[str, Any]] = {}
    raw_map = version.get("ImageMap")
    if isinstance(raw_map, dict):
        image_map = {
            str(key): value
            for key, value in raw_map.items()
            if isinstance(value, dict)
        }

    candidates: list[ImageCandidate] = []
    seen: set[str] = set()

    def add(
        *,
        url: Any,
        caption: Any,
        image_id: Any,
        image_name: Any,
        image_kind: str,
        width: Any,
        height: Any,
    ) -> None:
        resolved_url = normalize_image_url(str(url or ""))
        if not resolved_url.startswith(("http://", "https://")):
            return
        key = normalize_text(image_id) or resolved_url
        if key in seen:
            return
        seen.add(key)
        candidates.append(
            ImageCandidate(
                image_url=resolved_url,
                source_page=source_page,
                page_title=title,
                caption=rich_text(caption),
                image_id=normalize_text(image_id),
                image_name=normalize_text(image_name),
                image_kind=image_kind,
                declared_width=safe_int(width),
                declared_height=safe_int(height),
            )
        )

    head_images = version.get("HeadImageList")
    if isinstance(head_images, list):
        for image in head_images:
            if not isinstance(image, dict):
                continue
            image_id = normalize_text(image.get("ID"))
            mapped = image_map.get(image_id, {})
            url = image.get("URL") or mapped.get("URL")
            add(
                url=url,
                caption=image.get("Note") or "",
                image_id=image_id,
                image_name=image.get("Name") or mapped.get("Name"),
                image_kind="head",
                width=image.get("Width") or mapped.get("Width"),
                height=image.get("Height") or mapped.get("Height"),
            )

    raw_content = version.get("Content")
    content: Any = raw_content
    if isinstance(raw_content, str):
        try:
            content = json.loads(raw_content)
        except json.JSONDecodeError:
            content = []
    for node in walk_content_nodes(content):
        if node.get("type") not in {"image", "block_image"}:
            continue
        attrs = node.get("attrs")
        if not isinstance(attrs, dict):
            continue
        image_id = normalize_text(attrs.get("id"))
        mapped = image_map.get(image_id, {})
        url = attrs.get("url") or mapped.get("URL")
        add(
            url=url,
            caption=attrs.get("note") or "",
            image_id=image_id,
            image_name=attrs.get("name") or mapped.get("Name"),
            image_kind="content",
            width=attrs.get("width") or mapped.get("Width"),
            height=attrs.get("height") or mapped.get("Height"),
        )

    for image_id, mapped in image_map.items():
        if image_id in seen:
            continue
        add(
            url=mapped.get("URL"),
            caption="",
            image_id=image_id,
            image_name=mapped.get("Name"),
            image_kind="gallery",
            width=mapped.get("Width"),
            height=mapped.get("Height"),
        )
    return title, description, candidates


def extract_ambiguous_documents(
    data: Mapping[str, Any],
) -> list[dict[str, str]]:
    raw = data.get("AmbiguousDocList")
    if not isinstance(raw, list):
        return []
    documents: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        doc_id = normalize_text(item.get("DocID"))
        if not doc_id or doc_id in seen:
            continue
        seen.add(doc_id)
        documents.append(
            {
                "doc_id": doc_id,
                "title": normalize_text(item.get("Title")),
                "subtitle": normalize_text(item.get("SubTitle")),
            }
        )
    return documents


def rank_ambiguous_documents(
    documents: Sequence[Mapping[str, str]],
    *,
    role: RoleTarget,
) -> list[tuple[int, dict[str, str]]]:
    role_terms = ROLE_CONTEXT_TERMS.get(role.role_id, ())
    ranked: list[tuple[int, dict[str, str]]] = []
    for raw in documents:
        document = {
            "doc_id": normalize_text(raw.get("doc_id")),
            "title": normalize_text(raw.get("title")),
            "subtitle": normalize_text(raw.get("subtitle")),
        }
        if not document["doc_id"]:
            continue
        subtitle = document["subtitle"]
        score = sum(3 for term in role_terms if term in subtitle)
        score += sum(1 for term in HISTORICAL_CONTEXT_TERMS if term in subtitle)
        score += 2 if role.display_name in document["title"] else 0
        if score:
            ranked.append((score, document))
    ranked.sort(
        key=lambda item: (
            item[0],
            len(item[1]["subtitle"]),
            item[1]["doc_id"],
        ),
        reverse=True,
    )
    return ranked


def safe_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def image_metadata_rejections(candidate: ImageCandidate) -> list[str]:
    combined = f"{candidate.caption} {candidate.image_name}".lower()
    reasons: list[str] = []
    for term in MEDIA_REJECT_TERMS:
        if term.lower() in combined:
            reasons.append(f"media-term:{term}")
    for term in GROUP_REJECT_TERMS:
        if term.lower() in combined:
            reasons.append(f"group-or-context-term:{term}")
    return reasons


def portrait_bonus(candidate: ImageCandidate) -> int:
    combined = f"{candidate.caption} {candidate.image_name}"
    return 1 if any(term in combined for term in PORTRAIT_BONUS_TERMS) else 0


def title_matches_role(
    title: str,
    role: RoleTarget,
) -> tuple[bool, list[str]]:
    title_without_suffix = re.sub(r"[（(][^（）()]*[）)]\s*$", "", title)
    normalized_title = re.sub(r"[\s·\-—_]+", "", title_without_suffix)
    if not normalized_title:
        return False, ["missing-page-title"]
    aliases = {
        re.sub(r"[\s·\-—_]+", "", alias)
        for alias in role.aliases
        if alias
    }
    if normalized_title not in aliases:
        return False, ["page-title-does-not-match-role"]
    return True, []


def context_rejections(
    *,
    role: RoleTarget,
    page_text: str,
) -> tuple[list[str], list[str]]:
    if not any(term in page_text for term in HISTORICAL_CONTEXT_TERMS):
        return ["historical-context-not-confirmed"], []
    required_groups = ROLE_CONTEXT_TERMS.get(role.role_id)
    if not required_groups:
        return [], [
            term for term in HISTORICAL_CONTEXT_TERMS if term in page_text
        ][:5]
    matched = [term for term in required_groups if term in page_text]
    if not matched:
        return ["ambiguous-role-context-not-confirmed"], []
    return [], matched


def frontal_geometry_score(detection: identity_qa.FaceDetection) -> float:
    if len(detection.landmarks) < 5:
        return 0.0
    left_eye, right_eye, nose, left_mouth, right_mouth = detection.landmarks[:5]
    left_eye, right_eye = sorted((left_eye, right_eye), key=lambda point: point[0])
    eye_span = max(right_eye[0] - left_eye[0], 1.0)
    eye_mid_x = (left_eye[0] + right_eye[0]) / 2
    eye_mid_y = (left_eye[1] + right_eye[1]) / 2
    mouth_mid_x = (left_mouth[0] + right_mouth[0]) / 2
    mouth_mid_y = (left_mouth[1] + right_mouth[1]) / 2
    mouth_span = max(right_mouth[0] - left_mouth[0], 1.0)

    eye_roll = abs(left_eye[1] - right_eye[1]) / eye_span
    nose_offset = abs(nose[0] - eye_mid_x) / eye_span
    mouth_offset = abs(mouth_mid_x - eye_mid_x) / eye_span
    mouth_tilt = abs(left_mouth[1] - right_mouth[1]) / mouth_span
    vertical_span = max(mouth_mid_y - eye_mid_y, 1.0)
    nose_progress = (nose[1] - eye_mid_y) / vertical_span

    score = (
        0.32 * (1.0 - min(eye_roll / 0.10, 1.0))
        + 0.28 * (1.0 - min(nose_offset / 0.24, 1.0))
        + 0.20 * (1.0 - min(mouth_offset / 0.24, 1.0))
        + 0.10 * (1.0 - min(mouth_tilt / 0.12, 1.0))
        + 0.10 * (1.0 - min(abs(nose_progress - 0.58) / 0.35, 1.0))
    )
    return round(max(0.0, min(1.0, score)), 6)


def measure_image(
    *,
    payload: bytes,
    content_type: str,
    candidate: ImageCandidate,
    role: RoleTarget,
    detector_session: Any,
) -> tuple[CandidateMeasurement, bytes]:
    reasons = image_metadata_rejections(candidate)
    try:
        image = Image.open(io.BytesIO(payload))
        image.load()
    except (UnidentifiedImageError, OSError) as error:
        raise BaikeCollectionError(f"downloaded payload is not an image: {error}") from error
    source_width, source_height = image.size
    source_sha256 = sha256_bytes(payload)
    source_bytes = len(payload)
    mime = str(Image.MIME.get(image.format or "") or content_type.split(";")[0])
    extension = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/gif": ".gif",
    }.get(mime.lower(), Path(candidate.image_url).suffix or ".img")
    if source_width < 240 or source_height < 240:
        reasons.append("image-too-small")

    detections: list[identity_qa.FaceDetection] = []
    if not any(reason.startswith(("media-term:", "group-or-context-term:")) for reason in reasons):
        detections = identity_qa.detect_faces(
            image.convert("RGB"),
            detector_session,
            score_threshold=0.35,
            min_face_pixels=12,
        )
    working_image = image.convert("RGB")
    working_payload = payload
    crop_box: list[int] | None = None
    if len(detections) > 1:
        ranked_detections = sorted(
            detections,
            key=lambda detection: (
                max(0.0, detection.bbox[2] - detection.bbox[0])
                * max(0.0, detection.bbox[3] - detection.bbox[1])
            ),
            reverse=True,
        )
        primary = ranked_detections[0]
        primary_area = max(0.0, primary.bbox[2] - primary.bbox[0]) * max(
            0.0, primary.bbox[3] - primary.bbox[1]
        )
        secondary = ranked_detections[1]
        secondary_area = max(0.0, secondary.bbox[2] - secondary.bbox[0]) * max(
            0.0, secondary.bbox[3] - secondary.bbox[1]
        )
        caption_is_identity = (
            role.display_name in candidate.caption
            or portrait_bonus(candidate) > 0
        )
        if (
            caption_is_identity
            and primary_area >= secondary_area * 1.65
            and frontal_geometry_score(primary) >= 0.55
        ):
            x1, y1, x2, y2 = primary.bbox
            face_width = max(x2 - x1, 1.0)
            face_height = max(y2 - y1, 1.0)
            center_x = (x1 + x2) / 2
            crop_width = max(face_width * 3.1, face_height * 2.3)
            crop_height = crop_width * 1.25
            crop_left = int(round(center_x - crop_width / 2))
            crop_right = int(round(center_x + crop_width / 2))
            crop_top = int(round(y1 - face_height * 0.75))
            crop_bottom = int(round(crop_top + crop_height))
            if crop_bottom > source_height:
                crop_bottom = source_height
                crop_top = max(0, int(round(crop_bottom - crop_height)))
            if crop_left < 0:
                crop_right -= crop_left
                crop_left = 0
            if crop_right > source_width:
                crop_left = max(0, crop_left - (crop_right - source_width))
                crop_right = source_width
            crop_box = [
                max(0, crop_left),
                max(0, crop_top),
                min(source_width, crop_right),
                min(source_height, crop_bottom),
            ]
            working_image = working_image.crop(tuple(crop_box))
            buffer = io.BytesIO()
            working_image.save(buffer, format="JPEG", quality=94, optimize=True)
            working_payload = buffer.getvalue()
            image = Image.open(io.BytesIO(working_payload))
            detections = identity_qa.detect_faces(
                working_image,
                detector_session,
                score_threshold=0.35,
                min_face_pixels=12,
            )

    width, height = working_image.size
    mime = "image/jpeg" if crop_box is not None else mime
    extension = ".jpg" if crop_box is not None else extension
    face_count = len(detections)
    if face_count == 0:
        reasons.append("no-qualifying-face")
    elif face_count > 1:
        reasons.append(f"multiple-faces:{face_count}")

    face_area = 0
    face_area_ratio = 0.0
    detector_score = 0.0
    frontal_score = 0.0
    if face_count == 1:
        detection = detections[0]
        face_area = int(
            round(
                max(0.0, detection.bbox[2] - detection.bbox[0])
                * max(0.0, detection.bbox[3] - detection.bbox[1])
            )
        )
        face_area_ratio = face_area / max(width * height, 1)
        detector_score = float(detection.score)
        frontal_score = frontal_geometry_score(detection)
        if face_area < 4096:
            reasons.append("face-area-below-4096")
        if face_area_ratio < 0.0025:
            reasons.append("face-area-ratio-below-0.25pct")
        if frontal_score < 0.55:
            reasons.append("non-frontal-face")

    resolution_score = min(1.0, math.sqrt((width * height) / (1600 * 1600)))
    face_scale_score = min(1.0, math.sqrt(face_area_ratio / 0.05))
    candidate_score = (
        0.48 * frontal_score
        + 0.22 * face_scale_score
        + 0.12 * resolution_score
        + 0.10 * detector_score
        + 0.08 * (1 if candidate.image_kind == "head" else 0)
        + 0.02 * portrait_bonus(candidate)
    )
    status = "accepted" if not reasons else "rejected"
    measurement = CandidateMeasurement(
        candidate=candidate,
        width=width,
        height=height,
        mime=mime,
        extension=extension,
        sha256=sha256_bytes(working_payload),
        bytes=len(working_payload),
        source_sha256=source_sha256,
        source_bytes=source_bytes,
        source_width=source_width,
        source_height=source_height,
        crop_box=crop_box,
        source_local_file="",
        face_count=face_count,
        face_area=face_area,
        face_area_ratio=round(face_area_ratio, 8),
        detector_score=round(detector_score, 8),
        frontal_score=frontal_score,
        candidate_score=round(candidate_score, 8),
        local_file="",
        status=status,
        reasons=reasons,
    )
    return measurement, working_payload


def page_urls_for_role(role: RoleTarget) -> list[str]:
    names = list(dict.fromkeys(role.aliases))
    return [
        f"{BAIKE_HOST}/wiki/{urllib.parse.quote(name, safe='')}"
        for name in names
    ]


def select_image_candidates(
    candidates: Sequence[CandidateMeasurement],
    *,
    limit: int = 3,
) -> list[CandidateMeasurement]:
    accepted = [candidate for candidate in candidates if candidate.status == "accepted"]
    accepted.sort(
        key=lambda candidate: (
            candidate.candidate_score,
            candidate.frontal_score,
            candidate.face_area,
            candidate.width * candidate.height,
        ),
        reverse=True,
    )
    unique: list[CandidateMeasurement] = []
    seen: set[str] = set()
    for candidate in accepted:
        if candidate.sha256 in seen:
            continue
        seen.add(candidate.sha256)
        unique.append(candidate)
        if len(unique) >= limit:
            break
    return unique


def collect_role(
    role: RoleTarget,
    *,
    client: HttpClient,
    detector_session: Any,
    output_dir: Path,
    root: Path,
    max_images: int,
) -> RoleResult:
    errors: list[str] = []
    page_records: list[dict[str, Any]] = []
    measured: list[CandidateMeasurement] = []
    seen_pages: set[str] = set()
    seen_image_urls: set[str] = set()
    queue: list[tuple[str, str]] = [
        (url, "alias") for url in page_urls_for_role(role)
    ]
    processed_pages = 0

    while queue and processed_pages < 12:
        page_url, page_source = queue.pop(0)
        normalized_page_url = page_url.rstrip("/")
        if normalized_page_url in seen_pages:
            continue
        seen_pages.add(normalized_page_url)
        processed_pages += 1
        try:
            page_payload, _, final_url = client.get(
                page_url,
                accept="text/html,application/xhtml+xml",
                max_bytes=MAX_PAGE_BYTES,
            )
            page_text = page_payload.decode("utf-8", errors="replace")
            data = extract_prefetch_data(page_text)
            title, description, page_candidates = extract_candidates(
                data, source_page=final_url
            )
            version = data.get("VersionContent")
            body_text = ""
            if isinstance(version, dict):
                body_text = content_text(version.get("Content"))
            combined_text = " ".join(
                value for value in (title, description, body_text) if value
            )
            title_ok, title_reasons = title_matches_role(title, role)
            context_reasons: list[str] = []
            matched_context_terms: list[str] = []
            if title_ok:
                context_reasons, matched_context_terms = context_rejections(
                    role=role, page_text=combined_text
                )
            page_reasons = title_reasons + context_reasons
            page_status = "accepted" if not page_reasons else "rejected"
            accepted_this_page = 0
            page_error_start = len(errors)
            if page_status == "accepted":
                role_dir = output_dir / "roles" / role.role_id
                role_dir.mkdir(parents=True, exist_ok=True)
                for index, candidate in enumerate(
                    page_candidates[:max_images], start=1
                ):
                    if candidate.image_url in seen_image_urls:
                        continue
                    seen_image_urls.add(candidate.image_url)
                    metadata_reasons = image_metadata_rejections(candidate)
                    if metadata_reasons:
                        measured.append(
                            CandidateMeasurement(
                                candidate=candidate,
                                width=candidate.declared_width,
                                height=candidate.declared_height,
                                mime="",
                                extension="",
                                sha256="",
                                bytes=0,
                                source_sha256="",
                                source_bytes=0,
                                source_width=candidate.declared_width,
                                source_height=candidate.declared_height,
                                crop_box=None,
                                source_local_file="",
                                face_count=0,
                                face_area=0,
                                face_area_ratio=0.0,
                                detector_score=0.0,
                                frontal_score=0.0,
                                candidate_score=0.0,
                                local_file="",
                                status="rejected",
                                reasons=metadata_reasons,
                            )
                        )
                        continue
                    try:
                        payload, content_type, _ = client.get(
                            candidate.image_url,
                            referer=final_url,
                            accept=(
                                "image/avif,image/webp,image/png,image/jpeg,"
                                "image/*,*/*;q=0.8"
                            ),
                            max_bytes=MAX_IMAGE_BYTES,
                        )
                    except BaikeCollectionError as error:
                        errors.append(f"{candidate.image_url}: {error}")
                        continue
                    try:
                        item, output_payload = measure_image(
                            payload=payload,
                            content_type=content_type,
                            candidate=candidate,
                            role=role,
                            detector_session=detector_session,
                        )
                    except BaikeCollectionError as error:
                        errors.append(f"{candidate.image_url}: {error}")
                        continue
                    local_path = role_dir / f"candidate_{index:02d}_{item.sha256[:8]}"
                    final_path = local_path.with_suffix(item.extension)
                    final_path.write_bytes(output_payload)
                    item.local_file = final_path.relative_to(root).as_posix()
                    if item.crop_box is not None:
                        source_path = role_dir / (
                            f"candidate_{index:02d}_{item.source_sha256[:8]}_source"
                            f"{Path(candidate.image_url).suffix or '.jpg'}"
                        )
                        source_path.write_bytes(payload)
                        item.source_local_file = source_path.relative_to(root).as_posix()
                    else:
                        item.source_local_file = item.local_file
                    measured.append(item)
                    if item.status == "accepted":
                        accepted_this_page += 1

            page_records.append(
                {
                    "requested_url": page_url,
                    "final_url": final_url,
                    "source": page_source,
                    "title": title,
                    "description": description,
                    "matched_context_terms": matched_context_terms,
                    "candidate_count": len(page_candidates),
                    "accepted_candidate_count": accepted_this_page,
                    "new_errors": errors[page_error_start:],
                    "status": page_status,
                    "reasons": page_reasons,
                }
            )

            ambiguous = rank_ambiguous_documents(
                extract_ambiguous_documents(data),
                role=role,
            )
            should_follow_ambiguous = page_status != "accepted" or accepted_this_page == 0
            if should_follow_ambiguous and ambiguous:
                top_score = ambiguous[0][0]
                role_terms = ROLE_CONTEXT_TERMS.get(role.role_id, ())
                if role_terms:
                    follow = [
                        document
                        for score, document in ambiguous
                        if score >= top_score - 1
                    ]
                elif len(ambiguous) == 1 or top_score > ambiguous[1][0]:
                    follow = [ambiguous[0][1]]
                else:
                    follow = []
                for document in follow:
                    doc_url = f"{BAIKE_HOST}/wikiid/{document['doc_id']}"
                    if doc_url.rstrip("/") not in seen_pages:
                        queue.append((doc_url, "ambiguous-document"))
        except BaikeCollectionError as error:
            errors.append(f"{page_url}: {error}")
            page_records.append(
                {
                    "requested_url": page_url,
                    "final_url": "",
                    "source": page_source,
                    "title": "",
                    "description": "",
                    "matched_context_terms": [],
                    "candidate_count": 0,
                    "accepted_candidate_count": 0,
                    "new_errors": [str(error)],
                    "status": "error",
                    "reasons": ["page-request-failed"],
                }
            )

    selected_pool = select_image_candidates(measured, limit=3)
    selected = selected_pool[0] if selected_pool else None
    if selected is not None:
        chosen = next(
            (
                page
                for page in page_records
                if page.get("final_url") == selected.candidate.source_page
            ),
            None,
        )
    else:
        chosen = next(
            (
                page
                for page in page_records
                if page.get("status") == "accepted"
            ),
            None,
        ) or (page_records[-1] if page_records else None)

    if chosen is None:
        chosen_page_url = page_urls_for_role(role)[0]
        chosen_final_url = ""
        chosen_title = ""
        chosen_page_status = "missing"
        chosen_page_reasons = ["baike-page-not-found"]
    else:
        chosen_page_url = str(chosen.get("requested_url") or "")
        chosen_final_url = str(chosen.get("final_url") or "")
        chosen_title = str(chosen.get("title") or "")
        chosen_page_status = str(chosen.get("status") or "missing")
        chosen_page_reasons = list(chosen.get("reasons") or [])
        if selected is None and chosen_page_status == "accepted":
            chosen_page_status = "reference-missing"
            chosen_page_reasons = [
                "no-image-passed-single-frontal-face-gates"
            ]
    return RoleResult(
        role=role,
        page_url=chosen_page_url or page_urls_for_role(role)[0],
        final_page_url=chosen_final_url,
        page_title=chosen_title,
        page_status=chosen_page_status,
        page_reasons=chosen_page_reasons,
        candidates=measured,
        selected=selected,
        errors=errors,
        pages=page_records,
    )


def font_for_size(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        Path(r"C:\Windows\Fonts\msyh.ttc"),
        Path(r"C:\Windows\Fonts\simhei.ttf"),
        Path(r"C:\Windows\Fonts\arial.ttf"),
    )
    for path in candidates:
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def text_fit(draw: ImageDraw.ImageDraw, text: str, font: Any, width: int) -> str:
    value = text
    while value and draw.textbbox((0, 0), value, font=font)[2] > width:
        value = value[:-1]
    return value.rstrip()


def make_contact_sheets(
    *,
    results: Sequence[RoleResult],
    output_dir: Path,
    root: Path,
    columns: int = 4,
    rows: int = 5,
) -> list[Path]:
    title_font = font_for_size(24)
    label_font = font_for_size(17)
    detail_font = font_for_size(14)
    cell_width = 320
    cell_height = 360
    margin = 28
    gap = 14
    sheet_width = margin * 2 + columns * cell_width + (columns - 1) * gap
    sheet_height = margin * 2 + rows * cell_height + (rows - 1) * gap
    page_size = columns * rows
    pages: list[Path] = []

    for page_index, start in enumerate(range(0, len(results), page_size), start=1):
        chunk = results[start : start + page_size]
        canvas = Image.new("RGB", (sheet_width, sheet_height), "#e9e2d4")
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((0, 0, sheet_width, 60), fill="#2f2924")
        draw.text(
            (margin, 15),
            f"baike.com reference candidates  /  page {page_index}",
            fill="#f6efe4",
            font=title_font,
        )
        for cell_index in range(page_size):
            row = cell_index // columns
            column = cell_index % columns
            left = margin + column * (cell_width + gap)
            top = 74 + row * (cell_height + gap)
            right = left + cell_width
            bottom = top + cell_height
            draw.rounded_rectangle(
                (left, top, right, bottom),
                radius=12,
                fill="#fffdf8",
                outline="#b7aa97",
                width=1,
            )
            if start + cell_index >= len(results):
                continue
            result = chunk[cell_index]
            image_box = (left + 12, top + 12, right - 12, top + 276)
            if result.selected and result.selected.local_file:
                path = root / result.selected.local_file
                try:
                    with Image.open(path) as source:
                        preview = ImageOps.contain(
                            source.convert("RGB"),
                            (image_box[2] - image_box[0], image_box[3] - image_box[1]),
                            method=Image.Resampling.LANCZOS,
                        )
                    paste_x = image_box[0] + (image_box[2] - image_box[0] - preview.width) // 2
                    paste_y = image_box[1] + (image_box[3] - image_box[1] - preview.height) // 2
                    canvas.paste(preview, (paste_x, paste_y))
                except (OSError, UnidentifiedImageError):
                    draw.rectangle(image_box, fill="#d8d0c5")
                    draw.text(
                        (image_box[0] + 12, image_box[1] + 12),
                        "IMAGE READ ERROR",
                        fill="#8b1e1e",
                        font=label_font,
                    )
            else:
                draw.rectangle(image_box, fill="#d8d0c5")
                draw.multiline_text(
                    (image_box[0] + 16, image_box[1] + 82),
                    "NO ACCEPTED\nFRONTAL PORTRAIT",
                    fill="#6d6256",
                    font=label_font,
                    spacing=8,
                )
            label = f"{result.role.display_name}  ·  {result.role.role_id}"
            draw.text(
                (left + 12, top + 286),
                text_fit(draw, label, label_font, cell_width - 24),
                fill="#2f2924",
                font=label_font,
            )
            if result.selected:
                detail = (
                    f"frontal {result.selected.frontal_score:.2f}  "
                    f"face {result.selected.face_area_ratio:.2%}  "
                    f"{result.selected.width}x{result.selected.height}"
                )
            else:
                detail = " / ".join(result.page_reasons) or "reference missing"
            draw.text(
                (left + 12, top + 313),
                text_fit(draw, detail, detail_font, cell_width - 24),
                fill="#74695e",
                font=detail_font,
            )
            status = "ACCEPTED" if result.selected else "REVIEW"
            color = "#2d6b47" if result.selected else "#9b5724"
            draw.text(
                (left + 12, top + 333),
                status,
                fill=color,
                font=detail_font,
            )
        output = output_dir / f"contact_{page_index:02d}.jpg"
        canvas.save(output, format="JPEG", quality=91, optimize=True)
        pages.append(output)
    return pages


def make_unresolved_contact_sheets(
    *,
    results: Sequence[RoleResult],
    output_dir: Path,
    root: Path,
    columns: int = 4,
    rows: int = 5,
) -> list[Path]:
    unresolved = [result for result in results if result.selected is None]
    title_font = font_for_size(24)
    label_font = font_for_size(17)
    detail_font = font_for_size(13)
    cell_width = 320
    cell_height = 360
    margin = 28
    gap = 14
    sheet_width = margin * 2 + columns * cell_width + (columns - 1) * gap
    sheet_height = margin * 2 + rows * cell_height + (rows - 1) * gap
    page_size = columns * rows
    pages: list[Path] = []

    def fallback_candidate(result: RoleResult) -> CandidateMeasurement | None:
        candidates = [
            candidate
            for candidate in result.candidates
            if candidate.local_file
            and not any(
                reason.startswith("media-term:") for reason in candidate.reasons
            )
        ]
        if not candidates:
            return None
        candidates.sort(
            key=lambda candidate: (
                candidate.candidate.image_kind == "head",
                candidate.face_count == 1,
                candidate.frontal_score,
                candidate.candidate.declared_width
                * candidate.candidate.declared_height,
            ),
            reverse=True,
        )
        return candidates[0]

    for page_index, start in enumerate(
        range(0, len(unresolved), page_size), start=1
    ):
        chunk = unresolved[start : start + page_size]
        canvas = Image.new("RGB", (sheet_width, sheet_height), "#e3ddd2")
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((0, 0, sheet_width, 60), fill="#4a3025")
        draw.text(
            (margin, 15),
            f"manual review only  /  auto gates not met  /  page {page_index}",
            fill="#fff7eb",
            font=title_font,
        )
        for cell_index in range(page_size):
            row = cell_index // columns
            column = cell_index % columns
            left = margin + column * (cell_width + gap)
            top = 74 + row * (cell_height + gap)
            right = left + cell_width
            bottom = top + cell_height
            draw.rounded_rectangle(
                (left, top, right, bottom),
                radius=12,
                fill="#fffdf8",
                outline="#b7aa97",
                width=1,
            )
            if start + cell_index >= len(unresolved):
                continue
            result = chunk[cell_index]
            candidate = fallback_candidate(result)
            image_box = (left + 12, top + 12, right - 12, top + 276)
            if candidate:
                path = root / candidate.local_file
                try:
                    with Image.open(path) as source:
                        preview = ImageOps.contain(
                            source.convert("RGB"),
                            (
                                image_box[2] - image_box[0],
                                image_box[3] - image_box[1],
                            ),
                            method=Image.Resampling.LANCZOS,
                        )
                    paste_x = (
                        image_box[0]
                        + (image_box[2] - image_box[0] - preview.width) // 2
                    )
                    paste_y = (
                        image_box[1]
                        + (image_box[3] - image_box[1] - preview.height) // 2
                    )
                    canvas.paste(preview, (paste_x, paste_y))
                except (OSError, UnidentifiedImageError):
                    draw.rectangle(image_box, fill="#d8d0c5")
            else:
                draw.rectangle(image_box, fill="#d8d0c5")
                draw.multiline_text(
                    (image_box[0] + 16, image_box[1] + 92),
                    "NO REVIEWABLE IMAGE",
                    fill="#6d6256",
                    font=label_font,
                )
            label = f"{result.role.display_name}  ·  {result.role.role_id}"
            draw.text(
                (left + 12, top + 286),
                text_fit(draw, label, label_font, cell_width - 24),
                fill="#2f2924",
                font=label_font,
            )
            if candidate:
                detail = (
                    f"faces {candidate.face_count}  "
                    f"frontal {candidate.frontal_score:.2f}  "
                    f"{candidate.width}x{candidate.height}"
                )
            else:
                detail = " / ".join(result.page_reasons) or "no image"
            draw.text(
                (left + 12, top + 313),
                text_fit(draw, detail, detail_font, cell_width - 24),
                fill="#74695e",
                font=detail_font,
            )
            reason = (
                " / ".join(candidate.reasons)
                if candidate
                else (" / ".join(result.page_reasons) or "reference missing")
            )
            draw.text(
                (left + 12, top + 333),
                text_fit(draw, reason, detail_font, cell_width - 24),
                fill="#9b5724",
                font=detail_font,
            )
        output = output_dir / f"unresolved_contact_{page_index:02d}.jpg"
        canvas.save(output, format="JPEG", quality=91, optimize=True)
        pages.append(output)
    return pages


def build_report_markdown(manifest: Mapping[str, Any]) -> str:
    summary = manifest["summary"]
    lines = [
        "# baike.com 正脸参考候选（2026-12-10）",
        "",
        "候选审核包，未改动 `character_refs/_reference_audit.json`、角色圣经、"
        "生成清单或发布状态。",
        "",
        "## 结果",
        "",
        f"- 目标角色：`{summary['role_count']}`",
        f"- 找到可用单正脸候选：`{summary['selected_roles']}`",
        f"- 页面存在但图片门禁未通过：`{summary['reference_missing_roles']}`",
        f"- 页面缺失或错误：`{summary['page_missing_roles']}`",
        f"- 已下载并检测图片：`{summary['measured_images']}`",
        "",
        "## 硬门禁",
        "",
        "- 页面标题必须匹配人物名或已登记别名。",
        "- 泛化姓名必须命中角色专属历史上下文。",
        "- 图片题注不得出现演员、剧照、电影、电视剧、游戏、漫画等媒体证据。",
        "- 图片题注不得出现群像、起义、战役、战场、路线图、地图等非单人头像证据。",
        "- YuNet 必须恰好检测到一张脸。",
        "- 脸区至少 `4096` 像素，占全图至少 `0.25%`。",
        "- 正面几何分至少 `0.55`。",
        "",
        "## 角色明细",
        "",
        "| 角色 | 首集 | 页面 | 状态 | 正脸分 | 脸区占比 | 候选文件 |",
        "| --- | ---: | --- | --- | ---: | ---: | --- |",
    ]
    for record in manifest["roles"]:
        selected = record.get("selected")
        page = record.get("final_page_url") or record.get("page_url") or ""
        if selected:
            status = "可用候选"
            frontal = f"{selected['frontal_score']:.3f}"
            ratio = f"{selected['face_area_ratio']:.2%}"
            local_file = f"`{selected['local_file']}`"
        else:
            status = "; ".join(record.get("page_reasons") or record.get("errors") or [])
            status = status.replace("|", "/")
            frontal = "-"
            ratio = "-"
            local_file = "-"
        lines.append(
            "| "
            + " | ".join(
                (
                    f"{record['display_name']} (`{record['role_id']}`)",
                    str(record["first_episode"]),
                    f"[来源]({page})" if page else "-",
                    status or "待查",
                    frontal,
                    ratio,
                    local_file,
                )
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "## 联系表",
            "",
            *[
                f"- [`{path}`](../../../{path})"
                for path in manifest.get("contact_sheets", [])
            ],
            "",
            "自动门禁未通过、但保留下来的图片只用于人工复核：",
            "",
            *[
                f"- [`{path}`](../../../{path})"
                for path in manifest.get("unresolved_contact_sheets", [])
            ],
            "",
            "## 采用边界",
            "",
            "`accepted` 只表示自动视觉与来源门禁通过，不等于历史真人长相已由学术资料证实。"
            "快懂百科属于 C 级补缺来源；进入生产参考前仍需人工确认身份、服饰年代与图像用途。",
            "",
        ]
    )
    return "\n".join(lines)


def collect_candidates(
    *,
    targets: Sequence[RoleTarget],
    output_dir: Path,
    root: Path = ROOT,
    face_model: Path = DEFAULT_FACE_MODEL,
    timeout: float = 30.0,
    retries: int = 3,
    workers: int = 4,
    max_images: int = 10,
) -> dict[str, Any]:
    if not face_model.is_file():
        raise BaikeCollectionError(f"YuNet model is missing: {face_model}")
    output_dir.mkdir(parents=True, exist_ok=True)
    detector_session = identity_qa._onnx_session(face_model)
    client = HttpClient(timeout=timeout, retries=retries)
    results: list[RoleResult] = []

    def run(role: RoleTarget) -> RoleResult:
        return collect_role(
            role,
            client=client,
            detector_session=detector_session,
            output_dir=output_dir,
            root=root,
            max_images=max_images,
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(run, role): role for role in targets}
        completed = 0
        for future in concurrent.futures.as_completed(futures):
            role = futures[future]
            try:
                result = future.result()
            except Exception as error:  # Keep the batch resumable and auditable.
                result = RoleResult(
                    role=role,
                    page_url=page_urls_for_role(role)[0],
                    final_page_url="",
                    page_title="",
                    page_status="error",
                    page_reasons=[],
                    candidates=[],
                    selected=None,
                    errors=[f"unexpected error: {error}"],
                )
            results.append(result)
            completed += 1
            if completed == len(targets) or completed % 5 == 0:
                print(
                    f"[{completed}/{len(targets)}] {role.role_id}: "
                    f"{'accepted' if result.selected else result.page_status}",
                    file=sys.stderr,
                    flush=True,
                )
    results.sort(key=lambda item: (item.role.first_episode, item.role.role_id))
    contact_sheets = make_contact_sheets(
        results=results,
        output_dir=output_dir,
        root=root,
    )
    unresolved_contact_sheets = make_unresolved_contact_sheets(
        results=results,
        output_dir=output_dir,
        root=root,
    )
    selected_roles = sum(1 for result in results if result.selected)
    reference_missing = sum(
        1
        for result in results
        if not result.selected and result.page_status == "reference-missing"
    )
    page_missing = sum(
        1
        for result in results
        if not result.selected and result.page_status != "reference-missing"
    )
    manifest = {
        "schema_version": 1,
        "generated_at": dt.datetime.now().astimezone().replace(microsecond=0).isoformat(),
        "status": "candidate-only",
        "source": {
            "site": "https://www.baike.com/",
            "source_grade": "C",
            "policy": (
                "Private visual-reference research. Candidate acceptance is not "
                "canonical identity approval."
            ),
        },
        "thresholds": {
            "min_face_area": 4096,
            "min_face_area_ratio": 0.0025,
            "min_frontal_score": 0.55,
            "detector_score": 0.35,
            "exactly_one_face": True,
        },
        "summary": {
            "role_count": len(results),
            "selected_roles": selected_roles,
            "reference_missing_roles": reference_missing,
            "page_missing_roles": page_missing,
            "measured_images": sum(len(result.candidates) for result in results),
        },
        "contact_sheets": [
            path.relative_to(root).as_posix() for path in contact_sheets
        ],
        "unresolved_contact_sheets": [
            path.relative_to(root).as_posix()
            for path in unresolved_contact_sheets
        ],
        "roles": [
            {
                "role_id": result.role.role_id,
                "display_name": result.role.display_name,
                "aliases": list(result.role.aliases),
                "first_episode": result.role.first_episode,
                "base_names": list(result.role.base_names),
                "page_url": result.page_url,
                "final_page_url": result.final_page_url,
                "page_title": result.page_title,
                "page_status": result.page_status,
                "page_reasons": result.page_reasons,
                "pages": result.pages,
                "selected": (
                    result.selected.manifest_record() if result.selected else None
                ),
                "alternatives": [
                    candidate.manifest_record()
                    for candidate in select_image_candidates(result.candidates, limit=3)
                    if result.selected is None
                    or candidate.sha256 != result.selected.sha256
                ],
                "candidates": [
                    candidate.manifest_record() for candidate in result.candidates
                ],
                "errors": result.errors,
            }
            for result in results
        ],
    }
    atomic_write_json(output_dir / "manifest.json", manifest)
    (output_dir / "README.md").write_text(
        build_report_markdown(manifest),
        encoding="utf-8",
    )
    return manifest


def recover_existing_candidates(
    *,
    targets: Sequence[RoleTarget],
    output_dir: Path,
    root: Path = ROOT,
    face_model: Path = DEFAULT_FACE_MODEL,
    prior_manifest_path: Path | None = None,
) -> dict[str, Any]:
    if not face_model.is_file():
        raise BaikeCollectionError(f"YuNet model is missing: {face_model}")
    detector_session = identity_qa._onnx_session(face_model)
    prior_roles: dict[str, dict[str, Any]] = {}
    if prior_manifest_path and prior_manifest_path.is_file():
        prior = load_json(prior_manifest_path)
        prior_roles = {
            str(record.get("role_id")): record
            for record in prior.get("roles", [])
            if isinstance(record, dict) and record.get("role_id")
        }
    image_suffixes = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
    results: list[RoleResult] = []

    for role in targets:
        role_dir = output_dir / "roles" / role.role_id
        files = (
            sorted(
                (
                    path
                    for path in role_dir.iterdir()
                    if path.is_file()
                    and path.suffix.lower() in image_suffixes
                    and "_source" not in path.stem
                ),
                key=lambda path: path.name,
            )
            if role_dir.is_dir()
            else []
        )
        measured: list[CandidateMeasurement] = []
        errors: list[str] = []
        for index, path in enumerate(files, start=1):
            payload = path.read_bytes()
            digest = sha256_bytes(payload)
            source_page = (
                f"{BAIKE_HOST}/wiki/{urllib.parse.quote(role.display_name, safe='')}"
            )
            candidate = ImageCandidate(
                image_url="",
                source_page=source_page,
                page_title=role.display_name,
                caption=path.name,
                image_id=digest[:16],
                image_name=path.name,
                image_kind="recovered",
                declared_width=0,
                declared_height=0,
            )
            try:
                item, output_payload = measure_image(
                    payload=payload,
                    content_type="application/octet-stream",
                    candidate=candidate,
                    role=role,
                    detector_session=detector_session,
                )
            except BaikeCollectionError as error:
                errors.append(f"{path}: {error}")
                continue
            if item.crop_box is not None:
                recovered_path = role_dir / (
                    f"recovered_{index:02d}_{item.sha256[:8]}.jpg"
                )
                recovered_path.write_bytes(output_payload)
                item.local_file = recovered_path.relative_to(root).as_posix()
                item.source_local_file = path.relative_to(root).as_posix()
            else:
                item.local_file = path.relative_to(root).as_posix()
                item.source_local_file = item.local_file
            measured.append(item)

        selected_pool = select_image_candidates(measured, limit=3)
        selected = selected_pool[0] if selected_pool else None
        prior = prior_roles.get(role.role_id, {})
        if selected:
            page_status = "recovered-existing"
            page_reasons: list[str] = []
        elif files:
            page_status = "reference-missing"
            page_reasons = ["stored-images-failed-current-face-gates"]
        elif prior.get("page_status") == "error":
            page_status = "network-blocked"
            page_reasons = ["baike-com-security-interstitial-blocked-live-refresh"]
        else:
            page_status = "missing"
            page_reasons = list(prior.get("page_reasons") or ["baike-page-not-found"])
        page_url = (
            f"{BAIKE_HOST}/wiki/{urllib.parse.quote(role.display_name, safe='')}"
        )
        page_record = {
            "requested_url": page_url,
            "final_url": selected.candidate.source_page if selected else page_url,
            "source": "local-recovery",
            "title": role.display_name,
            "description": "Recovered from images downloaded before security interstitial",
            "matched_context_terms": [],
            "candidate_count": len(files),
            "accepted_candidate_count": len(selected_pool),
            "new_errors": errors,
            "status": "accepted" if selected else page_status,
            "reasons": page_reasons,
        }
        results.append(
            RoleResult(
                role=role,
                page_url=page_url,
                final_page_url=page_record["final_url"],
                page_title=role.display_name,
                page_status=page_status,
                page_reasons=page_reasons,
                candidates=measured,
                selected=selected,
                errors=errors,
                pages=[page_record],
            )
        )

    results.sort(key=lambda item: (item.role.first_episode, item.role.role_id))
    contact_sheets = make_contact_sheets(
        results=results,
        output_dir=output_dir,
        root=root,
    )
    unresolved_contact_sheets = make_unresolved_contact_sheets(
        results=results,
        output_dir=output_dir,
        root=root,
    )
    selected_roles = sum(1 for result in results if result.selected)
    reference_missing = sum(
        1 for result in results if not result.selected and result.page_status == "reference-missing"
    )
    page_missing = sum(
        1 for result in results if not result.selected and result.page_status != "reference-missing"
    )
    manifest = {
        "schema_version": 1,
        "generated_at": dt.datetime.now().astimezone().replace(microsecond=0).isoformat(),
        "status": "candidate-only-recovered",
        "source": {
            "site": "https://www.baike.com/",
            "source_grade": "C",
            "policy": (
                "Private visual-reference research. This recovery pass rechecks "
                "locally stored images after baike.com returned a security "
                "interstitial during live refresh."
            ),
        },
        "recovery": {
            "local_only": True,
            "live_page_metadata_complete": False,
            "note": (
                "Source-page captions and final wikiid URLs from the interrupted "
                "first pass were not persisted before the report crash."
            ),
        },
        "thresholds": {
            "min_face_area": 4096,
            "min_face_area_ratio": 0.0025,
            "min_frontal_score": 0.55,
            "detector_score": 0.35,
            "exactly_one_face": True,
        },
        "summary": {
            "role_count": len(results),
            "selected_roles": selected_roles,
            "reference_missing_roles": reference_missing,
            "page_missing_roles": page_missing,
            "measured_images": sum(len(result.candidates) for result in results),
        },
        "contact_sheets": [
            path.relative_to(root).as_posix() for path in contact_sheets
        ],
        "unresolved_contact_sheets": [
            path.relative_to(root).as_posix()
            for path in unresolved_contact_sheets
        ],
        "roles": [
            {
                "role_id": result.role.role_id,
                "display_name": result.role.display_name,
                "aliases": list(result.role.aliases),
                "first_episode": result.role.first_episode,
                "base_names": list(result.role.base_names),
                "page_url": result.page_url,
                "final_page_url": result.final_page_url,
                "page_title": result.page_title,
                "page_status": result.page_status,
                "page_reasons": result.page_reasons,
                "pages": result.pages,
                "selected": (
                    result.selected.manifest_record() if result.selected else None
                ),
                "alternatives": [
                    candidate.manifest_record()
                    for candidate in select_image_candidates(result.candidates, limit=3)
                    if result.selected is None
                    or candidate.sha256 != result.selected.sha256
                ],
                "candidates": [
                    candidate.manifest_record() for candidate in result.candidates
                ],
                "errors": result.errors,
            }
            for result in results
        ],
    }
    atomic_write_json(output_dir / "manifest.json", manifest)
    (output_dir / "README.md").write_text(
        build_report_markdown(manifest),
        encoding="utf-8",
    )
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Collect baike.com reference candidates and enforce single-face, "
            "face-scale and frontal-orientation gates."
        )
    )
    parser.add_argument("--bible", type=Path, default=DEFAULT_BIBLE)
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    parser.add_argument("--episode-start", type=int)
    parser.add_argument("--episode-end", type=int)
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        help="Collect one role id; repeat for multiple roles.",
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--face-model", type=Path, default=DEFAULT_FACE_MODEL)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--max-images", type=int, default=10)
    parser.add_argument(
        "--recover-existing",
        action="store_true",
        help=(
            "Re-audit images already stored under the output directory without "
            "network access; use after an interrupted live pass."
        ),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    targets = role_targets_from_plan(
        bible_path=args.bible.resolve(),
        plan_path=args.plan.resolve(),
        episode_start=args.episode_start,
        episode_end=args.episode_end,
        only=args.only,
    )
    if not targets:
        raise SystemExit("no description-mode roles matched the requested scope")
    if args.recover_existing:
        manifest = recover_existing_candidates(
            targets=targets,
            output_dir=args.output_dir.resolve(),
            root=ROOT,
            face_model=args.face_model.resolve(),
            prior_manifest_path=args.output_dir.resolve() / "manifest.json",
        )
    else:
        manifest = collect_candidates(
            targets=targets,
            output_dir=args.output_dir.resolve(),
            root=ROOT,
            face_model=args.face_model.resolve(),
            timeout=args.timeout,
            retries=args.retries,
            workers=args.workers,
            max_images=args.max_images,
        )
    print(json.dumps(manifest["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
