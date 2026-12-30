"""AstrBot BMI 计算器插件入口。"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path

from astrbot.api import AstrBotConfig
from astrbot.api.event import AstrMessageEvent, MessageEventResult, filter
from astrbot.api.star import Context, Star

from .bmi_plugin.bmi import (
    AIAdviceConfig,
    BMIInputError,
    build_result_text,
    calculate_bmi,
    parse_input,
    pick_tip,
)
from .bmi_plugin.bmi.messages import get_message
from .bmi_plugin.services import (
    AIAdviceError,
    LLMClient,
    PromptLoader,
    PromptLoadError,
)
from .bmi_plugin.tools import BMICalculatorTool

_PROMPT_DIR = Path(__file__).resolve().parent / "prompts"


class BMICalculatorPlugin(Star):
    """BMI 计算器：/bmi <身高cm> <体重斤>（别名 bmi-calculator）。

    计算 BMI 与健康分级，输出可配置的提示语；可选追加 AI 健康建议，
    并向 Agent 注册 calculate_bmi 工具。
    """

    def __init__(self, context: Context, config: AstrBotConfig) -> None:
        super().__init__(context, config)
        self.config = config
        self._prompts = PromptLoader(_PROMPT_DIR)
        self._llm = LLMClient(
            context,
            AIAdviceConfig.from_mapping(config),
            self._prompts,
        )
        self.context.add_llm_tools(BMICalculatorTool())

    @filter.command("bmi", alias={"bmi-calculator"})
    async def bmi(
        self,
        event: AstrMessageEvent,
        height: str = "",
        weight: str = "",
    ) -> AsyncGenerator[MessageEventResult, None]:
        """计算 BMI 与健康分级。用法：/bmi <身高cm> <体重斤>，例：/bmi 175 145"""
        umo = event.unified_msg_origin
        locale = await self.context.get_locale(umo)
        try:
            bmi_input = parse_input(height, weight)
            result = calculate_bmi(bmi_input)
        except BMIInputError as exc:
            yield event.plain_result(get_message(locale, exc.message_key))
            return

        raw_tips = self.config.get(result.category.value, [])
        tip = pick_tip(raw_tips if isinstance(raw_tips, list) else [], result.category)
        advice: str | None = None
        ai_config = AIAdviceConfig.from_mapping(self.config)
        if ai_config.enabled:
            try:
                advice = await self._llm.generate_advice(
                    umo=umo,
                    bmi_input=bmi_input,
                    result=result,
                    tip=tip,
                    locale=locale,
                )
            except (AIAdviceError, PromptLoadError) as exc:
                self.logger.warning("AI 健康建议生成失败，已降级为规则输出: %s", exc)

        yield event.plain_result(
            build_result_text(result, tip, locale=locale, advice=advice)
        )

    async def terminate(self) -> None:
        """插件卸载时的清理逻辑：目前无需要释放的资源。"""
