"""LLM 调用封装：Provider 解析、限流、超时、重试与异常映射。"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Callable
from typing import Any, Protocol

from ..bmi import AIAdviceConfig, BMIInput, BMIResult
from ..bmi.messages import get_message
from .prompts import PromptLoader

_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
_BACKOFF_BASE_SECONDS = 0.5
_WINDOW_SECONDS = 60.0


class AIAdviceError(Exception):
    """AI 建议生成失败的基类。"""


class ProviderUnavailableError(AIAdviceError):
    """未配置可用 Provider 或相关接口不可用。"""


class RateLimitExceededError(AIAdviceError):
    """当前会话触发限流。"""


class LLMContext(Protocol):
    """LLMClient 所需的最小 Context 接口，便于单元测试替身。"""

    async def llm_generate(
        self,
        *,
        chat_provider_id: str,
        prompt: str | None = None,
        system_prompt: str | None = None,
        **kwargs: Any,
    ) -> Any:
        """调用 AstrBot 文本生成接口。"""
        ...

    async def get_current_chat_provider_id(self, umo: str) -> str:
        """返回当前会话默认聊天 Provider ID。"""
        ...


class LLMClient:
    """通过 AstrBot 内置 LLM Provider 生成健康建议。"""

    def __init__(
        self,
        context: LLMContext,
        config: AIAdviceConfig,
        prompts: PromptLoader,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Any] = asyncio.sleep,
    ) -> None:
        self._context = context
        self._config = config
        self._prompts = prompts
        self._clock = clock
        self._sleep = sleep
        self._requests: dict[str, deque[float]] = {}

    async def generate_advice(
        self,
        *,
        umo: str,
        bmi_input: BMIInput,
        result: BMIResult,
        tip: str,
        locale: str = "zh-CN",
    ) -> str:
        """生成建议文本；失败时抛出 AIAdviceError 及其子类。"""
        if not self._config.enabled:
            raise ProviderUnavailableError("AI advice disabled")

        provider_id = await self._resolve_provider_id(umo)
        self._check_rate_limit(umo)

        bundle = self._prompts.load()
        values = {
            "height_cm": f"{bmi_input.height_cm:g}",
            "weight_jin": f"{bmi_input.weight_jin:g}",
            "bmi": f"{result.bmi:.1f}",
            "category": get_message(locale, f"category_{result.category.value}"),
            "tip": tip,
            "language": get_message(locale, "language_name"),
        }
        user_prompt = (
            PromptLoader.render(bundle.user, values)
            + "\n\n"
            + (PromptLoader.render(bundle.output, values))
        )
        system_prompt = PromptLoader.render(bundle.system, values)
        return await self._request_with_retry(
            provider_id=provider_id,
            prompt=user_prompt,
            system_prompt=system_prompt,
        )

    async def _resolve_provider_id(self, umo: str) -> str:
        if self._config.provider_id:
            return self._config.provider_id
        try:
            provider_id = await self._context.get_current_chat_provider_id(umo=umo)
        except Exception as exc:
            raise ProviderUnavailableError(f"无法获取当前会话 Provider: {exc}") from exc
        if not provider_id:
            raise ProviderUnavailableError("当前会话未配置 Provider")
        return provider_id

    def _check_rate_limit(self, umo: str) -> None:
        limit = self._config.rate_limit_per_minute
        if limit <= 0:
            return
        now = self._clock()
        window = self._requests.setdefault(umo, deque())
        while window and now - window[0] >= _WINDOW_SECONDS:
            window.popleft()
        if len(window) >= limit:
            raise RateLimitExceededError("AI advice rate limit exceeded")
        window.append(now)

    async def _request_with_retry(
        self,
        *,
        provider_id: str,
        prompt: str,
        system_prompt: str,
    ) -> str:
        max_attempts = self._config.max_retries + 1
        last_error: AIAdviceError | None = None
        for attempt in range(max_attempts):
            try:
                response = await asyncio.wait_for(
                    self._context.llm_generate(
                        chat_provider_id=provider_id,
                        prompt=prompt,
                        system_prompt=system_prompt,
                    ),
                    timeout=self._config.timeout_seconds,
                )
                text = getattr(response, "completion_text", None)
                if not isinstance(text, str) or not text.strip():
                    raise AIAdviceError("模型返回空内容")
                return text.strip()
            except asyncio.CancelledError:
                raise
            except TimeoutError:
                last_error = AIAdviceError("AI 请求超时")
                retryable = True
            except Exception as exc:
                last_error = (
                    exc
                    if isinstance(exc, AIAdviceError)
                    else AIAdviceError(f"AI 请求失败: {exc}")
                )
                retryable = _is_retryable(exc)
            if not retryable or attempt >= max_attempts - 1:
                raise last_error
            await self._sleep(_BACKOFF_BASE_SECONDS * (2**attempt))
        raise last_error or AIAdviceError("AI 请求失败")


def _is_retryable(exc: BaseException) -> bool:
    status = getattr(exc, "status_code", None)
    if status is None:
        response = getattr(exc, "response", None)
        status = getattr(response, "status_code", None)
    return isinstance(status, int) and status in _RETRYABLE_STATUS_CODES
