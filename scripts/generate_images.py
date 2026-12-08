from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import http.client
import io
import json
import os
import re
import shutil
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

from PIL import Image, ImageOps, UnidentifiedImageError

try:
    from scripts.teleapi_credentials import (
        load_ainc_image_key,
        load_draw_api_key,
        load_lyzm_image_key,
        load_muse2api_key,
        load_new_api_muse_key,
    )
except ImportError:  # Direct CLI execution puts scripts/ first on sys.path.
    from teleapi_credentials import (  # type: ignore[no-redef]
        load_ainc_image_key,
        load_draw_api_key,
        load_lyzm_image_key,
        load_muse2api_key,
        load_new_api_muse_key,
    )

API_URL = "https://ai01.teleapi.top/draw-api/v1/images/generations"
MODEL = "xiadeng-image-1"
MUSE2API_BASE_URL = "http://127.0.0.1:18610"
NEW_API_MUSE_BASE_URL = "https://api.freeshengtu.com"
LYZM_BASE_URL = "https://llm.lyzm.xyz"
AINC_IMAGE_BASE_URL = "https://ainc.ccwu.cc"
MUSE2API_MODEL = "muse-image"
LYZM_MODEL = "gpt-image-2.6"
AINC_IMAGE_MODEL = "gpt-image-2.6"
NEW_API_IMAGE_DEFAULT_MODEL = "gpt-image-2.6-flare"
NEW_API_IMAGE_MODELS = {
    "gpt-image-2.6",
    "gpt-image-2.6-flare",
    "gpt-image-2.6-sunburst",
}
AINC_IMAGE_MODELS = {
    AINC_IMAGE_MODEL,
}
DEFAULT_IMAGE_PROVIDER = "teleapi"
MUSE_IMAGE_PROVIDERS = {"muse2api", "new-api-muse"}
SUPPORTED_IMAGE_PROVIDERS = {
    "ainc-image",
    "teleapi",
    "lyzm-image",
    "new-api-image",
    *MUSE_IMAGE_PROVIDERS,
}
PROVIDER_CONCURRENCY_LIMITS = {
    "ainc-image": 3,
    "new-api-image": 3,
    "lyzm-image": 1,
}
MAX_PROMPT_CHARS = 500
MAX_NEGATIVE_PROMPT_CHARS = 200
MUSE2API_MAX_PROMPT_CHARS = 1600
MUSE2API_MAX_NEGATIVE_PROMPT_CHARS = 800
NEGATIVE_PROMPT_PREFIX = "\nNegative constraints (never render these): "
COMBINED_PROMPT_PROVIDERS = {
    "ainc-image",
    "new-api-image",
    *MUSE_IMAGE_PROVIDERS,
}
ALLOWED_SIZES = {
    "1*1",
    "9*16",
    "16*9",
    "2K",
    "2048*2048",
    "2048*1080",
    "1920*1080",
    "1792*1024",
    "1312*736",
    "736*1312",
    "4K",
    "4096*4096",
    "3840*2160",
    "2160*3840",
}
EXPLICIT_PIXEL_SIZES = {
    value: tuple(int(part) for part in value.split("*"))
    for value in ALLOWED_SIZES
    if "*" in value and all(int(part) >= 128 for part in value.split("*"))
}
RETRYABLE_HTTP_STATUS = {408, 409, 425, 429, 500, 502, 503, 504, 520, 522, 524}
MAX_REFERENCE_B64_CHARS = 8 * 1024 * 1024
MAX_MUSE_REFERENCE_IMAGES = 10
MUSE2API_MAX_TOTAL_DATA_URL_CHARS = 800_000
MUSE2API_MAX_REQUEST_BYTES = 1_000_000
LYZM_MAX_REQUEST_BYTES = 1_000_000
REFERENCE_MAX_EDGE = 1536
IMAGE_USER_AGENT = "Ming609Production/2.0 (Windows NT 10.0; Win64; x64)"
MIN_IMAGE_REQUEST_INTERVAL = 15.0
MAX_CHARACTER_NETWORK_ATTEMPTS = 3
REFERENCE_BACKGROUND_RGB = (31, 34, 38)


class GenerationError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        retryable: bool = True,
        retry_after: float | None = None,
        status_code: int | None = None,
        code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.retry_after = retry_after
        self.status_code = status_code
        self.code = code


class RequestPacer:
    def __init__(
        self,
        min_interval: float = MIN_IMAGE_REQUEST_INTERVAL,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self.min_interval = min_interval
        self.clock = clock
        self.sleep = time.sleep if sleep is None else sleep
        self._last_finished: float | None = None
        self._lock = threading.Lock()

    def remaining_delay(self) -> float:
        with self._lock:
            if self._last_finished is None:
                return 0.0
            return max(
                0.0,
                self.min_interval - (self.clock() - self._last_finished),
            )

    def before_request(self) -> None:
        remaining = self.remaining_delay()
        if remaining > 0:
            self.sleep(remaining)

    def after_response(self) -> None:
        with self._lock:
            self._last_finished = self.clock()

    @property
    def last_finished(self) -> float | None:
        return self._last_finished

    def wait_before_retry(self, minimum_delay: float) -> None:
        delay = max(minimum_delay, self.remaining_delay())
        self.sleep(delay)
        with self._lock:
            self._last_finished = None


def _validate_provider(provider: str) -> None:
    if provider not in SUPPORTED_IMAGE_PROVIDERS:
        allowed = ", ".join(sorted(SUPPORTED_IMAGE_PROVIDERS))
        raise ValueError(f"unknown image provider {provider!r}; allowed: {allowed}")


def _is_muse_provider(provider: str) -> bool:
    return provider in MUSE_IMAGE_PROVIDERS


def _muse_size(size: str) -> str:
    if size in {"9*16", "2160*3840"}:
        return "9:16"
    if size in {"16*9", "1920*1080", "2048*1080", "3840*2160", "1312*736"}:
        return "16:9"
    if size in {"1*1", "2048*2048", "4096*4096"}:
        return "1:1"
    if size in {"2K", "4K"}:
        return "auto"
    raise ValueError(f"Muse2API does not support image size {size!r}")


def _new_api_muse_size(size: str) -> str:
    if size in {"9*16", "2160*3840", "736*1312"}:
        return "1024x1792"
    if size in {"16*9", "1920*1080", "2048*1080", "3840*2160", "1312*736"}:
        return "1792x1024"
    if size in {"1*1", "2048*2048", "4096*4096"}:
        return "1024x1024"
    if size in {"2K", "4K"}:
        return "auto"
    raise ValueError(f"New API Muse does not support image size {size!r}")


def _new_api_image_size(size: str) -> str:
    if size in {"9*16", "2160*3840", "736*1312"}:
        return "1024x1792"
    if size in {
        "16*9",
        "1920*1080",
        "2048*1080",
        "3840*2160",
        "1792*1024",
        "1312*736",
    }:
        return "1792x1024"
    if size in {"1*1", "2048*2048", "4096*4096"}:
        return "1024x1024"
    if size in {"2K", "4K"}:
        return "auto"
    raise ValueError(f"New API GPT Image does not support image size {size!r}")


def _new_api_image_model(model: str | None) -> str:
    selected = (model or NEW_API_IMAGE_DEFAULT_MODEL).strip()
    if selected not in NEW_API_IMAGE_MODELS:
        allowed = ", ".join(sorted(NEW_API_IMAGE_MODELS))
        raise ValueError(
            f"unknown new-api-image model {selected!r}; allowed: {allowed}"
        )
    return selected


def _ainc_image_model(model: str | None) -> str:
    selected = (model or AINC_IMAGE_MODEL).strip()
    if selected not in AINC_IMAGE_MODELS:
        allowed = ", ".join(sorted(AINC_IMAGE_MODELS))
        raise ValueError(
            f"unknown ainc-image model {selected!r}; allowed: {allowed}"
        )
    return selected


def _ainc_image_size(size: str) -> str:
    if size in {"9*16", "2160*3840", "736*1312"}:
        return "1024x1536"
    if size in {
        "16*9",
        "1920*1080",
        "2048*1080",
        "3840*2160",
        "1792*1024",
        "1312*736",
    }:
        return "1536x1024"
    if size in {"1*1", "2048*2048", "4096*4096"}:
        return "1024x1024"
    if size in {"2K", "4K"}:
        return "auto"
    raise ValueError(f"AINC GPT Image does not support image size {size!r}")


def _ainc_single_reference_prompt(prompt: str) -> str:
    replacement = (
        "Apply the established 609 ink-cel flat-gouache style, dark neutral "
        "background, and centered bust composition without copying another "
        "person's facial identity. "
    )
    transformed, contract_replacements = re.subn(
        r"(?is)when\s+\[image2\]\s+is\s+the\s+same\s+person's\s+other\s+stage"
        r".*?\[image3\][^.]*\.\s*",
        replacement,
        prompt,
    )
    if contract_replacements == 0:
        transformed, replacements = re.subn(
            r"(?is)\buse\s+\[image2\][^.]*\.\s*"
            r"(?:do not copy its facial identity\.\s*)?",
            replacement,
            transformed,
        )
        if replacements == 0:
            transformed = transformed.replace(
                "[image2]",
                "the established 609 style reference",
            )
    transformed = transformed.replace(
        "[image3]",
        "the established 609 style reference",
    )
    return re.sub(r"\s+", " ", transformed).strip()


def build_provider_prompt(
    prompt: str,
    negative_prompt: str = "",
    *,
    provider: str = DEFAULT_IMAGE_PROVIDER,
) -> str:
    image_prompt = (
        _ainc_single_reference_prompt(prompt)
        if provider == "ainc-image"
        else prompt
    )
    if negative_prompt and provider != "teleapi":
        image_prompt = (
            image_prompt.rstrip()
            + NEGATIVE_PROMPT_PREFIX
            + negative_prompt
        )
    return image_prompt


def _lyzm_size(size: str) -> str:
    if size in {"9*16", "2160*3840"}:
        return "1024x1536"
    if size in {"16*9", "1920*1080", "2048*1080", "3840*2160"}:
        return "1536x1024"
    if size in {"1*1", "2048*2048", "4096*4096"}:
        return "1024x1024"
    raise ValueError(f"LYZM image does not support image size {size!r}")


def validate_image_request(
    prompt: str,
    negative_prompt: str = "",
    size: str = "1920*1080",
    *,
    provider: str = DEFAULT_IMAGE_PROVIDER,
    model: str | None = None,
) -> None:
    _validate_provider(provider)
    if provider == "new-api-image":
        _new_api_image_model(model)
    if provider == "ainc-image":
        _ainc_image_model(model)
    if not prompt.strip():
        raise ValueError("prompt must not be empty")
    max_prompt = (
        MUSE2API_MAX_PROMPT_CHARS
        if _is_muse_provider(provider)
        or provider in {"new-api-image", "ainc-image"}
        else MAX_PROMPT_CHARS
    )
    max_negative = (
        MUSE2API_MAX_NEGATIVE_PROMPT_CHARS
        if _is_muse_provider(provider)
        or provider in {"new-api-image", "ainc-image"}
        else MAX_NEGATIVE_PROMPT_CHARS
    )
    if len(prompt) > max_prompt:
        raise ValueError(
            f"prompt exceeds the {provider} {max_prompt}-character limit: "
            f"{len(prompt)} characters"
        )
    if len(negative_prompt) > max_negative:
        raise ValueError(
            f"negative prompt exceeds the {provider} {max_negative}-character limit: "
            f"{len(negative_prompt)} characters"
        )
    if provider in COMBINED_PROMPT_PROVIDERS:
        combined_prompt = build_provider_prompt(
            prompt,
            negative_prompt,
            provider=provider,
        )
        if len(combined_prompt) > max_prompt:
            raise ValueError(
                f"{provider} prompt plus negative constraints exceeds the "
                f"{max_prompt}-character combined limit: "
                f"{len(combined_prompt)} characters"
            )
    if size not in ALLOWED_SIZES:
        allowed = ", ".join(sorted(ALLOWED_SIZES))
        raise ValueError(f"Unsupported size {size!r}; allowed: {allowed}")



@dataclass(frozen=True)
class GenerationTask:
    name: str
    prompt: str
    size: str
    output: Path
    negative_prompt: str = ""
    ref_image: Path | None = None
    ref_images: tuple[Path, ...] = ()
    provider: str = DEFAULT_IMAGE_PROVIDER
    model: str = ""

    def reference_paths(self) -> tuple[Path, ...]:
        if self.ref_images:
            return self.ref_images
        if self.ref_image is not None:
            return (self.ref_image,)
        return ()


def validate_generation_task(task: GenerationTask) -> None:
    validate_image_request(
        task.prompt,
        task.negative_prompt,
        task.size,
        provider=task.provider,
        model=task.model or None,
    )
    reference_count = len(task.reference_paths())
    if task.provider == "ainc-image" and reference_count > 1:
        raise ValueError("AINC GPT Image supports exactly one reference image")
    if task.provider == "teleapi" and reference_count > 1:
        raise ValueError("TeleAPI supports exactly one reference image")


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare_reference_base64(
    path: Path,
    *,
    max_b64_chars: int = MAX_REFERENCE_B64_CHARS,
) -> tuple[str, dict[str, Any]]:
    if not path.is_file():
        raise GenerationError(f"missing reference image: {path}", retryable=False)
    try:
        with Image.open(path) as source:
            source.load()
            image = ImageOps.exif_transpose(source)
    except (UnidentifiedImageError, OSError, ValueError) as error:
        raise GenerationError(
            f"invalid reference image {path}: {error}", retryable=False
        ) from error
    original_size = image.size
    original_mode = image.mode
    alpha = image.getchannel("A") if "A" in image.getbands() else None
    opaque_pixel_count = (
        sum(value > 0 for value in alpha.get_flattened_data())
        if alpha
        else image.width * image.height
    )
    transparent_pixel_count = image.width * image.height - opaque_pixel_count
    if image.mode != "RGB":
        background = Image.new("RGB", image.size, REFERENCE_BACKGROUND_RGB)
        if "A" in image.getbands():
            background.paste(image.convert("RGBA"), mask=image.getchannel("A"))
        else:
            background.paste(image.convert("RGB"))
        image = background
    try:
        image.thumbnail((REFERENCE_MAX_EDGE, REFERENCE_MAX_EDGE), Image.Resampling.LANCZOS)
        encoded = ""
        for edge_limit in (1536, 1280, 1024, 768, 512, 384, 256, 128, 96, 64, 32, 16):
            if max(image.size) > edge_limit:
                image.thumbnail((edge_limit, edge_limit), Image.Resampling.LANCZOS)
            for quality in (88, 82, 75, 68, 60, 50, 40, 30, 20, 10, 5, 1):
                buffer = io.BytesIO()
                image.save(buffer, format="JPEG", quality=quality, optimize=True)
                encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
                if len(encoded) <= max_b64_chars:
                    return encoded, {
                        "original_width": original_size[0],
                        "original_height": original_size[1],
                        "width": image.width,
                        "height": image.height,
                        "alpha_composite_rgb": list(REFERENCE_BACKGROUND_RGB),
                        "original_mode": original_mode,
                        "opaque_pixel_count": opaque_pixel_count,
                        "transparent_pixel_count": transparent_pixel_count,
                        "jpeg_bytes": len(buffer.getvalue()),
                        "base64_chars": len(encoded),
                        "quality": quality,
                        "compressed_sha256": _sha256_bytes(buffer.getvalue()),
                    }
    finally:
        image.close()
    raise GenerationError(
        f"reference base64 exceeds the requested cap after compression: "
        f"{len(encoded)} characters",
        retryable=False,
    )


def prepare_muse_reference_data_urls(
    paths: tuple[Path, ...] | list[Path],
    *,
    max_total_data_url_chars: int = MUSE2API_MAX_TOTAL_DATA_URL_CHARS,
) -> tuple[list[str], list[dict[str, Any]]]:
    if not paths:
        return [], []
    if len(paths) > MAX_MUSE_REFERENCE_IMAGES:
        raise GenerationError(
            f"Muse2API accepts at most {MAX_MUSE_REFERENCE_IMAGES} references; "
            f"got {len(paths)}",
            retryable=False,
        )
    prefix = "data:" + "image/jpeg;base64,"
    overhead = len(prefix) * len(paths)
    if max_total_data_url_chars <= overhead:
        raise GenerationError(
            "Muse2API reference budget is too small for the data URL prefixes",
            retryable=False,
        )
    per_item_b64_chars = max(
        1,
        (max_total_data_url_chars - overhead) // len(paths),
    )
    data_urls: list[str] = []
    metadata: list[dict[str, Any]] = []
    for index, path in enumerate(paths):
        encoded, item_metadata = prepare_reference_base64(
            path,
            max_b64_chars=per_item_b64_chars,
        )
        data_url = f"{prefix}{encoded}"
        data_urls.append(data_url)
        metadata.append(
            {
                "index": index,
                **item_metadata,
                "data_url_chars": len(data_url),
            }
        )
    total_chars = sum(len(value) for value in data_urls)
    if total_chars > max_total_data_url_chars:
        raise GenerationError(
            "Muse2API reference payload exceeds the configured request budget: "
            f"{total_chars} > {max_total_data_url_chars} characters",
            retryable=False,
        )
    return data_urls, metadata


def image_task_identity(task: GenerationTask) -> dict[str, str]:
    reference_paths = task.reference_paths()
    reference_hashes = [
        _file_sha256(path)
        for path in reference_paths
        if path.is_file()
    ]
    reference_sha256 = (
        _sha256_bytes("\n".join(reference_hashes).encode("ascii"))
        if reference_hashes
        else ""
    )
    return {
        "provider": task.provider,
        "model": (
            MUSE2API_MODEL
            if _is_muse_provider(task.provider)
            else LYZM_MODEL
            if task.provider == "lyzm-image"
            else _new_api_image_model(task.model)
            if task.provider == "new-api-image"
            else _ainc_image_model(task.model)
            if task.provider == "ainc-image"
            else MODEL
        ),
        "prompt_sha256": _sha256_bytes(task.prompt.encode("utf-8")),
        "negative_prompt_sha256": _sha256_bytes(task.negative_prompt.encode("utf-8")),
        "size": task.size,
        "reference_sha256": reference_sha256,
        "reference_images_sha256_json": json.dumps(
            reference_hashes,
            separators=(",", ":"),
        ),
    }


def _latest_generation_log(state_file: Path) -> dict[str, dict[str, Any]]:
    logs: dict[str, dict[str, Any]] = {}
    if not state_file.is_file():
        return logs
    with state_file.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                print(
                    f"warning: ignoring invalid state JSON at {state_file}:{line_number}",
                    file=sys.stderr,
                    flush=True,
                )
                continue
            if not isinstance(entry, dict):
                continue
            name = entry.get("name")
            if isinstance(name, str):
                logs[name] = entry
    return logs


def _latest_reusable_generation_log(
    state_file: Path,
) -> dict[str, dict[str, Any]]:
    logs: dict[str, dict[str, Any]] = {}
    if not state_file.is_file():
        return logs
    with state_file.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                print(
                    f"warning: ignoring invalid state JSON at {state_file}:{line_number}",
                    file=sys.stderr,
                    flush=True,
                )
                continue
            if (
                isinstance(entry, dict)
                and isinstance(entry.get("name"), str)
                and entry.get("status") in {"success", "replaced", "skipped"}
            ):
                logs[str(entry["name"])] = entry
    return logs


def _skipped_log(name: str, task: GenerationTask, width: int, height: int) -> dict[str, Any]:
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "status": "skipped",
        "name": name,
        "output": str(task.output),
        "width": width,
        "height": height,
        **image_task_identity(task),
    }


def _can_reuse_image(task: GenerationTask, logged: dict[str, Any] | None) -> bool:
    if not logged or logged.get("status") not in {"success", "replaced", "skipped"}:
        return False
    identity = image_task_identity(task)
    for key, value in identity.items():
        if logged.get(key) != value:
            return False
    if not task.output.is_file():
        return False
    try:
        width, height = validate_image_file(task.output)
    except GenerationError:
        return False
    expected_size = EXPLICIT_PIXEL_SIZES.get(task.size)
    if expected_size is not None and (width, height) != expected_size:
        return False
    return (
        logged.get("width") == width
        and logged.get("height") == height
        and logged.get("sha256", _file_sha256(task.output)) == _file_sha256(task.output)
    )


def _redact_generation_diagnostic(value: str) -> str:
    value = re.sub(
        r'(?i)(ref_b64\s*[=:]\s*")[^"]*',
        r"\1[REDACTED]",
        value,
    )
    value = re.sub(
        r"(?i)[a-z][a-z0-9+.-]*:[^\s\"']*;base64,[A-Za-z0-9+/=]+",
        "[REDACTED_EMBEDDED_IMAGE]",
        value,
    )
    value = re.sub(
        r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{256,}={0,2}(?![A-Za-z0-9+/=])",
        "[REDACTED]",
        value,
    )
    return value[:1000]


def _api_key(provider: str = DEFAULT_IMAGE_PROVIDER) -> str:
    _validate_provider(provider)
    if provider == "lyzm-image":
        return load_lyzm_image_key()
    if provider in {"new-api-muse", "new-api-image"}:
        return load_new_api_muse_key()
    if provider == "ainc-image":
        return load_ainc_image_key()
    if provider == "muse2api":
        return load_muse2api_key()
    return load_draw_api_key()


def _error_body(error: urllib.error.HTTPError) -> str:
    try:
        body = error.read(400).decode("utf-8", errors="replace").strip()
    except Exception:
        return ""
    finally:
        error.close()
    return _redact_generation_diagnostic(re.sub(r"\s+", " ", body))


def _http_error_to_generation_error(
    error: urllib.error.HTTPError,
    provider: str,
) -> GenerationError:
    body_text = _error_body(error)
    detail = f"HTTP {error.code}"
    if body_text:
        detail += f": {body_text}"
    retry_after: float | None = None
    raw_retry_after = error.headers.get("Retry-After") if error.headers else None
    if raw_retry_after:
        try:
            candidate = float(raw_retry_after)
        except ValueError:
            candidate = 0.0
        if candidate > 0:
            retry_after = candidate
    if error.code == 413:
        detail += (
            " (request body rejected; reduce the inline reference payload"
        )
        if _is_muse_provider(provider):
            detail += (
                "; use the direct Muse2API listener or raise the reverse "
                "proxy client_max_body_size above 1 MiB"
            )
        detail += ")"
    quota_exhausted = (
        provider in MUSE_IMAGE_PROVIDERS
        or provider in {"new-api-image", "ainc-image"}
    ) and any(
        marker in body_text.lower()
        for marker in (
            "宸茶揪鐢ㄩ噺涓婇檺",
            "鐢ㄩ噺涓婇檺",
            "insufficient_user_quota",
            "subscription quota insufficient",
            "quota exhausted",
            "usage limit",
        )
    )
    delivery_failed = (
        provider == "new-api-muse"
        and error.code == 400
        and (
            "image_generation_failed" in body_text
            or "image generation or delivery failed" in body_text.lower()
        )
    )
    return GenerationError(
        detail,
        retryable=(
            (error.code in RETRYABLE_HTTP_STATUS or delivery_failed)
            and not quota_exhausted
        ),
        retry_after=retry_after,
        status_code=error.code,
        code=(
            "quota_exhausted"
            if quota_exhausted
            else "image_generation_failed" if delivery_failed else None
        ),
    )


def _parse_generation_response(
    body: str,
    *,
    provider: str,
    base_url: str,
) -> dict[str, Any]:
    try:
        result = json.loads(body)
    except json.JSONDecodeError as error:
        raise GenerationError(
            f"API returned invalid JSON: {body[:200]!r}", retryable=True
        ) from error
    if (
        not isinstance(result, dict)
        or not isinstance(result.get("data"), list)
        or not result["data"]
    ):
        raise GenerationError(
            f"API response has no data: {body[:200]!r}",
            retryable=True,
        )
    first = result["data"][0]
    if not isinstance(first, dict) or not (
        first.get("url") or first.get("b64_json")
    ):
        raise GenerationError(
            "API response contains neither url nor b64_json",
            retryable=True,
        )
    if _is_muse_provider(provider) and first.get("url"):
        first["url"] = urllib.parse.urljoin(
            f"{base_url.rstrip('/')}/",
            str(first["url"]),
        )
    return result


def _multipart_form_data(
    fields: dict[str, str],
    *,
    file_field: str,
    filename: str,
    file_content_type: str,
    file_bytes: bytes,
) -> tuple[bytes, str]:
    boundary = f"----MingPortrait{os.getpid()}{time.time_ns()}"
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.extend(
            [
                f"--{boundary}\r\n".encode("ascii"),
                (
                    f'Content-Disposition: form-data; name="{name}"\r\n'
                    "Content-Type: text/plain; charset=utf-8\r\n\r\n"
                ).encode("utf-8"),
                value.encode("utf-8"),
                b"\r\n",
            ]
        )
    chunks.extend(
        [
            f"--{boundary}\r\n".encode("ascii"),
            (
                f'Content-Disposition: form-data; name="{file_field}"; '
                f'filename="{filename}"\r\n'
                f"Content-Type: {file_content_type}\r\n\r\n"
            ).encode("ascii"),
            file_bytes,
            b"\r\n",
            f"--{boundary}--\r\n".encode("ascii"),
        ]
    )
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _request_ainc_edit_result(
    prompt: str,
    size: str,
    timeout: float,
    negative_prompt: str = "",
    *,
    ref_data_url: str,
    model: str | None = None,
) -> dict[str, Any]:
    ref_data_url = ref_data_url.replace(
        "[image omitted]",
        "data:" + "image/jpeg;base64,",
    )
    if not ref_data_url.startswith("data:") or "," not in ref_data_url:
        raise ValueError("AINC edit reference must be an image data URL")
    metadata, encoded = ref_data_url.split(",", 1)
    if ";base64" not in metadata:
        raise ValueError("AINC edit reference must use base64 encoding")
    try:
        reference = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as error:
        raise ValueError(f"AINC edit reference is invalid base64: {error}") from error
    image_prompt = build_provider_prompt(
        prompt,
        negative_prompt,
        provider="ainc-image",
    )
    if len(image_prompt) > MUSE2API_MAX_PROMPT_CHARS:
        raise ValueError(
            "AINC GPT Image prompt plus negative constraints exceeds "
            f"{MUSE2API_MAX_PROMPT_CHARS} characters"
        )
    fields = {
        "model": _ainc_image_model(model),
        "prompt": image_prompt,
        "size": _ainc_image_size(size),
        "n": "1",
        "response_format": "b64_json",
    }
    file_content_type = metadata.split(";", 1)[0][5:] or "image/jpeg"
    extension = "png" if file_content_type == "image/png" else "jpg"
    body, content_type = _multipart_form_data(
        fields,
        file_field="image",
        filename=f"reference.{extension}",
        file_content_type=file_content_type,
        file_bytes=reference,
    )
    if len(body) > MUSE2API_MAX_REQUEST_BYTES:
        raise GenerationError(
            "AINC image edit request body exceeds the local 413 guard: "
            f"{len(body)} > {MUSE2API_MAX_REQUEST_BYTES} bytes",
            retryable=False,
        )
    request = urllib.request.Request(
        f"{AINC_IMAGE_BASE_URL}/v1/images/edits",
        data=body,
        headers={
            "Authorization": f"Bearer {_api_key('ainc-image')}",
            "Content-Type": content_type,
            "User-Agent": IMAGE_USER_AGENT,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response_body = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        raise _http_error_to_generation_error(error, "ainc-image") from error
    except http.client.HTTPException as error:
        raise GenerationError(
            f"API response was interrupted: {error}", retryable=True
        ) from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise GenerationError(
            f"network request failed: {error}",
            retryable=True,
        ) from error
    return _parse_generation_response(
        response_body,
        provider="ainc-image",
        base_url=AINC_IMAGE_BASE_URL,
    )


def _request_result(
    prompt: str,
    size: str,
    timeout: float,
    negative_prompt: str = "",
    ref_b64: str = "",
    *,
    provider: str = DEFAULT_IMAGE_PROVIDER,
    model: str | None = None,
    base_url: str | None = None,
    ref_data_urls: list[str] | tuple[str, ...] = (),
) -> dict[str, Any]:
    _validate_provider(provider)
    base_url = base_url or (
        LYZM_BASE_URL
        if provider == "lyzm-image"
        else NEW_API_MUSE_BASE_URL
        if provider in {"new-api-muse", "new-api-image"}
        else AINC_IMAGE_BASE_URL
        if provider == "ainc-image"
        else MUSE2API_BASE_URL
    )
    if provider == "lyzm-image":
        if ref_b64:
            raise ValueError("LYZM image reference requests must use ref_data_urls")
        lyzm_prompt = build_provider_prompt(
            prompt,
            negative_prompt,
            provider=provider,
        )
        payload = {
            "model": LYZM_MODEL,
            "prompt": lyzm_prompt,
            "size": _lyzm_size(size),
            "n": 1,
            "response_format": "b64_json",
        }
        if ref_data_urls:
            payload["images"] = list(ref_data_urls)
        endpoint = f"{base_url.rstrip('/')}/v1/images/generations"
    elif provider == "new-api-image":
        if ref_b64:
            raise ValueError(
                "New API GPT Image multi-reference requests must use ref_data_urls"
            )
        selected_model = _new_api_image_model(model)
        image_prompt = build_provider_prompt(
            prompt,
            negative_prompt,
            provider=provider,
        )
        if len(image_prompt) > MUSE2API_MAX_PROMPT_CHARS:
            raise ValueError(
                "New API GPT Image prompt plus negative constraints exceeds "
                f"{MUSE2API_MAX_PROMPT_CHARS} characters"
            )
        payload = {
            "model": selected_model,
            "prompt": image_prompt,
            "size": _new_api_image_size(size),
            "n": 1,
            "response_format": "b64_json",
        }
        if ref_data_urls:
            payload["images"] = list(ref_data_urls)
        endpoint = f"{base_url.rstrip('/')}/v1/images/generations"
    elif provider == "ainc-image":
        if ref_b64:
            raise ValueError(
                "AINC GPT Image multi-reference requests must use ref_data_urls"
            )
        image_prompt = build_provider_prompt(
            prompt,
            negative_prompt,
            provider=provider,
        )
        if len(image_prompt) > MUSE2API_MAX_PROMPT_CHARS:
            raise ValueError(
                "AINC GPT Image prompt plus negative constraints exceeds "
                f"{MUSE2API_MAX_PROMPT_CHARS} characters"
            )
        payload = {
            "model": _ainc_image_model(model),
            "prompt": image_prompt,
            "size": _ainc_image_size(size),
            "n": 1,
            "response_format": "b64_json",
        }
        if ref_data_urls:
            payload["images"] = list(ref_data_urls)
        endpoint = f"{base_url.rstrip('/')}/v1/images/generations"
    elif _is_muse_provider(provider):
        if ref_b64:
            raise ValueError("Muse2API multi-reference requests must use ref_data_urls")
        muse_prompt = build_provider_prompt(
            prompt,
            negative_prompt,
            provider=provider,
        )
        if len(muse_prompt) > MUSE2API_MAX_PROMPT_CHARS:
            raise ValueError(
                "Muse2API prompt plus negative constraints exceeds "
                f"{MUSE2API_MAX_PROMPT_CHARS} characters"
            )
        payload: dict[str, Any] = {
            "model": MUSE2API_MODEL,
            "prompt": muse_prompt,
            "size": (
                _new_api_muse_size(size)
                if provider == "new-api-muse"
                else _muse_size(size)
            ),
            "n": 1,
            "response_format": "url",
        }
        if provider == "muse2api":
            payload["timeout"] = max(1, min(600, round(timeout)))
        if ref_data_urls:
            payload["images"] = list(ref_data_urls)
        endpoint = f"{base_url.rstrip('/')}/v1/images/generations"
    else:
        if ref_data_urls:
            raise ValueError("TeleAPI image requests support one bare reference")
        payload = {
            "model": MODEL,
            "prompt": prompt,
            "size": size,
            "n": 1,
            "response_format": "url",
        }
        if negative_prompt:
            payload["negative_prompt"] = negative_prompt
        if ref_b64:
            payload["ref_b64"] = ref_b64
        endpoint = API_URL
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if (
        (
            provider in MUSE_IMAGE_PROVIDERS
            or provider in {"new-api-image", "ainc-image"}
        )
        and len(body) > MUSE2API_MAX_REQUEST_BYTES
    ):
        raise GenerationError(
            "Image API request body exceeds the local 413 guard: "
            f"{len(body)} > {MUSE2API_MAX_REQUEST_BYTES} bytes",
            retryable=False,
        )
    lyzm_body_too_large = provider == "lyzm-image" and len(body) > 1_000_000
    if lyzm_body_too_large:
        raise GenerationError(
            "LYZM image request body exceeds the local 413 guard: "
            f"{len(body)} > {LYZM_MAX_REQUEST_BYTES} bytes",
            retryable=False,
        )
    request = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Authorization": f"Bearer {_api_key(provider)}",
            "Content-Type": "application/json",
            "User-Agent": IMAGE_USER_AGENT,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        body_text = _error_body(error)
        detail = f"HTTP {error.code}"
        if body_text:
            detail += f": {body_text}"
        retry_after: float | None = None
        raw_retry_after = error.headers.get("Retry-After") if error.headers else None
        if raw_retry_after:
            try:
                candidate = float(raw_retry_after)
            except ValueError:
                candidate = 0.0
            if candidate > 0:
                retry_after = candidate
        if error.code == 413:
            detail += (
                " (request body rejected; reduce the inline reference payload"
            )
            if _is_muse_provider(provider):
                detail += (
                    "; use the direct Muse2API listener or raise the reverse "
                    "proxy client_max_body_size above 1 MiB"
            )
            detail += ")"
        quota_exhausted = (
            provider in MUSE_IMAGE_PROVIDERS
            or provider in {"new-api-image", "ainc-image"}
        ) and any(
            marker in body_text.lower()
            for marker in (
                "已达用量上限",
                "用量上限",
                "insufficient_user_quota",
                "subscription quota insufficient",
                "quota exhausted",
                "usage limit",
            )
        )
        delivery_failed = (
            provider == "new-api-muse"
            and error.code == 400
            and (
                "image_generation_failed" in body_text
                or "image generation or delivery failed" in body_text.lower()
            )
        )
        raise GenerationError(
            detail,
            retryable=(
                (
                    error.code in RETRYABLE_HTTP_STATUS
                    or delivery_failed
                )
                and not quota_exhausted
            ),
            retry_after=retry_after,
            status_code=error.code,
            code=(
                "quota_exhausted"
                if quota_exhausted
                else "image_generation_failed" if delivery_failed else None
            ),
        ) from error
    except http.client.HTTPException as error:
        raise GenerationError(
            f"API response was interrupted: {error}", retryable=True
        ) from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise GenerationError(f"network request failed: {error}", retryable=True) from error

    try:
        result = json.loads(body)
    except json.JSONDecodeError as error:
        raise GenerationError(
            f"API returned invalid JSON: {body[:200]!r}", retryable=True
        ) from error
    if not isinstance(result, dict) or not isinstance(result.get("data"), list) or not result["data"]:
        raise GenerationError(f"API response has no data: {body[:200]!r}", retryable=True)
    first = result["data"][0]
    if not isinstance(first, dict) or not (first.get("url") or first.get("b64_json")):
        raise GenerationError(
            "API response contains neither url nor b64_json", retryable=True
        )
    if _is_muse_provider(provider) and first.get("url"):
        first["url"] = urllib.parse.urljoin(
            f"{base_url.rstrip('/')}/",
            str(first["url"]),
        )
    return result


def generate_image(
    prompt: str,
    size: str,
    timeout: float = 240.0,
    retries: int = MAX_CHARACTER_NETWORK_ATTEMPTS - 1,
    backoff_base: float = 30.0,
    backoff_max: float = 120.0,
    negative_prompt: str = "",
    ref_image: Path | None = None,
    ref_images: Sequence[Path] | None = None,
    provider: str = DEFAULT_IMAGE_PROVIDER,
    model: str | None = None,
    base_url: str | None = None,
    pacer: RequestPacer | None = None,
) -> dict[str, Any]:
    validate_image_request(
        prompt,
        negative_prompt,
        size,
        provider=provider,
        model=model,
    )
    if retries < 0:
        raise ValueError("retries must be non-negative")
    reference_paths = tuple(ref_images or ())
    if not reference_paths and ref_image is not None:
        reference_paths = (ref_image,)
    if provider == "teleapi" and len(reference_paths) > 1:
        raise ValueError("TeleAPI supports exactly one reference image")
    if provider == "ainc-image" and len(reference_paths) > 1:
        raise ValueError("AINC GPT Image supports exactly one reference image")
    last_error: GenerationError | None = None
    reference: dict[str, Any] | list[dict[str, Any]] | None = None
    pacer = pacer or RequestPacer(min_interval=MIN_IMAGE_REQUEST_INTERVAL)
    reference_b64 = ""
    reference_data_urls: list[str] = []
    if reference_paths and (
        _is_muse_provider(provider)
        or provider in {"ainc-image", "lyzm-image", "new-api-image"}
    ):
        reference_data_urls, reference = prepare_muse_reference_data_urls(
            reference_paths
        )
    elif reference_paths:
        reference_b64, reference = prepare_reference_base64(reference_paths[0])
    try:
        for attempt in range(retries + 1):
            pacer.before_request()
            try:
                try:
                    if provider == "ainc-image" and reference_data_urls:
                        result = _request_ainc_edit_result(
                            prompt,
                            size,
                            timeout,
                            negative_prompt,
                            ref_data_url=reference_data_urls[0],
                            model=model,
                        )
                    else:
                        result = _request_result(
                            prompt,
                            size,
                            timeout,
                            negative_prompt,
                            ref_b64=reference_b64,
                            provider=provider,
                            model=model,
                            base_url=base_url,
                            ref_data_urls=reference_data_urls,
                        )
                finally:
                    pacer.after_response()
                result["_generation"] = {
                    "attempts": attempt + 1,
                    "finished_at": datetime.now(timezone.utc).isoformat(),
                    "provider": provider,
                    "model": (
                        MUSE2API_MODEL
                        if _is_muse_provider(provider)
                        else LYZM_MODEL
                        if provider == "lyzm-image"
                        else _new_api_image_model(model)
                        if provider == "new-api-image"
                        else _ainc_image_model(model)
                        if provider == "ainc-image"
                        else MODEL
                    ),
                    "reference": reference,
                }
                return result
            except GenerationError as error:
                last_error = error
                if not error.retryable or attempt >= retries:
                    raise
                delay = min(backoff_max, backoff_base * (2**attempt))
                print(
                    f"[retry] attempt {attempt + 1}/{retries + 1} failed: "
                    f"{_redact_generation_diagnostic(str(error))}; sleeping {delay:.1f}s",
                    file=sys.stderr,
                    flush=True,
                )
                pacer.wait_before_retry(max(error.retry_after or 0.0, delay))
                continue
    finally:
        del reference_b64
        reference_data_urls.clear()
        del reference_data_urls
    raise last_error or GenerationError("image generation failed")


def _download_bytes(
    url: str,
    *,
    timeout: float,
    retries: int,
) -> bytes:
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as response:
                data = response.read()
            if len(data) < 128:
                raise GenerationError(f"downloaded image is too small: {len(data)} bytes")
            return data
        except (
            urllib.error.URLError,
            http.client.HTTPException,
            TimeoutError,
            OSError,
            GenerationError,
        ) as error:
            last_error = error
            if attempt < retries:
                delay = min(30.0, 2.0 * (2**attempt))
                print(
                    f"[retry] image download attempt {attempt + 1}/{retries + 1} failed: "
                    f"{error}; sleeping {delay:.1f}s",
                    file=sys.stderr,
                    flush=True,
                )
                time.sleep(delay)
    raise GenerationError(f"image download failed after {retries + 1} attempts: {last_error}")


def _normalized_image(raw: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(raw)) as source:
            source.load()
            if source.width < 128 or source.height < 128:
                raise GenerationError(
                    f"generated image is too small: {source.width}x{source.height}"
                )
            if source.mode not in {"RGB", "RGBA"}:
                return source.convert("RGB")
            return source.copy()
    except (UnidentifiedImageError, OSError, ValueError) as error:
        raise GenerationError(f"generated payload is not a valid image: {error}") from error


def _center_crop_to_size(
    image: Image.Image,
    target_size: tuple[int, int],
) -> tuple[Image.Image, dict[str, Any]]:
    target_width, target_height = target_size
    if target_width <= 0 or target_height <= 0:
        raise ValueError("target image dimensions must be positive")
    source_width, source_height = image.size
    target_ratio = target_width / target_height
    source_ratio = source_width / source_height
    if source_ratio > target_ratio:
        crop_width = max(1, int(round(source_height * target_ratio)))
        crop_height = source_height
        left = (source_width - crop_width) // 2
        top = 0
    else:
        crop_width = source_width
        crop_height = max(1, int(round(source_width / target_ratio)))
        left = 0
        top = (source_height - crop_height) // 2
    crop_box = (left, top, left + crop_width, top + crop_height)
    cropped = image.crop(crop_box)
    try:
        normalized = cropped.resize(
            target_size,
            Image.Resampling.LANCZOS,
        )
    finally:
        cropped.close()
    return normalized, {
        "source_size": [source_width, source_height],
        "crop_box": list(crop_box),
        "target_size": [target_width, target_height],
    }


def _backup_existing_output(output: Path) -> Path | None:
    if not output.is_file():
        return None
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    backup_dir = (
        output.parent
        / "_generation_backups"
        / f"{timestamp}_{os.getpid()}"
    )
    backup_dir.mkdir(parents=True, exist_ok=False)
    backup = backup_dir / output.name
    temporary = backup.with_name(f".{backup.name}.part")
    expected_sha256 = _file_sha256(output)
    try:
        shutil.copyfile(output, temporary)
        if _file_sha256(temporary) != expected_sha256:
            raise OSError(f"backup verification failed for {output}")
        os.replace(temporary, backup)
    finally:
        if temporary.exists():
            temporary.unlink()
    return backup


def validate_image_file(path: Path) -> tuple[int, int]:
    if not path.is_file() or path.stat().st_size < 128:
        raise GenerationError(f"missing or empty image: {path}")
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            width, height = image.size
    except (UnidentifiedImageError, OSError, ValueError) as error:
        raise GenerationError(f"invalid image file {path}: {error}") from error
    if width < 128 or height < 128:
        raise GenerationError(f"image file is too small: {path} ({width}x{height})")
    return width, height


def save_generation(
    result: dict[str, Any],
    output: Path,
    *,
    requested_size: str | None = None,
    download_timeout: float = 180.0,
    download_retries: int = 3,
) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    item = result["data"][0]
    if item.get("b64_json"):
        try:
            raw = base64.b64decode(item["b64_json"], validate=True)
        except (ValueError, TypeError) as error:
            raise GenerationError(f"invalid b64_json image payload: {error}") from error
    elif item.get("url"):
        raw = _download_bytes(
            item["url"], timeout=download_timeout, retries=download_retries
        )
    else:
        raise GenerationError("API response contains neither url nor b64_json")

    image = _normalized_image(raw)
    target_size = EXPLICIT_PIXEL_SIZES.get(requested_size or "")
    if target_size is not None and image.size != target_size:
        normalized, normalization = _center_crop_to_size(image, target_size)
        image.close()
        image = normalized
        result.setdefault("_generation", {})["normalization"] = normalization
    elif target_size is not None:
        result.setdefault("_generation", {})["normalization"] = {
            "source_size": list(image.size),
            "crop_box": [0, 0, image.width, image.height],
            "target_size": list(target_size),
        }
    temporary = output.with_name(f".{output.name}.{os.getpid()}.{time.time_ns()}.part")
    try:
        image.save(temporary, format="PNG")
        validate_image_file(temporary)
        backup = _backup_existing_output(output)
        os.replace(temporary, output)
        if backup is not None:
            result.setdefault("_generation", {})["backup"] = str(backup)
    finally:
        image.close()
        if temporary.exists():
            temporary.unlink()
    return output


def _safe_name(value: str, fallback: str) -> str:
    safe = re.sub(r"[^\w\-.]+", "_", value, flags=re.UNICODE).strip("._")
    return safe or fallback


def load_tasks(manifest: Path, output_dir: Path) -> list[GenerationTask]:
    with manifest.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = set(reader.fieldnames or [])
        missing = {"name", "prompt", "size"} - fields
        if missing:
            raise ValueError(
                f"manifest {manifest} missing columns: {', '.join(sorted(missing))}"
            )
        tasks: list[GenerationTask] = []
        for index, row in enumerate(reader, 1):
            prompt = (row.get("prompt") or "").strip()
            size = (row.get("size") or "1920*1080").strip()
            negative_prompt = (row.get("negative_prompt") or "").strip()
            provider = (row.get("provider") or DEFAULT_IMAGE_PROVIDER).strip()
            model = (row.get("model") or "").strip()
            if not prompt:
                raise ValueError(f"manifest row {index} has an empty prompt")
            name = _safe_name((row.get("name") or "").strip(), f"image_{index:03d}")
            reference_value = (row.get("ref_image") or "").strip()
            reference = (
                manifest.parent / reference_value
                if reference_value
                else None
            )
            ordered_reference_values: list[str] = []
            raw_reference_list = (row.get("ref_images_json") or "").strip()
            if raw_reference_list:
                try:
                    parsed_references = json.loads(raw_reference_list)
                except json.JSONDecodeError as error:
                    raise ValueError(
                        f"manifest row {index}: invalid ref_images_json: {error}"
                    ) from error
                if (
                    not isinstance(parsed_references, list)
                    or not all(
                        isinstance(value, str) and value.strip()
                        for value in parsed_references
                    )
                ):
                    raise ValueError(
                        f"manifest row {index}: ref_images_json must be a "
                        "JSON array of non-empty paths"
                    )
                ordered_reference_values = [
                    value.strip() for value in parsed_references
                ]
            ordered_references = tuple(
                manifest.parent / value
                for value in ordered_reference_values
            )
            task = GenerationTask(
                name=name,
                prompt=prompt,
                size=size,
                output=output_dir / f"{name}.png",
                negative_prompt=negative_prompt,
                ref_image=reference,
                ref_images=ordered_references,
                provider=provider,
                model=model,
            )
            try:
                validate_generation_task(task)
            except ValueError as error:
                raise ValueError(f"manifest row {index}: {error}") from error
            tasks.append(task)
    return tasks


def _write_log(state_file: Path, entry: dict[str, Any]) -> None:
    state_file.parent.mkdir(parents=True, exist_ok=True)
    with state_file.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _success_entry(
    task: GenerationTask,
    width: int,
    height: int,
    attempts: int,
    reference_metadata: dict[str, Any] | None = None,
    normalization_metadata: dict[str, Any] | None = None,
    backup_path: str | None = None,
) -> dict[str, Any]:
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "status": "success",
        "name": task.name,
        "output": str(task.output),
        "size": task.size,
        "width": width,
        "height": height,
        "attempts": attempts,
        "bytes": task.output.stat().st_size,
        "sha256": hashlib.sha256(task.output.read_bytes()).hexdigest(),
        **image_task_identity(task),
        "reference": reference_metadata,
        "normalization": normalization_metadata,
        "backup": backup_path,
    }


def _existing_task_result(
    task: GenerationTask,
    *,
    index: int,
    total: int,
    overwrite: bool,
    state_file: Path,
    reusable_logs: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    if overwrite:
        return None
    # Files created before identity state existed keep their verbatim skip behavior.
    if task.output.is_file() and not state_file.is_file():
        width, height = validate_image_file(task.output)
        expected_size = EXPLICIT_PIXEL_SIZES.get(task.size)
        if expected_size is None or (width, height) == expected_size:
            skipped = _skipped_log(task.name, task, width, height)
            _write_log(state_file, skipped)
            print(
                f"[{index}/{total}] skip existing {task.output}",
                flush=True,
            )
            return skipped
        print(
            f"[{index}/{total}] replace noncanonical existing "
            f"{task.output} ({width}x{height})",
            file=sys.stderr,
            flush=True,
        )
    reusable_logged = reusable_logs.get(task.name)
    if _can_reuse_image(task, reusable_logged):
        width, height = validate_image_file(task.output)
        skipped = _skipped_log(task.name, task, width, height)
        _write_log(state_file, skipped)
        print(f"[{index}/{total}] skip existing {task.output}", flush=True)
        return skipped
    if reusable_logged and task.output.is_file():
        print(
            f"[{index}/{total}] replace existing {task.output}",
            file=sys.stderr,
            flush=True,
        )
    elif task.output.is_file():
        print(
            f"[{index}/{total}] replace invalid existing file {task.output}",
            file=sys.stderr,
            flush=True,
        )
    return None


def _generate_task_result(
    task: GenerationTask,
    *,
    index: int,
    total: int,
    timeout: float,
    retries: int,
    backoff_base: float,
    backoff_max: float,
    base_url: str | None,
    pacer: RequestPacer,
    previously_logged: bool,
    provider_limiter: threading.Semaphore | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if provider_limiter is not None:
        provider_limiter.acquire()
    try:
        result = generate_image(
            task.prompt,
            task.size,
            timeout=timeout,
            retries=retries,
            backoff_base=backoff_base,
            backoff_max=backoff_max,
            negative_prompt=task.negative_prompt,
            ref_image=task.ref_image,
            ref_images=task.ref_images,
            provider=task.provider,
            model=task.model or None,
            base_url=base_url,
            pacer=pacer,
        )
    finally:
        if provider_limiter is not None:
            provider_limiter.release()
    save_generation(result, task.output, requested_size=task.size)
    width, height = validate_image_file(task.output)
    attempts = int(result.get("_generation", {}).get("attempts", 1))
    entry = _success_entry(
        task,
        width,
        height,
        attempts,
        result.get("_generation", {}).get("reference"),
        result.get("_generation", {}).get("normalization"),
        result.get("_generation", {}).get("backup"),
    )
    if previously_logged:
        entry["status"] = "replaced"
    report = {
        "status": entry["status"],
        "name": task.name,
        "output": str(task.output),
        "width": width,
        "height": height,
        "attempts": attempts,
    }
    print(
        f"[{index}/{total}] generated {task.output} ({width}x{height})",
        flush=True,
    )
    return entry, report


def run_batch(
    manifest: Path,
    output_dir: Path,
    *,
    dry_run: bool,
    overwrite: bool = False,
    validate_only: bool = False,
    retries: int = MAX_CHARACTER_NETWORK_ATTEMPTS - 1,
    timeout: float = 240.0,
    backoff_base: float = 30.0,
    backoff_max: float = 120.0,
    min_interval: float = MIN_IMAGE_REQUEST_INTERVAL,
    max_concurrent: int = 1,
    max_consecutive_failures: int = 3,
    state_file: Path | None = None,
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
) -> list[dict[str, Any]]:
    if max_concurrent < 1:
        raise ValueError("max_concurrent must be at least 1")
    tasks = load_tasks(manifest, output_dir)
    if provider is not None:
        _validate_provider(provider)
        tasks = [replace(task, provider=provider) for task in tasks]
    if model is not None:
        if not tasks:
            raise ValueError("model override requires at least one manifest row")
        tasks = [replace(task, model=model) for task in tasks]
    if provider is not None or model is not None:
        for task in tasks:
            validate_generation_task(task)
    if dry_run:
        return [
            {
                "status": "planned",
                "name": task.name,
                "output": str(task.output),
                "size": task.size,
                "prompt": task.prompt,
            }
            for task in tasks
        ]
    if validate_only:
        report = []
        for task in tasks:
            try:
                width, height = validate_image_file(task.output)
                report.append(
                    {
                        "status": "valid",
                        "name": task.name,
                        "output": str(task.output),
                        "width": width,
                        "height": height,
                    }
                )
            except GenerationError as error:
                report.append(
                    {
                        "status": "invalid",
                        "name": task.name,
                        "output": str(task.output),
                        "error": str(error),
                    }
                )
        return report

    state_file = state_file or output_dir / "_generation_state.jsonl"
    latest_logs = _latest_generation_log(state_file)
    reusable_logs = _latest_reusable_generation_log(state_file)
    consecutive_failures = 0
    pacer = RequestPacer(min_interval=min_interval)
    provider_limiters = {
        provider: threading.Semaphore(limit)
        for provider, limit in PROVIDER_CONCURRENCY_LIMITS.items()
    }
    results_by_index: dict[int, dict[str, Any]] = {}
    pending: list[tuple[int, GenerationTask]] = []
    for index, task in enumerate(tasks, 1):
        skipped = _existing_task_result(
            task,
            index=index,
            total=len(tasks),
            overwrite=overwrite,
            state_file=state_file,
            reusable_logs=reusable_logs,
        )
        if skipped is not None:
            results_by_index[index] = skipped
        else:
            pending.append((index, task))
    if not pending:
        return [results_by_index[index] for index in sorted(results_by_index)]

    task_iter = iter(pending)
    in_flight: dict[Future[tuple[dict[str, Any], dict[str, Any]]], tuple[int, GenerationTask]] = {}
    stop_scheduling = False

    def submit_next(executor: ThreadPoolExecutor) -> None:
        try:
            index, task = next(task_iter)
        except StopIteration:
            return
        future = executor.submit(
            _generate_task_result,
            task,
            index=index,
            total=len(tasks),
            timeout=timeout,
            retries=retries,
            backoff_base=backoff_base,
            backoff_max=backoff_max,
            base_url=base_url,
            pacer=pacer,
            previously_logged=latest_logs.get(task.name) is not None,
            provider_limiter=provider_limiters.get(task.provider),
        )
        in_flight[future] = (index, task)

    with ThreadPoolExecutor(max_workers=max_concurrent) as executor:
        for _ in range(max_concurrent):
            submit_next(executor)
        while in_flight:
            done, _ = wait(in_flight, return_when=FIRST_COMPLETED)
            for future in done:
                index, task = in_flight.pop(future)
                try:
                    entry, report = future.result()
                    _write_log(state_file, entry)
                    results_by_index[index] = report
                    consecutive_failures = 0
                except (GenerationError, RuntimeError, ValueError) as error:
                    consecutive_failures += 1
                    retryable = getattr(error, "retryable", False)
                    identity = image_task_identity(task)
                    entry = {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "status": "failed",
                        "name": task.name,
                        "output": str(task.output),
                        "size": task.size,
                        "retryable": retryable,
                        "error": _redact_generation_diagnostic(str(error)),
                        **identity,
                    }
                    if getattr(error, "code", None):
                        entry["error_code"] = str(error.code)
                    _write_log(state_file, entry)
                    results_by_index[index] = entry
                    print(
                        f"[{index}/{len(tasks)}] failed {task.name}: "
                        f"{_redact_generation_diagnostic(str(error))}",
                        file=sys.stderr,
                        flush=True,
                    )
                    if getattr(error, "code", None) == "quota_exhausted":
                        print(
                            "[stop] image quota exhausted; no further manifest "
                            "rows will be submitted",
                            file=sys.stderr,
                            flush=True,
                        )
                        stop_scheduling = True
                    if getattr(error, "status_code", None) == 413:
                        print(
                            "[stop] HTTP 413 rejected the body; no further "
                            "manifest rows will be replayed",
                            file=sys.stderr,
                            flush=True,
                        )
                        stop_scheduling = True
                    if retryable and consecutive_failures >= max_consecutive_failures:
                        print(
                            f"[stop] {consecutive_failures} retryable failures "
                            "in a row; rerun the same manifest after the "
                            "service recovers",
                            file=sys.stderr,
                            flush=True,
                        )
                        stop_scheduling = True
            if not stop_scheduling:
                for _ in done:
                    submit_next(executor)
    return [results_by_index[index] for index in sorted(results_by_index)]


def _add_generation_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--retries", type=int, default=MAX_CHARACTER_NETWORK_ATTEMPTS - 1)
    parser.add_argument("--timeout", type=float, default=240.0)
    parser.add_argument("--backoff-base", type=float, default=30.0)
    parser.add_argument("--backoff-max", type=float, default=120.0)
    parser.add_argument("--min-interval", type=float, default=MIN_IMAGE_REQUEST_INTERVAL)
    parser.add_argument("--max-concurrent", type=int, default=1)
    parser.add_argument("--max-consecutive-failures", type=int, default=3)
    parser.add_argument("--overwrite", action="store_true")


def _direct_generation_result(args: argparse.Namespace) -> dict[str, Any]:
    return generate_image(
        args.prompt,
        args.size,
        timeout=args.timeout,
        retries=args.retries,
        backoff_base=args.backoff_base,
        backoff_max=args.backoff_max,
        negative_prompt=args.negative_prompt,
        ref_image=args.ref_image,
        ref_images=args.ref_images,
        provider=args.provider or DEFAULT_IMAGE_PROVIDER,
        model=args.model,
        base_url=args.base_url,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate images with TeleAPI or Muse2API multi-reference mode."
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--prompt")
    source.add_argument("--manifest", type=Path)
    parser.add_argument("--size", default="1920*1080")
    parser.add_argument("--negative-prompt", default="")
    parser.add_argument("--ref-image", type=Path)
    parser.add_argument("--ref-images", nargs="+", type=Path, default=[])
    parser.add_argument(
        "--provider",
        choices=sorted(SUPPORTED_IMAGE_PROVIDERS),
        default=None,
    )
    parser.add_argument("--model")
    parser.add_argument("--base-url")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("assets/generated"))
    parser.add_argument("--state-file", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--validate-only", action="store_true")
    _add_generation_options(parser)
    args = parser.parse_args()

    try:
        if args.manifest:
            outputs = run_batch(
                args.manifest,
                args.output_dir,
                dry_run=args.dry_run,
                overwrite=args.overwrite,
                validate_only=args.validate_only,
                retries=args.retries,
                timeout=args.timeout,
                backoff_base=args.backoff_base,
                backoff_max=args.backoff_max,
                min_interval=args.min_interval,
                max_concurrent=args.max_concurrent,
                max_consecutive_failures=args.max_consecutive_failures,
                state_file=args.state_file,
                provider=args.provider,
                model=args.model,
                base_url=args.base_url,
            )
            if args.dry_run or args.validate_only:
                for item in outputs:
                    print(json.dumps(item, ensure_ascii=False))
            failed = [item for item in outputs if item["status"] in {"failed", "invalid"}]
            return 2 if failed else 0

        output = args.output or args.output_dir / "image_001.png"
        state_file = args.state_file or output.parent / "_generation_state.jsonl"
        direct_task = GenerationTask(
            "direct",
            args.prompt,
            args.size,
            output,
            negative_prompt=args.negative_prompt,
            ref_image=args.ref_image,
            ref_images=tuple(
                ([args.ref_image] if args.ref_image is not None else [])
                + list(args.ref_images)
            ),
            provider=args.provider or DEFAULT_IMAGE_PROVIDER,
            model=args.model or "",
        )
        if output.is_file() and not args.overwrite:
            if not state_file.is_file():
                width, height = validate_image_file(output)
                _write_log(state_file, _skipped_log("direct", direct_task, width, height))
                print(f"skip existing: {output} ({width}x{height})")
                return 0
            logged = _latest_generation_log(state_file).get("direct")
            if _can_reuse_image(direct_task, logged):
                width, height = validate_image_file(output)
                _write_log(state_file, _skipped_log("direct", direct_task, width, height))
                print(f"skip existing: {output} ({width}x{height})")
                return 0
            if output.is_file():
                print(f"replace existing: {output}", file=sys.stderr, flush=True)
        if args.dry_run:
            print(f"{output}\t{args.size}\t{args.prompt}")
            return 0
        result = _direct_generation_result(args)
        save_generation(result, output, requested_size=args.size)
        width, height = validate_image_file(output)
        entry = _success_entry(
                direct_task,
                width,
                height,
                int(result.get("_generation", {}).get("attempts", 1)),
                result.get("_generation", {}).get("reference"),
                result.get("_generation", {}).get("normalization"),
                result.get("_generation", {}).get("backup"),
        )
        if _latest_generation_log(state_file).get("direct") is not None:
            entry["status"] = "replaced"
        _write_log(state_file, entry)
        print(f"{output} ({width}x{height})")
        return 0
    except (GenerationError, RuntimeError, ValueError, OSError) as error:
        print(f"error: {_redact_generation_diagnostic(str(error))}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
