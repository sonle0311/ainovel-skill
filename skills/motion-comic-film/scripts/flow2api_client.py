#!/usr/bin/env python3
"""
Production Flow2API Media Provider Adapter for ainovel-skill (motion-comic-film).

Zero external dependencies (Python 3.9+ stdlib only).
Implements the official Flow2API contract:
  - Server-side env config (FLOW2API_BASE_URL, FLOW2API_API_KEY, concurrency caps),
    with automatic secret masking in logs and startup validation.
  - Read-only GET discovery (/v1/models, /v1/models/aliases, /v1beta/models).
  - Exact registered short-model registry (image & video), strict dependent
    validation (no cross-row combinations, retired models rejected).
  - Local image -> base64 data URI conversion with MIME & byte-size validation,
    and extend://ID (data-media-id) validation for omni-1.2-flash extend/edit.
  - POST /v1/chat/completions (non-stream & chunked CRLF-safe SSE streaming with
    delta.reasoning_content progress separated from delta.content final media,
    data-media-id extraction, [DONE] verification, zero auto-retry).
  - Async Job API (POST /v1/jobs with Idempotency-Key, GET /v1/jobs/{id} polling,
    DELETE /v1/jobs/{id} cancellation with upstream caveat).
  - Client-side per-media concurrency limiter, 400ms pacing, and smart HTTP 429
    Retry-After backoff (never retrying 400/401/403/422 or credit_budget_exceeded).
  - Safe media URL parsing (never executes returned HTML; validates scheme/origin).
"""

from __future__ import annotations

import argparse
import base64
import concurrent.futures
import json
import mimetypes
import os
import random
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# Registered Model Matrix (Strictly derived from Flow2API contract snapshot)
# ---------------------------------------------------------------------------

IMAGE_ASPECTS = ("16:9", "9:16", "1:1", "4:3", "3:4")
IMAGE_SIZES = ("1K", "2K", "4K")
VIDEO_ASPECTS = ("16:9", "9:16")

RETIRED_MODELS = {
    "omni-1.1-flash": "2026-12-05",
    "veo-3.1-fast": "2026-12-05",
    "veo-3.1-quality": "2026-12-05",
}

IMAGE_MODELS: Dict[str, Dict[str, Any]] = {
    "gemini-3.0-pro-image": {
        "kind": "image",
        "aspectRatios": IMAGE_ASPECTS,
        "imageSizes": IMAGE_SIZES,
        "minRefs": 0,
        "maxRefs": None,  # unspecified in registry
        "defaults": {"aspectRatio": "16:9", "imageSize": "1K"},
    },
    "gemini-3.1-flash-image": {
        "kind": "image",
        "aspectRatios": IMAGE_ASPECTS,
        "imageSizes": IMAGE_SIZES,
        "minRefs": 0,
        "maxRefs": None,
        "defaults": {"aspectRatio": "16:9", "imageSize": "1K"},
    },
    "gemini-3.1-flash-lite-image": {
        "kind": "image",
        "aspectRatios": IMAGE_ASPECTS,
        "imageSizes": IMAGE_SIZES,
        "minRefs": 0,
        "maxRefs": None,
        "defaults": {"aspectRatio": "16:9", "imageSize": "1K"},
    },
}

# Each video model lists exact registered rows (no cross-row inference!)
VIDEO_MODELS: Dict[str, Dict[str, Any]] = {
    "veo-3.1-lite": {
        "kind": "video",
        "defaultMode": "t2v",
        "modeDefaults": {
            "t2v": {"durationSeconds": 8, "aspectRatio": "16:9", "mode": "t2v"},
            "i2v": {"durationSeconds": 4, "aspectRatio": "16:9", "mode": "i2v"},
            "r2v": {"durationSeconds": 8, "aspectRatio": "16:9", "mode": "r2v"},
        },
        "rows": [
            {"mode": "t2v", "aspectRatios": VIDEO_ASPECTS, "durations": (4, 6, 8), "minRefs": 0, "maxRefs": 0, "requiresExtendId": False},
            {"mode": "i2v", "aspectRatios": VIDEO_ASPECTS, "durations": (4, 6), "minRefs": 1, "maxRefs": 2, "requiresExtendId": False},
            {"mode": "r2v", "aspectRatios": VIDEO_ASPECTS, "durations": (8,), "minRefs": 1, "maxRefs": 3, "localMinRefs": 0, "requiresExtendId": False},
        ],
    },
    "veo-3.1-lite-lower-priority": {
        "kind": "video",
        "defaultMode": "t2v",
        "modeDefaults": {
            "t2v": {"durationSeconds": 8, "aspectRatio": "16:9", "mode": "t2v"},
            "i2v": {"durationSeconds": 4, "aspectRatio": "16:9", "mode": "i2v"},
            "r2v": {"durationSeconds": 8, "aspectRatio": "16:9", "mode": "r2v"},
        },
        "rows": [
            {"mode": "t2v", "aspectRatios": VIDEO_ASPECTS, "durations": (4, 6, 8), "minRefs": 0, "maxRefs": 0, "requiresExtendId": False},
            {"mode": "i2v", "aspectRatios": VIDEO_ASPECTS, "durations": (4, 6), "minRefs": 1, "maxRefs": 2, "requiresExtendId": False},
            {"mode": "r2v", "aspectRatios": VIDEO_ASPECTS, "durations": (8,), "minRefs": 1, "maxRefs": 3, "localMinRefs": 0, "requiresExtendId": False},
        ],
    },
    "omni-1.2-flash": {
        "kind": "video",
        "defaultMode": "auto",
        "modeDefaults": {
            "auto": {"durationSeconds": 8, "aspectRatio": "16:9", "mode": "auto"},
            "i2v": {"durationSeconds": 8, "aspectRatio": "16:9", "mode": "i2v"},
            "extend": {"durationSeconds": 8, "aspectRatio": "16:9", "mode": "extend"},
            "edit": {"durationSeconds": 8, "aspectRatio": "16:9", "mode": "edit"},
        },
        "rows": [
            {"mode": "i2v", "aspectRatios": VIDEO_ASPECTS, "durations": tuple(range(3, 11)), "minRefs": 1, "maxRefs": 2, "requiresExtendId": False},
            {"mode": "i2v", "aspectRatios": VIDEO_ASPECTS, "durations": tuple(range(11, 16)), "minRefs": 1, "maxRefs": 1, "requiresExtendId": False},
            {"mode": "auto", "aspectRatios": VIDEO_ASPECTS, "durations": tuple(range(3, 16)), "minRefs": 0, "maxRefs": 10, "requiresExtendId": False},
            {"mode": "extend", "aspectRatios": VIDEO_ASPECTS, "durations": tuple(range(3, 11)), "minRefs": 0, "maxRefs": 0, "requiresExtendId": True},
            {"mode": "edit", "aspectRatios": VIDEO_ASPECTS, "durations": tuple(range(3, 16)), "minRefs": 0, "maxRefs": 0, "requiresExtendId": True},
        ],
    },
}

ALL_MODELS: Dict[str, Dict[str, Any]] = {**IMAGE_MODELS, **VIDEO_MODELS}

ALLOWED_IMAGE_MIMES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024       # 20 MB per reference image
MAX_INLINE_DATA_URI_LEN = 30_000_000      # 30M chars safety cap on returned data URIs
IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
EXTEND_ID_RE = re.compile(r"^[A-Za-z0-9._:@/-]+$")
PLACEHOLDER_KEYS = {"", "REPLACE_WITH_SERVER_API_KEY", "YOUR_API_KEY", "changeme"}


# ---------------------------------------------------------------------------
# Exceptions & Masking
# ---------------------------------------------------------------------------

class Flow2APIError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: Optional[int] = None,
        code: Optional[str] = None,
        error_type: Optional[str] = None,
        retryable: bool = False,
        retry_after: Optional[float] = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.error_type = error_type
        self.retryable = retryable
        self.retry_after = retry_after


class Flow2APIValidationError(Flow2APIError):
    """Client-side contract validation error (never retry)."""


def mask_secret(value: str) -> str:
    if not value:
        return "<unset>"
    if value in PLACEHOLDER_KEYS:
        return "<placeholder>"
    if len(value) <= 8:
        return "***"
    return f"{value[:4]}...{value[-4:]}"


def sanitize_log_text(text: str, secret: Optional[str] = None) -> str:
    out = re.sub(r"(Bearer\s+)([^\s\"']+)", r"\1***", text, flags=re.I)
    out = re.sub(r"([?&]key=)([^&\s\"']+)", r"\1***", out, flags=re.I)
    if secret and len(secret) >= 4:
        out = out.replace(secret, "***")
    return out


# ---------------------------------------------------------------------------
# Configuration (Server-side only)
# ---------------------------------------------------------------------------

@dataclass
class Flow2APIConfig:
    base_url: str = "http://localhost:8000"
    api_key: str = ""
    max_parallel_image: int = 4
    max_parallel_video: int = 2
    pacing_ms: int = 400
    request_timeout_s: float = 3600.0
    connect_timeout_s: float = 15.0
    allowed_media_origins: Tuple[str, ...] = ()

    @classmethod
    def from_env(cls, env_file: Optional[Path] = None) -> "Flow2APIConfig":
        file_vars: Dict[str, str] = {}
        candidate = env_file or (Path.home() / ".config" / "flow2api" / "env")
        if candidate.exists():
            for raw in candidate.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                file_vars[k.strip()] = v.strip().strip("'\"")

        def get(name: str, default: str = "") -> str:
            return os.environ.get(name) or file_vars.get(name) or default

        root = get("FLOW2API_BASE_URL", "http://localhost:8000").rstrip("/")
        if root.endswith("/v1"):
            root = root[:-3].rstrip("/")
        key = get("FLOW2API_API_KEY", "")
        max_img = max(1, min(20, int(get("FLOW2API_MAX_PARALLEL_IMAGE", "4"))))
        max_vid = max(1, min(20, int(get("FLOW2API_MAX_PARALLEL_VIDEO", "2"))))
        extra_origins = tuple(
            o.strip() for o in get("FLOW2API_ALLOWED_MEDIA_ORIGINS", "").split(",") if o.strip()
        )
        return cls(
            base_url=root,
            api_key=key,
            max_parallel_image=max_img,
            max_parallel_video=max_vid,
            allowed_media_origins=extra_origins,
        )

    def validate(self, require_key: bool = True) -> List[str]:
        issues: List[str] = []
        parsed = urllib.parse.urlparse(self.base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            issues.append(f"FLOW2API_BASE_URL không hợp lệ: {self.base_url!r} (cần http:// hoặc https://)")
        if self.base_url.rstrip("/").endswith("/v1"):
            issues.append("FLOW2API_BASE_URL không được kết thúc bằng /v1 (chỉ nhập ROOT kể cả prefix proxy).")
        if require_key and (not self.api_key or self.api_key in PLACEHOLDER_KEYS):
            issues.append("FLOW2API_API_KEY chưa được cấu hình bằng key thật trên server.")
        return issues

    def url(self, route: str) -> str:
        """Join ROOT (preserving reverse-proxy prefix) with an API route."""
        return self.base_url.rstrip("/") + "/" + route.lstrip("/")

    def public_summary(self) -> Dict[str, Any]:
        """Safe non-secret summary suitable for logs or UI display."""
        return {
            "base_url": self.base_url,
            "api_key_configured": bool(self.api_key and self.api_key not in PLACEHOLDER_KEYS),
            "api_key_masked": mask_secret(self.api_key),
            "max_parallel_image": self.max_parallel_image,
            "max_parallel_video": self.max_parallel_video,
        }


# ---------------------------------------------------------------------------
# Strict Contract Validation & Payload Builder
# ---------------------------------------------------------------------------

def get_model_kind(model: str) -> str:
    if model in RETIRED_MODELS:
        raise Flow2APIValidationError(
            f"Model '{model}' đã bị Flow ngừng hỗ trợ từ {RETIRED_MODELS[model]}. "
            f"Hãy dùng 'omni-1.2-flash' hoặc 'veo-3.1-lite'."
        )
    if model in IMAGE_MODELS:
        return "image"
    if model in VIDEO_MODELS:
        return "video"
    raise Flow2APIValidationError(
        f"Model '{model}' không nằm trong danh sách dòng ngắn hợp lệ: {', '.join(ALL_MODELS.keys())}"
    )


def validate_extend_source_id(source_id: Optional[str]) -> str:
    if not source_id or not isinstance(source_id, str):
        raise Flow2APIValidationError("Chế độ extend/edit yêu cầu source media ID (data-media-id từ kết quả stream).")
    raw = source_id.strip()
    if raw.startswith("extend://"):
        raw = raw[len("extend://"):]
    if not raw or raw.startswith("REPLACE_WITH") or not EXTEND_ID_RE.match(raw.split("?", 1)[0]):
        raise Flow2APIValidationError(f"Source media ID không hợp lệ: {source_id!r}")
    return f"extend://{raw}"


def encode_image_attachment(ref: str) -> str:
    """Validate and encode a local file path or HTTPS/data image URL for OpenAI image_url."""
    if not isinstance(ref, str) or not ref.strip():
        raise Flow2APIValidationError("Đường dẫn/URL ảnh tham chiếu không được rỗng.")
    s = ref.strip()
    if s.startswith("extend://"):
        raise Flow2APIValidationError("Không truyền extend:// vào danh sách ảnh tham chiếu; hãy dùng tham số source_media_id.")
    if s.startswith("https://"):
        return s
    if s.startswith("http://"):
        return s
    if s.startswith("data:"):
        if not re.match(r"^data:image/(png|jpeg|webp|gif);base64,[A-Za-z0-9+/=\s]+$", s, re.I):
            raise Flow2APIValidationError("Data URI ảnh phải có MIME image/png|jpeg|webp|gif và base64 hợp lệ.")
        if len(s) > MAX_INLINE_DATA_URI_LEN:
            raise Flow2APIValidationError("Data URI ảnh vượt quá giới hạn kích thước cho phép.")
        return s

    p = Path(s).expanduser()
    if not p.exists() or not p.is_file():
        raise Flow2APIValidationError(f"Không tìm thấy file ảnh tham chiếu cục bộ: {s}")
    size = p.stat().st_size
    if size <= 0 or size > MAX_UPLOAD_BYTES:
        raise Flow2APIValidationError(f"Kích thước file ảnh '{p.name}' ({size} bytes) không hợp lệ (tối đa {MAX_UPLOAD_BYTES // (1024*1024)} MB).")
    mime, _ = mimetypes.guess_type(str(p))
    if mime == "image/jpg":
        mime = "image/jpeg"
    if mime not in ALLOWED_IMAGE_MIMES:
        raise Flow2APIValidationError(f"Định dạng ảnh không được hỗ trợ ({mime}): chỉ nhận PNG, JPEG, WEBP, GIF.")
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def validate_and_build_payload(
    *,
    model: str,
    prompt: str,
    aspect_ratio: Optional[str] = None,
    image_size: Optional[str] = None,
    mode: Optional[str] = None,
    duration_seconds: Optional[int] = None,
    refs: Sequence[str] = (),
    source_media_id: Optional[str] = None,
    stream: bool = False,
) -> Dict[str, Any]:
    """Validate all dependent parameters against the contract table and build OpenAI chat/completions payload."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise Flow2APIValidationError("Prompt không được để trống.")

    kind = get_model_kind(model)
    ref_list = list(refs or ())

    if kind == "image":
        spec = IMAGE_MODELS[model]
        if mode is not None or duration_seconds is not None or source_media_id:
            raise Flow2APIValidationError("Không gửi tham số video (mode/durationSeconds/source_media_id) cho model ảnh.")
        ar = aspect_ratio or spec["defaults"]["aspectRatio"]
        sz = image_size or spec["defaults"]["imageSize"]
        if ar not in spec["aspectRatios"]:
            raise Flow2APIValidationError(f"Tỉ lệ '{ar}' không hợp lệ cho {model}. Cho phép: {', '.join(spec['aspectRatios'])}")
        if sz not in spec["imageSizes"]:
            raise Flow2APIValidationError(f"Kích thước '{sz}' không hợp lệ cho {model}. Cho phép: {', '.join(spec['imageSizes'])}")

        encoded_refs = [encode_image_attachment(r) for r in ref_list]
        content: Any
        if encoded_refs:
            content = [{"type": "text", "text": prompt.strip()}] + [
                {"type": "image_url", "image_url": {"url": u}} for u in encoded_refs
            ]
        else:
            content = prompt.strip()

        return {
            "model": model,
            "messages": [{"role": "user", "content": content}],
            "stream": bool(stream),
            "generationConfig": {
                "imageConfig": {
                    "aspectRatio": str(ar),
                    "imageSize": str(sz),
                }
            },
        }

    # Video model validation (exact row matching — never infer cross-row!)
    if image_size is not None:
        raise Flow2APIValidationError("Không gửi imageSize / imageConfig cho model video.")
    spec = VIDEO_MODELS[model]
    chosen_mode = mode or spec["defaultMode"]
    if chosen_mode not in spec["modeDefaults"]:
        raise Flow2APIValidationError(
            f"Mode '{chosen_mode}' không hỗ trợ cho {model}. Cho phép: {', '.join(spec['modeDefaults'].keys())}"
        )

    defaults = spec["modeDefaults"][chosen_mode]
    ar = aspect_ratio or defaults["aspectRatio"]
    dur = defaults["durationSeconds"] if duration_seconds is None else duration_seconds
    if isinstance(dur, bool) or not isinstance(dur, int):
        raise Flow2APIValidationError("durationSeconds phải là số nguyên (integer).")

    matching_rows = [
        r for r in spec["rows"]
        if r["mode"] == chosen_mode and ar in r["aspectRatios"] and dur in r["durations"]
    ]
    if not matching_rows:
        valid_durs = sorted({d for r in spec["rows"] if r["mode"] == chosen_mode for d in r["durations"]})
        raise Flow2APIValidationError(
            f"Tổ hợp không hợp lệ cho {model} (mode={chosen_mode}, aspectRatio={ar}, durationSeconds={dur}). "
            f"Thời lượng hợp lệ cho mode '{chosen_mode}': {valid_durs}, tỉ lệ: {VIDEO_ASPECTS}."
        )

    row = matching_rows[0]
    n_refs = len(ref_list)
    if n_refs < row["minRefs"] or n_refs > row["maxRefs"]:
        raise Flow2APIValidationError(
            f"{model} mode={chosen_mode} ({dur}s) yêu cầu {row['minRefs']}–{row['maxRefs']} ảnh tham chiếu "
            f"(đang có {n_refs})."
        )

    parts: List[Dict[str, Any]] = [{"type": "text", "text": prompt.strip()}]
    if row["requiresExtendId"]:
        extend_uri = validate_extend_source_id(source_media_id)
        parts.append({"type": "image_url", "image_url": {"url": extend_uri}})
    else:
        if source_media_id:
            raise Flow2APIValidationError(f"Mode '{chosen_mode}' không nhận source_media_id (chỉ dùng cho extend/edit).")
        for r in ref_list:
            parts.append({"type": "image_url", "image_url": {"url": encode_image_attachment(r)}})

    content = parts if len(parts) > 1 else prompt.strip()
    return {
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "stream": bool(stream),
        "generationConfig": {
            "videoConfig": {
                "durationSeconds": int(dur),
                "aspectRatio": str(ar),
                "mode": str(chosen_mode),
            }
        },
    }


# ---------------------------------------------------------------------------
# Safe Media Parsing & Chunked SSE Parser
# ---------------------------------------------------------------------------

@dataclass
class ParsedMedia:
    kind: str  # "image" | "video"
    url: str
    media_id: Optional[str] = None
    raw_content: str = ""


def parse_safe_media(
    content: str,
    *,
    service_root: str,
    allowed_origins: Sequence[str] = (),
) -> ParsedMedia:
    """
    Safely parse Markdown image or HTML <video> output without executing HTML.
    Validates scheme, origin allowlist, and bounded image data URI.
    """
    if not content or not content.strip():
        raise Flow2APIError("Kết quả rỗng: không tìm thấy media cuối.")

    img_match = re.search(r"!\[[^\]]*\]\(([^\r\n)]+)\)", content)
    vid_match = re.search(r"<video\b([^>]*)>", content, flags=re.I)

    media_id: Optional[str] = None
    if vid_match:
        attrs = vid_match.group(1)
        src_m = re.search(r"\bsrc\s*=\s*(['\"])(.*?)\1", attrs, flags=re.I)
        id_m = re.search(r"\bdata-media-id\s*=\s*(['\"])(.*?)\1", attrs, flags=re.I)
        if id_m:
            media_id = id_m.group(2).strip() or None
        if not src_m:
            raise Flow2APIError("Thẻ video trả về không có thuộc tính src hợp lệ.")
        raw_url = src_m.group(2).strip()
        kind = "video"
    elif img_match:
        raw_url = img_match.group(1).strip()
        kind = "image"
    else:
        raise Flow2APIError("Không tìm thấy URL ảnh hoặc video hợp lệ trong kết quả.")

    if raw_url.lower().startswith("data:"):
        if kind != "image":
            raise Flow2APIError("Không chấp nhận data URI cho video.")
        if not re.match(r"^data:image/(png|jpeg|webp|gif);base64,[A-Za-z0-9+/=]+$", raw_url, re.I):
            raise Flow2APIError("Data URI ảnh trả về không hợp lệ.")
        if len(raw_url) > MAX_INLINE_DATA_URI_LEN:
            raise Flow2APIError("Data URI ảnh vượt quá giới hạn dung lượng an toàn.")
        return ParsedMedia(kind="image", url=raw_url, media_id=media_id, raw_content=content)

    resolved = urllib.parse.urljoin(service_root.rstrip("/") + "/", raw_url)
    parsed = urllib.parse.urlparse(resolved)
    if parsed.scheme not in ("http", "https"):
        raise Flow2APIError(f"Scheme URL không được phép: {parsed.scheme!r}")

    origin = f"{parsed.scheme}://{parsed.netloc}"
    root_p = urllib.parse.urlparse(service_root)
    approved = {f"{root_p.scheme}://{root_p.netloc}"} | set(allowed_origins)
    if origin not in approved:
        raise Flow2APIError(f"Media origin chưa được duyệt: {origin}")

    return ParsedMedia(kind=kind, url=resolved, media_id=media_id, raw_content=content)


@dataclass
class SSEResult:
    final_content: str
    progress_chunks: List[str] = field(default_factory=list)
    saw_done: bool = False


def parse_sse_chunks(
    chunks: Iterable[bytes],
    on_progress: Optional[Callable[[str], None]] = None,
) -> SSEResult:
    """
    Incremental UTF-8 + CRLF SSE parser:
      - buffers partial UTF-8 bytes and split SSE frames across network chunks
      - separates delta.reasoning_content (progress) from delta.content (final media)
      - detects HTTP 200 in-stream JSON error envelopes
      - enforces [DONE] completion and non-empty final media
    """
    decoder_buf = bytearray()
    text_buf = ""
    progress: List[str] = []
    final_parts: List[str] = []
    saw_done = False

    def handle_frame(block: str) -> None:
        nonlocal saw_done
        data_lines = [
            line[5:].lstrip(" ") if line.startswith("data: ") else line[5:]
            for line in re.split(r"\r?\n", block)
            if line.startswith("data:")
        ]
        if not data_lines:
            return
        data = "\n".join(data_lines).strip()
        if not data:
            return
        if data == "[DONE]":
            saw_done = True
            return
        event = json.loads(data)
        if isinstance(event, dict) and event.get("error"):
            err = event["error"]
            msg = err.get("message", json.dumps(err, ensure_ascii=False)) if isinstance(err, dict) else str(err)
            code = err.get("code") if isinstance(err, dict) else None
            sc = err.get("status_code") if isinstance(err, dict) else None
            ra = err.get("retry_after") if isinstance(err, dict) else None
            raise Flow2APIError(
                f"Lỗi trong SSE stream: {msg}",
                status_code=sc,
                code=code,
                retryable=(sc == 429 and code != "credit_budget_exceeded"),
                retry_after=float(ra) if ra is not None else None,
            )
        for choice in event.get("choices") or []:
            delta = choice.get("delta") or {}
            rc = delta.get("reasoning_content")
            if isinstance(rc, str) and rc:
                progress.append(rc)
                if on_progress:
                    on_progress(rc)
            c = delta.get("content")
            if isinstance(c, str) and c:
                final_parts.append(c)

    def drain(final: bool = False) -> None:
        nonlocal text_buf
        while True:
            m = re.search(r"\r?\n\r?\n", text_buf)
            if not m:
                break
            handle_frame(text_buf[: m.start()])
            text_buf = text_buf[m.end() :]
        if final and text_buf.strip():
            handle_frame(text_buf)
            text_buf = ""

    for chunk in chunks:
        if not chunk:
            continue
        decoder_buf.extend(chunk)
        # Decode largest valid UTF-8 prefix
        for cut in range(len(decoder_buf), max(-1, len(decoder_buf) - 4), -1):
            try:
                text_buf += decoder_buf[:cut].decode("utf-8")
                del decoder_buf[:cut]
                break
            except UnicodeDecodeError:
                continue
        drain(False)
        if saw_done:
            break

    if decoder_buf:
        text_buf += decoder_buf.decode("utf-8", errors="replace")
    drain(True)

    final_content = "".join(final_parts)
    if not saw_done:
        raise Flow2APIError("SSE stream kết thúc trước [DONE]; kiểm tra kết quả một phần trước khi thử lại.")
    if not final_content.strip():
        raise Flow2APIError("SSE stream hoàn tất nhưng không có nội dung media cuối.")
    return SSEResult(final_content=final_content, progress_chunks=progress, saw_done=True)


# ---------------------------------------------------------------------------
# Error Classification (No retry on 400/401/403/422 or credit_budget_exceeded)
# ---------------------------------------------------------------------------

def classify_http_error(status: int, body_text: str, retry_after_header: Optional[str] = None, secret: Optional[str] = None) -> Flow2APIError:
    safe_body = sanitize_log_text(body_text, secret)
    code: Optional[str] = None
    err_type: Optional[str] = None
    msg = safe_body
    retry_after: Optional[float] = None

    if retry_after_header:
        try:
            retry_after = float(retry_after_header)
        except ValueError:
            pass

    try:
        parsed = json.loads(safe_body)
        if isinstance(parsed, dict):
            if "detail" in parsed:
                msg = str(parsed["detail"])
            elif isinstance(parsed.get("error"), dict):
                e = parsed["error"]
                msg = str(e.get("message") or safe_body)
                code = e.get("code") or e.get("status")
                err_type = e.get("type")
                if e.get("retry_after") is not None and retry_after is None:
                    retry_after = float(e["retry_after"])
    except Exception:
        pass

    lower = msg.lower()
    if status == 401:
        return Flow2APIError(f"HTTP 401 xác thực thất bại: {msg}", status_code=401, code="unauthorized", retryable=False)
    if status == 403:
        return Flow2APIError(f"HTTP 403 không có quyền dùng model/tài nguyên: {msg}", status_code=403, code=code or "model_not_allowed", error_type=err_type or "permission_error", retryable=False)
    if status in (400, 422):
        return Flow2APIError(f"HTTP {status} lỗi dữ liệu đầu vào: {msg}", status_code=status, code=code or "validation_error", retryable=False)
    if status == 409:
        return Flow2APIError(f"HTTP 409 xung đột Idempotency-Key (cùng key nhưng body khác): {msg}", status_code=409, code="idempotency_conflict", retryable=False)
    if status == 429:
        if code == "credit_budget_exceeded":
            return Flow2APIError(
                f"HTTP 429 hết hạn mức credit tháng (credit_budget_exceeded): {msg}",
                status_code=429,
                code="credit_budget_exceeded",
                retryable=False,
                retry_after=retry_after,
            )
        return Flow2APIError(
            f"HTTP 429 giới hạn tốc độ / hàng đợi đầy ({code or 'rate_limit'}): {msg}",
            status_code=429,
            code=code or "rate_limit",
            retryable=True,
            retry_after=retry_after,
        )

    retryable_text = any(k in lower for k in ("recaptcha evaluation failed", "quota", "rate limit"))
    return Flow2APIError(
        f"HTTP {status}: {msg}",
        status_code=status,
        code=code,
        retryable=retryable_text,
        retry_after=retry_after,
    )


# ---------------------------------------------------------------------------
# HTTP Client + Concurrency Limiter + Async Job API
# ---------------------------------------------------------------------------

def _default_ssl_context() -> ssl.SSLContext:
    cafile = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE") or os.environ.get("CURL_CA_BUNDLE")
    if cafile and Path(cafile).exists():
        return ssl.create_default_context(cafile=cafile)
    return ssl.create_default_context()


class Flow2APIClient:
    def __init__(
        self,
        config: Optional[Flow2APIConfig] = None,
        opener: Optional[Callable[[urllib.request.Request, float], Any]] = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = config or Flow2APIConfig.from_env()
        self._ssl_ctx = _default_ssl_context()
        self._opener = opener or (lambda req, timeout: urllib.request.urlopen(req, timeout=timeout, context=self._ssl_ctx))
        self._sleep = sleep_fn
        self._img_sem = threading.BoundedSemaphore(self.config.max_parallel_image)
        self._vid_sem = threading.BoundedSemaphore(self.config.max_parallel_video)
        self._pace_lock = threading.Lock()
        self._last_send = 0.0

    def _headers(self, extra: Optional[Dict[str, str]] = None, gemini: bool = False) -> Dict[str, str]:
        h: Dict[str, str] = {"Accept": "application/json", "User-Agent": "ainovel-flow2api/1.0"}
        if gemini:
            h["x-goog-api-key"] = self.config.api_key
        else:
            h["Authorization"] = f"Bearer {self.config.api_key}"
        if extra:
            h.update(extra)
        return h

    def _pace(self) -> None:
        if self.config.pacing_ms <= 0:
            return
        with self._pace_lock:
            now = time.monotonic()
            gap = (self.config.pacing_ms / 1000.0) - (now - self._last_send)
            if gap > 0:
                self._sleep(gap)
            self._last_send = time.monotonic()

    def _request_json(
        self,
        method: str,
        route: str,
        *,
        body: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: Optional[float] = None,
        gemini: bool = False,
    ) -> Tuple[int, Dict[str, str], Any]:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        req_headers = self._headers(headers, gemini=gemini)
        if data is not None:
            req_headers.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(self.config.url(route), data=data, headers=req_headers, method=method)
        try:
            resp = self._opener(req, timeout or self.config.request_timeout_s)
            status = getattr(resp, "status", 200)
            resp_headers = {k.lower(): v for k, v in dict(getattr(resp, "headers", {})).items()}
            raw = resp.read().decode("utf-8", errors="replace")
            return status, resp_headers, (json.loads(raw) if raw.strip() else {})
        except urllib.error.HTTPError as e:
            body_text = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else str(e)
            ra = e.headers.get("Retry-After") if getattr(e, "headers", None) else None
            raise classify_http_error(e.code, body_text, retry_after_header=ra, secret=self.config.api_key) from e
        except urllib.error.URLError as e:
            raise Flow2APIError(f"Không kết nối được tới {self.config.base_url}: {sanitize_log_text(str(e), self.config.api_key)}") from e

    # --- Read-only GET Discovery (safe limited retry) ---
    def discover_models(self, max_retries: int = 2) -> Dict[str, Any]:
        issues = self.config.validate(require_key=True)
        if issues:
            raise Flow2APIValidationError("; ".join(issues))
        result: Dict[str, Any] = {"ok": False, "base_url": self.config.base_url, "models": [], "aliases": {}, "errors": []}
        for route, key, gemini in (
            ("/v1/models", "models", False),
            ("/v1/models/aliases", "aliases", False),
            ("/v1beta/models", "gemini_models", True),
        ):
            last_err: Optional[Exception] = None
            for attempt in range(max_retries + 1):
                try:
                    _, _, data = self._request_json("GET", route, timeout=self.config.connect_timeout_s, gemini=gemini)
                    if key == "models":
                        ids = [m.get("id") for m in data.get("data", []) if isinstance(m, dict) and m.get("id")]
                        result["models"] = ids
                        result["ok"] = True
                    else:
                        result[key] = data
                    last_err = None
                    break
                except Flow2APIError as e:
                    last_err = e
                    if e.status_code in (400, 401, 403, 422):
                        break
                    if attempt < max_retries:
                        self._sleep(0.5 * (attempt + 1))
            if last_err is not None:
                result["errors"].append({"route": route, "error": str(last_err), "status_code": getattr(last_err, "status_code", None)})
        return result

    # --- Direct Chat Completions (NEVER auto-retry to avoid double billing) ---
    def generate_chat(
        self,
        *,
        model: str,
        prompt: str,
        aspect_ratio: Optional[str] = None,
        image_size: Optional[str] = None,
        mode: Optional[str] = None,
        duration_seconds: Optional[int] = None,
        refs: Sequence[str] = (),
        source_media_id: Optional[str] = None,
        stream: bool = True,
        on_progress: Optional[Callable[[str], None]] = None,
    ) -> ParsedMedia:
        issues = self.config.validate(require_key=True)
        if issues:
            raise Flow2APIValidationError("; ".join(issues))
        payload = validate_and_build_payload(
            model=model,
            prompt=prompt,
            aspect_ratio=aspect_ratio,
            image_size=image_size,
            mode=mode,
            duration_seconds=duration_seconds,
            refs=refs,
            source_media_id=source_media_id,
            stream=stream,
        )
        kind = get_model_kind(model)
        sem = self._img_sem if kind == "image" else self._vid_sem
        with sem:
            self._pace()
            if not stream:
                _, _, data = self._request_json("POST", "/v1/chat/completions", body=payload)
                if isinstance(data, dict) and data.get("error"):
                    raise Flow2APIError(str(data["error"]))
                content = (((data.get("choices") or [{}])[0]).get("message") or {}).get("content") or ""
                return parse_safe_media(
                    content,
                    service_root=self.config.base_url,
                    allowed_origins=self.config.allowed_media_origins,
                )

            req = urllib.request.Request(
                self.config.url("/v1/chat/completions"),
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers=self._headers({"Content-Type": "application/json", "Accept": "text/event-stream"}),
                method="POST",
            )
            try:
                resp = self._opener(req, self.config.request_timeout_s)
                ctype = (dict(getattr(resp, "headers", {})).get("Content-Type") or dict(getattr(resp, "headers", {})).get("content-type") or "").lower()
                if "text/event-stream" not in ctype:
                    raise Flow2APIError(f"Kỳ vọng phản hồi SSE (text/event-stream), nhận được: {ctype or 'unknown'}")

                def iter_chunks() -> Iterable[bytes]:
                    while True:
                        buf = resp.read(4096)
                        if not buf:
                            break
                        yield buf

                sse = parse_sse_chunks(iter_chunks(), on_progress=on_progress)
                return parse_safe_media(
                    sse.final_content,
                    service_root=self.config.base_url,
                    allowed_origins=self.config.allowed_media_origins,
                )
            except urllib.error.HTTPError as e:
                body_text = e.read().decode("utf-8", errors="replace") if hasattr(e, "read") else str(e)
                ra = e.headers.get("Retry-After") if getattr(e, "headers", None) else None
                raise classify_http_error(e.code, body_text, retry_after_header=ra, secret=self.config.api_key) from e

    # --- Async Job API (Recommended for long tasks & safe idempotent retries) ---
    def submit_job(
        self,
        payload: Dict[str, Any],
        *,
        idempotency_key: Optional[str] = None,
        max_429_retries: int = 3,
    ) -> Dict[str, Any]:
        issues = self.config.validate(require_key=True)
        if issues:
            raise Flow2APIValidationError("; ".join(issues))
        idem = idempotency_key or f"ainovel-{uuid.uuid4().hex}"
        if not IDEMPOTENCY_RE.match(idem):
            raise Flow2APIValidationError(f"Idempotency-Key không hợp lệ (tối đa 128 ký tự [A-Za-z0-9._:-]): {idem!r}")

        kind = get_model_kind(payload["model"])
        sem = self._img_sem if kind == "image" else self._vid_sem
        backoffs = (5.0, 15.0, 45.0)
        with sem:
            for attempt in range(max_429_retries + 1):
                self._pace()
                try:
                    status, headers, data = self._request_json(
                        "POST",
                        "/v1/jobs",
                        body=payload,
                        headers={"Idempotency-Key": idem},
                        timeout=self.config.connect_timeout_s + 30.0,
                    )
                    if isinstance(data, dict):
                        data.setdefault("http_status", status)
                        data.setdefault("idempotent_replayed", headers.get("idempotent-replayed", "").lower() == "true")
                        if headers.get("retry-after"):
                            try:
                                data.setdefault("retry_after", float(headers["retry-after"]))
                            except ValueError:
                                pass
                    return data
                except Flow2APIError as e:
                    if not e.retryable or attempt >= max_429_retries:
                        raise
                    wait = e.retry_after if e.retry_after is not None else backoffs[min(attempt, len(backoffs) - 1)]
                    self._sleep(wait + random.uniform(0.0, 1.0))
        raise Flow2APIError("Hết lượt thử lại khi gửi job.")

    def poll_job(
        self,
        job_id: str,
        *,
        timeout_s: Optional[float] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> Dict[str, Any]:
        deadline = time.monotonic() + (timeout_s or self.config.request_timeout_s)
        while True:
            if cancel_event and cancel_event.is_set():
                return self.cancel_job(job_id)
            _, headers, data = self._request_json("GET", f"/v1/jobs/{job_id}", timeout=self.config.connect_timeout_s + 15.0)
            status = (data.get("status") or "").lower()
            if status in ("succeeded", "failed", "canceled"):
                return data
            if time.monotonic() >= deadline:
                raise Flow2APIError(f"Hết thời gian chờ job {job_id} (status={status}).")
            ra = headers.get("retry-after")
            wait = float(ra) if (ra and ra.replace(".", "", 1).isdigit()) else 3.0
            self._sleep(max(1.0, min(wait, 30.0)))

    def cancel_job(self, job_id: str) -> Dict[str, Any]:
        _, _, data = self._request_json("DELETE", f"/v1/jobs/{job_id}", timeout=self.config.connect_timeout_s + 15.0)
        if isinstance(data, dict):
            data.setdefault("status", "canceled")
            data.setdefault("upstream_caveat", "DELETE /v1/jobs/{id} ngừng chờ và giải phóng slot nhưng không thu hồi được việc Flow đã nhận.")
        return data

    def download_media_to_file(self, url_or_data: str, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if url_or_data.lower().startswith("data:"):
            header, b64 = url_or_data.split(",", 1)
            dest.write_bytes(base64.b64decode(b64))
            return dest
        resolved = urllib.parse.urljoin(self.config.base_url.rstrip("/") + "/", url_or_data)
        req = urllib.request.Request(
            resolved,
            headers={"User-Agent": "ainovel-flow2api/1.0", "Accept": "*/*"},
            method="GET",
        )
        # Send Bearer auth if downloading from the Flow2API gateway's own cache origin
        if urllib.parse.urlparse(resolved).netloc == urllib.parse.urlparse(self.config.base_url).netloc:
            req.add_header("Authorization", f"Bearer {self.config.api_key}")
        resp = self._opener(req, 120.0)
        dest.write_bytes(resp.read())
        return dest


def _extract_job_media_url(job: Dict[str, Any], service_root: str) -> Tuple[str, Optional[str]]:
    out_url = job.get("output_url")
    if isinstance(out_url, str) and out_url.strip():
        return urllib.parse.urljoin(service_root.rstrip("/") + "/", out_url.strip()), job.get("media_id")
    res = job.get("result")
    content = ""
    if isinstance(res, str):
        content = res
    elif isinstance(res, dict):
        if isinstance(res.get("output_url"), str):
            return urllib.parse.urljoin(service_root.rstrip("/") + "/", res["output_url"].strip()), res.get("media_id")
        content = (((res.get("choices") or [{}])[0]).get("message") or {}).get("content") or res.get("content") or ""
    if content:
        # Allow any HTTPS CDN URL returned by the gateway job result
        img_m = re.search(r"!\[[^\]]*\]\(([^\r\n)]+)\)", content)
        vid_m = re.search(r"<video\b([^>]*)>", content, flags=re.I)
        if vid_m:
            attrs = vid_m.group(1)
            src_m = re.search(r"\bsrc\s*=\s*(['\"])(.*?)\1", attrs, flags=re.I)
            id_m = re.search(r"\bdata-media-id\s*=\s*(['\"])(.*?)\1", attrs, flags=re.I)
            if src_m:
                return urllib.parse.urljoin(service_root.rstrip("/") + "/", src_m.group(2).strip()), (id_m.group(2).strip() if id_m else None)
        if img_m:
            return urllib.parse.urljoin(service_root.rstrip("/") + "/", img_m.group(1).strip()), None
    raise Flow2APIError(f"Job hoàn tất nhưng không tìm thấy URL media: {json.dumps(job, ensure_ascii=False)[:300]}")


def run_batch_file(
    jobs_path: Path,
    *,
    parallel: int = 4,
    dry_run: bool = False,
    force: bool = False,
    quota_log: Optional[Path] = None,
    run_tag: str = "r1",
) -> Dict[str, Any]:
    import hashlib
    cfg = Flow2APIConfig.from_env()
    cfg.max_parallel_image = max(1, min(20, parallel))
    issues = cfg.validate(require_key=not dry_run)
    if issues:
        raise Flow2APIValidationError("; ".join(issues))

    raw_lines = [ln.strip() for ln in jobs_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    items = [json.loads(ln) for ln in raw_lines]
    to_run: List[Tuple[int, Dict[str, Any], Path]] = []
    skipped = 0
    for idx, item in enumerate(items, start=1):
        out_dir = Path(item["out"])
        name = item["name"]
        ext = ".mp4" if item.get("kind") == "video" else ".jpg"
        existing = [out_dir / f"{name}{e}" for e in (".jpg", ".png", ".webp", ".mp4") if (out_dir / f"{name}{e}").exists()]
        if existing and not force:
            skipped += 1
            continue
        # Validate payload upfront
        validate_and_build_payload(
            model=item["model"],
            prompt=item["prompt"],
            aspect_ratio=item.get("aspect"),
            image_size=item.get("size") if item.get("kind", "image") == "image" else None,
            mode=item.get("mode") if item.get("kind") == "video" else None,
            duration_seconds=item.get("duration") if item.get("kind") == "video" else None,
            refs=item.get("ref") or (),
            source_media_id=item.get("source_media_id"),
            stream=False,
        )
        to_run.append((idx, item, out_dir / f"{name}{ext}"))

    if dry_run:
        summary = {"ok": True, "dry_run": True, "total": len(items), "skipped": skipped, "to_run": len(to_run)}
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return summary

    client = Flow2APIClient(cfg)
    stop_event = threading.Event()
    results_path = jobs_path.with_suffix(jobs_path.suffix + ".results.jsonl")
    log_lock = threading.Lock()
    stats = {"succeeded": 0, "failed": 0, "skipped": skipped, "stopped_early": False}

    def record_quota() -> None:
        if not quota_log or not quota_log.exists():
            return
        with log_lock:
            d = json.loads(quota_log.read_text(encoding="utf-8"))
            d["flow2api_images_succeeded"] = d.get("flow2api_images_succeeded", 0) + 1
            quota_log.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")

    def worker(entry: Tuple[int, Dict[str, Any], Path]) -> None:
        idx, item, dest = entry
        name = item["name"]
        if stop_event.is_set():
            return
        payload = validate_and_build_payload(
            model=item["model"],
            prompt=item["prompt"],
            aspect_ratio=item.get("aspect"),
            image_size=item.get("size") if item.get("kind", "image") == "image" else None,
            mode=item.get("mode") if item.get("kind") == "video" else None,
            duration_seconds=item.get("duration") if item.get("kind") == "video" else None,
            refs=item.get("ref") or (),
            source_media_id=item.get("source_media_id"),
            stream=False,
        )
        digest = hashlib.sha256(f"{run_tag}|{name}|{item['model']}|{item['prompt']}".encode("utf-8")).hexdigest()[:16]
        idem_key = re.sub(r"[^A-Za-z0-9._:-]", "_", f"ainovel-{name}-{digest}")[:120]
        t0 = time.monotonic()
        try:
            submitted = client.submit_job(payload, idempotency_key=idem_key)
            job_id = submitted.get("id") or submitted.get("job_id")
            if not job_id:
                raise Flow2APIError(f"POST /v1/jobs không trả về job id: {submitted}")
            final_job = client.poll_job(job_id)
            if (final_job.get("status") or "").lower() != "succeeded":
                raise Flow2APIError(f"Job {job_id} kết thúc với trạng thái {final_job.get('status')}: {final_job.get('error')}")
            media_url, media_id = _extract_job_media_url(final_job, cfg.base_url)
            client.download_media_to_file(media_url, dest)
            elapsed = round(time.monotonic() - t0, 1)
            with log_lock:
                stats["succeeded"] += 1
                with results_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"name": name, "status": "ok", "file": str(dest), "job_id": job_id, "media_id": media_id, "sec": elapsed}, ensure_ascii=False) + "\n")
                print(f"[OK {stats['succeeded']}/{len(to_run)}] {name} -> {dest.name} ({elapsed}s)", flush=True)
            record_quota()
        except Flow2APIError as e:
            with log_lock:
                stats["failed"] += 1
                with results_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"name": name, "status": "error", "error": str(e), "code": e.code, "status_code": e.status_code}, ensure_ascii=False) + "\n")
                print(f"[ERR] {name}: {e}", flush=True)
                if e.code in ("credit_budget_exceeded", "model_not_allowed") or e.status_code in (401, 403):
                    stats["stopped_early"] = True
                    stop_event.set()
        except Exception as e:
            with log_lock:
                stats["failed"] += 1
                with results_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"name": name, "status": "error", "error": str(e)}, ensure_ascii=False) + "\n")
                print(f"[ERR] {name}: {e}", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(9, parallel))) as pool:
        list(pool.map(worker, to_run))

    summary = {"ok": stats["failed"] == 0, **stats, "total_queued": len(to_run)}
    print(json.dumps(summary, indent=2, ensure_ascii=False), flush=True)
    return summary


# ---------------------------------------------------------------------------
# CLI Entrypoint (Read-only check, registry & batch runner)
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description="Flow2API media provider adapter for ainovel-skill")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="Validate server config & run read-only GET model discovery")
    sub.add_parser("registry", help="Print registered short model families and valid combinations")
    bp = sub.add_parser("batch", help="Run validated jobs.jsonl in parallel via /v1/jobs")
    bp.add_argument("jobs_file", help="Path to jobs.jsonl")
    bp.add_argument("--parallel", type=int, default=4, help="Concurrent workers (default 4, max 9)")
    bp.add_argument("--dry-run", action="store_true", help="Validate jobs without sending network requests")
    bp.add_argument("--force", action="store_true", help="Regenerate even if output file already exists")
    bp.add_argument("--quota-log", default=None, help="Optional image_quota_log.json to increment")
    bp.add_argument("--run-tag", default="r1", help="Optional idempotency salt when retrying previously failed jobs")
    args = ap.parse_args()

    if args.cmd == "registry":
        print(json.dumps({"image": IMAGE_MODELS, "video": VIDEO_MODELS, "retired": RETIRED_MODELS}, indent=2, ensure_ascii=False))
        return

    if args.cmd == "batch":
        run_batch_file(
            Path(args.jobs_file),
            parallel=args.parallel,
            dry_run=args.dry_run,
            force=args.force,
            quota_log=Path(args.quota_log) if args.quota_log else None,
            run_tag=args.run_tag,
        )
        return

    cfg = Flow2APIConfig.from_env()
    print(json.dumps({"config": cfg.public_summary(), "config_issues": cfg.validate(require_key=True)}, indent=2, ensure_ascii=False))
    if not cfg.validate(require_key=True):
        client = Flow2APIClient(cfg)
        print(json.dumps(client.discover_models(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
