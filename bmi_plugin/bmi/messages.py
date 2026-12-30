"""用户可见文案加载：从插件 .astrbot-plugin/i18n/*.json 读取。"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

DEFAULT_LOCALE = "zh-CN"

_I18N_DIR = Path(__file__).resolve().parents[2] / ".astrbot-plugin" / "i18n"


@lru_cache(maxsize=8)
def _load_locale_file(locale: str) -> dict[str, Any]:
    path = _I18N_DIR / f"{locale}.json"
    try:
        with path.open(encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _lookup(locale: str, key: str) -> str | None:
    messages = _load_locale_file(locale).get("messages", {})
    if not isinstance(messages, dict):
        return None
    value = messages.get(key)
    return value if isinstance(value, str) else None


def get_message(locale: str, key: str, **params: Any) -> str:
    """按 locale → zh-CN → key 的顺序查找并格式化文案。"""
    template = _lookup(locale, key)
    if template is None:
        template = _lookup(DEFAULT_LOCALE, key)
    if template is None:
        return key
    try:
        return template.format(**params)
    except (KeyError, ValueError, IndexError):
        return template
