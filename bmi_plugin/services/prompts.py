"""Prompt 文件加载与热加载（基于 mtime 缓存）。"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

_PROMPT_FILES = ("system.md", "user.md", "output.md")


class PromptLoadError(RuntimeError):
    """Prompt 文件缺失、为空或无法读取。"""


@dataclass(frozen=True, slots=True)
class PromptBundle:
    """system / user / output 三段 Prompt。"""

    system: str
    user: str
    output: str


class PromptLoader:
    """读取 prompt 目录；文件 mtime 变化时自动重新加载。"""

    def __init__(self, directory: Path) -> None:
        self._directory = Path(directory)
        self._cache: PromptBundle | None = None
        self._stamp: tuple[int, ...] | None = None

    @property
    def directory(self) -> Path:
        """返回 Prompt 目录。"""
        return self._directory

    def load(self) -> PromptBundle:
        """返回当前 Prompt；文件损坏时保留上一次成功加载的缓存。"""
        paths = [self._directory / name for name in _PROMPT_FILES]
        try:
            stamp = tuple(path.stat().st_mtime_ns for path in paths)
        except OSError as exc:
            if self._cache is not None:
                logger.warning("Prompt 文件不可访问，沿用缓存: %s", exc)
                return self._cache
            raise PromptLoadError(f"Prompt 文件缺失: {exc}") from exc
        if self._cache is not None and stamp == self._stamp:
            return self._cache

        texts: list[str] = []
        for path in paths:
            try:
                text = path.read_text(encoding="utf-8").strip()
            except OSError as exc:
                raise PromptLoadError(f"无法读取 Prompt 文件 {path}: {exc}") from exc
            if not text:
                raise PromptLoadError(f"Prompt 文件为空: {path}")
            texts.append(text)

        bundle = PromptBundle(system=texts[0], user=texts[1], output=texts[2])
        self._cache = bundle
        self._stamp = stamp
        return bundle

    @staticmethod
    def render(template: str, values: Mapping[str, str]) -> str:
        """显式占位符替换，避免 str.format 解析花括号。"""
        rendered = template
        for key, value in values.items():
            rendered = rendered.replace("{" + key + "}", value)
        return rendered
