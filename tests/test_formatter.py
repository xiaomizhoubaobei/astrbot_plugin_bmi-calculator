"""formatter 单元测试。"""

from __future__ import annotations

import random
import unittest

from bmi_plugin.bmi import BMIResult, HealthCategory, build_result_text, pick_tip


class PickTipTests(unittest.TestCase):
    def test_empty_or_blank_returns_empty(self) -> None:
        for tips in (None, [], [""], ["   "], ["", "  "]):
            with self.subTest(tips=tips):
                self.assertEqual(pick_tip(tips, HealthCategory.NORMAL), "")

    def test_strips_and_uses_seeded_choice(self) -> None:
        tips = ["  第一条  ", "第二条", "第三条"]
        chosen = pick_tip(tips, HealthCategory.NORMAL, rng=random.Random(42))
        self.assertIn(chosen, ["第一条", "第二条", "第三条"])
        self.assertEqual(chosen, chosen.strip())


class BuildResultTextTests(unittest.TestCase):
    def setUp(self) -> None:
        self.result = BMIResult(bmi=22.857, category=HealthCategory.NORMAL)

    def test_rule_only(self) -> None:
        text = build_result_text(self.result, "保持健康生活方式。")
        self.assertEqual(text, "您的BMI指数为22.9。\n保持健康生活方式。")

    def test_empty_tip_omits_second_line(self) -> None:
        text = build_result_text(self.result, "")
        self.assertEqual(text, "您的BMI指数为22.9。")

    def test_with_advice(self) -> None:
        text = build_result_text(self.result, "提示", advice="  多运动  ")
        self.assertEqual(
            text,
            "您的BMI指数为22.9。\n提示\n\nAI 健康建议：\n多运动",
        )

    def test_english_locale(self) -> None:
        text = build_result_text(
            self.result, "Keep going.", locale="en-US", advice="Walk daily."
        )
        self.assertEqual(
            text,
            "Your BMI is 22.9.\nKeep going.\n\nAI health advice:\nWalk daily.",
        )


if __name__ == "__main__":
    unittest.main()
