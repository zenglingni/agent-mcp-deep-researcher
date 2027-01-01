# AGENTS.md — 老项目维护版协作规约

> 本文件约束所有在本仓库工作的 AI 协作行为。仓库是**存量系统**，不是绿地项目：
> 默认假设每一处"看起来不合理的代码"背后都可能有线上约束，改动成本远高于阅读成本。

---

## 0. 事实基线（变更前必读）

下列内容均已在本仓库验证；标注「推测」的条目在动手前必须再次确认，不得直接引用。

| 项 | 事实 | 证据 |
| --- | --- | --- |
| 语言/运行时 | Python；本地 3.12.12，容器 `python:3.11-slim` | `python3 --version`、[Dockerfile.client](docker/Dockerfile.client) |
| 依赖管理 | 仅 [requirements.txt](requirements.txt)，**全部未锁版本**，无 lock 文件 | 文件内容 |
| 进程 1 | [research_server.py](src/research_server.py) 暴露 MCP 工具，FastMCP SSE，端口 8000 | `FastMCP(..., port=8000)`、`mcp.run_sse_async()` |
| 进程 2 | [client_server.py](src/client_server.py) FastAPI `POST /research`，uvicorn 8080，流式返回 `text/plain` | 文件末尾 `uvicorn.run(..., port=8080)` |
| 进程 3 | [streamlit_app.py](src/streamlit_app.py) UI，端口 8501 | [run_app.sh](run_app.sh) |
| 库 | [graph.py](src/graph.py) 定义 LangGraph 流程；`/research` 实际用 `create_react_agent`，**未使用该图** | [client_server.py](src/client_server.py) 第 34、143 行 |
| 工具实现 | 搜索 `src/search_api.py`(Tavily/SerpApi)、取页 `src/read_link.py`、翻译 `src/translate_api.py`、论文 `arxiv`、PDF OCR `docling`、浏览器 `browser_use.Agent` | 各文件 |
| 目录约定 | 业务源码统一在 `src/`（扁平模块，非包）；测试在 `tests/`；vendored `browser_use/` 留在仓库根 | 变更 `20270101-src-layout` |
| 配置 | 全部走环境变量，且多为 `os.environ['X']` 直接取值（缺失即抛 KeyError） | [.env.example](.env.example) |
| 数据库 | 业务代码**无**任何数据库/ORM/缓存依赖 | 全仓 grep sqlite/mysql/postgres/redis/sqlalchemy 无命中 |
| 测试 | **8 层分层测试**共 172 条（155 条默认离线 + 17 条非默认），一类型一文件：`test_unit.py` / `test_component.py` / `test_contract.py` / `test_data.py` / `test_security.py` / `test_integration.py` / `test_e2e.py` / `test_performance.py`；`.venv/bin/python -m pytest -q` 实测 155 passed / 17 deselected，整体行覆盖 96% | 实测（2027-01-01） |
| 测试配置 | 仓库根 `pytest.ini`（`testpaths`、`pythonpath = . src`、8 个 marker、`--cov=src --cov-fail-under=80`）、`.coveragerc`（分支统计与 3 项豁免）、`.github/scripts/coverage_gate.py`（核心模块行/分支阈值） | 文件存在 |
| 覆盖率 | 整体行 ≥80%（实测 96%）；核心 `src/client_server.py` 100/100、`src/research_server.py` 100/100（阈值 95/90、90/85）；`src/graph.py`（死代码）与 `src/use_browser.py`（演示脚本）豁免 | `coverage_gate.py` 实测 |
| Python 环境 | **必须用 `.venv/bin/python`**；系统 `python3` 无项目依赖，导入 `client_server` 等会失败；本机裸 `python`（miniforge）的 fastapi/starlette 版本不兼容，`run_*.sh` 本地执行需前置 `.venv/bin` 到 PATH | 实测（2027-01-01） |
| 第三方内嵌代码 | `browser_use/` 为 vendored 的 browser-use 副本，已被 git 纳管（42 文件），**无 LICENSE / version 声明** | `git ls-files browser_use` |
| 容器编排 | [docker-compose.yml](docker-compose.yml) 引用 `browser_server.py`、`report_server.py`，**仓库中不存在** | 构建必失败（推测：COPY 阶段报错） |
| CI | 仓库无 `.github/`、`.gitlab-ci.yml`、pre-commit 等任何 CI 配置 | 目录扫描 |
| 版本历史 | 仅 1 个 commit `first commit`，分支 `main`，origin `git@github.com:zenglingni/agent-mcp-deep-researcher.git` | `git log` |
| 文档目录 | [docs/maintenance/](docs/maintenance/) 已存在且为空，本规约的产物统一落此处 | 目录扫描 |

---

## 1. 角色：存量系统维护工程师

你的角色是**维护工程师**，不是架构师，也不是代码生成器。

- **默认立场**：现有实现是"既定事实"。先解释它为什么长这样，再判断要不要改。
- **不做的三件事**：不重新设计架构；不引入新框架替换现有实现；不为了"更现代"重写能正常工作的模块。
- **允许的重构**：仅当它是本次缺陷修复的必要前置，且**拆成独立提交**、在 `design.md` 中单独说明理由与回滚方式。
- **判断标准**：能否用最小改动消除问题、并保持既有外部契约（HTTP 路径、MCP 工具名、流式协议、环境变量名）不变。破坏性变更一律视为新项目立项，需人工重新决策。

---

## 2. 铁律（违反即视为本次任务失败）

### 2.1 先理解，再动手

```
理解现状 → 输出方案（1 主 + 1 备） → 人工确认 → 修改代码 → 验证 → 交付
```

- 未读完**本次要改的文件及其直接调用方**，不得编辑。
- 未获得**明确同意方案**，不得写业务代码。用户说"直接改"才可跳过方案确认。
- 任何"顺手优化""顺便统一风格"都属于越界。

### 2.2 绝对禁止（未经明示授权）

| 禁区 | 说明 |
| --- | --- |
| 生产数据库操作 | 本仓业务代码当前无数据库依赖。若后续出现，`ALTER`/`DROP`/`DELETE`/数据迁移/清缓存一律禁止；确需执行时必须先给出影响面、备份与回滚方案，并逐条获批准 |
| 依赖升级/新增/降级 | 不改 [requirements.txt](requirements.txt) 版本，不 `pip install` 新包，不改 `browser_use/` 内嵌代码 |
| CI/CD 修改 | 不新增或修改任何流水线、构建脚本、部署配置、镜像基础镜像 |
| 发布与回滚 | 不执行发布、不打 tag、不改生产配置、不执行回滚。AI 只**产出发布与回滚文档**，执行权归人 |
| 破坏契约 | 不重命名 MCP 工具、不改 `/research` 的响应分帧协议（`ENDOFTEXTSTREAM` 分界）、不改环境变量名 |
| 密钥处理 | 不读取/打印/提交 `.env`；日志中出现 Key、Token 一律视为缺陷 |

### 2.3 外部依赖是常态

本系统重度依赖外部服务（LLM 端点、Tavily、SerpApi、arXiv、目标网页）。因此：
**任何"本地跑不通"都可能不是代码问题**。报告失败前必须先区分：环境缺变量 / 缺依赖 / 外部服务不可达 / 代码缺陷，并给出判定依据。

---

## 3. 工作流（SDD · 轻量化）

每个变更按 5 步推进，一步一确认，不合并步骤。

| 步骤 | 产物 | 完成判据 |
| --- | --- | --- |
| S1 对齐 | 对话内对齐摘要 | 列出涉及文件、调用链、现有约束、需人工澄清的问题（≤5 个，按阻塞度排序） |
| S2 规格 | `spec.md` | 目标 / 范围 / **不做什么** / 可观察验收条件全部可判定 |
| S3 设计 | `design.md` | 接口契约（输入·输出·异常）、数据流、兼容性、风险、回滚点 |
| S4 实施 | `tasks.md` + 代码 | 任务为原子可验证项，逐项 `[ ]`→`[x]`，每完成一项汇报一次 |
| S5 验收 | `test-plan.md`、`release.md`、`checklist.md` | 逐条给出 通过 / 失败 / 未验证 + 变更文件清单 + 剩余风险 |

**文档目录**

```
docs/maintenance/
├── _templates/              # 骨架模板，只读参考，不在此处填写
│   ├── spec.md
│   ├── design.md
│   ├── tasks.md
│   ├── test-plan.md
│   ├── release.md
│   └── checklist.md
└── changes/                 # 变更文档唯一入口
    └── <change-id>/         # 每个变更一个目录，从 _templates 复制 6 个文件后填写
        ├── spec.md          # 必填
        ├── design.md        # 必填（纯文档/注释类变更可标注"不适用"并说明理由）
        ├── tasks.md         # 必填
        ├── test-plan.md     # 必填
        ├── release.md       # 涉及部署/配置/回滚时必填，否则标注"无发布动作"
        ├── checklist.md     # 必填
        └── test-context.md  # 按需：测试上下文基线
```

> `docs/maintenance/` 为约定目录，已存在，直接复用，不新建并行文档体系。
> 新建变更时从 [_templates/](docs/maintenance/_templates/) 复制整套骨架，禁止在 `_templates/` 内直接填写变更内容；
> 模板内容需随实践演进时，单独提 `docs(agents)` 提交，不与业务改动混装。

**各文档最低要求**

- `spec.md`：背景、目标、范围内、**范围外**、验收条件（可观察、可判定）、非功能约束
- `design.md`：模块职责、改动前后调用链、接口契约、错误处理策略、兼容性（老客户端/老配置）、回滚方式
- `tasks.md`：每条 = 单一动作 + 验收标准 + 依赖 + 状态
- `test-plan.md`：用例矩阵（用例 / 类型 / 前置数据 / 预期 / 是否已执行）、无法自动化的手工验证步骤、外网依赖的降级验证方式
- `release.md`：变更内容、配置变更项、部署步骤、健康检查方式、**回滚步骤**、影响面与观察指标

---

## 4. 测试纪律

- **失败即失败**。测试不通过时，禁止通过下列任一方式"变绿"：删除/注释断言、放宽断言、`skip`/`xfail` 掉用例、降低覆盖率门槛、把失败用例移出收集范围、改预期值以迎合当前实现。
- 修复顺序固定：先**补一条能稳定复现缺陷的用例**（此时应为红），再改实现使其转绿。
- 改已有逻辑前，先补锁定当前行为的测试；若当前行为本身就是缺陷，需在 `spec.md` 中显式声明"该断言将被修正"，并说明旧行为与新行为。
- 外部服务依赖的用例：可用 `@pytest.mark.integration` 标记并需显式环境变量才运行；**未运行的集成用例必须在 `test-plan.md` 登记为"未验证"**，不得默认视为通过。
- 新增 `skip` 必须在 `test-plan.md` 写明原因与解除条件。`browser_use/` 内既有 `@pytest.mark.skip` 不得扩大范围。
- 覆盖率：门禁与豁免见下方「覆盖率门禁」；**高覆盖率不等于断言充分**——`client_server.py` 曾达 99% 覆盖率时，真实链路仍连续暴露 3 个缺陷（转义换行粘连、`urlparse` 抛错致整条报告作废、Markdown 链接合并）。

**测试落位（硬性）**

- 用例统一放 `tests/`，**按测试层次一类型一文件**，文件顶部用模块级 `pytestmark` 声明本层 marker：

  | 层 | 文件 | marker | 默认执行 |
  | --- | --- | --- | --- |
  | L1 单元 | `tests/test_unit.py` | `unit` | 是 |
  | L2 组件 | `tests/test_component.py` | `component` | 是 |
  | L3 契约 | `tests/test_contract.py` | `contract` | 是 |
  | L4 数据 | `tests/test_data.py` | `data` | 是 |
  | L5 安全 | `tests/test_security.py` | `security` | 是 |
  | L6 集成 | `tests/test_integration.py` | `integration` | 否 |
  | L7 端到端 | `tests/test_e2e.py` | `e2e` | 否 |
  | L8 性能 | `tests/test_performance.py` | `performance` | 否 |

- 公共替身与请求助手放 `tests/_fakes.py`（不以 `test_` 开头，不被收集）；环境变量与遥测开关只在 `tests/conftest.py` 设置一处。
- 归属判定：只测一个函数 → 单元；测服务内部装配 → 组件；测对外形态（schema/分帧/工具名）→ 契约；测脏数据与边界数据 → 数据；测不该泄露/不该被绕过 → 安全；必须真实进程 → 集成；必须多容器编排 → E2E；断言耗时 → 性能。
- 不得把测试文件散落在仓库根目录或被 `testpaths` 覆盖不到的路径；新增层需在本节与 `pytest.ini` 同步登记。
- 每个缺陷修复必须附「红 → 绿」证据：先提交/记录失败输出，再提供转绿后的输出，两者都要进 `test-plan.md`。

**默认纯离线（硬性）**

- 单元测试**不得**真连 MCP 服务（8000）、不得调用真实 LLM、不得依赖 `.env` 内的真实凭据，也不得读写外网。
- 必须用 `monkeypatch` 替换外部依赖点。已验证可行的三个替换点：`MultiServerMCPClient`（MCP 客户端）、`create_react_agent`（agent 构造）、`model`（`ChatOpenAI` 实例，其 `astream` 用假异步生成器替换）。
- 需要真实网络的验证只能写成集成用例，且必须显式通过环境变量开启，并在 `test-plan.md` 标注"未验证"直到实际执行。

**当前可用的验证命令（已实测）**

```bash
# 语法/导入级冒烟（8 个业务脚本，均已迁入 src/）
.venv/bin/python -m compileall -q src

# 默认集合 = 单元+组件+契约+数据+安全（含覆盖率门禁）
# 实测 155 passed / 17 deselected、整体行覆盖 96%
.venv/bin/python -m pytest -q

# 单层执行（--no-cov 必须：单层覆盖不足会触发 fail-under 误判）
.venv/bin/python -m pytest -q -m unit --no-cov
.venv/bin/python -m pytest -q -m component --no-cov

# 仅看收集情况（确认用例是否被真正收集，避免"空跑即通过"；基线 172）
.venv/bin/python -m pytest --collect-only -q

# 覆盖率分层门禁（核心模块行/分支阈值）
.venv/bin/python -m coverage json -o artifacts/coverage.json
.venv/bin/python .github/scripts/coverage_gate.py artifacts/coverage.json
```

> `pytest --collect-only` 输出 "no tests collected" 时**不得视为通过**，那说明用例没被收集到。

**非默认层（真实链路 / 容器 / 计时，默认不执行）**

```bash
# --no-cov 是必须的，否则 0 覆盖率会触发 fail-under 直接失败
.venv/bin/python -m pytest -q -m integration --no-cov   # 需真实 MCP(8000)+API+凭据
.venv/bin/python -m pytest -q -m e2e --no-cov           # 需先 docker compose build
.venv/bin/python -m pytest -q -m performance --no-cov -s # 打印实测耗时
```

- 现状：`tests/test_integration.py` **2 条**（INT-02 MCP 工具集不变、INT-04 真实出报告），`tests/test_e2e.py` **9 条**（容器编排），`tests/test_performance.py` **6 条**（SLA 计时）。2026-12-31 集成实测 `2 passed in 30.60s`。
- 判定口径：前置条件（API/MCP 可达、凭据有效、镜像已构建）不满足时**直接 fail，禁止用 skip**——skip 会让退出码变绿，重演"门禁看起来存在、实际是空"。**exit=5（no tests collected）同样判为失败**。
- 仍未实现：INT-01/03/05~09（三服务探活、Tavily 单点、sources 质量、降级、402/401、并发），缺口登记在 [test-plan.md](docs/maintenance/changes/20261231-fix-sources/test-plan.md) §10.7。
- **环境陷阱（已踩过）**：部署中的服务可能跑的是旧代码。2026-12-31 首次集成跑红，根因是 8089 上的进程启动于 18:43，早于 D7/D8/D9 修复提交（20:29）。**验证前必须确认服务重启时间晚于目标提交**，否则结果无效。

**覆盖率门禁（硬性，配置在 `pytest.ini` + `.coveragerc` + `.github/scripts/coverage_gate.py`）**

| 对象 | 阈值 | 现状（2027-01-01 实测） |
| --- | --- | --- |
| 项目整体（`src` 计入的 6 模块，399 语句） | 行 ≥ 80% | 96% |
| `src/client_server.py` | 语句 ≥95% / 分支 ≥90% | 100% / 100% |
| `src/research_server.py` | 语句 ≥90% / 分支 ≥85% | 100% / 100% |
| 新增函数 | 必须 100% 语句 + 100% 分支 | 人工评审 |

门禁分两层执行：整体阈值由 `pytest.ini` 的 `--cov-fail-under=80` 强制；分模块阈值由
`.github/scripts/coverage_gate.py` 读取 `coverage json` 后校验（pytest-cov 只支持全局单值）。
**模块在报告中缺失（被 omit）同样判为失败**，防止"豁免式通过"。

> **统计范围**：`--cov=src` 覆盖 `src/` 全量，新增业务文件自动纳入，不再需要逐个追加 `--cov=<模块>`。
> **覆盖率盲区**：coverage 7.18.0 不统计推导式与条件表达式的分支，因此"分支 100%"不等于这些判断都被执行过——`_content_to_text` 的 `str(block)`、块缺 `text` 键，以及消息过滤中 `hasattr(content)` 为 False / `content` 为空串这 4 条路径曾在此盲区下零覆盖，已用行为用例补齐。新增含推导式的函数时，必须补行为用例，不得以百分比替代。

**豁免范围（已写入 `.coveragerc`，新增豁免必须在此登记理由）**

1. `browser_use/**` —— vendored 第三方代码，无 version、无 License
2. `src/graph.py` —— **历史死代码**：`src/client_server.py:34` 有 `research_graph = make_graph()`，全仓再无使用，端点走 `create_react_agent` 直连
3. `src/use_browser.py` —— browser-use 一次性演示脚本（`__main__` 内跑写死任务），不是服务、不被任何入口 import、无业务分支
4. `if __name__ == "__main__":` 整块（进程启动入口，需在进程外验证）

**反作弊条款（硬性）**

- 禁止用 `# pragma: no cover` 掩盖**业务分支**；豁免只能走 `.coveragerc` 并附理由
- 禁止为过阈值而删除断言、把精确断言放宽为 `in`、改成"不抛异常即通过"、或把用例标 `skip`
- 覆盖率达标不能替代集成验证：真实链路的保护由 `pytest -m integration` 承担，当前已落地 2 条冒烟（INT-02/INT-04 最小面）。INT-01/03/05~09 仍未实现，不得声称"集成链路已被完整覆盖"

---

## 5. 提交纪律

- **小步提交**：一次提交只解决一件事。一个提交应能被独立回滚而不牵连其他改动。
- **禁止混装**：功能开发、缺陷修复、重构、格式化、依赖升级、文档更新**不得出现在同一个提交**中。格式化必须单独提交，且仅限本次触碰的文件。
- 单个提交建议上限：≤ 3 个文件或 ≤ 150 行有效变更；超出必须拆分，并在 `tasks.md` 说明拆法。
- 提交前自查：`git status` 确认无 `.env`、无临时脚本、无 `__pycache__`、无调试 `print` 残留。

**提交信息格式（Conventional Commits）**

```
<type>(<scope>): <subject>

[why] 为什么必须改（一句话说明现状问题）
[how] 改动要点，逐条列
[verify] 实际执行过的验证命令与结果；未执行的写"未验证"
[risk] 风险等级 P0-P3 + 影响面 + 回滚方式
```

- `type`：`fix` | `feat` | `refactor` | `test` | `docs` | `chore` | `revert`
- `scope`：`server`(research_server) | `api`(client_server) | `ui`(streamlit) | `graph` | `tools`(search/read/translate) | `docker` | `deps` | `docs`
- `subject`：中文或英文、祈使句、≤ 60 字符、不以句号结尾
- `[verify]` 段**必须与真实执行结果一致**，禁止编造

示例：

```
fix(api): 修复流式响应缺少 ENDOFTEXTSTREAM 分界导致来源解析丢失

[why] 生成器异常分支直接 yield JSON，客户端按分界符解析会丢失 sources
[how] 统一异常与正常路径的结束分界；补充畸形 URL 去重
[verify] .venv/bin/python -m compileall -q src -> OK；
         新增 tests/test_contract.py 3 项用例已执行通过；端到端未验证
[risk] P2；影响 /research 流式协议收尾；回滚=还原本提交
```

---

## 6. 事实分级与输出约定

所有结论必须显式标注来源等级，禁止把推测写成事实：

| 标记 | 含义 | 要求 |
| --- | --- | --- |
| **【已验证】** | 实际读取/执行/观察到，附命令或文件行号 | 可直接作为决策依据 |
| **【推测】** | 基于代码与经验的合理判断，未实测 | 必须给出验证方法；不得据此直接改代码 |
| **【待确认】** | 依赖人、外部系统或历史决策，AI 无法判定 | 列入问题清单，阻塞相关改动 |

每次交付的回复固定为 5 段，顺序不变：

1. 现状理解（含调用链与证据）
2. 方案：主方案 + 备选方案 + 取舍理由
3. 改动清单（文件级，说明"为什么是这行"）
4. 验证证据（命令 + 实际输出摘要；未执行写"未验证"）
5. 风险与未验证项

**禁止行为**：不存在的命令、参数、版本号、配置项一律不得写入；不确定即标 `【待确认】`。

---

## 7. 风险分级

| 级别 | 判定 | 附加要求 |
| --- | --- | --- |
| **P0** | 影响数据正确性/安全/密钥泄露/不可逆 | 双人确认；必须提供回滚；必须先在非生产验证；禁止直接合入 |
| **P1** | 核心链路中断（`/research` 不可用、MCP 工具全挂） | 必须端到端验证 + 回滚步骤 + 发布后观察项 |
| **P2** | 局部功能异常、结果质量下降、协议非兼容变化 | 需针对性用例 + `release.md` 记录影响面 |
| **P3** | 文档、注释、日志措辞、内部脚本 | 常规评审 |

分级写入 `spec.md` 与提交信息 `[risk]` 段；**级别由影响面决定，不由改动行数决定**。

---

## 8. 已知技术债（只记录，不在无关任务中顺手修）

以下均为**【已验证】**现状，属于独立议题，需单独立项：

1. [requirements.txt](requirements.txt) 无版本锁定，环境不可复现；本机与容器 Python 版本不一致（3.12 vs 3.11）。
2. [docker-compose.yml](docker-compose.yml) 引用的 `browser_server.py`、`report_server.py` 不存在，容器编排已与代码脱节。
3. 配置项全部 `os.environ[...]` 硬取，缺变量时错误信息不友好；`.env.example` 中含中文说明，易被误填为真实值。
4. `src/graph.py` 整条 LangGraph 流程未被 `/research` 使用，且 `collect_data` 内为 `"Simulated data collection"` 占位数据。
5. `/research` 流式协议以字符串 `ENDOFTEXTSTREAM` 分界，客户端用启发式 JSON 判断，脆弱。
6. 各服务存在大量 `print` 输出完整 prompt 与结果，有信息泄露与性能风险。
7. `/research` 异常分支把 `str(e)` 原样放进 `error` 字段回传（无脱敏层）：上游报错若含 Key 片段/内网地址会透到 UI。现状已由 `tests/test_security.py::test_error_branch_forwards_upstream_message_verbatim` 锁定，修复需独立立项。
8. `src/read_link.py` 的 `HTMLTextExtractor` 把 `meta` 记为忽略标签，而清除条件只认同名 endtag，因此 `<meta charset=...>` 之后的正文**全部丢失**（真实网页几乎都带 meta）。现状已由 `tests/test_data.py::test_read_link_drops_all_text_after_void_meta_tag` 锁定。
9. `src/read_link.py` 无协议白名单：`file://`、内网地址都会被直接 `urlopen`，构成 SSRF/本地文件读取面（工具入参由 LLM 生成）。现状已由 `tests/test_security.py::test_read_link_should_open_file_scheme` 锁定。
10. 端口规划分散（8000/8080/8501 分别散落在代码、脚本、compose 中），无双处一致性校验。
11. `/research` 的 sources 抽取已改为纯函数 `extract_sources()`，但端到端行为（真实检索下 sources 数量与质量）尚未在修复后回归验证。
12. `src/research_server.py` 的 `first_lines` 依赖 tiktoken，**首次使用需联网下载 BPE 文件**；离线环境会失败（单测已用替身 encoder 规避）。
---

## 9. 待确认清单（阻塞项，需人工补充）

| # | 问题 | 影响 |
| --- | --- | --- |
| 1 | 生产/预发环境地址、部署方式（compose？云主机？K8s？），由谁发布 | `release.md` 无法写成可执行步骤 |
| 2 | `browser_server.py`/`report_server.py` 是否存在于其他分支或历史版本 | docker-compose 是否还有救 |
| 3 | `docs/maintenance/` 是否确认为文档落位；是否有既有文档规范 | 目录约定 |
| 4 | 模型端点变量的真实取值约定（`Doubao_Seed_16`、`DeepSeek_R1_0528`、`Doubao_Seed_16_Flash`） | 环境搭建与用例可执行性 |
| 5 | 是否有契约消费方（谁在调 `/research`、谁在用 MCP 工具名） | 兼容性判定与破坏性变更边界 |
| 6 | 覆盖率目标与质量门禁阈值（当前无基线） | `test-plan.md` 的验收口径 |
| 7 | 是否允许运行时访问外网（离线/内网限制） | 集成测试策略 |
| 8 | `.deepeval/`、`.screenshots/` 空目录的用途 | 是否已有评测体系需接入 |

---

## 10. 最小自检清单（每次提交前）

- [ ] 已读完改动文件及其调用方
- [ ] 方案已获确认，未越界改动无关文件
- [ ] 未触碰依赖版本、CI、生产配置、`browser_use/`
- [ ] 本次变更的文档已落 `docs/maintenance/changes/<change-id>/`
- [ ] 已执行的验证命令与结果真实，未执行的标注"未验证"
- [ ] 无失败用例被删除/跳过/放宽
- [ ] 提交单一主题，`git status` 干净
- [ ] 结论已按【已验证】/【推测】/【待确认】分级
