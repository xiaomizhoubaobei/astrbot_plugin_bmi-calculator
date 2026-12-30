# astrbot_plugin_bmi_calculator

AstrBot 的 BMI 计算器插件：根据身高（cm）和体重（斤）计算 BMI，输出健康分级与可配置提示语；可选调用 AstrBot 内置 LLM 生成个性化健康建议，并向 Agent 注册 `calculate_bmi` 工具。

## 功能

- 指令 `/bmi <身高cm> <体重斤>`（别名 `bmi-calculator`）。
- 按中国成人标准 6 档分级，区间连续无重叠：`<18.5`、`18.5–25`、`25–30`、`30–35`、`35–40`、`≥40`。
- 每组分级可配置提示语列表，命中后随机输出一条。
- 可选 AI 健康建议：在规则结果后追加 LLM 生成的建议；关闭、无 Provider、超时、限流或异常时自动降级为纯规则输出。
- Agent 工具：`calculate_bmi(height_cm, weight_jin)`，返回确定性 BMI 与分级。
- 中英文本地化（`.astrbot-plugin/i18n/`），支持配置界面与回复文案。

## 安装

将本仓库放到 AstrBot 的 `data/plugins/astrbot_plugin_bmi_calculator/` 目录下（或在 WebUI 插件市场安装），重启/重载插件即可。目录名需与 `metadata.yaml` 中的 `name` 一致。

- 要求：AstrBot `>=4.16,<5`
- 额外依赖：无（仅使用 AstrBot 内置 API 与 Python 标准库）

## 指令

```text
/bmi 175 145
bmi-calculator 175 145
```

输出示例：

```text
您的BMI指数为23.7。
您的体重很标准，继续保持健康的生活方式吧！
```

启用 AI 后：

```text
您的BMI指数为23.7。
您的体重很标准，继续保持健康的生活方式吧！

AI 健康建议：
...
```

参数校验与原版一致：必须为非 0 正整数；身高不超过 300、体重不超过 1200；计算结果超出 10–100 时提示异常。

## 配置

配置文件中的配置项由 `_conf_schema.json` 定义：

| 配置项 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `underweight` | list | 5 条文案 | BMI < 18.5 的提示语 |
| `normal` | list | 5 条文案 | 18.5 ≤ BMI < 25 的提示语 |
| `overweight` | list | 5 条文案 | 25 ≤ BMI < 30 的提示语 |
| `moderately_obese` | list | 5 条文案 | 30 ≤ BMI < 35 的提示语 |
| `severely_obese` | list | 5 条文案 | 35 ≤ BMI < 40 的提示语 |
| `very_severely_obese` | list | 5 条文案 | BMI ≥ 40 的提示语 |
| `enable_ai_advice` | bool | `false` | 是否启用 AI 健康建议 |
| `ai_provider_id` | string | `""` | LLM 选择器（`select_provider`），留空使用当前会话默认模型 |
| `ai_timeout_seconds` | float | `15.0` | 单次请求超时时间 |
| `ai_max_retries` | int | `2` | 超时/429/5xx 的最大重试次数（指数退避） |
| `ai_rate_limit_per_minute` | int | `10` | 每会话每分钟 AI 建议次数上限 |

## AI 行为说明

- BMI 数值和分级始终由确定性代码给出，AI 只补充生活方式建议，不重新计算。
- Prompt 外置在 `prompts/system.md`、`user.md`、`output.md`，修改文件后下一次调用自动热加载。
- 不向模型发送用户 ID、昵称、会话 ID；仅发送身高、体重、BMI、分级与提示语。
- AI 输出声明非医疗诊断；请求失败自动降级为规则输出。

## 开发

```bash
python3 -m unittest discover -s tests -v
```

目录结构：

```text
bmi_plugin/
  bmi/      领域模型、纯计算、文案、格式化
  services/ Prompt 加载与 LLMClient（限流/重试/超时）
  tools/    Agent 工具 calculate_bmi
prompts/    system/user/output Prompt
tests/      单元测试
main.py     插件入口
```

## License

AGPL-3.0
