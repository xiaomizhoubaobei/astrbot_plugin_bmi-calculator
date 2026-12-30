"""PromptLoader 热加载与错误处理测试。"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from bmi_plugin.services.prompts import PromptLoader, PromptLoadError


class PromptLoaderTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.directory = Path(self._tmp.name)
        self._write("system.md", "系统提示")
        self._write("user.md", "身高 {height_cm}")
        self._write("output.md", "输出约束")

    def _write(self, name: str, text: str, mtime: int | None = None) -> None:
        path = self.directory / name
        path.write_text(text, encoding="utf-8")
        if mtime is not None:
            os.utime(path, ns=(mtime, mtime))

    def test_load_and_cache_identity(self) -> None:
        loader = PromptLoader(self.directory)
        first = loader.load()
        second = loader.load()
        self.assertIs(first, second)
        self.assertEqual(first.system, "系统提示")

    def test_hot_reload_on_mtime_change(self) -> None:
        loader = PromptLoader(self.directory)
        first = loader.load()
        original = (self.directory / "system.md").stat().st_mtime_ns
        self._write("system.md", "新的系统提示", mtime=original + 10_000_000)
        second = loader.load()
        self.assertIsNot(first, second)
        self.assertEqual(second.system, "新的系统提示")

    def test_missing_file_raises(self) -> None:
        loader = PromptLoader(self.directory / "missing")
        with self.assertRaises(PromptLoadError):
            loader.load()

    def test_empty_file_raises(self) -> None:
        self._write("output.md", "   ")
        loader = PromptLoader(self.directory)
        with self.assertRaises(PromptLoadError):
            loader.load()

    def test_keeps_previous_cache_when_files_disappear(self) -> None:
        loader = PromptLoader(self.directory)
        first = loader.load()
        (self.directory / "system.md").unlink()
        self.assertIs(loader.load(), first)

    def test_render_replaces_known_placeholders_only(self) -> None:
        text = PromptLoader.render("A {height_cm} B {unknown}", {"height_cm": "175"})
        self.assertEqual(text, "A 175 B {unknown}")


if __name__ == "__main__":
    unittest.main()
