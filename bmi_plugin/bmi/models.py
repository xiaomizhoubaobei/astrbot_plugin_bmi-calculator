"""BMI 领域模型：输入、结果、健康分级与配置值对象。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class HealthCategory(StrEnum):
    """中国成人 BMI 健康分级（键名同时作为提示语配置键）。"""

    UNDERWEIGHT = "underweight"
    NORMAL = "normal"
    OVERWEIGHT = "overweight"
    MODERATELY_OBESE = "moderately_obese"
    SEVERELY_OBESE = "severely_obese"
    VERY_SEVERELY_OBESE = "very_severely_obese"


# 半开区间 [lower, upper)，阈值沿用原插件 18.5 / 25 / 30 / 35 / 40。
BMI_THRESHOLDS: tuple[tuple[float, float, HealthCategory], ...] = (
    (float("-inf"), 18.5, HealthCategory.UNDERWEIGHT),
    (18.5, 25.0, HealthCategory.NORMAL),
    (25.0, 30.0, HealthCategory.OVERWEIGHT),
    (30.0, 35.0, HealthCategory.MODERATELY_OBESE),
    (35.0, 40.0, HealthCategory.SEVERELY_OBESE),
    (40.0, float("inf"), HealthCategory.VERY_SEVERELY_OBESE),
)


@dataclass(frozen=True, slots=True)
class BMIInput:
    """用户输入：身高（厘米）、体重（斤）。"""

    height_cm: float
    weight_jin: float


@dataclass(frozen=True, slots=True)
class BMIResult:
    """确定性计算结果。"""

    bmi: float
    category: HealthCategory


@dataclass(frozen=True, slots=True)
class AIAdviceConfig:
    """AI 健康建议配置，由插件 AstrBotConfig 映射得到。"""

    enabled: bool = False
    provider_id: str = ""
    timeout_seconds: float = 15.0
    max_retries: int = 2
    rate_limit_per_minute: int = 10

    @classmethod
    def from_mapping(cls, config: Mapping[str, Any]) -> AIAdviceConfig:
        """从原始配置安全读取各项，类型异常时回退默认值。"""
        enabled = bool(config.get("enable_ai_advice", False))
        raw_provider = config.get("ai_provider_id", "")
        provider_id = raw_provider.strip() if isinstance(raw_provider, str) else ""
        timeout = _as_float(config.get("ai_timeout_seconds"), 15.0)
        max_retries = _as_int(config.get("ai_max_retries"), 2)
        rate_limit = _as_int(config.get("ai_rate_limit_per_minute"), 10)
        return cls(
            enabled=enabled,
            provider_id=provider_id,
            timeout_seconds=max(timeout, 0.1),
            max_retries=max(max_retries, 0),
            rate_limit_per_minute=max(rate_limit, 0),
        )


def _as_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
