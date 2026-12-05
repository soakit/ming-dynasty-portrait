from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import html
import json
import mimetypes
import os
import re
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field, replace
from io import BytesIO
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from PIL import Image, UnidentifiedImageError


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BIBLES = (
    ROOT / "character_refs" / "_character_bible_1_608.json",
    ROOT / "character_refs" / "_character_bible.json",
)
DEFAULT_OUTPUT_DIR = ROOT / "character_refs" / "web_source"
DEFAULT_MANIFEST = DEFAULT_OUTPUT_DIR / "_character_reference_manifest.json"
DEFAULT_REPORT = DEFAULT_OUTPUT_DIR / "_character_reference_report.json"
DEFAULT_REFERENCE_AUDIT = ROOT / "character_refs" / "_reference_audit.json"
EXTENDED_REFERENCE_FIELDS = (
    "reference_url",
    "reference_image_url",
    "reference_license",
    "reference_source_kind",
    "reference_scope",
    "reference_sha256",
    "reference_collected_at",
)

USER_AGENT = (
    "MingCharacterReferenceCollector/1.0 "
    "(local historical-animation reference research)"
)
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
ZHWIKI_API = "https://zh.wikipedia.org/w/api.php"
BING_IMAGES = "https://cn.bing.com/images/search"
BAIKE_LEMMA_API = "https://baike.baidu.com/api/openapi/BaikeLemmaCardApi"
SO_IMAGE_SEARCH = "https://image.so.com/j"

IMAGE_MIME_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/tiff": ".tif",
}

REJECT_TITLE_TERMS = (
    "行书",
    "草书",
    "楷书",
    "篆书",
    "书法",
    "诗卷",
    "画卷",
    "手卷",
    "文集",
    "诗集",
    "奏折",
    "书影",
    "封面",
    "书名",
    ".djvu",
    ".pdf",
    "书签",
    "地图",
    "map of",
    "cadastral",
    "disambig",
    "disambiguation",
    "commons-logo",
)
ARCHITECTURE_TERMS = (
    "庙全景",
    "祠堂",
    "故居",
    "牌坊",
    "陵墓",
    "神道碑",
    "墓碑",
    "墓园",
    "遗址",
    "全景",
    "大楼",
    "temple",
    "memorial hall",
    "former residence",
    "street view",
)
PORTRAIT_TERMS = (
    "画像",
    "肖像",
    "真像",
    "写真",
    "坐像",
    "立像",
    "塑像",
    "雕像",
    "半身像",
    "全身像",
    "像",
    "portrait",
    "statue",
    "sculpture",
    "bust",
    "painting",
)
HISTORICAL_DESCRIPTION_TERMS = (
    "明朝",
    "明代",
    "明初",
    "明末",
    "中国",
    "皇帝",
    "皇后",
    "官员",
    "将领",
    "政治",
    "军事",
    "书法家",
    "文学家",
    "思想家",
    "历史",
    "emperor",
    "official",
    "general",
    "dynasty",
    "politician",
    "military",
    "historian",
    "writer",
)
IRRELEVANT_ENTITY_TERMS = (
    "电视节目",
    "电视剧",
    "电影",
    "小说",
    "歌曲",
    "电子游戏",
    "游戏角色",
    "动漫",
    "动画",
    "行政区",
    "组织",
    "虚构",
    "television series",
    "film",
    "album",
    "video game",
    "fictional",
)
MODERN_RESULT_TERMS = (
    "中国内地女演员",
    "中国内地男演员",
    "香港男演员",
    "女演员",
    "男演员",
    "歌手",
    "足球运动员",
    "篮球运动员",
    "职业斯诺克",
    "斯诺克球手",
    "中国人民解放军",
    "国防大学",
    "新华社",
    "中央纪委",
    "国家监察委员会",
    "党委书记",
    "党组书记",
    "副校长",
    "副司令员",
    "司令员",
    "市长",
    "董事长",
    "企业家",
    "计算机工程师",
    "中国科学院",
    "工程院院士",
    "教授",
    "博士生导师",
    "研究员",
    "现任",
    "物业",
    "房地产",
    "花园二期",
    "注册查询",
    "查询成功率",
    "天文现象",
    "柏科",
    "共产主义活动家",
    "美食",
    "简笔画",
    "二维码",
    "电影全集",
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
    "作品展",
    "拍卖品",
    "手抄报",
    "作文",
    "范文",
    "试卷",
    "答案",
    "壁纸",
    "头像",
    "游戏攻略",
)
FOREIGN_DYNASTY_TERMS = (
    "西汉",
    "东汉",
    "汉景帝",
    "汉武帝",
    "西晋",
    "东晋",
    "南朝",
    "北朝",
    "唐朝",
    "唐代",
    "北宋",
    "南宋",
    "辽朝",
    "金朝",
)

# Ambiguous names are resolved with a role-context query rather than accepting
# the first search hit. This is especially important for common Chinese names
# shared by historical figures and modern public figures.
REFERENCE_QUERY_OVERRIDES: dict[str, tuple[str, ...]] = {
    "wang_zhi": (
        "王直 明朝 海盗 画像",
        "汪直 明朝 海盗 画像",
        "汪五峰 明朝 海盗 画像",
    ),
    "gao_yingxiang": (
        "高迎祥 明末 闯王 画像",
        "高迎祥 农民军 首领",
    ),
    "wang_zhen": ("王振 明朝 宦官 画像",),
    "liang_fang": ("梁芳 明朝 宦官 画像",),
    "liu_jian_minister": ("刘健 明朝 内阁首辅 画像",),
    "zhang_yong": ("张永 明朝 宦官 画像",),
    "wang_hua": ("王华 明朝 官员 画像", "王阳明 父亲 王华"),
    "qian_ning": ("钱宁 明朝 锦衣卫 画像",),
    "zhang_zhong": ("张忠 明朝 宦官 画像",),
    "zhao_wenhua": ("赵文华 明朝 官员 画像",),
    "chen_dong": (
        "陈东 明朝 矿工 民变 画像",
        "陈东 明朝 织工 起义",
    ),
    "mao_haifeng": ("毛海峰 明朝 海盗 画像",),
    "wang_xijue": ("王锡爵 明朝 内阁首辅 画像",),
    "du_song": ("杜松 明朝 将领 画像",),
    "ma_lin": ("马林 明朝 将领 画像", "马林 明末 总兵"),
    "wang_an": ("王安 明朝 宦官 画像",),
    "shi_xing": ("石星 明朝 官员 画像",),
    "wang_yue": ("王岳 明朝 宦官 画像",),
    "zhang_huanghou": ("张皇后 明孝宗 画像", "明孝宗 张皇后"),
    "wang_furen": ("王夫人 明朝 女将 画像", "王夫人 抗倭 城防"),
    "qi_tai": ("齐泰 明朝 官员 画像",),
    "shang_ming": ("尚铭 明朝 宦官 画像",),
    "ji_fei": ("纪妃 明宪宗 画像",),
    "zhang_min": ("张敏 明朝 宦官 画像",),
    "jiang_bin": ("江彬 明朝 将领 画像",),
    "zhang_cai": ("张彩 明朝 官员 画像",),
    "li_shishi": ("李士实 明朝 宁王 画像",),
    "liu_yangzheng": ("刘养正 明朝 宁王 画像",),
    "jiang_taihou": ("蒋太后 明世宗 生母 画像",),
    "chou_luan": ("仇鸾 明朝 将领 画像",),
    "xu_hai": ("徐海 明朝 海盗 画像",),
    "xia_zheng": ("夏正 明朝 官员 画像",),
    "xu_hong": ("徐洪 明朝 海盗 画像",),
    "wang_dachen": ("王大臣 明朝 官员 画像",),
    "jiao_shengguang": ("皦生光 明朝 妖书案 画像",),
    "zheng_guotai": ("郑国泰 明朝 外戚 画像",),
    "wang_gao": ("王杲 明朝 建州女真 画像",),
    "atai": ("阿台 明朝 建州女真 画像",),
    "taksi": ("塔克世 建州女真 画像",),
    "jingwen": ("静闻 明朝 僧人 画像", "静闻 徐霞客"),
    "zou_yinglong": ("邹应龙 明朝 官员 画像",),
    "li_dongyang": ("李东阳 明朝 画像 高清",),
    "li_sancai": ("李三才 明朝 画像",),
    "zhang_wenda": ("张问达 明朝 画像",),
    "li_menyang": ("李梦阳 明朝 文学家 画像",),
    "yuan_bin": ("袁彬 明朝 官员 画像",),
    "yang_bo": ("杨博 明朝 官员 画像",),
    "zhao_quan": ("赵全 明朝 白莲教 画像",),
    "li_tianchong": ("李天宠 明朝 巡抚 画像",),
    "sun_taihou": ("孙太后 明朝 明英宗 画像",),
}

REFERENCE_EXTRA_ALIASES: dict[str, tuple[str, ...]] = {
    "wang_zhi": ("王直", "汪五峰", "五峰船主"),
}

REFERENCE_CONTEXT_TERMS: dict[str, tuple[str, ...]] = {
    "wang_zhi": ("海盗", "海商"),
    "gao_yingxiang": ("闯王", "农民军", "明末"),
    "wang_zhen": ("宦官", "太监"),
    "liang_fang": ("宦官", "太监", "明代"),
    "liu_jian_minister": ("首辅", "内阁", "明朝"),
    "zhang_yong": ("宦官", "太监", "明朝"),
    "wang_hua": ("王华", "王阳明", "明代", "明朝"),
    "qian_ning": ("锦衣卫", "明朝"),
    "zhang_zhong": ("宦官", "太监", "明朝"),
    "zhao_wenhua": ("明朝", "明代", "官员"),
    "chen_dong": ("矿工", "织工", "民变", "起义", "明朝"),
    "mao_haifeng": ("海盗", "明朝"),
    "wang_xijue": ("首辅", "内阁", "明朝"),
    "du_song": ("明朝", "将领", "总兵"),
    "ma_lin": ("明朝", "将领", "总兵"),
    "wang_an": ("宦官", "太监", "明朝"),
    "shi_xing": ("明朝", "官员", "尚书"),
    "wang_yue": ("宦官", "太监", "明朝"),
    "zhang_huanghou": ("明孝宗", "皇后", "明朝"),
    "wang_furen": ("抗倭", "女将", "明朝"),
    "qi_tai": ("明朝", "官员", "尚书"),
    "shang_ming": ("宦官", "太监", "明朝"),
    "ji_fei": ("明宪宗", "妃", "明朝"),
    "zhang_min": ("宦官", "太监", "明朝"),
    "jiang_bin": ("明朝", "将领", "锦衣卫"),
    "zhang_cai": ("明朝", "官员", "吏部"),
    "li_shishi": ("宁王", "明朝", "朱宸濠", "王守仁"),
    "liu_yangzheng": ("宁王", "明朝", "朱宸濠", "王守仁"),
    "jiang_taihou": ("明世宗", "嘉靖", "太后", "兴献王"),
    "chou_luan": ("明朝", "将领", "总兵"),
    "xu_hai": ("海盗", "明朝", "倭寇"),
    "xia_zheng": ("明朝", "官员", "胡宗宪", "抗倭"),
    "xu_hong": ("海盗", "明朝", "倭寇", "萨尔浒"),
    "wang_dachen": ("明朝", "官员", "万历", "梃击案"),
    "jiao_shengguang": ("妖书案", "明朝", "万历"),
    "zheng_guotai": ("明朝", "外戚", "郑贵妃", "梃击案"),
    "wang_gao": ("建州女真", "明朝", "女真"),
    "atai": ("建州女真", "明朝", "女真"),
    "taksi": ("建州女真", "女真", "清朝", "努尔哈赤", "后金"),
    "jingwen": ("僧人", "明朝", "徐霞客", "地理学家"),
    "zou_yinglong": ("明朝", "官员", "御史"),
    "li_dongyang": ("明朝", "内阁", "首辅"),
    "li_sancai": ("明朝", "官员", "总督"),
    "zhang_wenda": ("明朝", "官员", "刑部", "梃击案"),
    "li_menyang": ("明朝", "文学家", "复古"),
    "yuan_bin": ("明朝", "官员", "锦衣卫"),
    "yang_bo": ("明朝", "官员", "兵部"),
    "zhao_quan": ("明朝", "白莲教", "俺答"),
    "li_tianchong": ("明朝", "巡抚", "浙江"),
    "sun_taihou": ("明朝", "太后", "明英宗"),
}


class ReferenceCollectionError(RuntimeError):
    pass


def retry_delay_from_error(error: BaseException, *, default: float) -> float:
    if not isinstance(error, urllib.error.HTTPError) or error.headers is None:
        return default
    raw = error.headers.get("Retry-After")
    if not raw:
        return default
    try:
        seconds = float(raw)
    except ValueError:
        try:
            parsed = dt.datetime.strptime(raw, "%a, %d %b %Y %H:%M:%S %Z")
        except ValueError:
            return default
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
        seconds = (parsed - dt.datetime.now(dt.timezone.utc)).total_seconds()
    return max(1.0, min(300.0, seconds))


class RequestGate:
    def __init__(self, min_interval: float) -> None:
        self._min_interval = max(0.0, min_interval)
        self._next_allowed = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            delay = max(0.0, self._next_allowed - now)
            self._next_allowed = max(now, self._next_allowed) + self._min_interval
        if delay:
            time.sleep(delay)

    def defer(self, seconds: float) -> None:
        with self._lock:
            self._next_allowed = max(
                self._next_allowed, time.monotonic() + max(0.0, seconds)
            )


@dataclass(frozen=True)
class RoleSpec:
    key: str
    display_name: str
    first_episode: int
    aliases: tuple[str, ...] = ()
    stages: tuple[str, ...] = ()
    existing_reference_file: str = ""
    existing_reference_url: str = ""
    existing_reference_status: str = ""


@dataclass(frozen=True)
class ReferenceCandidate:
    title: str
    image_url: str
    description_url: str
    license_name: str
    width: int
    height: int
    mime: str
    source_kind: str
    description: str = ""
    artist: str = ""
    credit: str = ""
    thumbnail_url: str = ""
    entity_id: str = ""
    match_scope: str = "identity"

    def as_manifest(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "image_url": self.image_url,
            "source_page": self.description_url,
            "license": self.license_name,
            "width": self.width,
            "height": self.height,
            "mime": self.mime,
            "source_kind": self.source_kind,
            "description": self.description,
            "artist": self.artist,
            "credit": self.credit,
            "thumbnail_url": self.thumbnail_url,
            "entity_id": self.entity_id,
            "match_scope": self.match_scope,
        }


@dataclass
class RoleCollectionResult:
    role: RoleSpec
    status: str
    record: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


def _merge_unique(values: Iterable[str]) -> tuple[str, ...]:
    return tuple(sorted({value.strip() for value in values if value and value.strip()}))


def load_role_catalog(paths: Sequence[Path]) -> list[RoleSpec]:
    merged: dict[str, dict[str, Any]] = {}
    for path in paths:
        value = json.loads(path.read_text(encoding="utf-8"))
        roles = value.get("roles") if isinstance(value, dict) else None
        if not isinstance(roles, dict) or not roles:
            raise ReferenceCollectionError(f"{path} has no roles object")
        for key, raw in roles.items():
            if not isinstance(raw, dict):
                raise ReferenceCollectionError(f"{path}: role {key} is not an object")
            display_name = str(raw.get("display_name") or "").strip()
            if not display_name:
                raise ReferenceCollectionError(f"{path}: role {key} has no display_name")
            entry = merged.setdefault(
                key,
                {
                    "display_name": display_name,
                    "first_episode": int(raw.get("first_episode") or 10**9),
                    "aliases": set(),
                    "stages": set(),
                    "reference_file": "",
                    "reference_url": "",
                    "reference_status": "",
                },
            )
            entry["first_episode"] = min(
                entry["first_episode"], int(raw.get("first_episode") or 10**9)
            )
            entry["aliases"].update(
                str(alias) for alias in raw.get("aliases", []) if str(alias).strip()
            )
            stages = raw.get("stages")
            if isinstance(stages, dict):
                entry["stages"].update(str(stage) for stage in stages)
            for source, target in (
                ("reference_file", "reference_file"),
                ("reference_url", "reference_url"),
                ("reference_status", "reference_status"),
            ):
                if raw.get(source):
                    entry[target] = str(raw[source])

    roles = [
        RoleSpec(
            key=key,
            display_name=entry["display_name"],
            first_episode=int(entry["first_episode"]),
            aliases=_merge_unique(entry["aliases"]),
            stages=tuple(sorted(entry["stages"])),
            existing_reference_file=entry["reference_file"],
            existing_reference_url=entry["reference_url"],
            existing_reference_status=entry["reference_status"],
        )
        for key, entry in merged.items()
    ]
    return sorted(roles, key=lambda role: (role.first_episode, role.key))


def strip_html(value: Any) -> str:
    text = str(value or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def api_url(base: str, params: Mapping[str, Any]) -> str:
    return f"{base}?{urllib.parse.urlencode(params, doseq=True)}"


def normalize_request_url(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    path = urllib.parse.quote(
        urllib.parse.unquote(parts.path),
        safe="/:@!$&'()*+,;=-._~%",
    )
    query = urllib.parse.quote(
        urllib.parse.unquote(parts.query),
        safe="=&?/:@!$'()*+,;-._~%",
    )
    fragment = urllib.parse.quote(
        urllib.parse.unquote(parts.fragment),
        safe="=&?/:@!$'()*+,;-._~%",
    )
    return urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, path, query, fragment)
    )


class HttpClient:
    def __init__(
        self,
        *,
        proxy: str | None = None,
        timeout: float = 30.0,
        retries: int = 3,
        min_interval: float = 0.8,
    ) -> None:
        handlers: list[urllib.request.BaseHandler] = []
        if proxy:
            handlers.append(
                urllib.request.ProxyHandler({"http": proxy, "https": proxy})
            )
        self._opener = urllib.request.build_opener(*handlers)
        self._timeout = timeout
        self._retries = max(1, retries)
        self._gate = RequestGate(min_interval)

    def get_bytes(
        self,
        url: str,
        *,
        referer: str = "",
        accept: str = "*/*",
    ) -> tuple[bytes, str]:
        url = normalize_request_url(url)
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": accept,
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.7",
        }
        if referer:
            headers["Referer"] = referer
        request = urllib.request.Request(url, headers=headers)
        last_error: Exception | None = None
        for attempt in range(self._retries):
            self._gate.wait()
            try:
                with self._opener.open(request, timeout=self._timeout) as response:
                    return response.read(), response.headers.get_content_type()
            except urllib.error.HTTPError as error:
                last_error = error
                if error.code in {429, 503}:
                    delay = retry_delay_from_error(
                        error, default=min(45.0, 4.0 * (attempt + 1))
                    )
                    self._gate.defer(delay)
                    time.sleep(delay)
                error.close()
                if attempt + 1 < self._retries:
                    if error.code not in {429, 503}:
                        time.sleep(0.75 * (attempt + 1))
            except (OSError, urllib.error.URLError) as error:
                last_error = error
                if attempt + 1 < self._retries:
                    time.sleep(0.75 * (attempt + 1))
        raise ReferenceCollectionError(f"download failed for {url}: {last_error}")

    def get_json(self, url: str, *, referer: str = "") -> dict[str, Any]:
        payload, _ = self.get_bytes(url, accept="application/json", referer=referer)
        try:
            value = json.loads(payload.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ReferenceCollectionError(f"invalid JSON from {url}: {error}") from error
        if not isinstance(value, dict):
            raise ReferenceCollectionError(f"JSON response from {url} is not an object")
        return value


def inspect_image_payload(payload: bytes, content_type: str = "") -> tuple[str, int, int]:
    if not payload:
        raise ReferenceCollectionError("image payload is empty")
    if "html" in content_type.lower():
        raise ReferenceCollectionError("server returned HTML instead of an image")
    try:
        with Image.open(BytesIO(payload)) as image:
            image.verify()
        with Image.open(BytesIO(payload)) as image:
            width, height = image.size
            image_format = str(image.format or "").upper()
    except (
        Image.DecompressionBombError,
        UnidentifiedImageError,
        OSError,
        ValueError,
    ) as error:
        raise ReferenceCollectionError(f"invalid image payload: {error}") from error
    mime = Image.MIME.get(image_format, "")
    if not mime or not mime.startswith("image/"):
        guessed, _ = mimetypes.guess_type(f"image.{image_format.lower()}")
        mime = guessed or content_type.lower()
    if not mime.startswith("image/"):
        raise ReferenceCollectionError(f"unsupported image type: {mime or image_format}")
    if width < 80 or height < 80:
        raise ReferenceCollectionError(
            f"image is too small for a character reference: {width}x{height}"
        )
    return mime, width, height


def write_reference_bytes(
    destination: Path,
    payload: bytes,
    *,
    content_type: str = "",
) -> dict[str, Any]:
    mime, width, height = inspect_image_payload(payload, content_type)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=destination.parent,
            delete=False,
        ) as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
            temporary_path = Path(handle.name)
        os.replace(temporary_path, destination)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
    return {
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "mime": mime,
        "width": width,
        "height": height,
    }


def _candidate_text(candidate: ReferenceCandidate) -> str:
    return " ".join(
        (
            strip_html(candidate.title),
            strip_html(candidate.description),
            strip_html(candidate.description_url),
        )
    ).lower()


def _matches_name(text: str, display_name: str, aliases: Sequence[str]) -> bool:
    lowered = text.lower()
    return any(name and name.lower() in lowered for name in (display_name, *aliases))


def candidate_has_blocking_content(candidate: ReferenceCandidate) -> bool:
    text = _candidate_text(candidate)
    return any(
        term in text
        for term in (
            *REJECT_TITLE_TERMS,
            *MODERN_RESULT_TERMS,
            *FOREIGN_DYNASTY_TERMS,
        )
    )


def reference_candidate_score(
    candidate: ReferenceCandidate,
    *,
    display_name: str,
    aliases: Sequence[str],
) -> int | None:
    if not candidate.image_url:
        return None
    if candidate.mime and not candidate.mime.lower().startswith("image/"):
        return None
    text = _candidate_text(candidate)
    title = strip_html(candidate.title).lower()
    if any(term in text for term in REJECT_TITLE_TERMS):
        return None
    if any(term in text for term in MODERN_RESULT_TERMS):
        return None
    if any(term in text for term in FOREIGN_DYNASTY_TERMS):
        return None
    has_exact_name = _matches_name(text, display_name, aliases)
    has_portrait_signal = any(term in text for term in PORTRAIT_TERMS)
    has_architecture_signal = any(term in text for term in ARCHITECTURE_TERMS)
    if has_architecture_signal and not has_portrait_signal:
        return None
    if candidate.source_kind == "bing-image-search" and not has_exact_name:
        return None
    if candidate.source_kind == "commons-search" and not has_exact_name:
        return None
    if (
        candidate.source_kind == "zhwiki-page-image"
        and not has_exact_name
        and not has_portrait_signal
    ):
        return None
    if candidate.source_kind == "wikidata-p18":
        score = 100
    elif candidate.source_kind in {"existing-reference", "existing-manifest"}:
        score = 90
    elif candidate.source_kind == "zhwiki-page-image":
        score = 45
    elif candidate.source_kind == "baidu-baike":
        score = 65
    elif candidate.source_kind == "360-image-search":
        score = 20
    elif candidate.source_kind == "commons-search":
        score = 30
    else:
        score = 10
    if has_exact_name:
        score += 30
    if has_portrait_signal:
        score += 35
    if candidate.source_kind == "360-image-search" and title.startswith(
        display_name.lower()
    ):
        score += 20
    if candidate.width and candidate.height:
        if candidate.width >= 500 and candidate.height >= 500:
            score += 8
        if candidate.height > candidate.width:
            score += 4
        if candidate.width / candidate.height > 2.4:
            score -= 12
    elif candidate.source_kind == "bing-image-search":
        score -= 4
    if "画像" in title or "portrait" in title:
        score += 15
    if "塑像" in title or "statue" in title or "sculpture" in title:
        score += 12
    if "public domain" in candidate.license_name.lower():
        score += 8
    elif candidate.license_name.lower().startswith("cc "):
        score += 5
    return score


def choose_reference_candidate(
    *,
    display_name: str,
    aliases: Sequence[str],
    candidates: Sequence[ReferenceCandidate],
) -> ReferenceCandidate | None:
    scored: list[tuple[int, int, ReferenceCandidate]] = []
    for index, candidate in enumerate(candidates):
        score = reference_candidate_score(
            candidate, display_name=display_name, aliases=aliases
        )
        if score is not None:
            scored.append((score, -index, candidate))
    if not scored:
        return None
    return max(scored, key=lambda item: (item[0], item[1]))[2]


def candidate_download_urls(candidate: ReferenceCandidate) -> list[str]:
    urls = [candidate.image_url, candidate.thumbnail_url]
    unique_urls = [url for url in dict.fromkeys(urls) if url]
    if (
        candidate.thumbnail_url
        and candidate.width * candidate.height > 40_000_000
        and len(unique_urls) > 1
    ):
        return [candidate.thumbnail_url, candidate.image_url]
    return unique_urls


def rank_reference_candidates(
    *,
    display_name: str,
    aliases: Sequence[str],
    candidates: Sequence[ReferenceCandidate],
) -> list[ReferenceCandidate]:
    scored: list[tuple[int, int, ReferenceCandidate]] = []
    for index, candidate in enumerate(candidates):
        score = reference_candidate_score(
            candidate, display_name=display_name, aliases=aliases
        )
        if score is not None:
            scored.append((score, -index, candidate))
    return [
        candidate
        for _, _, candidate in sorted(scored, key=lambda item: item[:2], reverse=True)
    ]


def candidate_matches_role_context(
    candidate: ReferenceCandidate,
    role: RoleSpec,
    *,
    aliases: Sequence[str],
) -> bool:
    text = _candidate_text(candidate)
    if not _matches_name(text, role.display_name, aliases):
        return False
    context_terms = REFERENCE_CONTEXT_TERMS.get(role.key)
    if not context_terms:
        return True
    augmented_terms = (*context_terms, "明朝", "明代", "明初", "明末")
    return any(term.lower() in text for term in augmented_terms)


def candidate_context_score(candidate: ReferenceCandidate, role: RoleSpec) -> int:
    text = _candidate_text(candidate)
    context_terms = (
        *REFERENCE_CONTEXT_TERMS.get(role.key, ()),
        "明朝",
        "明代",
        "明初",
        "明末",
    )
    return sum(1 for term in context_terms if term.lower() in text)


def _common_metadata(imageinfo: dict[str, Any]) -> dict[str, str]:
    metadata = imageinfo.get("extmetadata") or {}
    if not isinstance(metadata, dict):
        metadata = {}

    def value(name: str) -> str:
        entry = metadata.get(name)
        return strip_html(entry.get("value")) if isinstance(entry, dict) else ""

    return {
        "license": value("LicenseShortName") or value("UsageTerms"),
        "artist": value("Artist"),
        "credit": value("Credit"),
        "description": value("ImageDescription") or value("ObjectName"),
    }


def _candidate_from_imageinfo(
    title: str,
    imageinfo: dict[str, Any],
    *,
    source_kind: str,
    entity_id: str = "",
) -> ReferenceCandidate | None:
    image_url = str(imageinfo.get("url") or "")
    description_url = str(imageinfo.get("descriptionurl") or "")
    if not image_url or not description_url:
        return None
    metadata = _common_metadata(imageinfo)
    return ReferenceCandidate(
        title=strip_html(title),
        image_url=image_url,
        description_url=description_url,
        license_name=metadata["license"] or "Unknown; verify before redistribution",
        width=int(imageinfo.get("width") or 0),
        height=int(imageinfo.get("height") or 0),
        mime=str(imageinfo.get("mime") or ""),
        source_kind=source_kind,
        description=metadata["description"],
        artist=metadata["artist"],
        credit=metadata["credit"],
        thumbnail_url=str(imageinfo.get("thumburl") or ""),
        entity_id=entity_id,
    )


def commons_image_candidates(
    client: HttpClient,
    titles: Sequence[str],
    *,
    source_kind: str,
    entity_id: str = "",
) -> list[ReferenceCandidate]:
    unique_titles = [title for title in dict.fromkeys(titles) if title]
    if not unique_titles:
        return []
    result: list[ReferenceCandidate] = []
    for start in range(0, len(unique_titles), 40):
        chunk = unique_titles[start : start + 40]
        value = client.get_json(
            api_url(
                COMMONS_API,
                {
                    "action": "query",
                    "titles": "|".join(chunk),
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata|size|mime",
                    "iiurlwidth": 1600,
                    "format": "json",
                    "formatversion": "2",
                },
            )
        )
        pages = (value.get("query") or {}).get("pages") or []
        if isinstance(pages, dict):
            pages = list(pages.values())
        for page in pages:
            imageinfo = (page.get("imageinfo") or [{}])[0]
            candidate = _candidate_from_imageinfo(
                str(page.get("title") or ""),
                imageinfo,
                source_kind=source_kind,
                entity_id=entity_id,
            )
            if candidate is not None:
                result.append(candidate)
    return result


def search_wikidata_entities(
    client: HttpClient, role: RoleSpec
) -> tuple[list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    search_terms: list[str] = []
    for value in (role.display_name, *role.aliases):
        if value and value not in search_terms:
            search_terms.append(value)
    search_terms.append(f"{role.display_name} 明朝")
    ids: list[str] = []
    for term in search_terms[:4]:
        try:
            value = client.get_json(
                api_url(
                    WIKIDATA_API,
                    {
                        "action": "wbsearchentities",
                        "search": term,
                        "language": "zh",
                        "uselang": "zh",
                        "type": "item",
                        "limit": 8,
                        "format": "json",
                    },
                )
            )
        except ReferenceCollectionError as error:
            errors.append(str(error))
            continue
        for item in value.get("search") or []:
            entity_id = str(item.get("id") or "")
            if entity_id and entity_id not in ids:
                ids.append(entity_id)
    if not ids:
        return [], errors
    entities: list[dict[str, Any]] = []
    for start in range(0, len(ids), 40):
        chunk = ids[start : start + 40]
        try:
            value = client.get_json(
                api_url(
                    WIKIDATA_API,
                    {
                        "action": "wbgetentities",
                        "ids": "|".join(chunk),
                        "props": "claims|labels|descriptions|aliases|sitelinks",
                        "languages": "zh|en",
                        "sitefilter": "zhwiki|enwiki",
                        "format": "json",
                    },
                )
            )
        except ReferenceCollectionError as error:
            errors.append(str(error))
            continue
        entity_map = value.get("entities") or {}
        for entity_id in chunk:
            entity = entity_map.get(entity_id)
            if isinstance(entity, dict):
                entities.append(entity)
    return entities, errors


def _claim_values(entity: Mapping[str, Any], property_id: str) -> list[Any]:
    claims = entity.get("claims") or {}
    values: list[Any] = []
    for claim in claims.get(property_id, []) if isinstance(claims, dict) else []:
        mainsnak = claim.get("mainsnak") if isinstance(claim, dict) else None
        datavalue = mainsnak.get("datavalue") if isinstance(mainsnak, dict) else None
        if isinstance(datavalue, dict) and "value" in datavalue:
            values.append(datavalue["value"])
    return values


def _entity_labels(entity: Mapping[str, Any]) -> dict[str, str]:
    labels = entity.get("labels") or {}
    return {
        language: str(value.get("value") or "")
        for language, value in labels.items()
        if isinstance(value, dict)
    }


def _entity_descriptions(entity: Mapping[str, Any]) -> dict[str, str]:
    descriptions = entity.get("descriptions") or {}
    return {
        language: str(value.get("value") or "")
        for language, value in descriptions.items()
        if isinstance(value, dict)
    }


def _entity_aliases(entity: Mapping[str, Any]) -> set[str]:
    aliases = entity.get("aliases") or {}
    values: set[str] = set()
    for language_aliases in aliases.values():
        if not isinstance(language_aliases, list):
            continue
        for value in language_aliases:
            if isinstance(value, dict) and value.get("value"):
                values.add(str(value["value"]))
    return values


def rank_entity_for_role(role: RoleSpec, entity: Mapping[str, Any]) -> int | None:
    labels = _entity_labels(entity)
    descriptions = _entity_descriptions(entity)
    names = set(labels.values()) | _entity_aliases(entity) | {role.display_name, *role.aliases}
    description = " ".join(descriptions.values()).lower()
    if any(term in description for term in IRRELEVANT_ENTITY_TERMS):
        return None
    exact = any(
        name == role.display_name or name in role.aliases for name in names
    )
    if not exact:
        return None
    score = 30
    if not description:
        score -= 10
    if any(term in description for term in HISTORICAL_DESCRIPTION_TERMS):
        score += 35
    p31_values = _claim_values(entity, "P31")
    if any(
        isinstance(value, dict) and value.get("id") == "Q5" for value in p31_values
    ):
        score += 30
    if _claim_values(entity, "P18"):
        score += 25
    sitelinks = entity.get("sitelinks") or {}
    if "zhwiki" in sitelinks:
        score += 10
    if "enwiki" in sitelinks:
        score += 5
    return score


def best_entity_for_role(
    role: RoleSpec, entities: Sequence[Mapping[str, Any]]
) -> Mapping[str, Any] | None:
    ranked: list[tuple[int, int, Mapping[str, Any]]] = []
    for index, entity in enumerate(entities):
        score = rank_entity_for_role(role, entity)
        if score is not None:
            ranked.append((score, -index, entity))
    if not ranked:
        return None
    return max(ranked, key=lambda item: item[:2])[2]


def wikidata_candidates(
    client: HttpClient, role: RoleSpec
) -> tuple[list[ReferenceCandidate], Mapping[str, Any] | None, list[str]]:
    entities, errors = search_wikidata_entities(client, role)
    entity = best_entity_for_role(role, entities)
    if entity is None:
        return [], None, errors
    entity_id = str(entity.get("id") or "")
    filenames = [
        str(value) for value in _claim_values(entity, "P18") if isinstance(value, str)
    ]
    candidates: list[ReferenceCandidate] = []
    if filenames:
        try:
            candidates.extend(
                commons_image_candidates(
                    client,
                    [f"File:{name}" for name in filenames],
                    source_kind="wikidata-p18",
                    entity_id=entity_id,
                )
            )
        except ReferenceCollectionError as error:
            errors.append(str(error))
    return candidates, entity, errors


def wikipedia_page_candidates(
    client: HttpClient,
    role: RoleSpec,
    entity: Mapping[str, Any] | None,
) -> tuple[list[ReferenceCandidate], list[str]]:
    page_titles: list[str] = []
    if entity:
        sitelinks = entity.get("sitelinks") or {}
        for site in ("zhwiki", "enwiki"):
            value = sitelinks.get(site) if isinstance(sitelinks, dict) else None
            if isinstance(value, dict) and value.get("title"):
                page_titles.append(str(value["title"]))
    if not any(title == role.display_name for title in page_titles):
        page_titles.insert(0, role.display_name)
    errors: list[str] = []
    candidates: list[ReferenceCandidate] = []
    for wiki_api in (ZHWIKI_API,):
        try:
            value = client.get_json(
                api_url(
                    wiki_api,
                    {
                        "action": "query",
                        "titles": "|".join(dict.fromkeys(page_titles[:3])),
                        "prop": "images",
                        "imlimit": "max",
                        "redirects": 1,
                        "format": "json",
                        "formatversion": "2",
                    },
                )
            )
        except ReferenceCollectionError as error:
            errors.append(str(error))
            continue
        pages = (value.get("query") or {}).get("pages") or []
        if isinstance(pages, dict):
            pages = list(pages.values())
        file_titles: list[str] = []
        for page in pages:
            for image in page.get("images") or []:
                title = str(image.get("title") or "")
                lowered = title.lower()
                if any(term in lowered for term in REJECT_TITLE_TERMS):
                    continue
                if re.search(r"\.(jpe?g|png|webp|gif|tiff?)$", lowered):
                    file_titles.append(title)
        if file_titles:
            try:
                candidates.extend(
                    commons_image_candidates(
                        client,
                        file_titles[:20],
                        source_kind="zhwiki-page-image",
                        entity_id=str((entity or {}).get("id") or ""),
                    )
                )
            except ReferenceCollectionError as error:
                errors.append(str(error))
    return candidates, errors


def commons_search_candidates(
    client: HttpClient,
    role: RoleSpec,
    entity: Mapping[str, Any] | None,
) -> tuple[list[ReferenceCandidate], list[str]]:
    labels = _entity_labels(entity or {})
    search_names = [
        role.display_name,
        labels.get("zh", ""),
        labels.get("en", ""),
        *role.aliases[:2],
    ]
    errors: list[str] = []
    titles: list[str] = []
    entity_id = str((entity or {}).get("id") or "")
    for name in dict.fromkeys(value for value in search_names if value):
        try:
            value = client.get_json(
                api_url(
                    COMMONS_API,
                    {
                        "action": "query",
                        "generator": "search",
                        "gsrsearch": f'intitle:"{name}" filetype:bitmap',
                        "gsrnamespace": 6,
                        "gsrlimit": 15,
                        "gsrsort": "relevance",
                        "prop": "imageinfo",
                        "iiprop": "url|extmetadata|size|mime",
                        "format": "json",
                        "formatversion": 2,
                    },
                )
            )
        except ReferenceCollectionError as error:
            errors.append(str(error))
            continue
        pages = (value.get("query") or {}).get("pages") or []
        if isinstance(pages, dict):
            pages = list(pages.values())
        titles.extend(str(page.get("title") or "") for page in pages)
    if not titles:
        return [], errors
    try:
        return (
            commons_image_candidates(
                client,
                titles,
                source_kind="commons-search",
                entity_id=entity_id,
            ),
            errors,
        )
    except ReferenceCollectionError as error:
        errors.append(str(error))
        return [], errors


def parse_bing_image_results(page: str) -> list[ReferenceCandidate]:
    results: list[ReferenceCandidate] = []
    pattern = re.compile(
        r'<a[^>]*\bclass="iusc"[^>]*\bm="([^"]+)"', re.IGNORECASE
    )
    for encoded in pattern.findall(page):
        try:
            value = json.loads(html.unescape(encoded))
        except json.JSONDecodeError:
            continue
        if not isinstance(value, dict):
            continue
        image_url = str(value.get("murl") or "")
        if not image_url:
            continue
        title = strip_html(value.get("t") or value.get("desc") or "Bing image result")
        description = strip_html(value.get("desc") or "")
        source_page = str(value.get("purl") or "")
        results.append(
            ReferenceCandidate(
                title=title,
                image_url=image_url,
                description_url=source_page,
                license_name="Unknown; private reference only",
                width=0,
                height=0,
                mime="",
                source_kind="bing-image-search",
                description=description,
                thumbnail_url=str(value.get("turl") or ""),
            )
        )
    return results


def parse_baike_card(
    value: Mapping[str, Any], display_name: str, aliases: Sequence[str]
) -> ReferenceCandidate | None:
    image_url = str(value.get("image") or "")
    if not image_url:
        return None
    title = strip_html(value.get("title") or value.get("key") or "")
    key = strip_html(value.get("key") or "")
    names = {display_name, *aliases}
    if title not in names and key not in names:
        return None
    description = strip_html(value.get("desc") or "")
    abstract = strip_html(value.get("abstract") or "")
    identity_text = f"{title} {description}".lower()
    if any(term in identity_text for term in IRRELEVANT_ENTITY_TERMS):
        return None
    if any(term in identity_text for term in MODERN_RESULT_TERMS):
        return None
    if any(term in identity_text for term in FOREIGN_DYNASTY_TERMS):
        return None
    return ReferenceCandidate(
        title=f"{title} {description}".strip(),
        image_url=image_url,
        description_url=str(value.get("url") or value.get("wapUrl") or ""),
        license_name="Unknown; Baidu Baike private reference only",
        width=int(value.get("imageWidth") or 0),
        height=int(value.get("imageHeight") or 0),
        mime="",
        source_kind="baidu-baike",
        description=abstract or description,
        credit="Baidu Baike",
    )


def baike_card_candidates(
    client: HttpClient, role: RoleSpec
) -> tuple[list[ReferenceCandidate], list[str]]:
    errors: list[str] = []
    for term in (role.display_name, *role.aliases[:2]):
        try:
            value = client.get_json(
                api_url(
                    BAIKE_LEMMA_API,
                    {
                        "scope": 103,
                        "format": "json",
                        "appid": 379020,
                        "bk_key": term,
                        "bk_length": 600,
                    },
                )
            )
        except ReferenceCollectionError as error:
            errors.append(str(error))
            continue
        candidate = parse_baike_card(value, role.display_name, role.aliases)
        if candidate is not None:
            return [candidate], errors
    return [], errors


def parse_360_image_results(value: Mapping[str, Any]) -> list[ReferenceCandidate]:
    results: list[ReferenceCandidate] = []
    for item in value.get("list") or []:
        if not isinstance(item, dict):
            continue
        image_url = str(item.get("img") or "")
        if not image_url:
            continue
        try:
            width = int(item.get("width") or 0)
            height = int(item.get("height") or 0)
        except (TypeError, ValueError):
            width = 0
            height = 0
        results.append(
            ReferenceCandidate(
                title=strip_html(item.get("title") or "360 image result"),
                image_url=image_url,
                description_url=str(item.get("link") or ""),
                license_name="Unknown; 360 Image Search private reference only",
                width=width,
                height=height,
                mime="",
                source_kind="360-image-search",
                description=strip_html(item.get("dspurl") or item.get("site") or ""),
                thumbnail_url=str(item.get("thumb") or item.get("thumb_bak") or ""),
                credit="360 Image Search",
            )
        )
    return results


def so_image_candidates(
    client: HttpClient,
    role: RoleSpec,
    *,
    queries: Sequence[str] | None = None,
) -> tuple[list[ReferenceCandidate], list[str]]:
    errors: list[str] = []
    all_candidates: list[ReferenceCandidate] = []
    search_queries = tuple(queries or (
        f"{role.display_name} 画像",
        f"{role.display_name} 塑像",
        f"{role.display_name} 明朝",
    ))
    for query in search_queries:
        try:
            value = client.get_json(
                api_url(
                    SO_IMAGE_SEARCH,
                    {
                        "q": query,
                        "src": "srp",
                        "correct": query,
                        "sn": 0,
                        "pn": 50,
                    },
                ),
                referer="https://image.so.com/",
            )
        except ReferenceCollectionError as error:
            errors.append(str(error))
            continue
        candidates = parse_360_image_results(value)
        all_candidates.extend(candidates)
        if any(
            _matches_name(candidate.title, role.display_name, role.aliases)
            for candidate in candidates
        ):
            break
    return all_candidates, errors


def bing_image_candidates(
    client: HttpClient, role: RoleSpec
) -> tuple[list[ReferenceCandidate], list[str]]:
    queries = (
        f"{role.display_name} 画像",
        f"{role.display_name} 塑像",
        f"{role.display_name} 明朝",
    )
    errors: list[str] = []
    candidates: list[ReferenceCandidate] = []
    for query in queries:
        try:
            payload, _ = client.get_bytes(
                api_url(
                    BING_IMAGES,
                    {
                        "q": query,
                        "form": "HDRSC2",
                        "first": 1,
                        "count": 35,
                        "adlt": "off",
                    },
                ),
                accept="text/html,application/xhtml+xml",
            )
            candidates.extend(parse_bing_image_results(payload.decode("utf-8", "replace")))
        except ReferenceCollectionError as error:
            errors.append(str(error))
        if candidates:
            break
    return candidates, errors


def _existing_candidate(role: RoleSpec, root: Path) -> ReferenceCandidate | None:
    if not role.existing_reference_file:
        return None
    path = Path(role.existing_reference_file)
    if not path.is_absolute():
        path = root / path
    if not path.is_file():
        return None
    mime, width, height = inspect_image_payload(path.read_bytes())
    return ReferenceCandidate(
        title=path.name,
        image_url=role.existing_reference_url or path.resolve().as_uri(),
        description_url=role.existing_reference_url,
        license_name="Existing project reference; verify before redistribution",
        width=width,
        height=height,
        mime=mime,
        source_kind="existing-reference",
    )


def _old_manifest_records(manifest_path: Path) -> dict[str, dict[str, Any]]:
    if not manifest_path.is_file():
        return {}
    try:
        value = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    records = value.get("roles") if isinstance(value, dict) else None
    if not isinstance(records, list):
        return {}
    return {
        str(record.get("key")): record
        for record in records
        if isinstance(record, dict) and record.get("key")
    }


def collect_role(
    role: RoleSpec,
    *,
    client: HttpClient,
    output_dir: Path,
    root: Path,
    overwrite: bool = False,
    use_bing: bool = True,
) -> RoleCollectionResult:
    existing_outputs = sorted(output_dir.glob(f"{role.key}_reference.*"))
    if existing_outputs and not overwrite:
        path = existing_outputs[0]
        try:
            mime, width, height = inspect_image_payload(path.read_bytes())
        except ReferenceCollectionError:
            pass
        else:
            return RoleCollectionResult(
                role=role,
                status="cached",
                record={
                    "key": role.key,
                    "display_name": role.display_name,
                    "aliases": list(role.aliases),
                    "first_episode": role.first_episode,
                    "stages": list(role.stages),
                    "local_file": path.relative_to(root).as_posix(),
                    "bytes": path.stat().st_size,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "width": width,
                    "height": height,
                    "mime": mime,
                    "source_kind": "cached",
                    "title": path.name,
                    "image_url": "",
                    "source_page": "",
                    "license": "See prior manifest/source review",
                    "confidence": "cached",
                },
            )

    errors: list[str] = []
    candidates: list[ReferenceCandidate] = []
    override_results: list[ReferenceCandidate] = []
    effective_aliases = tuple(
        dict.fromkeys((*role.aliases, *REFERENCE_EXTRA_ALIASES.get(role.key, ())))
    )
    override_queries = REFERENCE_QUERY_OVERRIDES.get(role.key)
    if override_queries:
        override_results, so_errors = so_image_candidates(
            client, role, queries=override_queries
        )
        errors.extend(so_errors)
        candidates.extend(
            candidate
            for candidate in override_results
            if candidate_matches_role_context(
                candidate, role, aliases=effective_aliases
            )
        )
    else:
        existing = _existing_candidate(role, root)
        if existing is not None:
            candidates.append(existing)

    ranked = rank_reference_candidates(
        display_name=role.display_name,
        aliases=effective_aliases,
        candidates=candidates,
    )
    if override_queries:
        baike_results, baike_errors = baike_card_candidates(client, role)
        errors.extend(baike_errors)
        baike_ranked = [
            candidate
            for candidate in baike_results
            if candidate_matches_role_context(
                candidate, role, aliases=effective_aliases
            )
        ]
        ranked = baike_ranked + [
            candidate
            for candidate in ranked
            if candidate.image_url
            not in {baike_candidate.image_url for baike_candidate in baike_ranked}
        ]
        ranked_urls = {candidate.image_url for candidate in ranked}
        contextual = [
            replace(candidate, match_scope="contextual")
            for candidate in sorted(
                override_results,
                key=lambda item: candidate_context_score(item, role),
                reverse=True,
            )
            if candidate.image_url not in ranked_urls
            and not candidate_has_blocking_content(candidate)
        ]
        ranked.extend(contextual[:8])
    if not ranked and not override_queries:
        baike_results, baike_errors = baike_card_candidates(client, role)
        errors.extend(baike_errors)
        candidates.extend(baike_results)
        ranked = rank_reference_candidates(
            display_name=role.display_name,
            aliases=effective_aliases,
            candidates=candidates,
        )

    if not ranked and not override_queries:
        so_results, so_errors = so_image_candidates(client, role)
        errors.extend(so_errors)
        candidates.extend(so_results)
        ranked = rank_reference_candidates(
            display_name=role.display_name,
            aliases=effective_aliases,
            candidates=candidates,
        )

    entity: Mapping[str, Any] | None = None
    if not ranked:
        wikidata_results, entity, wikidata_errors = wikidata_candidates(client, role)
        candidates.extend(wikidata_results)
        errors.extend(wikidata_errors)
        ranked = rank_reference_candidates(
            display_name=role.display_name,
            aliases=effective_aliases,
            candidates=candidates,
        )
    if not ranked:
        page_results, page_errors = wikipedia_page_candidates(client, role, entity)
        candidates.extend(page_results)
        errors.extend(page_errors)
        ranked = rank_reference_candidates(
            display_name=role.display_name,
            aliases=effective_aliases,
            candidates=candidates,
        )
    if not ranked:
        commons_results, commons_errors = commons_search_candidates(
            client, role, entity
        )
        candidates.extend(commons_results)
        errors.extend(commons_errors)
        ranked = rank_reference_candidates(
            display_name=role.display_name,
            aliases=effective_aliases,
            candidates=candidates,
        )
    if not ranked and use_bing:
        bing_results, bing_errors = bing_image_candidates(client, role)
        errors.extend(bing_errors)
        ranked = rank_reference_candidates(
            display_name=role.display_name,
            aliases=effective_aliases,
            candidates=bing_results,
        )

    for candidate in ranked[:8]:
        payload: bytes | None = None
        content_type = ""
        for image_url in candidate_download_urls(candidate):
            if not image_url.startswith(("http://", "https://", "file://")):
                errors.append(f"unsupported image URL: {image_url}")
                continue
            if image_url.startswith("file://"):
                path = Path(urllib.parse.unquote(urllib.parse.urlparse(image_url).path))
                payload = path.read_bytes()
                content_type = ""
                break
            try:
                payload, content_type = client.get_bytes(
                    image_url,
                    referer=candidate.description_url,
                    accept="image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
                )
            except ReferenceCollectionError as error:
                errors.append(str(error))
                continue
            break
        if payload is None:
            continue
        try:
            mime, width, height = inspect_image_payload(payload, content_type)
        except ReferenceCollectionError as error:
            errors.append(str(error))
            continue
        extension = IMAGE_MIME_EXTENSIONS.get(mime, ".jpg")
        destination = output_dir / f"{role.key}_reference{extension}"
        try:
            file_info = write_reference_bytes(
                destination, payload, content_type=content_type
            )
        except ReferenceCollectionError as error:
            errors.append(str(error))
            continue
        for stale in existing_outputs:
            if stale != destination and stale.exists():
                try:
                    stale.unlink()
                except OSError:
                    pass
        record = {
            "key": role.key,
            "display_name": role.display_name,
            "aliases": list(role.aliases),
            "first_episode": role.first_episode,
            "stages": list(role.stages),
            "local_file": destination.relative_to(root).as_posix(),
            **candidate.as_manifest(),
            **file_info,
            "confidence": (
                "contextual-reference-needs-review"
                if candidate.match_scope == "contextual"
                else (
                    "verified-public-source"
                    if candidate.source_kind
                    in {"wikidata-p18", "commons-search", "zhwiki-page-image"}
                    else (
                        "verified-name-matched-reference"
                        if candidate.source_kind == "baidu-baike"
                        else "unverified-source-metadata"
                    )
                )
            ),
        }
        return RoleCollectionResult(role=role, status="collected", record=record)

    return RoleCollectionResult(
        role=role,
        status="missing",
        record={
            "key": role.key,
            "display_name": role.display_name,
            "aliases": list(role.aliases),
            "first_episode": role.first_episode,
            "stages": list(role.stages),
            "local_file": "",
            "image_url": "",
            "source_page": "",
            "license": "",
            "source_kind": "",
            "confidence": "unresolved",
        },
        errors=errors,
    )


def atomic_write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)


def _source_summary(records: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for record in records:
        source = str(record.get("source_kind") or "unresolved")
        counts[source] = counts.get(source, 0) + 1
    return dict(sorted(counts.items()))


def build_manifest(
    *,
    bible_paths: Sequence[Path],
    results: Sequence[RoleCollectionResult],
    generated_at: str,
) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    for result in results:
        record = dict(result.record)
        record.setdefault("match_scope", "identity")
        records.append(record)
    downloaded = [
        record for record in records if record.get("local_file") and record.get("sha256")
    ]
    missing = [record for record in records if not record.get("local_file")]
    return {
        "schema_version": 1,
        "generated_at": generated_at,
        "scope": {
            "bibles": [path.relative_to(ROOT).as_posix() for path in bible_paths],
            "roles": len(records),
            "stages": sum(len(result.role.stages) for result in results),
        },
        "source_policy": (
            "One verified primary reference per role. Prefer Wikidata P18 and "
            "Wikimedia Commons; then the relevant Wikipedia page image; then a "
            "name-matched Bing image search result as an explicitly unverified "
            "private research reference. Every downloaded file records its source "
            "page, license label, dimensions and SHA-256."
        ),
        "summary": {
            "collected": len(downloaded),
            "missing": len(missing),
            "by_source": _source_summary(downloaded),
        },
        "roles": records,
        "errors": {
            result.role.key: result.errors
            for result in results
            if result.errors
        },
    }


def apply_manifest_to_bibles(
    bible_paths: Sequence[Path],
    manifest: Mapping[str, Any],
    *,
    reference_audit_path: Path = DEFAULT_REFERENCE_AUDIT,
) -> int:
    records = {
        str(record.get("key")): record
        for record in manifest.get("roles", [])
        if isinstance(record, dict) and record.get("key")
    }
    audit = (
        json.loads(reference_audit_path.read_text(encoding="utf-8"))
        if reference_audit_path.is_file()
        else {"references": []}
    )
    rejected_roles = {
        str(record["role_ids"][0])
        for record in audit.get("references", [])
        if isinstance(record, dict)
        and record.get("status") == "rejected"
        and record.get("role_ids")
    }
    updated = 0
    for path in bible_paths:
        value = json.loads(path.read_text(encoding="utf-8"))
        roles = value.get("roles") if isinstance(value, dict) else None
        if not isinstance(roles, dict):
            continue
        for key, role in roles.items():
            if not isinstance(role, dict):
                continue
            record = records.get(key)
            if not record:
                continue
            if key in rejected_roles:
                continue
            if key == "zhang_cong":
                for field in EXTENDED_REFERENCE_FIELDS:
                    role.pop(field, None)
                role["reference_status"] = "confirmed portrait"
                role["reference_file"] = "character_refs/zhang_cong_portrait.jpg"
                role["reference_url"] = (
                    "https://upload.wikimedia.org/wikipedia/commons/f/fb/"
                    "Zhang_Cong_%28cropped%29.jpg"
                )
                updated += 1
                continue
            role["reference_status"] = (
                str(record.get("confidence") or "unresolved")
                if record.get("local_file")
                else "web reference search exhausted with no relevant image"
            )
            role["reference_file"] = str(record.get("local_file") or "")
            role["reference_url"] = str(
                record.get("source_page") or record.get("image_url") or ""
            )
            role["reference_image_url"] = str(record.get("image_url") or "")
            role["reference_license"] = str(record.get("license") or "")
            role["reference_source_kind"] = str(record.get("source_kind") or "")
            role["reference_scope"] = str(
                record.get("match_scope") or "identity"
            )
            role["reference_sha256"] = str(record.get("sha256") or "")
            role["reference_collected_at"] = str(
                manifest.get("generated_at") or ""
            )
            updated += 1
        atomic_write_json(path, value)
    return updated


def collect_character_references(
    *,
    bible_paths: Sequence[Path],
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    manifest_path: Path = DEFAULT_MANIFEST,
    report_path: Path = DEFAULT_REPORT,
    proxy: str | None = None,
    workers: int = 8,
    timeout: float = 30.0,
    retries: int = 3,
    overwrite: bool = False,
    use_bing: bool = True,
    only: Sequence[str] = (),
    refresh_roles: Sequence[str] = (),
    update_bibles: bool = True,
    limit: int = 0,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    roles = load_role_catalog(bible_paths)
    allowed = set(only)
    if allowed:
        unknown = allowed - {role.key for role in roles}
        if unknown:
            raise ReferenceCollectionError(
                "unknown role keys: " + ", ".join(sorted(unknown))
            )
        roles = [role for role in roles if role.key in allowed]
    if limit:
        roles = roles[:limit]
    client = HttpClient(proxy=proxy, timeout=timeout, retries=retries)
    old_records = _old_manifest_records(manifest_path)
    refresh_set = set(refresh_roles)
    results: list[RoleCollectionResult] = []

    def run(role: RoleSpec) -> RoleCollectionResult:
        old = old_records.get(role.key)
        force_refresh = overwrite or role.key in refresh_set
        if old and not force_refresh:
            local = root_relative_path(old.get("local_file"))
            if local.is_file() and local.stat().st_size > 80:
                return RoleCollectionResult(
                    role=role, status="cached", record={**old, **role_record_base(role)}
                )
        return collect_role(
            role,
            client=client,
            output_dir=output_dir,
            root=ROOT,
            overwrite=force_refresh,
            use_bing=use_bing,
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(run, role): role for role in roles}
        completed = 0
        for future in concurrent.futures.as_completed(futures):
            role = futures[future]
            try:
                result = future.result()
            except Exception as error:  # Keep the batch auditable and resumable.
                result = RoleCollectionResult(
                    role=role,
                    status="missing",
                    record={
                        **role_record_base(role),
                        "local_file": "",
                        "image_url": "",
                        "source_page": "",
                        "license": "",
                        "source_kind": "",
                        "confidence": "unresolved",
                    },
                    errors=[f"unexpected error: {error}"],
                )
            results.append(result)
            completed += 1
            if completed == len(roles) or completed % 10 == 0:
                print(
                    f"[{completed}/{len(roles)}] {role.key}: {result.status}",
                    file=sys.stderr,
                    flush=True,
                )
    results.sort(key=lambda result: (result.role.first_episode, result.role.key))
    generated_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    manifest = build_manifest(
        bible_paths=bible_paths, results=results, generated_at=generated_at
    )
    atomic_write_json(manifest_path, manifest)

    missing = [
        {
            "key": record["key"],
            "display_name": record["display_name"],
            "first_episode": record.get("first_episode"),
            "errors": manifest.get("errors", {}).get(record["key"], [])[-5:],
        }
        for record in manifest["roles"]
        if not record.get("local_file")
    ]
    report = {
        "ready": not missing,
        "generated_at": generated_at,
        "manifest": manifest_path.relative_to(ROOT).as_posix(),
        "scope": manifest["scope"],
        "summary": manifest["summary"],
        "missing": missing,
        "roles_with_errors": len(manifest.get("errors") or {}),
        "policy": (
            "Generation must not start from prompt DNA alone. Each role needs one "
            "locally stored web-sourced visual reference or an explicit unresolved "
            "gate failure."
        ),
    }
    atomic_write_json(report_path, report)
    if update_bibles:
        apply_manifest_to_bibles(bible_paths, manifest)
    return report


def role_record_base(role: RoleSpec) -> dict[str, Any]:
    return {
        "key": role.key,
        "display_name": role.display_name,
        "aliases": list(role.aliases),
        "first_episode": role.first_episode,
        "stages": list(role.stages),
    }


def root_relative_path(value: Any) -> Path:
    text = str(value or "")
    path = Path(text)
    return path if path.is_absolute() else ROOT / path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Collect and audit web-sourced character references."
    )
    parser.add_argument(
        "--bible",
        type=Path,
        action="append",
        dest="bibles",
        help="Character bible JSON; repeat for multiple episode ranges.",
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument(
        "--proxy",
        default=os.environ.get("MING_REFERENCE_PROXY", ""),
        help="HTTP proxy used for Wikimedia and image downloads.",
    )
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--skip-bing", action="store_true")
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--refresh-role", action="append", default=[])
    parser.add_argument("--no-update-bibles", action="store_true")
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Limit roles for a smoke test; zero collects the full scope.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    bible_paths = tuple(args.bibles or DEFAULT_BIBLES)
    try:
        report = collect_character_references(
            bible_paths=bible_paths,
            output_dir=args.output_dir.resolve(),
            manifest_path=args.manifest.resolve(),
            report_path=args.report.resolve(),
            proxy=args.proxy or None,
            workers=args.workers,
            timeout=args.timeout,
            retries=args.retries,
            overwrite=args.overwrite,
            use_bing=not args.skip_bing,
            only=args.only,
            refresh_roles=args.refresh_role,
            update_bibles=not args.no_update_bibles,
            limit=args.limit,
        )
    except ReferenceCollectionError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
