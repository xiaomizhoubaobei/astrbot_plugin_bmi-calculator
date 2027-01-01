# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目速览

AstrBot 插件 `astrbot_plugin_bmi_calculator`：根据身高（cm）与体重（斤）计算 BMI，按中国成人标准 6 档分级并随机输出可配置提示语；可选用 AstrBot 内置 LLM 追加健康建议（失败自动降级为纯规则输出），并向 Agent 注册确定性工具 `calculate_bmi`。无第三方运行依赖（仅 AstrBot 内置 API 与 Python 标准库）。

> 详细的项目约定（提交规范、GPG 签名、编码规范、CNB 流水线、记忆库、业务逻辑指导等）见仓库根目录 **`AGENTS.md`**，那是权威规范来源，本文件不重复其全文；项目上下文细节见 AGENTS.md §10。

## 常用命令

```bash
# GPG 签名环境初始化（commit 前必须执行一次，AGENTS.md §1.5 强制要求）
bash install_gpg_keys.sh
git commit -S -- <files>
git log --show-signature   # 确认签名落在个人密钥上

# 单元测试（unittest，不是 pytest；纯逻辑用例无需 AstrBot）
python3 -m unittest tests.test_calculator tests.test_formatter tests.test_llm_client tests.test_prompts -v

# 提交前格式/静态检查（版本以 .pre-commit-config.yaml 的 rev 为准；钩子自动修复后重跑至全绿）
python3 -m pip install pre-commit
pre-commit run --all-files
```

运行联调：把仓库放进 AstrBot 的 `data/plugins/astrbot_plugin_bmi_calculator/`（目录名须与 `metadata.yaml` 的 `name` 一致）。集成测试 `tests/test_astrbot_integration.py` 需要真实 AstrBot 源码：克隆上游到 `AstrBot/` 并将 `astrbot` 包派生到仓库根（两者都被 `.gitignore` 忽略，禁止提交），否则该测试类整体 skip 属正常。

## 架构与数据流

```
消息事件 /bmi 175 145（别名 bmi-calculator）
  └─ main.py: BMICalculatorPlugin(Star)
       ├─ @filter.command("bmi", alias={"bmi-calculator"})（单命令入口，yield event.plain_result）
       └─ 编排：get_locale(umo) → parse_input → calculate_bmi → pick_tip
            ├─ 可选 LLMClient.generate_advice（services/）：失败仅 warning 并降级
            └─ build_result_text → yield event.plain_result(text)
```

关键文件：

| 文件 | 职责 |
| --- | --- |
| `main.py` | `BMICalculatorPlugin(Star)`：唯一命令入口与装配编排，`__init__` 注册 `BMICalculatorTool` |
| `bmi_plugin/bmi/` | 领域层（**不 import astrbot**）：`models.py`（`BMI_THRESHOLDS` / `AIAdviceConfig`）、`calculator.py`（`parse_input` / `calculate_bmi`）、`formatter.py`（`pick_tip` / `build_result_text`）、`messages.py`（i18n 读取） |
| `bmi_plugin/services/` | `llm_client.py`（超时 / 重试 / 60s 滑动窗口限流）、`prompts.py`（按 mtime 热加载外置 Prompt） |
| `bmi_plugin/tools/` | Agent 工具 `calculate_bmi`（固定 zh-CN 文案，自行吞异常返回字符串） |
| `prompts/{system,user,output}.md` | 外置 Prompt，随改随生效（占位符走 `PromptLoader.render`，不是 `str.format`） |
| `.astrbot-plugin/i18n/{zh-CN,en-US}.json` | 元数据 / 配置项 / 回复文案 |
| `_conf_schema.json` | AstrBot 后台可编辑配置的唯一声明源 |
| `tests/` | unittest：calculator / formatter / llm_client / prompts / AstrBot 集成 |

> 细节（业务规则、配置约定、AI 行为、CI/CD 要点）见 AGENTS.md §5 与 §10。

## 修改时的注意点

- **单位是斤**：`weight_kg = weight_jin * 0.5`（`bmi/calculator.py`）。命令、工具、README、测试全链路都是「斤」，不得改成 kg。
- **阈值只在 `models.py`**：`BMI_THRESHOLDS` 是半开区间 `[lower, upper)`，边界归上一档；改阈值必须同步 README 表格、i18n `config.*.hint` 与 `tests/test_calculator.py` 边界用例。
- **领域层不依赖宿主**：纯计算/分级/文案/格式化只放 `bmi_plugin/bmi/`（不得 import `astrbot`）；新增模块在对应 `__init__.py` 的 `__all__` 导出，`main.py` 只做装配与依赖注入。
- **入口只做编排**：命令层不写业务逻辑；`height` / `weight` 是裸字符串，解析与校验统一走 `parse_input`（抛 `BMIInputError(message_key)`）。
- **文案必须走 i18n**：用户可见文案（含错误提示）放两份 locale 的 `messages` 段，经 `get_message` 读取；新增文案两份 locale 都要加。命令侧按 locale 本地化，Agent 工具侧固定 zh-CN。
- **配置无默认值合并**：本插件没有 `_init_config`，`self.config` 可能缺键或类型不对；读取方必须自带默认值与容错（范式是 `AIAdviceConfig.from_mapping`）。新增配置项 = `_conf_schema.json` + 两份 i18n `config` 文案 + 读取方默认值 + README 配置表，四处同步；提示语读取禁止硬编码 fallback。
- **AI 只补建议，不改结论**：BMI 数值、分级、提示语永远来自确定性代码；AI 失败（无 Provider / 超时 / 限流 / 空返回）必须记 warning 后按纯规则输出，禁止异常逃逸或把失败提示当建议。隐私边界：禁止向模型发送 `user_id`、昵称、`umo`、会话历史。
- **测试用 unittest**：`python3 -m unittest discover -s tests -v`；改 `bmi_plugin/` 逻辑必须同步补/改对应测试断言。用户可见变化三处同步：`CHANGELOG.md`（Keep a Changelog + 语义化版本）、`README.md`、两份 i18n；`metadata.yaml` 的 `version` 与 CHANGELOG 保持一致。
- **没有 `docs/` 目录**：说明只写在 README 与 `prompts/` 里，不要引用不存在的文档。
- **改 AstrBot API 前先查上游源码（强制）**：涉及 `plain_result` / `MessageEventResult` / `filter` / `Star` / `Context` 等 AstrBot API 修改，动手前先查 `AstrBot/` 源码（重点 `astrbot/core/platform/astr_message_event.py`、`astrbot/core/message/message_event_result.py`、`astrbot/api/` 对外导出清单），以源码契约为唯一事实（AGENTS.md §3.6）。
- **提交必须是中文且签名**：Angular 格式 `type(scope): subject`（AGENTS.md §1）；所有提交（含 `docs`/`chore`）先 `bash install_gpg_keys.sh`，未签名/验签未通过禁止 push。
- **CNB 推送约束**：禁止直接 push 主分支，走 PR（CNB API 操作先从 `https://api.cnb.cool/swagger.json` 查接口定义，调用时 `Content-Type` 与 `Accept` 均带 `application/vnd.cnb.api+json`）。本仓库 `.cnb.yml` 已含 `main: push:` 的 `git-sync` 同步到 `https://github.com/xiaomizhoubaobei/astrbot_plugin_bmi-calculator.git`，AGENTS.md §3.5 的双端 PR 要求适用：CNB 建 PR 时须在 GitHub 镜像同步创建同名、同分支、同内容 PR。
- **CI 与 lint 分工**：`.cnb.yml` 的 `main: pull_request:` 只有两条并行流水线——单元测试（纯逻辑四条用例）与集成测试（克隆上游、跑集成用例且日志出现 `skipped` 即判失败）；lint/格式不在流水线内，靠本地 `pre-commit run --all-files`（共享钩子不带 `--fix`，本地 `--fix` 后须重新检查至通过）。`.cnb.yml` 的 `$: vscode:` 是开发工作区装配与 OpenViking 记忆快照，排查问题时别混淆。

## 任务收尾记忆纪律（每次任务必做）

**每次任务收尾时，自动判断本轮是否产出「跨会话仍成立」的记忆，需要则写入记忆库**（AGENTS.md §9.2 的收尾启发式；本地环境即 OpenViking 记忆库，经 MCP 的 openviking `write` / `search` 读写）：

> **记忆库唯一通道为 OpenViking**（`write` 写入、`search`/`read` 检索），**禁止**将记忆写入本地 memory 文件（如 `/root/.claude/projects/*/memory/` 下的任何路径）——那边无人读取，写了等于丢失。

- **要存**：跨会话成立的踩坑结论、调试路径。平台约定、用户长期偏好、可复用手法。
- **不存**：逐次流水、命令日志、本次 PR 上下文、只在本仓库成立的临时信息（放 `meta_data`）。
- **已有归属不重复**：AGENTS.md / git 提交 / `.cnb.yml` 已记录的内容/skills 的仓库文档已覆盖的，不进记忆库。
- **每次只补新增的判断**：上轮刚判过的结论不重复判；收尾时简单汇报「本轮新增 / 未新增（判断依据一句）」，用户可否决。
