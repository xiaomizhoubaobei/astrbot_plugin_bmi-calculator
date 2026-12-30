"""LLMClient 单元测试（使用内存 Provider 替身，不访问网络）。"""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from typing import Any

from bmi_plugin.bmi import AIAdviceConfig, BMIInput, BMIResult, HealthCategory
from bmi_plugin.services.llm_client import (
    AIAdviceError,
    LLMClient,
    ProviderUnavailableError,
    RateLimitExceededError,
)
from bmi_plugin.services.prompts import PromptLoader, PromptLoadError


class FakeResponse:
    def __init__(self, text: str) -> None:
        self.completion_text = text


class HttpError(Exception):
    def __init__(self, status_code: int) -> None:
        super().__init__(f"http {status_code}")
        self.status_code = status_code


class FakeContext:
    def __init__(
        self,
        responses: list[Any] | None = None,
        provider_id: str = "session-provider",
    ) -> None:
        self.responses = list(responses or [])
        self.calls: list[dict[str, Any]] = []
        self.provider_calls: list[str] = []
        self._provider_id = provider_id

    async def llm_generate(
        self,
        *,
        chat_provider_id: str,
        prompt: str | None = None,
        system_prompt: str | None = None,
        **kwargs: Any,
    ) -> Any:
        self.calls.append(
            {
                "chat_provider_id": chat_provider_id,
                "prompt": prompt or "",
                "system_prompt": system_prompt or "",
                "kwargs": kwargs,
            }
        )
        item = self.responses.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    async def get_current_chat_provider_id(self, umo: str) -> str:
        self.provider_calls.append(umo)
        return self._provider_id


class SleepingRecorder:
    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)


class LLMClientTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        directory = Path(self._tmp.name)
        (directory / "system.md").write_text(
            "使用{language}回答，非医疗诊断。", encoding="utf-8"
        )
        (directory / "user.md").write_text(
            "身高{height_cm} 体重{weight_jin} BMI{bmi} 分级{category} 提示{tip}",
            encoding="utf-8",
        )
        (directory / "output.md").write_text("不超过200字", encoding="utf-8")
        self.prompts = PromptLoader(directory)
        self.bmi_input = BMIInput(height_cm=175, weight_jin=145)
        self.result = BMIResult(bmi=22.857, category=HealthCategory.NORMAL)

    def _client(
        self,
        context: FakeContext,
        *,
        enabled: bool = True,
        provider_id: str = "",
        timeout: float = 1.0,
        retries: int = 0,
        rate_limit: int = 10,
        sleep: SleepingRecorder | None = None,
        clock: Any = None,
    ) -> LLMClient:
        config = AIAdviceConfig(
            enabled=enabled,
            provider_id=provider_id,
            timeout_seconds=timeout,
            max_retries=retries,
            rate_limit_per_minute=rate_limit,
        )
        kwargs: dict[str, Any] = {"sleep": sleep or SleepingRecorder()}
        if clock is not None:
            kwargs["clock"] = clock
        return LLMClient(context, config, self.prompts, **kwargs)

    async def _advice(self, client: LLMClient) -> str:
        return await client.generate_advice(
            umo="webchat:FriendMessage:u1",
            bmi_input=self.bmi_input,
            result=self.result,
            tip="继续保持",
            locale="zh-CN",
        )

    async def test_disabled_raises_without_calling_context(self) -> None:
        context = FakeContext([FakeResponse("x")])
        client = self._client(context, enabled=False)
        with self.assertRaises(ProviderUnavailableError):
            await self._advice(client)
        self.assertEqual(context.calls, [])

    async def test_configured_provider_id_is_used(self) -> None:
        context = FakeContext([FakeResponse("  建议内容  ")])
        client = self._client(context, provider_id="picked-provider")
        self.assertEqual(await self._advice(client), "建议内容")
        self.assertEqual(context.provider_calls, [])
        call = context.calls[0]
        self.assertEqual(call["chat_provider_id"], "picked-provider")
        self.assertIn("身高175 体重145 BMI22.9 分级正常体重", call["prompt"])
        self.assertIn("不超过200字", call["prompt"])
        self.assertIn("使用简体中文回答", call["system_prompt"])

    async def test_empty_provider_id_falls_back_to_session_provider(self) -> None:
        context = FakeContext([FakeResponse("建议")], provider_id="session-p")
        client = self._client(context)
        await self._advice(client)
        self.assertEqual(context.provider_calls, ["webchat:FriendMessage:u1"])
        self.assertEqual(context.calls[0]["chat_provider_id"], "session-p")

    async def test_session_provider_error_degrades(self) -> None:
        class BrokenContext(FakeContext):
            async def get_current_chat_provider_id(self, umo: str) -> str:
                raise RuntimeError("provider not found")

        client = self._client(BrokenContext())
        with self.assertRaises(ProviderUnavailableError):
            await self._advice(client)

    async def test_timeout_retries_then_succeeds(self) -> None:
        sleep = SleepingRecorder()
        context = FakeContext([TimeoutError(), FakeResponse("重试成功")])
        client = self._client(context, retries=1, sleep=sleep)
        self.assertEqual(await self._advice(client), "重试成功")
        self.assertEqual(len(context.calls), 2)
        self.assertEqual(sleep.delays, [0.5])

    async def test_timeout_eventually_exhausts_retries(self) -> None:
        sleep = SleepingRecorder()
        context = FakeContext([TimeoutError(), TimeoutError()])
        client = self._client(context, retries=1, sleep=sleep)
        with self.assertRaises(AIAdviceError):
            await self._advice(client)
        self.assertEqual(len(context.calls), 2)
        self.assertEqual(sleep.delays, [0.5])

    async def test_rate_limit_error_retries(self) -> None:
        sleep = SleepingRecorder()
        context = FakeContext([HttpError(429), FakeResponse("ok")])
        client = self._client(context, retries=1, sleep=sleep)
        self.assertEqual(await self._advice(client), "ok")
        self.assertEqual(len(context.calls), 2)
        self.assertEqual(sleep.delays, [0.5])

    async def test_non_retryable_error_degrades_immediately(self) -> None:
        sleep = SleepingRecorder()
        context = FakeContext([ValueError("bad request"), FakeResponse("never")])
        client = self._client(context, retries=2, sleep=sleep)
        with self.assertRaises(AIAdviceError):
            await self._advice(client)
        self.assertEqual(len(context.calls), 1)
        self.assertEqual(sleep.delays, [])

    async def test_empty_response_is_not_retried(self) -> None:
        sleep = SleepingRecorder()
        context = FakeContext([FakeResponse("   "), FakeResponse("later")])
        client = self._client(context, retries=2, sleep=sleep)
        with self.assertRaises(AIAdviceError):
            await self._advice(client)
        self.assertEqual(len(context.calls), 1)
        self.assertEqual(sleep.delays, [])

    async def test_rate_limit_per_umo(self) -> None:
        context = FakeContext([FakeResponse("a"), FakeResponse("b")])
        client = self._client(context, rate_limit=1, clock=lambda: 100.0)
        await self._advice(client)
        with self.assertRaises(RateLimitExceededError):
            await self._advice(client)
        self.assertEqual(len(context.calls), 1)

    async def test_rate_limit_window_slides(self) -> None:
        now = [100.0]
        context = FakeContext([FakeResponse("a"), FakeResponse("b")])
        client = self._client(context, rate_limit=1, clock=lambda: now[0])
        await self._advice(client)
        now[0] = 161.0
        self.assertEqual(await self._advice(client), "b")
        self.assertEqual(len(context.calls), 2)

    async def test_prompt_missing_raises(self) -> None:
        context = FakeContext([FakeResponse("x")])
        config = AIAdviceConfig(enabled=True)
        client = LLMClient(context, config, PromptLoader(Path(self._tmp.name) / "none"))
        with self.assertRaises(PromptLoadError):
            await self._advice(client)

    async def test_real_asyncio_timeout(self) -> None:
        class SlowContext(FakeContext):
            async def llm_generate(self, **kwargs: Any) -> Any:
                self.calls.append(kwargs)
                await asyncio.sleep(1)

        context = SlowContext()
        client = self._client(context, timeout=0.01, retries=0)
        with self.assertRaises(AIAdviceError):
            await self._advice(client)


if __name__ == "__main__":
    unittest.main()
