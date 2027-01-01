"""真实 AstrBot 运行态集成测试：插件装载、命令处理、工具注册与 LLM 联动。"""

# AstrBot 为可选集成依赖，缺失时整个测试类跳过；声明该守卫导致的未绑定告警关闭。
# pyright: reportPossiblyUnboundVariable=false
# FakeProvider/FakeProviderManager 定义在测试类内部，pylint 会误判为使用前未绑定。
# pylint: disable=possibly-used-before-assignment

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

try:
    from astrbot.core import resource_settings
    from astrbot.core.config.astrbot_config import AstrBotConfig
    from astrbot.core.db.sqlite import SQLiteDatabase
    from astrbot.core.platform.astr_message_event import AstrMessageEvent
    from astrbot.core.platform.astrbot_message import AstrBotMessage, MessageMember
    from astrbot.core.platform.message_type import MessageType
    from astrbot.core.platform.platform_metadata import PlatformMetadata
    from astrbot.core.provider.entities import LLMResponse, ProviderMeta
    from astrbot.core.provider.func_tool_manager import FunctionToolManager
    from astrbot.core.provider.provider import Provider
    from astrbot.core.star import command_management
    from astrbot.core.star import star_manager as star_manager_module
    from astrbot.core.star.context import Context
    from astrbot.core.star.star import star_map, star_registry
    from astrbot.core.star.star_handler import star_handlers_registry
    from astrbot.core.star.star_manager import PluginManager
    from astrbot.core.utils import plugin_kv_store
    from astrbot.core.utils.pip_installer import PipInstaller
    from astrbot.core.utils.shared_preferences import SharedPreferences

    HAS_ASTRBOT = True
except ImportError:
    HAS_ASTRBOT = False

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_NAME = "astrbot_plugin_bmi_calculator"
MODULE_PATH = f"data.plugins.{PLUGIN_NAME}.main"


@unittest.skipUnless(
    HAS_ASTRBOT and importlib.util.find_spec("pydantic") is not None,
    "需要安装 AstrBot 及其运行依赖（在 AstrBot 仓库环境中运行）",
)
class AstrBotIntegrationTest(unittest.IsolatedAsyncioTestCase):
    """通过真实 PluginManager 装载插件，走真实 Context/Provider/事件路径。"""

    async def asyncSetUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="astrbot-bmi-int-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.plugin_dir = self.tmp / "data" / "plugins" / PLUGIN_NAME
        shutil.copytree(
            PLUGIN_ROOT,
            self.plugin_dir,
            ignore=shutil.ignore_patterns(
                "AstrBot",
                "astrbot",
                ".git",
                ".claude",
                ".venv",
                "__pycache__",
                "tests",
            ),
        )
        (self.tmp / "data" / "__init__.py").write_text("")
        (self.tmp / "data" / "plugins" / "__init__.py").write_text("")
        (self.tmp / "data" / "config").mkdir(parents=True, exist_ok=True)

        self._old_sys_path = list(sys.path)
        self._old_env = os.environ.get("ASTRBOT_ROOT")
        sys.path.insert(0, str(self.tmp))
        os.environ["ASTRBOT_ROOT"] = str(self.tmp)
        self.addCleanup(self._restore_path_env)

        self._old_globals = {
            (star_manager_module, "sp"): star_manager_module.sp,
            (star_manager_module, "db_helper"): star_manager_module.db_helper,
            (star_manager_module, "get_astrbot_plugin_path"): (
                star_manager_module.get_astrbot_plugin_path
            ),
            (star_manager_module, "get_astrbot_system_tmp_path"): (
                star_manager_module.get_astrbot_system_tmp_path
            ),
            (resource_settings, "sp"): resource_settings.sp,
            (command_management, "db_helper"): command_management.db_helper,
            (plugin_kv_store, "sp"): plugin_kv_store.sp,
        }
        self.addCleanup(self._restore_globals)

        self.db = SQLiteDatabase(str(self.tmp / "preferences.db"))
        await self.db.initialize()
        self.sp = SharedPreferences(self.db, json_storage_path=self.tmp / "old.json")
        star_manager_module.sp = self.sp
        resource_settings.sp = self.sp
        command_management.db_helper = self.db
        star_manager_module.db_helper = self.db
        plugin_kv_store.sp = self.sp
        star_manager_module.get_astrbot_plugin_path = lambda: str(
            self.tmp / "data" / "plugins"
        )
        star_manager_module.get_astrbot_system_tmp_path = lambda: str(
            self.tmp / "system"
        )
        star_handlers_registry.clear()
        star_map.clear()
        star_registry.clear()

        self.provider = FakeProvider()
        self.provider_manager = FakeProviderManager(self.provider)
        base_config = AstrBotConfig(
            str(self.tmp / "data" / "config" / "base_config.json"),
            default_config={"locale": "zh-CN"},
        )
        self.context = Context(
            asyncio.Queue(),  # type: ignore[arg-type]
            base_config,
            None,  # type: ignore[arg-type]
            self.provider_manager,  # type: ignore[arg-type]
            SimpleNamespace(),  # type: ignore[arg-type]
            SimpleNamespace(),  # type: ignore[arg-type]
            SimpleNamespace(),  # type: ignore[arg-type]
            SimpleNamespace(),  # type: ignore[arg-type]
            SimpleNamespace(get_conf=lambda _umo: base_config),  # type: ignore[arg-type]
            SimpleNamespace(),  # type: ignore[arg-type]
            SimpleNamespace(),  # type: ignore[arg-type]
            {},
        )
        self.pm = PluginManager(self.context, base_config, PipInstaller(""))
        self.pm.plugin_store_path = str(self.tmp / "data" / "plugins")
        self.pm.plugin_config_path = str(self.tmp / "data" / "config")
        self.pm.reserved_plugin_path = str(self.tmp / "reserved")

        loaded, error = await self.pm.load(specified_dir_name=PLUGIN_NAME)
        self.assertTrue(loaded, f"插件装载失败: {error}")
        self.meta = star_map[MODULE_PATH]
        self.plugin = self.meta.star_cls
        self.bmi_handler = next(
            handler
            for handler in star_handlers_registry
            if handler.handler_module_path == MODULE_PATH
            and handler.handler_name == "bmi"
        )

    async def asyncTearDown(self) -> None:
        del self.bmi_handler
        meta = getattr(self, "meta", None)
        if meta is not None:
            try:
                await self.pm._terminate_plugin(meta)
            except Exception:
                pass
        star_handlers_registry.clear()
        star_map.clear()
        star_registry.clear()
        for name in [
            m for m in sys.modules if m.startswith(f"data.plugins.{PLUGIN_NAME}")
        ]:
            sys.modules.pop(name, None)
        for name in ("data.plugins", "data"):
            sys.modules.pop(name, None)
        await self.sp.close()
        await self.db.engine.dispose()

    def _restore_path_env(self) -> None:
        sys.path[:] = self._old_sys_path
        if self._old_env is None:
            os.environ.pop("ASTRBOT_ROOT", None)
        else:
            os.environ["ASTRBOT_ROOT"] = self._old_env

    def _restore_globals(self) -> None:
        for (module, name), value in self._old_globals.items():
            setattr(module, name, value)

    def _make_event(self) -> AstrMessageEvent:
        message = AstrBotMessage()
        message.type = MessageType.FRIEND_MESSAGE
        message.self_id = "bot"
        message.session_id = "integration-session"
        message.message_id = "msg-1"
        message.sender = MessageMember(user_id="user-1", nickname="tester")
        message.message = []
        message.message_str = "/bmi 175 145"
        return AstrMessageEvent(
            message.message_str,
            message,
            PlatformMetadata("test", "", "test"),
            "integration-session",
        )

    async def _invoke_bmi(self, *args: str) -> str:
        event = self._make_event()
        outputs: list[str] = []
        async for result in self.bmi_handler.handler(event, *args):
            outputs.append(result.get_plain_text())
        return "\n".join(outputs)

    async def _reconfigure(self, **updates: Any) -> None:
        config_path = self.tmp / "data" / "config" / f"{PLUGIN_NAME}_config.json"
        saved = json.loads(config_path.read_text(encoding="utf-8-sig"))
        saved.update(updates)
        config_path.write_text(
            json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        loaded, error = await self.pm.reload(PLUGIN_NAME)
        self.assertTrue(loaded, f"插件重载失败: {error}")
        self.meta = star_map[MODULE_PATH]
        self.plugin = self.meta.star_cls
        self.bmi_handler = next(
            handler
            for handler in star_handlers_registry
            if handler.handler_module_path == MODULE_PATH
            and handler.handler_name == "bmi"
        )

    async def test_load_metadata_schema_and_tool_registration(self) -> None:
        self.assertEqual(self.meta.name, PLUGIN_NAME)
        self.assertEqual(self.meta.version, "v1.0.0")
        config = self.meta.config
        self.assertIsNotNone(config)
        assert isinstance(config, dict)
        self.assertEqual(config["enable_ai_advice"], False)
        self.assertEqual(config["ai_provider_id"], "")
        self.assertTrue(config["normal"])
        config_path = self.tmp / "data" / "config" / f"{PLUGIN_NAME}_config.json"
        self.assertTrue(config_path.is_file())
        saved = json.loads(config_path.read_text(encoding="utf-8-sig"))
        self.assertEqual(saved["enable_ai_advice"], False)

        tool_names = [
            tool.name for tool in self.context.provider_manager.llm_tools.func_list
        ]
        self.assertEqual(tool_names, ["calculate_bmi"])

    async def test_rule_command_and_validation_messages(self) -> None:
        result = await self._invoke_bmi("175", "145")
        self.assertIn("您的BMI指数为23.7。", result)
        self.assertNotIn("AI 健康建议：", result)

        missing = await self._invoke_bmi()
        self.assertEqual(
            missing,
            "请输入正确的身高（cm）和体重（斤），如：bmi 175 145。",
        )
        not_number = await self._invoke_bmi("abc", "145")
        self.assertEqual(
            not_number,
            "身高（cm）和体重（斤）应该输入数字，如：bmi 175 145。",
        )

    async def test_ai_advice_uses_session_provider_and_degrades_on_failure(
        self,
    ) -> None:
        await self._reconfigure(enable_ai_advice=True, ai_provider_id="")

        result = await self._invoke_bmi("175", "145")
        self.assertIn("您的BMI指数为23.7。", result)
        self.assertIn("AI 健康建议：\n建议：保持规律作息与均衡饮食。", result)
        self.assertEqual(
            self.provider_manager.using_calls[0][1],
            self._make_event().unified_msg_origin,
        )
        self.assertEqual(self.provider_manager.generated_ids, ["fake-session-provider"])
        self.assertEqual(len(self.provider.calls), 1)
        call = self.provider.calls[0]
        self.assertIn("身高：175 cm", call["prompt"])
        self.assertIn("体重：145 斤", call["prompt"])
        self.assertIn("BMI：23.7", call["prompt"])
        self.assertIn("健康分级：正常体重", call["prompt"])
        self.assertIn("不超过 200 字", call["prompt"])
        self.assertIn("请使用简体中文回答", call["system_prompt"])

        await self._reconfigure(ai_provider_id="explicit-provider")
        self.provider.response_text = "建议：多喝水。"
        result = await self._invoke_bmi("175", "145")
        self.assertIn("建议：多喝水。", result)
        self.assertEqual(self.provider_manager.generated_ids[-1], "explicit-provider")

        self.provider.raise_error = True
        result = await self._invoke_bmi("175", "145")
        self.assertIn("您的BMI指数为23.7。", result)
        self.assertNotIn("AI 健康建议：", result)

    async def test_tool_execution_returns_deterministic_bmi(self) -> None:
        tool_names = [
            tool.name for tool in self.context.provider_manager.llm_tools.func_list
        ]
        self.assertEqual(tool_names, ["calculate_bmi"])
        tool = self.context.provider_manager.llm_tools.func_list[0]
        result = await tool.call(None, height_cm=175, weight_jin=145)  # type: ignore[arg-type]
        self.assertEqual(result, "BMI：23.7，分级：正常体重。")
        invalid = await tool.call(None, height_cm="bad", weight_jin=145)  # type: ignore[arg-type]
        self.assertEqual(invalid, "参数 height_cm 和 weight_jin 必须为数字。")


if HAS_ASTRBOT:

    class FakeProvider(Provider):
        """最小可用的真实 Provider 子类，记录 Context.llm_generate 的调用。"""

        def __init__(self) -> None:
            super().__init__(
                {
                    "id": "fake-session-provider",
                    "type": "openai_chat_completion",
                    "key": ["test-key"],
                    "model": "fake-model",
                },
                {},
            )
            self.calls: list[dict[str, Any]] = []
            self.response_text = "建议：保持规律作息与均衡饮食。"
            self.raise_error = False

        def meta(self) -> ProviderMeta:
            return ProviderMeta(
                id="fake-session-provider",
                model="fake-model",
                type="openai_chat_completion",
            )

        def get_current_key(self) -> str:
            return "test-key"

        def set_key(self, key: str) -> None:
            self.provider_config["key"] = [key]

        async def get_models(self) -> list[str]:
            return ["fake-model"]

        async def text_chat(self, *args: Any, **kwargs: Any) -> LLMResponse:
            self.calls.append(kwargs)
            if self.raise_error:
                raise RuntimeError("fake provider failure")
            return LLMResponse(role="assistant", completion_text=self.response_text)

    class FakeProviderManager:
        """仅实现插件实际用到的 ProviderManager 接口。"""

        def __init__(self, provider: FakeProvider | None) -> None:
            self.llm_tools = FunctionToolManager()
            self.provider = provider
            self.generated_ids: list[str] = []
            self.using_calls: list[tuple[Any, str | None]] = []

        async def get_provider_by_id(self, provider_id: str) -> Provider | None:
            self.generated_ids.append(provider_id)
            return self.provider

        async def get_using_provider_async(
            self, provider_type: Any, umo: str | None = None
        ) -> Provider | None:
            self.using_calls.append((provider_type, umo))
            return self.provider


if __name__ == "__main__":
    unittest.main()
