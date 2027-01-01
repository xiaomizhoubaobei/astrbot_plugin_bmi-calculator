"""Agent 工具：向 AstrBot 注册确定性 BMI 计算能力。"""

from __future__ import annotations

from typing import Any

from astrbot.api import FunctionTool, ToolExecResult
from astrbot.api.agents import AstrAgentContext, ContextWrapper
from pydantic import Field
from pydantic.dataclasses import dataclass

from ..bmi import BMIInput, BMIInputError, calculate_bmi
from ..bmi.messages import get_message


@dataclass
class BMICalculatorTool(FunctionTool[AstrAgentContext]):
    """计算 BMI 并分级，仅返回确定性结果，不调用 LLM。"""

    name: str = "calculate_bmi"
    description: str = (
        "根据身高（cm）和体重（斤）计算 BMI，并按中国成人标准分级。"
        "当用户提供身高体重、询问 BMI 或需要基于 BMI 给出健康建议时调用。"
    )
    parameters: dict[str, Any] = Field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "height_cm": {
                    "type": "number",
                    "description": "身高（厘米），正数，不超过 300",
                },
                "weight_jin": {
                    "type": "number",
                    "description": "体重（斤），正数，不超过 1200",
                },
            },
            "required": ["height_cm", "weight_jin"],
        }
    )

    async def call(
        self, context: ContextWrapper[AstrAgentContext], **kwargs: Any
    ) -> ToolExecResult:
        """处理 Agent 工具调用，返回确定性 BMI 文案。"""
        del context
        try:
            height_cm = float(kwargs["height_cm"])
            weight_jin = float(kwargs["weight_jin"])
        except (KeyError, TypeError, ValueError):
            return get_message("zh-CN", "tool_invalid_args")
        try:
            result = calculate_bmi(BMIInput(height_cm=height_cm, weight_jin=weight_jin))
        except BMIInputError as exc:
            return get_message("zh-CN", exc.message_key)
        category_label = get_message("zh-CN", f"category_{result.category.value}")
        return get_message(
            "zh-CN",
            "tool_result",
            bmi=f"{result.bmi:.1f}",
            category=category_label,
        )
