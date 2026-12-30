"""BMI 计算与分级单元测试。"""

from __future__ import annotations

import unittest

from bmi_plugin.bmi import (
    BMIInput,
    BMIInputError,
    HealthCategory,
    calculate_bmi,
    classify_bmi,
    parse_input,
)


class ClassifyBoundaryTests(unittest.TestCase):
    def test_continuous_intervals(self) -> None:
        cases = [
            (17.9, HealthCategory.UNDERWEIGHT),
            (18.5, HealthCategory.NORMAL),
            (24.9, HealthCategory.NORMAL),
            (24.95, HealthCategory.NORMAL),
            (25.0, HealthCategory.OVERWEIGHT),
            (29.9, HealthCategory.OVERWEIGHT),
            (29.99, HealthCategory.OVERWEIGHT),
            (30.0, HealthCategory.MODERATELY_OBESE),
            (34.9, HealthCategory.MODERATELY_OBESE),
            (34.99, HealthCategory.MODERATELY_OBESE),
            (35.0, HealthCategory.SEVERELY_OBESE),
            (39.9, HealthCategory.SEVERELY_OBESE),
            (40.0, HealthCategory.VERY_SEVERELY_OBESE),
            (99.9, HealthCategory.VERY_SEVERELY_OBESE),
        ]
        for bmi, expected in cases:
            with self.subTest(bmi=bmi):
                self.assertEqual(classify_bmi(bmi), expected)


class CalculateTests(unittest.TestCase):
    def test_known_value(self) -> None:
        result = calculate_bmi(BMIInput(height_cm=175, weight_jin=145))
        self.assertAlmostEqual(result.bmi, 23.6734693877551, places=6)
        self.assertEqual(result.category, HealthCategory.NORMAL)

    def test_exact_lower_threshold_18_5(self) -> None:
        # 身高 100cm（1m），BMI = 斤 * 0.5 => 体重 37 斤 => 18.5
        result = calculate_bmi(BMIInput(height_cm=100, weight_jin=37))
        self.assertEqual(result.bmi, 18.5)
        self.assertEqual(result.category, HealthCategory.NORMAL)

    def test_invalid_bmi_too_low_and_too_high(self) -> None:
        low = BMIInput(height_cm=300, weight_jin=1)
        high = BMIInput(height_cm=60, weight_jin=1200)
        for bmi_input in (low, high):
            with self.subTest(bmi_input=bmi_input):
                with self.assertRaises(BMIInputError) as ctx:
                    calculate_bmi(bmi_input)
                self.assertEqual(ctx.exception.message_key, "invalid_bmi")


class ParseInputTests(unittest.TestCase):
    def test_valid_integers(self) -> None:
        parsed = parse_input(" 175 ", "145")
        self.assertEqual(parsed, BMIInput(height_cm=175.0, weight_jin=145.0))

    def test_error_keys(self) -> None:
        cases = [
            ("", "145", "missing_params"),
            ("175", "", "missing_params"),
            ("175.5", "145", "not_number"),
            ("abc", "145", "not_number"),
            ("-1", "145", "not_number"),
            ("0", "145", "zero_value"),
            ("175", "0", "zero_value"),
            ("301", "145", "out_of_range"),
            ("175", "1201", "out_of_range"),
        ]
        for height, weight, expected_key in cases:
            with self.subTest(height=height, weight=weight):
                with self.assertRaises(BMIInputError) as ctx:
                    parse_input(height, weight)
                self.assertEqual(ctx.exception.message_key, expected_key)


if __name__ == "__main__":
    unittest.main()
