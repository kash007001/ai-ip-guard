"""
Sensitive information redaction helpers.
Ensures subscription URLs, airport tokens, node passwords, UUIDs, API secrets,
and bearer tokens are never printed to stdout, saved to reports, or logged.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

# Known proxy URI schemes whose userinfo/body may embed passwords or UUIDs.
_PROXY_URI_RE = re.compile(
    r"\b((?:ss|ssr|vmess|vless|trojan|hysteria2|hy2|tuic|socks5|socks|http|https)://)([^\s\"'<>]+)",
    re.IGNORECASE,
)

# Common secret query params or key=value pairs.
_SECRET_QUERY_RE = re.compile(
    r"(?i)(token|secret|password|passwd|pwd|key|api_key|apikey|auth|uuid|sub|subscribe|ticket|sign|sig|access_token)=([^&\s\"'<>]+)"
)

_BEARER_RE = re.compile(r"(?i)(Bearer\s+)([A-Za-z0-9._\-~+/=]+)")

_SENSITIVE_DICT_KEYS = {
    "secret",
    "password",
    "passwd",
    "pwd",
    "token",
    "api_key",
    "apikey",
    "uuid",
    "psk",
    "private-key",
    "private_key",
    "obfs-password",
    "auth-str",
    "auth",
    "subscription_url",
    "sub_url",
    "raw_url",
    "url_raw",
    "authorization",
}

_UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)


def mask_url(url: str) -> str:
    """Redact credentials, path tokens, and sensitive query parameters from a URL."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
    except Exception:
        return "<REDACTED_URL>"

    scheme = parts.scheme.lower()
    if scheme in ("ss", "ssr", "vmess", "vless", "trojan", "hysteria2", "hy2", "tuic"):
        return f"{scheme}://<REDACTED>"

    if not scheme or not parts.netloc:
        return "<REDACTED_URL>"

    host = parts.hostname or "<host>"
    port_part = f":{parts.port}" if parts.port else ""
    netloc = f"<user>:***@{host}{port_part}" if parts.username or parts.password else f"{host}{port_part}"

    # Redact long path segments (often carry subscription tokens).
    segs = []
    for seg in parts.path.split("/"):
        if not seg:
            segs.append("")
        elif len(seg) >= 12 or re.search(r"[0-9a-fA-F]{8,}", seg):
            segs.append("***")
        else:
            segs.append(seg)
    path = "/".join(segs)

    query = ""
    if parts.query:
        query = "REDACTED"
    return urlunsplit((scheme, netloc, path, query, ""))


def redact_text(text: str) -> str:
    """Scrub sensitive tokens, proxy URIs, bearer headers, and UUIDs from text."""
    if not text:
        return text

    def _replace_uri(match: re.Match[str]) -> str:
        scheme_prefix = match.group(1)
        scheme = scheme_prefix.split("://", 1)[0].lower()
        full = match.group(0)
        if scheme in ("ss", "ssr", "vmess", "vless", "trojan", "hysteria2", "hy2", "tuic"):
            return f"{scheme}://<REDACTED>"
        # Preserve safe documentation/mirror URLs that carry no credentials or secrets.
        parts = urlsplit(full)
        has_creds = bool(parts.username or parts.password)
        has_secret_query = bool(parts.query and _SECRET_QUERY_RE.search(parts.query))
        looks_like_sub = bool(
            re.search(r"(?i)(/sub|/subscribe|/link/|/api/v1/client/subscribe)", parts.path)
        )
        if has_creds or has_secret_query or looks_like_sub:
            return mask_url(full)
        return full

    out = _PROXY_URI_RE.sub(_replace_uri, str(text))
    out = _BEARER_RE.sub(r"\1<REDACTED>", out)
    out = _SECRET_QUERY_RE.sub(r"\1=<REDACTED>", out)
    out = _UUID_RE.sub("<REDACTED_UUID>", out)
    return out


def redact_obj(obj: Any) -> Any:
    """Recursively redact sensitive fields inside dicts/lists before printing or logging."""
    if isinstance(obj, dict):
        cleaned = {}
        for k, v in obj.items():
            key_lower = str(k).lower()
            if key_lower in _SENSITIVE_DICT_KEYS and v not in ("", None, False):
                if isinstance(v, str) and "://" in v:
                    cleaned[k] = mask_url(v)
                else:
                    cleaned[k] = "<REDACTED>"
            else:
                cleaned[k] = redact_obj(v)
        return cleaned
    if isinstance(obj, list):
        return [redact_obj(x) for x in obj]
    if isinstance(obj, str):
        return redact_text(obj)
    return obj
