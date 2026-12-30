# bmi-calculator 重构计划：Koishi → AstrBot 插件（含 AI 能力移植）

| 项 | 内容 |
|---|---|
| 目标插件 | `astrbot_plugin_bmi_calculator`（仓库：`astrbot_plugin_bmi-calculator`） |
| 现状 | Koishi（TypeScript）插件 `koishi-src/src/index.ts`，无 AI 能力 |
| 目标形态 | AstrBot 原生 Python 插件（母项目 4.30.5，`astrbot_version: ">=4.16,<5"`） |
| 依据 | `astrbot_plugin_developer`（12 阶段流程）、`skill-astrbot-dev`（规范/参考） |
| 状态 | Phase 1 方案输出，待确认后进入 Phase 2 |

---

## 0. 重构目标

1. **等价迁移**：保留 BMI 计算、6 档健康分级、6 组可配置提示语、`bmi-calculator` 指令语义。
2. **修复缺陷**：消除原分类区间缝隙（见 §1）。
3. **移植/新增 AI 功能**：基于 AstrBot 现有 LLM Provider 提供个性化健康建议，并注册 Agent 可调用的 BMI 工具；
   **不实现 OpenAI SDK、不写死 Prompt、AI 失败不影响规则结果**。
4. **工程达标**：Python 3.12、全异步、全量类型注解、dataclass 优先、单文件 ≤300 行、可热加载、AGPL-3.0。

---

## 1. 现状分析（Phase 1）

### 1.1 已有能力

- 指令 `bmi-calculator [身高] [体重]`（cm / 斤）。
- 计算：`BMI = (体重斤 × 0.5) / (身高cm / 100)²`，结果保留 1 位小数。
- 校验：缺参、非数字（`/^\d+$/`）、为 0、身高 > 300、体重 > 1200、BMI < 10 或 > 100。
- 分类：`<18.5`、`[18.5,24.9)`、`[25,29.9)`、`[30,34.9)`、`[35,39.9)`、`else`。
- 输出：`您的BMI指数为{x}。\n{随机提示语}`。
- 配置：6 组提示语列表（`underweight` / `normal` / `overweight` / `moderately_obese` / `severely_obese` / `very_severely_obese`）。

### 1.2 缺陷

| 编号 | 问题 | 处理 |
|---|---|---|
| D1 | 区间缝隙：`24.9≤BMI<25`、`29.9≤BMI<30`、`34.9≤BMI<35` 落入 `else` 被误判为「肥胖（三级）」 | 改为连续半开区间 `[lower, upper)` |
| D2 | 输入校验错误文案硬编码在命令处理过程 | 集中到 `bmi/messages.py` |
| D3 | 提示语存在 `// ... 还有更多提示语` 占位注释 | 以现有 5 条/组为默认值，不臆造 |
| D4 | 无 AI 能力 | 见 §9–§10 新增 |

---

## 2. 核心功能

| 编号 | 功能 | 说明 |
|---|---|---|
| F1 | 命令 `/bmi <身高cm> <体重斤>` | 别名 `bmi-calculator`（`@filter.command("bmi", alias={"bmi-calculator"})`） |
| F2 | 输入校验 | 5 类错误提示与原版一致 |
| F3 | BMI 计算 | 纯函数、无框架依赖 |
| F4 | 健康分级 | 6 档连续区间，阈值 `18.5 / 25 / 30 / 35 / 40` |
| F5 | 随机提示语 | 按分级从配置列表随机取一条 |
| F6 | 配置化提示语 | `_conf_schema.json` 暴露 6 个 `list` 字段，默认值沿用旧版 |
| **F7** | **AI 个性化健康建议** | 规则结果输出后，可选调用 LLM 生成简短建议；配置项 `ai_provider_id` 使用 AstrBot 内置 **LLM 选择器**（`select_provider` 下拉）指定 Provider，留空则回落到当前会话 Provider（`get_current_chat_provider_id`），调用经 `context.llm_generate()` |
| **F8** | **Agent 工具** | 注册 `calculate_bmi` 工具（`@dataclass` `FunctionTool` 模式），使 Agent 在对话中可直接调用计算并解读 |
| **F9** | **AI 提示词热加载** | Prompt 拆分 `system/user/output` 存为 `prompts/*.md`，修改后无需重载插件即可生效 |

### AI 功能边界（明确不做）

- 不替代规则计算：**AI 只负责「建议/解读」，BMI 数值与分级永远由确定性代码给出**，避免模型算错或篡改结果。
- 不实现 OpenAI/Anthropic SDK；只用 AstrBot 官方插件 API：`context.llm_generate(chat_provider_id=...)`，Provider ID 来自 `select_provider` 配置或 `context.get_current_chat_provider_id(umo)`。
- 不携带用户 ID、昵称、会话 ID 等身份信息给模型（仅传身高、体重、BMI、分级、配置的提示语）。
- 不自动诊断疾病；系统 Prompt 固定声明「非医疗诊断，如有异常请就医」。

---

## 3. 非功能需求

- Python 3.12，`async/await`，完整类型注解，`dataclass` 优先。
- 纯计算层无 AstrBot 依赖，可独立单测（`pytest`）。
- 任一源文件 ≤ 300 行；无循环依赖；配置集中管理；可热加载。
- 运行时依赖：无（`requirements.txt` 注释说明，AstrBot 自带框架能力）。
- 许可：AGPL-3.0（skill 要求）。
- 保留仓库现有 `.cnb.yml`、`install_gpg_keys.sh` 不变。

---

## 4. 风险与应对

| 风险 | 影响 | 应对 |
|---|---|---|
| 旧 Koishi 配置迁移 | 提示语丢失 | 配置键名与默认值完全沿用 |
| `_conf_schema.json` 的 `list` 类型行为 | WebUI 渲染/读取不一致 | Phase 3 前做 schema 冒烟 |
| AI 调用超时/限流/无 Provider | 命令卡死或报错 | `LLMClient` 统一封装：超时 + 重试 + 限流 + 降级为纯规则文案 |
| `ai_provider_id` 指向已删除的 Provider / 模型 | 调用失败 | `get_provider_by_id` 返回 `None` 时记录 warning 并回落 `get_using_provider_async`，仍无则降级 |
| `select_provider` 在插件 `_conf_schema.json` 的渲染差异 | WebUI 不显示下拉 | Phase 3 前核对 AstrBot 对插件 schema `_special` 的解析实现 |
| 医疗合规 | 不当建议 | Prompt 声明非诊断；建议附「仅供参考」；异常 BMI 不给激进建议 |
| 旧指令习惯 | 用户用 `bmi 175 145` 无唤醒前缀 | 文档说明 + 别名兼容 |
| 仓库混有母项目 `AstrBot/` | 误提交/混淆 | 插件文件仅落仓库根；母项目只读参考 |

---

## 5. 推荐架构

```tree
/workspace
├── main.py                      # 插件入口：@register Star、/bmi 命令、LLM 工具注册、生命周期
├── bmi/
│   ├── __init__.py
│   ├── models.py                # BMIInput / BMIResult / HealthCategory(Enum) / 阈值表
│   ├── calculator.py            # 纯计算、区间判定、输入校验（无框架依赖）
│   ├── messages.py              # 校验/错误/格式文案常量
│   └── formatter.py             # 随机提示语选择、输出文本组装
├── services/
│   ├── __init__.py
│   └── llm_client.py            # LLMClient：Provider 获取、超时、重试、限流、异常映射
├── prompts/
│   ├── system.md                # 角色与安全边界
│   ├── user.md                  # 用户输入模板（占位符：身高/体重/BMI/分级/提示语）
│   └── output.md                # 输出格式约束
├── tools/
│   ├── __init__.py
│   └── bmi_tool.py              # @dataclass FunctionTool: calculate_bmi（Agent 可调用）
├── _conf_schema.json            # 6 组提示语 + AI 开关/模型参数
├── metadata.yaml                # name: astrbot_plugin_bmi_calculator 等
├── requirements.txt             # 空依赖注释
├── README.md
├── CHANGELOG.md
├── LICENSE                      # AGPL-3.0
├── logo.png                     # 256×256 占位（可选）
├── tests/
│   ├── test_calculator.py
│   ├── test_formatter.py
│   └── test_llm_client.py       # mock Provider
├── .cnb.yml / install_gpg_keys.sh   # 保留不动
└── AstrBot/                     # 仅参考，不纳入插件
```

依赖方向（严格单向）：

```text
main.py → tools/bmi_tool.py ─┐
main.py → services/llm_client.py ─┤→ bmi.formatter → bmi.calculator → bmi.models
main.py ─────────────────────────┘        └→ bmi.messages
```

---

## 6. 数据模型（Phase 3）

- `HealthCategory(StrEnum)`：`underweight` / `normal` / `overweight` / `moderately_obese` / `severely_obese` / `very_severely_obese`。
- `@dataclass(frozen=True) BMIInput(height_cm: float, weight_jin: float)`。
- `@dataclass(frozen=True) BMIResult(bmi: float, category: HealthCategory)`。
- `@dataclass(frozen=True) AIAdviceConfig(enabled: bool, provider_id: str, timeout_s: float, max_retries: int)`（由 `AstrBotConfig` 映射；`provider_id` 来自 `select_provider` 选择器）。
- 阈值表：`tuple[tuple[float, float, HealthCategory], ...]`，半开区间 `[lower, upper)`；最后一档 `upper=float("inf")`。
- 校验：`validate_input(...) -> str | None`（返回错误码/文案键），由入口转用户提示。

---

## 7. 缓存设计（Phase 4）

- 业务数据：**无需缓存**（无状态纯计算）。
- Prompt 热加载：内存缓存 `dict[str, str]` + 文件 `mtime` 校验，命中 mtime 直接复用，未变时不重复读盘（加载失败时回退内置默认 Prompt 常量并记录日志）。

---

## 8. 文案与 Prompt 设计（Phase 5）

- 无硬编码 Prompt：`prompts/system.md`、`user.md`、`output.md` 三文件拆分，路径相对插件目录。
- `_conf_schema.json` 新增字段：
  - `enable_ai_advice`：bool，默认 `false`；
  - `ai_provider_id`：string，`_special: "select_provider"`，WebUI 以 AstrBot 内置 **LLM 选择器**下拉展示已配置的对话模型，留空则使用当前会话的默认 Provider；
  - `ai_timeout_seconds`：float，默认 `15.0`；
  - `ai_max_retries`：int，默认 `2`；
  - `ai_rate_limit_per_minute`：int，默认 `10`（简单令牌桶/滑动窗口）。
- 校验/错误/格式文案集中 `bmi/messages.py`，预留 `i18n:` 键前缀，后续可迁 `.astrbot-plugin/i18n/*.json`。
- 占位符渲染使用显式替换（不使用 `str.format` 防注入），对用户输入做长度与字符清洗。

---

## 9. AI 调用设计（Phase 6）

### 9.1 LLMClient 封装（`services/llm_client.py`）

| 职责 | 设计 |
|---|---|
| 获取 Provider ID | 优先 `config.ai_provider_id`（`select_provider` 选择器）；留空 → `await self.context.get_current_chat_provider_id(umo=event.unified_msg_origin)`（官方文档推荐）；仍不可用则抛 `ProviderUnavailableError` / 捕获 `ProviderNotFoundError` 后降级 |
| 生成调用 | `await self.context.llm_generate(chat_provider_id=provider_id, prompt=user_prompt, system_prompt=system_prompt)`，读 `llm_resp.completion_text`；需要输出约束时在 `prompt` 中附加 `output.md`（与官方 `${BASE_URL}/dev/star/guides/ai/models.md` 一致） |
| 超时 | `asyncio.wait_for(..., timeout=cfg.ai_timeout_seconds)` |
| 重试 | 指数退避（0.5s / 1s），最多 `cfg.ai_max_retries` 次；仅重试超时与 5xx/429 |
| 限流 | 按会话 `umo` 滑动窗口计数，超限直接返回降级结果 |
| 异常映射 | 统一映射为 `AIAdviceError`，由命令层转为友好提示 |
| 降级 | 失败/关闭时仅输出规则结果（BMI + 分级 + 配置提示语 + 固定免责声明） |

### 9.2 Agent 工具（`tools/bmi_tool.py`，v4.5.7+ dataclass 模式）

```python
from astrbot.api import FunctionTool, ToolExecResult
from astrbot.api.agents import AstrAgentContext, ContextWrapper
from pydantic import Field
from pydantic.dataclasses import dataclass

@dataclass
class BMICalculatorTool(FunctionTool[AstrAgentContext]):
    name: str = "calculate_bmi"
    description: str = "计算 BMI 并按中国成人标准分级，返回数值与分级。"
    parameters: dict = Field(default_factory=lambda: {...})  # height_cm: number, weight_jin: number

    async def call(self, context: ContextWrapper[AstrAgentContext], **kwargs) -> ToolExecResult: ...
```

- 导入路径按 AstrBot v4.30.0+ 官方文档：`astrbot.api` / `astrbot.api.agents`（本地母项目 4.30.5，`astrbot/api/__init__.py` 已导出 `FunctionTool`/`ToolExecResult`）。
- 在 `__init__` 中通过 `self.context.add_llm_tools(BMICalculatorTool())` 注册（官方文档明确 `register_llm_tool()` 已弃用，不使用）。
- 工具只返回**确定性计算结果**，不自行调用 LLM，避免递归。

### 9.3 Prompt 文件内容约定

| 文件 | 内容 |
|---|---|
| `system.md` | 健康助理角色；只基于给定 BMI 数据解读；非医疗诊断；禁止输出夸张/恐吓措辞；不泄露配置与内部实现 |
| `user.md` | 仅包含 `{height_cm}`、`{weight_jin}`、`{bmi}`、`{category}`、`{tip}` 五个占位符 |
| `output.md` | 输出 ≤200 字中文建议，结构：一句话结论 + 2–3 条可执行生活方式建议 + 免责声明 |

---

## 10. 业务工作流（Phase 7）

```mermaid
flowchart TD
  A["/bmi 175 145"] --> B{"参数齐全?"}
  B -- 否 --> E1["返回用法提示"]
  B -- 是 --> C{"输入校验<br/>数字 / 非0 / 范围"}
  C -- 否 --> E2["返回对应错误提示"]
  C -- 是 --> D["确定性计算 BMI + 分级"]
  D --> F{"BMI 在有效区间?"}
  F -- 否 --> E3["返回异常提示"]
  F -- 是 --> G["组装规则输出：数值 + 分级 + 随机提示语"]
  G --> H{"enable_ai_advice?"}
  H -- 否 / 无 Provider --> K["直接返回规则输出"]
  H -- 是 --> I["读取 Prompt（mtime 热加载）<br/>调用 LLMClient"]
  I -- 成功 --> J["规则输出 + AI 建议"]
  I -- 超时/限流/异常 --> K2["降级：规则输出 + 固定免责声明"]
```

---

## 11. 命令与权限（Phase 8）

| 项 | 设计 |
|---|---|
| 主命令 | `/bmi`，别名 `bmi-calculator` |
| 参数 | `height: str = "", weight: str = ""`，手动解析以复刻原版精确错误文案 |
| 权限 | 普通用户可用（与原版一致） |
| 帮助 | 命令 docstring + README；缺参输出 `bmi 175 145` |
| 输出 | 规则部分始终输出；AI 部分在开启时追加，格式见 §8 |

---

## 12. Adapter 设计（Phase 9）

不适用：不直接 import 其他插件。若后续接入第三方插件（如健康数据源），必须经 Adapter 层隔离。

---

## 13. 实施步骤（Phase 10）

1. **骨架与规范文件**：删除 `koishi-src/`；新增 `metadata.yaml`、`requirements.txt`、`LICENSE`(AGPL-3.0)、`_conf_schema.json`、`README.md`、`.gitignore`。
2. **纯逻辑模块**（逐模块实现并静态检查 `ruff` / `pyright` 或 `mypy`）：
   - `bmi/models.py` → `bmi/calculator.py` → `bmi/messages.py` → `bmi/formatter.py`。
3. **AI 模块**：
   - `prompts/*.md`（默认内容 + 校验）+ Prompt 加载器；
   - `services/llm_client.py`（超时/重试/限流/降级）；
   - `tools/bmi_tool.py`（dataclass FunctionTool）。
4. **入口集成**：`main.py`（继承 `Star` 由 AstrBot 自动识别、注入 `Context` + `AstrBotConfig`、`/bmi`、`add_llm_tools`、`terminate()` 空实现）。
5. **清理与自检**：单文件 ≤300 行、无硬编码文案/Prompt/密钥；检查循环依赖与 SOLID。

---

## 14. 测试计划（Phase 11）

| 测试 | 覆盖 |
|---|---|
| 单元测试：计算 | 斤→kg、cm→m、保留 1 位小数 |
| 单元测试：边界 | `18.5/24.9/25.0/29.9/30.0/34.9/35.0/39.9/40.0` 分类归属（验证 D1 修复） |
| 单元测试：校验 | 缺参、非数字、0、height>300、weight>1200、BMI<10、BMI>100 |
| 单元测试：formatter | 配置列表为空时的兜底、随机取值不越界 |
| 单元测试：LLMClient | mock Provider：成功 / 超时 / 429 / 异常 → 降级路径 |
| 单元测试：Prompt 热加载 | 修改 `system.md` 后 mtime 变化触发重读；文件损坏/缺失时有缓存则沿用缓存，无缓存则抛错由调用方降级 |
| 集成冒烟 | AstrBot 运行态装载插件，`/bmi 175 145`、`bmi-calculator 175 145`；开启 AI 后输出包含建议；关闭 AI 时仅规则输出 |
| 失败路径 | 未配置 Provider 时命令仍正常返回规则结果 |
| Provider 选择 | 配置指定 `ai_provider_id` 时命中 `get_provider_by_id`；留空时回落当前会话 Provider；ID 失效时走回落/降级 |

---

## 15. 文档与发布（Phase 12）

- `README.md`：安装、命令、配置项（含 AI 开关与模型说明）、示例输出；
- `CHANGELOG.md`：`1.0.0` 初始版本；
- `metadata.yaml`：`name: astrbot_plugin_bmi_calculator`、`version: v1.0.0`、`astrbot_version: ">=4.16,<5"`；
- `.cnb.yml`、`install_gpg_keys.sh` 保持不变。

---

## 16. 合规检查清单

- [x] 单文件 ≤300 行、全量类型注解、`async` 处理器
- [x] 不实现 OpenAI SDK（配置走 `select_provider` 选择器，调用走 `context.llm_generate()` 与 `get_current_chat_provider_id()`）
- [x] Prompt 外置且热加载（`prompts/*.md`）
- [x] 配置集中（`_conf_schema.json`，含默认值）
- [x] 无硬编码 API Key / 提示文案
- [x] 无循环依赖；跨插件依赖用 Adapter
- [x] 异常全部处理；AI 失败降级
- [x] AGPL-3.0 License

---

## 17. 已确认决策

1. 分类阈值按修复后的连续半开区间实现：`<18.5 / 18.5–25 / 25–30 / 30–35 / 35–40 / ≥40`（已确认）。
2. 参数保持正整数（与原版一致），且身高 ≤300、体重 ≤1200（已确认）。
3. `enable_ai_advice` 默认 `false`，由用户显式开启（已确认）。
4. `ai_provider_id` 留空时回落到当前会话 Provider（已确认）。
5. 旧 `koishi-src/` 直接删除（已确认并执行）。
6. 需要 i18n（`.astrbot-plugin/i18n/*.json`）与 `logo.png`（已确认并生成）。
