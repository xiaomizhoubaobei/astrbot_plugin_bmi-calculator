"""BMI 纯计算与输入校验（不依赖 AstrBot）。"""

from __future__ import annotations

import math
import re

from .models import BMI_THRESHOLDS, BMIInput, BMIResult, HealthCategory

MAX_HEIGHT_CM = 300.0
MAX_WEIGHT_JIN = 1200.0
MIN_VALID_BMI = 10.0
MAX_VALID_BMI = 100.0

_INTEGER_PATTERN = re.compile(r"^[0-9]+$")


class BMIInputError(ValueError):
    """输入校验失败；message_key 对应 i18n 文案键。"""

    def __init__(self, message_key: str) -> None:
        super().__init__(message_key)
        self.message_key = message_key


def parse_input(height_text: str, weight_text: str) -> BMIInput:
    """解析两个文本参数并做完整校验，返回 BMIInput。"""
    height_text = height_text.strip()
    weight_text = weight_text.strip()
    if not height_text or not weight_text:
        raise BMIInputError("missing_params")
    if not _INTEGER_PATTERN.match(height_text) or not _INTEGER_PATTERN.match(
        weight_text
    ):
        raise BMIInputError("not_number")
    height = int(height_text)
    weight = int(weight_text)
    bmi_input = BMIInput(height_cm=float(height), weight_jin=float(weight))
    validate_input(bmi_input)
    return bmi_input


def validate_input(bmi_input: BMIInput) -> None:
    """校验数值范围；异常时抛出带文案键的 BMIInputError。"""
    height = bmi_input.height_cm
    weight = bmi_input.weight_jin
    if not math.isfinite(height) or not math.isfinite(weight):
        raise BMIInputError("not_number")
    if height <= 0 or weight <= 0:
        raise BMIInputError("zero_value")
    if height > MAX_HEIGHT_CM or weight > MAX_WEIGHT_JIN:
        raise BMIInputError("out_of_range")


def calculate_bmi(bmi_input: BMIInput) -> BMIResult:
    """计算 BMI 并分级；结果超出合理区间时抛出 BMIInputError。"""
    validate_input(bmi_input)
    weight_kg = bmi_input.weight_jin * 0.5
    height_m = bmi_input.height_cm / 100.0
    bmi = weight_kg / (height_m**2)
    if not math.isfinite(bmi) or bmi < MIN_VALID_BMI or bmi > MAX_VALID_BMI:
        raise BMIInputError("invalid_bmi")
    return BMIResult(bmi=bmi, category=classify_bmi(bmi))


def classify_bmi(bmi: float) -> HealthCategory:
    """按连续半开区间判定健康分级。"""
    for lower, upper, category in BMI_THRESHOLDS:
        if lower <= bmi < upper:
            return category
    return HealthCategory.VERY_SEVERELY_OBESE
