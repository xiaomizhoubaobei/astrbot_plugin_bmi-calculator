# RULES.md

`cnb.cool/XMZZUZHI/Astrbot` 组织通用硬规则（可放全局 `~/.omp/agent/RULES.md`，或按需放各仓库 `.omp/RULES.md`）。

每轮生效，主对话与子 agent 均须遵守；标明「仅主对话执行」的条款，子 agent 跳过。单仓库专属架构、配置、数据结构与 CI/发版细节见各自仓库的 `AGENTS.md` 或项目级 `.omp/RULES.md`。

## 修改与协作硬约束

- **先查上游源码再改 API（强制）**：涉及 `event.set_result`、`MessageEventResult`、`command`（`register_command`）、`Star`、`get_kv_data` 等 AstrBot API 时，动手前先核对上游源码（工作区有 `AstrBot/` 时重点查看 `astrbot/core/platform/astr_message_event.py`、`astrbot/core/message/message_event_result.py`、`astrbot/api/all.py`）。AstrBot 4.x 起旧路径 `astrbot.api.star`、`astrbot.api.event.filter` 已移除，导入一律走 `astrbot.core.star` / `astrbot.core.star.register`（`astrbot.api.event` 兼容层仍导出 `AstrMessageEvent` / `MessageEventResult`）。
- **规划文档不可当现状**：仓库内若存在 `docs/` 等规划类文档，不默认代表已实现功能，改动前先核对实际代码。
- **先读后改、局部精准修改**：编辑前先读取文件真实内容，禁止盲猜；禁止全量覆盖或混入无关改动；改完必须用 `git diff` 核对实际变更，确认无无关修改后才提交。
- **Python 编码规范**：Python 3.12+；函数与关键变量必须有类型注解，禁止滥用 `Any`（能用具体类型 / `TypedDict` / `dataclass` 就必须明确）；遵循 PEP 8；核心逻辑、阈值、正则、API 请求必须有中文注释；所有 `async`/`await` 调用必须有 `try/except` 兜底；业务日志使用项目 logger（禁止 `print`），异常日志保留完整堆栈与上下文。
- **提交前检查（存在 `.pre-commit-config.yaml` 时必须）**：先 `pip install pre-commit`，提交前执行 `pre-commit run --all-files`；钩子自动修复文件后必须重新运行至全部通过；版本固定为 black `26.12.0`、flake8 `7.5.0`、isort `10.0.0b3`、mypy `v2.4.1`、pydocstyle `6.3.0`、pylint `v4.1.3`（以配置 rev 为准）；pre-commit 只处理 Git 跟踪文件，避免扫描 `AstrBot/`、`astrbot/` 等上游副本；共享钩子与 CI 不得依赖未提交的自动修复。
- **提交前 GPG 签名与环境覆盖（强制）**：
  - 提交前须确保已导入个人 GPG 签名密钥（需已注入 `GPG_KEY` 或 `PLUGIN_GPG_KEY` 及分发 API 相关环境变量）：
    ```bash
    bash install_gpg_keys.sh
    ```
  - 该脚本会配置 `gpg.program`（`/tmp/gpg-wrapper.sh`）、`gpg.format=openpgp`、`commit.gpgsign=true`、`tag.gpgsign=true` 与 `user.name/email`，并输出环境覆盖脚本 `$(git rev-parse --git-dir)/gpg-commit-env.sh`（非仓库目录为 `/tmp/gpg-commit-env.sh`）。
  - 当前终端提交前**必须**执行 `source "$(git rev-parse --git-dir)/gpg-commit-env.sh"`（或重开终端让 `~/.bashrc` 生效），用以覆盖云开发环境默认注入的 `GIT_COMMITTER_NAME/EMAIL`（如 `cnb@cnb.local`），避免平台验签报 `no_user`。
  - 提交/推送前必须自检：`git config --get user.signingkey` 非空、`git config --get commit.gpgsign` 为 `true`、`gpg --list-secret-keys` 存在本人私钥；任一缺失即未接管，禁止提交/推送。
  - 严禁自行生成 GPG 密钥（平台不认，`unknown_key` 等同未签名）；脚本或签名异常如实上报，禁止裸推。
  - 验签必须落在本人密钥指纹（主 + 子）上；`unknown_key` / `NO_PUBKEY` / 平台章 `CNB Signing Key` 均视为未接管，禁止 push。
- **任务收尾闭环**：有文件改动时，完成后须确认 `git diff` 无无关修改，按规范提交、推送并创建/更新 PR；无改动或用户明确只要求本地改动时除外。
- **提交与双侧 PR 硬规矩**：
  - 提交信息必须使用中文 Angular 格式（`type(scope): subject`），subject ≤ 50 字符；含 `docs`、`chore` 在内全部走 GPG 签名；未签名/验签未通过的 commit 禁止 push。
  - 禁止直接 push 主分支（除非用户明确要求直推），一律走 PR。
  - 仅当 `.cnb.yml` 配置了 GitHub 镜像同步（`git-sync` / `github-mirror` / `sync-github` 等）stage 时，才强制 CNB 与 GitHub 镜像同步创建同名、同分支、同内容的双侧 PR；无镜像同步 stage 时只维护 CNB PR（本仓库现已配置 GitHub 镜像同步，双端 PR 适用）。
- **CNB OpenAPI 与 `.cnb.yml`**：调用 CNB API 前先从 `https://api.cnb.cool/swagger.json` 确认接口与参数，用 curl 发起；创建/修改 PR 时 `Content-Type` 与 `Accept` 必须同时为 `application/vnd.cnb.api+json`（缺头 406）；误建/需改的 PR 用 PATCH 修正或关闭，不得残留垃圾单。修改 `.cnb.yml` 禁止破坏 YAML 缩进；stage 内出现 docker build/run 等容器操作必须在事件/作业级声明 `services: - docker`。

## 记忆通道禁令（全部会话与子 agent 生效）

- **唯一记忆库通道为 OpenViking**（`mcp__openviking__write` / `search` / `read`）。
- **禁止**向本地 memory 文件（如 `/root/.claude/projects/*/memory/` 下任何路径）写入记忆。

## 任务收尾记忆纪律（仅主对话执行）

> 子 agent **禁止**执行本节写入与汇报；仅主对话在最终收尾阶段判断一次。

- 任务开始命中平台约定、历史踩坑、用户长期偏好或「上次/照旧」等场景时，先 `search` 召回并复用；空结果属正常，不重试、不报错。
- 每次任务收尾时，判断本轮是否产出跨会话仍成立的记忆，必要时写入 OpenViking。
- **只存**：跨会话成立的踩坑结论、调试路径、平台约定、用户长期偏好、可复用手法。
- **不存**：逐次流水、命令日志、当前 PR 临时上下文、仅单仓库有效的临时信息（放 `meta_data`）；严禁写入 Token、密钥、用户隐私、未脱敏内部链接。
- **写入前查重**：先 `search`，同结论用 `update` 而不重复 `add`；`delete` 不可恢复，执行前先 `search`/`list` 确认 `memory_node_id`。
- **不重复**：`AGENTS.md`、git 提交、`.cnb.yml` 或仓库文档已覆盖的内容不入库；上轮刚判过的结论不重复判。
- **失败不阻断**：记忆读写失败只告警并继续任务，绝不中断主流程；接线自检默认只读（`list`/`search`），禁止为自检 `add` 污染共享记忆线，确需写测必须用隔离测试实体并清理。
- 收尾时简要汇报：`本轮新增 / 未新增（判断依据一句）`，留待用户确认或否决。

## 运行时预装能力（按需使用）

- **浏览器自动化**：Playwright + Chromium 已预装（`PLAYWRIGHT_BROWSERS_PATH=/ms-playwright`，含 CJK 中文字体）；优先用 `/app/scripts/browser-automation.js`（`title`/`text`/`html`/`shot`/`eval`）；自写 Playwright 脚本需补 `NODE_PATH="$(npm root -g)"` 并 `require('module')._initPaths()`，启动参数用 `chromiumSandbox: false`、`args: ['--no-sandbox', '--disable-dev-shm-usage']`；禁止重复执行 `playwright install`。
- **CodeQL**：CLI 已预装 `/opt/codeql`（Python / JS-TS / Java-Kotlin / C-C++ / Go，含标准查询包），直接 `codeql database create ...` / `codeql database analyze ...`，无需额外下载。

## 本仓库专属红线（astrbot_plugin_bmi_calculator；复制为全局 RULES.md 时请删除本节）

- **单位是斤**：`weight_kg = weight_jin * 0.5`，命令、工具、README、测试全链路不得改成 kg。
- **BMI 计算与分级**：阈值只在 `bmi_plugin/bmi/models.py` 的 `BMI_THRESHOLDS`，半开区间 `[lower, upper)`（25 归入 `25–30` 档，不得留下 24.9/25 之类缝隙）；改阈值必须同步 README 表格、i18n `config.*.hint` 与 `tests/test_calculator.py` 边界用例。
- **输入校验单一入口**：裸字符串统一走 `parse_input`（`^[0-9]+$` 整数，不接受小数/负号/空白）；身高 ≤ 300cm、体重 ≤ 1200 斤、BMI 必须落在 `[10, 100]`，越界抛 `BMIInputError(message_key)`；`calculate_bmi` 内会重复 `validate_input`，不得绕过。
- **分层与入口**：`bmi_plugin/bmi/` 领域层不得 import `astrbot`；`main.py` 只做编排与依赖注入（唯一命令 `@filter.command("bmi", alias={"bmi-calculator"})`，`yield event.plain_result(...)`，错误分支 `yield` 后 `return`）；编排链：`get_locale(umo)` → `parse_input` / `calculate_bmi` → `pick_tip` →（可选）`LLMClient.generate_advice` → `build_result_text`，计算、校验、文案拼接不进 `main.py`；新增模块在对应 `__init__.py` 的 `__all__` 导出。
- **i18n 与配置**：用户可见文案（含错误提示）放 `.astrbot-plugin/i18n/{zh-CN,en-US}.json` 的 `messages` 段，新增文案两份 locale 同步；命令侧按 locale，工具侧固定 zh-CN。不存在 `_init_config`，`self.config` 读取方必须自带默认值与类型容错（范式 `AIAdviceConfig.from_mapping`）；新增配置项四处同步：`_conf_schema.json` + 两份 i18n `config` 文案 + 读取方默认值 + README 配置表；提示语只读配置列表（非 `list` 当空），`pick_tip` 过滤非字符串与空白项后随机取一条，空列表返回空字符串且不抛错，输出层仅在非空时拼入，禁止硬编码 fallback。
- **AI 建议边界**：BMI 数值、分级、提示语永远由确定性代码产出，AI 只追加建议；失败（未配置 Provider / 超时 / 限流 / 空返回）记 `logger.warning` 后按纯规则输出，禁止异常逃逸；只向模型发送身高、体重、BMI、分级、提示语与语言名，禁止发送 `user_id`、昵称、`umo`、会话历史；重试 `max_retries + 1` 次（仅超时与 429/500/502/503/504，退避 `0.5 * 2**attempt` 秒，`CancelledError` 原样上抛）；限流按 `umo` 60 秒滑动窗口，`0`/负数不限；`ai_provider_id` 为空/纯空白时回退 `context.get_current_chat_provider_id(umo=umo)`，两者都拿不到抛 `ProviderUnavailableError` 并由 `main.py` 降级，禁止在配置层猜模型名；新增外部等待统一 `asyncio.wait_for`，禁止裸 `sleep` 或自建 timeout；Prompt 按 mtime 热加载、占位符用 `PromptLoader.render`（禁止 `str.format`），文件缺失或为空抛 `PromptLoadError`，文件不可访问时沿用上次成功缓存；全链路无持久化（不写 KV、不存用户档案、不留历史）。
- **Agent 工具契约**：工具名 `calculate_bmi`，参数 `height_cm` / `weight_jin`（number，必填），返回确定性文本、固定 zh-CN 文案；`call` 自行吞掉 `BMIInputError` 与参数类型错误，不向 Agent 运行时抛异常；改工具名/描述/参数同步 JSON Schema、README 与 `tests/test_astrbot_integration.py`。
- **测试与文档同步**：测试用 unittest（不是 pytest），`python3 -m unittest discover -s tests -v`；改 `bmi_plugin/` 逻辑必须同步补/改测试断言；用户可见变化同步 `CHANGELOG.md`（Keep a Changelog + 语义化版本）、`README.md`、两份 i18n，`metadata.yaml` 的 `version` 与 CHANGELOG 一致；本仓库没有 `docs/` 目录，禁止引用不存在的文档；`AstrBot/`、`astrbot/`、`.claude/` 是本地或 CI 产物且已忽略，禁止提交；手工联调把仓库放入 AstrBot 的 `data/plugins/astrbot_plugin_bmi_calculator/`（目录名须与 `metadata.yaml` 的 `name` 一致）；集成测试 `tests/test_astrbot_integration.py` 在缺少真实 AstrBot 或 pydantic 时整类 skip 属正常（CI 另将日志出现 `skipped` 判失败）。
- **CI 现状**：本仓库 `.cnb.yml` 已含 `main: push:` 的 `git-sync` 同步到 GitHub 镜像 `xiaomizhoubaobei/astrbot_plugin_bmi-calculator`，双端 PR 要求适用；`main: pull_request:` 仅单测 + 集成测试两条并行（集成日志出现 `skipped` 即失败，防假绿）；lint 不在流水线内，靠本地 `pre-commit run --all-files`；`$: vscode:` 是工作区装配与 OpenViking 记忆快照，勿混淆；恢复 stage 的 MCP 接线必须 `claude mcp add --transport http openviking http://127.0.0.1:1933/mcp`（缺 `--transport http` 会被当 stdio 静默失败）。
