"""输出文案组装与随机提示语选择。"""

from __future__ import annotations

import random
from collections.abc import Sequence

from .messages import get_message
from .models import BMIResult, HealthCategory


def pick_tip(
    tips: Sequence[str] | None,
    category: HealthCategory,
    rng: random.Random | None = None,
) -> str:
    """从指定分级的配置列表随机取一条；空列表或空白项时回退为空字符串。"""
    del category  # 分类仅用于语义说明，提示语已由调用方按分类选取
    items = [
        tip.strip() for tip in (tips or []) if isinstance(tip, str) and tip.strip()
    ]
    if not items:
        return ""
    if rng is None:
        return random.choice(items)
    return rng.choice(items)


def build_result_text(
    result: BMIResult,
    tip: str,
    locale: str = "zh-CN",
    advice: str | None = None,
) -> str:
    """组装最终输出：BMI 数值 + 提示语 + 可选 AI 建议。"""
    lines = [get_message(locale, "result_line", bmi=f"{result.bmi:.1f}")]
    if tip.strip():
        lines.append(tip.strip())
    text = "\n".join(lines)
    cleaned_advice = advice.strip() if isinstance(advice, str) else ""
    if cleaned_advice:
        prefix = get_message(locale, "ai_prefix")
        text = f"{text}\n\n{prefix}\n{cleaned_advice}"
    return text
