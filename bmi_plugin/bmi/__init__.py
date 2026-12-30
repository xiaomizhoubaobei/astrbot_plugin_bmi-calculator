"""BMI 领域层：模型、纯计算、文案与格式化。"""

from .calculator import BMIInputError, calculate_bmi, classify_bmi, parse_input
from .formatter import build_result_text, pick_tip
from .models import (
    BMI_THRESHOLDS,
    AIAdviceConfig,
    BMIInput,
    BMIResult,
    HealthCategory,
)

__all__ = [
    "AIAdviceConfig",
    "BMI_THRESHOLDS",
    "BMIInput",
    "BMIInputError",
    "BMIResult",
    "HealthCategory",
    "build_result_text",
    "calculate_bmi",
    "classify_bmi",
    "parse_input",
    "pick_tip",
]
