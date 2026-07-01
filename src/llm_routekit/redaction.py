from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


REDACTED = "[REDACTED]"

_KEY_FIELD_RE = re.compile(
    r'(?i)(api[_-]?key|access[_-]?token|auth[_-]?token|authorization|x-api-key|key|token)'
)
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}")
_ASSIGNMENT_RE = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|auth[_-]?token|token|key)\s*[:=]\s*['\"]?[^'\"\s,&}]+"
)
_HOME_PATH_RE = re.compile("/" + "Users" + r"/[^/\s]+/[^\s'\"]*")


def redact_url(value: str) -> str:
    try:
        split = urlsplit(value)
    except ValueError:
        return value
    if not split.scheme or not split.netloc:
        return value
    pairs = []
    changed = False
    for key, item in parse_qsl(split.query, keep_blank_values=True):
        if _KEY_FIELD_RE.search(key):
            pairs.append((key, REDACTED))
            changed = True
        else:
            pairs.append((key, item))
    if not changed:
        return value
    return urlunsplit((split.scheme, split.netloc, split.path, urlencode(pairs), split.fragment))


def redact(value: Any) -> str:
    text = str(value)
    text = _BEARER_RE.sub(f"Bearer {REDACTED}", text)
    text = _ASSIGNMENT_RE.sub(lambda m: f"{m.group(1)}={REDACTED}", text)
    text = _HOME_PATH_RE.sub("[LOCAL_PATH]", text)
    for match in re.findall(r"https?://[^\s'\"<>]+", text):
        text = text.replace(match, redact_url(match))
    return text


def redact_mapping(mapping: dict[str, Any]) -> dict[str, Any]:
    safe: dict[str, Any] = {}
    for key, value in mapping.items():
        if _KEY_FIELD_RE.search(key):
            safe[key] = REDACTED
        elif isinstance(value, dict):
            safe[key] = redact_mapping(value)
        elif isinstance(value, list):
            safe[key] = [redact(item) if not isinstance(item, dict) else redact_mapping(item) for item in value]
        else:
            safe[key] = redact(value)
    return safe
