# test-plan — 20270101-test-pyramid

> 本文件即本次变更的**测试计划**（先计划、后执行）。执行结果逐条回填到 §6。
> 原则：失败即失败。禁止删除断言、放宽断言、`skip`/`xfail`、移出收集范围、改预期值迎合实现。
> 未实际执行的用例必须登记为"未验证"（§7），不得默认通过。

---

## 1. 测试策略总览

### 1.1 为什么分层

现状只有 `integration` 一个 marker：跑一次全量要同时等 9s 的 docling 导入，且无法回答
"这次改动破坏的是单元逻辑还是对外契约"。分层后每层有独立的执行命令、独立的失败含义、独立的耗时预算，
定位缺陷时先跑最便宜的一层。

### 1.2 八层定义（一类型一文件）

| 层 | 文件 | marker | 被测边界 | 外部依赖 | 默认执行 | 耗时预算 |
| --- | --- | --- | --- | --- | --- | --- |
| L1 单元 | `tests/test_unit.py` | `unit` | 单个纯函数/单方法（`extract_sources`、`_content_to_text`、`Article.from_arxiv_result`、`first_lines`、`read_link`、`search_by_tavily`、`translate_text`） | 全部 mock | 是 | ≤5s |
| L2 组件 | `tests/test_component.py` | `component` | 单个服务内部装配（FastAPI `TestClient` + mock MCP/agent/model；MCP 8 个工具函数；streamlit `AppTest`） | mock 掉进程外调用 | 是 | ≤40s |
| L3 契约 | `tests/test_contract.py` | `contract` | 对外契约：`POST /research` 请求/响应 schema、流式分帧 `ENDOFTEXTSTREAM`、MCP 工具名/描述/参数 schema | 无 | 是 | ≤10s |
| L4 数据 | `tests/test_data.py` | `data` | 数据形态与边界：URL 归一化数据集、HTML 噪声、`web_search` JSON 变体、Unicode/全角标点、超长与编码 | 无 | 是 | ≤5s |
| L5 安全 | `tests/test_security.py` | `security` | 密钥不落日志/不落镜像、错误响应脱敏、依赖漏洞门禁脚本、`.dockerignore` 基线 | 无（读文件 + 捕获 stdout） | 是 | ≤5s |
| L6 集成 | `tests/test_integration.py` | `integration` | 真实 MCP(:8000) + 真实 API 链路 | 真实服务 + 凭据 | **否** | 30~120s |
| L7 E2E | `tests/test_e2e.py` | `e2e` | `docker compose` 三服务编排全链路 | Docker + 3 镜像 | **否** | 10~30min |
| L8 性能 | `tests/test_performance.py` | `performance` | SLA：抽取吞吐、首字节延迟、流式分块耗时 | 无（本地计时） | **否** | ≤30s |

### 1.3 执行命令

```bash
# 默认集合（单元+组件+契约+数据+安全；含覆盖率门禁）
.venv/bin/python -m pytest -q

# 单层执行
.venv/bin/python -m pytest -q -m unit
.venv/bin/python -m pytest -q -m component
.venv/bin/python -m pytest -q -m contract
.venv/bin/python -m pytest -q -m data
.venv/bin/python -m pytest -q -m security

# 需显式开启的层（--no-cov 避免 0 覆盖率触发 fail-under）
.venv/bin/python -m pytest -q -m integration --no-cov
.venv/bin/python -m pytest -q -m performance --no-cov
.venv/bin/python -m pytest -q -m e2e --no-cov     # 需先 docker compose build

# 收集数守卫（防用例被静默移出收集范围）
.venv/bin/python -m pytest --collect-only -q | tail -2
```

### 1.4 验收标准（业界基线 + 本项目约束）

| 维度 | 标准 | 强制性 |
| --- | --- | --- |
| 通过率 | 默认集合 100% 通过，0 skipped / 0 xfail | 硬门禁 |
| 行覆盖率（整体） | ≥ 80%（`src` 计入的 6 个模块，399 语句） | 硬门禁 |
| 核心模块 | `client_server.py` 行 ≥95%、分支 ≥90%；`research_server.py` 行 ≥90%、分支 ≥85% | 硬门禁（`coverage_gate.py`） |
| 用例零丢失 | 迁移后收集数 ≥ 迁移前 73 条 | 硬门禁（CI collect guard） |
| 缺陷保护 | 每条已知缺陷至少 1 条回归用例（分帧标记、URL 粘连、括号截断、工具返回值拍平、`urlparse` 抛错） | 硬门禁 |
| 分层可独立执行 | 每层 `-m <layer>` 收集数 > 0 | 硬门禁 |
| 离线纯净 | 默认集合不产生任何外网请求、不依赖 `.env` 真值 | 硬门禁（conftest 注入假值 + 关闭遥测） |
| flaky | 默认集合连跑 3 次同结果 | 建议 |
| 执行时长 | 默认集合 ≤ 120s（`research_server` 导入约 9s） | 观察项 |

---

## 2. 环境前置

| 项 | 要求 | 当前状态 |
| --- | --- | --- |
| Python | `.venv/bin/python` 3.12.12（本地） | 【已验证】 |
| 测试依赖 | pytest 8.3.4 / pytest-cov 7.1.0 / httpx 0.29.0（已在 `requirements-dev.txt`） | 【已验证】 |
| 假环境变量 | `DeepSeek_R1_0528`、`Doubao_Seed_16`、`Doubao_Seed_16_Flash`、`OPENAI_API_KEY`、`OPENAI_BASE_URL`、`SERPAPI_KEY`、`TAVILY_API_KEY` 由 `conftest.py` 注入假值 | 待建（T2） |
| 遥测 | `ANONYMIZED_TELEMETRY=False`（`browser_use/telemetry/service.py:47`） | 待建（T2） |
| 集成层 | 真实 MCP 8000 + API 8089/8080 + 有效 `.env` | 【已验证】需人工启动 |
| E2E 层 | Docker + 3 镜像已构建 | 【已验证】镜像未随 src 迁移重建 |
| 外网 | 仅集成 / E2E 需要 | — |

---

## 3. 既有用例迁移映射（硬性：零丢失）

实际执行结果（2027-01-01）：迁移前 73 条收集 → 迁移后 172 条收集（其中 73 条为迁移内容，其余为新增）。
逐文件处理方式如下，"断言是否改动"一栏全部为**否**。

| 原文件 | 处理方式 | 迁入层 / 文件 | 条数 |
| --- | --- | --- | --- |
| `test_extract_sources.py` | `git mv` 改名 + 顶部加 `pytestmark` | L1 `test_unit.py` | 29（含参数化展开） |
| `test_sources_extraction.py` | `git mv` 改名 + 顶部加 `pytestmark`（本身是表驱动数据用例，天然属数据层） | L4 `test_data.py` | 3 |
| `test_research_stream.py` | 拆分为三处：2 条纯函数 → 单元；8 条契约断言 → 契约；16 条装配/来源语义 → 组件；原文件删除 | L1/L2/L3 | 26 |
| `test_integration_smoke.py` | `git mv` 改名（marker 原本已是 `integration`） | L6 `test_integration.py` | 2 |
| `test_container_compose.py` | `git mv` 改名 + marker `integration`→`e2e` | L7 `test_e2e.py` | 9 |
| `test_pip_audit_gate.py` | `git mv` 改名 + 顶部加 `pytestmark` | L5 `test_security.py` | 6 |

> 拆分 `test_research_stream.py` 的共享替身（`_Chunk`/`_Msg`/`_Model`/`_Agent`/`_MCP`/`_post`/`_post_case`/`_split_meta`）
> 抽到 `tests/_fakes.py`，两个新文件 `from _fakes import ...`，**函数体与断言逐字未改**。
> 核对方式：迁移阶段先只做搬运，`pytest -q` 复跑到与迁移前完全一致的 `62 passed, 11 deselected`、
> `--collect-only` 73 条，确认零丢失后才开始新增用例。

---

## 4. 用例矩阵（新增用例，按层）

### L1 单元 `tests/test_unit.py`

| ID | 场景 | 前置 | 预期 | 目标覆盖 |
| --- | --- | --- | --- | --- |
| U-01 | 迁移：URL 抽取 26 条（含参数化） | 无 | 全通过 | `extract_sources` 100% |
| U-02 | `_content_to_text`：str / 块列表 / 混合块 / 缺 `text` 键 / 非 dict 块 / 非 str 非 list | 无 | 逐类型返回预期字符串 | `_content_to_text` 100% 分支 |
| U-03 | `Article.from_arxiv_result`：有 `/pdf/` 链接 / 无链接 | 构造假 `arxiv.Result` | `pdf_link` 分别非空 / `None`；日期格式 `%Y-%m-%d` | `Article` |
| U-04 | `first_lines`：正常文本 / 首块即超限 / 空串 | 无 | 返回首块，不抛异常 | `first_lines` |
| U-05 | `read_link`：正常 HTML（script/style/head 被忽略、块级标签产生换行）/ `URLError` / 超 10000 字符截断 / 其他异常 | monkeypatch `urlopen` | 四种返回形态 | `read_link` 90%+ |
| U-06 | `search_by_tavily`：请求方法与 URL、`Authorization: Bearer`、`max_results`、返回 `response.text` 原样 | monkeypatch `requests.request` | 断言 payload 字段与返回 | `search_by_tavily` |
| U-07 | `translate_text`：prompt 含目标语言、返回内容 `strip()` | monkeypatch `llm.invoke` | 断言入参与返回 | `translate_text` 100% |

### L2 组件 `tests/test_component.py`

| ID | 场景 | 前置 | 预期 | 目标覆盖 |
| --- | --- | --- | --- | --- |
| C-01 | 迁移：`/research` 装配 17 条 | mock 三件套 | 全通过 | `client_server` 主路径 |
| C-02 | `web_search`：Agent 返回 JSON 数组 → 结构化字符串；返回前置说明文字 → 回退原始文本；返回非法 JSON → 含 `Error parsing` 且带原文 | monkeypatch `research_server.Agent` | 三种分支 | `web_search` 全分支 |
| C-03 | `web_search`：`num_results` 截断、缺字段用默认值（`Untitled` / `web search`） | 同上 | 条数与默认值 | 同上 |
| C-04 | `web_search` / `browse_url`：`Agent.run` 抛异常 | 同上 | 异常向上传播（MCP 层统一处理） | 异常路径 |
| C-05 | `browse_url`：返回 `final_result()` 文本 | 同上 | 不出现 `AgentHistoryList` 对象 | `browse_url` |
| C-06 | `search_arxiv`：有 pdf 链接的被保留、无链接被过滤、`max_results` 生效 | monkeypatch `arxiv.Client` | 过滤与拼接格式 `\n\n-------\n\n` | `get_articles*` |
| C-07 | `extract_article_content` / `get_article_preview`：OCR 结果 `strip()`、`chunk_size` 生效 | monkeypatch `DocumentConverter` | 返回文本 | 对应工具 |
| C-08 | `search_by_api` / `LinkReader` / `Translator`：委派给下游函数 | monkeypatch 下游 | 参数透传一致 | 三个薄封装 |
| C-09 | streamlit `AppTest`：初始无报告 → 显示欢迎语 | `AppTest.from_file` | 存在 info 文案 | `main()` 首屏 |
| C-10 | streamlit `AppTest`：新建报告 → 出现表单与下拉 | 触发 `New Report` 按钮 | 表单存在 | 会话状态分支 |
| C-11 | streamlit `AppTest`：提交主题且 API 正常 → 报告渲染、sources 渲染 | mock `requests.post` 流式返回 | 报告与来源均出现 | 主流程 |
| C-12 | streamlit `AppTest`：API 返回 error JSON → 透出服务端错误 | 同上 | `st.error` 出现且含原因 | 错误透出（回归 20261231 缺陷） |
| C-13 | streamlit `AppTest`：空响应 → 提示 Empty response | 同上 | `st.error` 出现 | 空响应分支 |

### L3 契约 `tests/test_contract.py`

| ID | 场景 | 预期 |
| --- | --- | --- |
| K-01 | 迁移：分帧与元数据 9 条 | 全通过 |
| K-02 | `ResearchRequest`：缺 `topic` → 422；`depth`/`format` 缺省值分别 `shallow`/`markdown` | Pydantic 契约 |
| K-03 | 响应头 `content-type` 为 `text/plain` | 契约不变 |
| K-04 | 分帧格式：正文后 `\nENDOFTEXTSTREAM\n` + 单行合法 JSON，且 **仅出现一次** | 分帧稳定 |
| K-05 | 成功元数据键集合精确等于 `{report_complete, sources}`；失败分支精确含 `error` 且 `report_complete=false` | 元数据 schema |
| K-06 | MCP 工具表：名称精确等于 8 个工具集合，且每个含非空 description | 工具表契约（对 `mcp.list_tools()` 离线内省） |
| K-07 | 8 个工具的参数名与必填性快照（`web_search(query,num_results)` 等） | 参数契约 |
| K-08 | `sources` 元素结构精确为 `{"url": str}`，无 `title` 等额外键 | 数据契约 |

### L4 数据 `tests/test_data.py`

| ID | 场景 | 预期 |
| --- | --- | --- |
| D-01 | URL 归一化参数化数据集（≥16 组：大小写、尾斜杠、查询串、锚点、端口、全角标点、中文句号、百分号编码、Unicode 域名、相邻粘连、Markdown 链接、转义换行、方括号主机、超长 URL、混合协议、空串） | 逐组精确期望 |
| D-02 | 重复与顺序稳定性：同一 URL 多次出现保留首次位置 | 顺序与去重 |
| D-03 | HTML 噪声：`<script>/<style>` 内容不进入正文；块级标签产生空白分隔 | `read_link` 输出 |
| D-04 | `web_search` JSON 变体：纯数组 / 前置文字 / 非法 JSON / 数组含非对象元素 / 超 `num_results` | 解析分支 |
| D-05 | 编码与字符集：全角标点、Emoji、CRLF、NUL 字符、超长单行 | 不抛异常且结果可判定 |
| D-06 | 幂等性：同输入连续两次调用结果一致 | 幂等 |

### L5 安全 `tests/test_security.py`

| ID | 场景 | 预期 |
| --- | --- | --- |
| S-01 | 迁移：pip-audit 门禁 6 条（allowlist 语义、退出码） | 全通过 |
| S-02 | `.dockerignore` 含 `.env` 与 `.env.*` 且保留 `.env.example` | 密钥不入构建上下文 |
| S-03 | 3 个 Dockerfile 均不含 `COPY .env` | 密钥不入镜像层 |
| S-04 | 源码中不存在硬编码真实密钥形态（`sk-` 长串、`tvly-` 长串） | 无硬编码凭据 |
| S-05 | `/research` 异常分支回传的 `error` 不含 `OPENAI_API_KEY` 的假值 | 错误脱敏 |
| S-06 | 工具函数打印的工具输出不含 Authorization 头 | 日志脱敏 |
| S-07 | `read_link` 对非 http(s) scheme 的现状行为记录（当前会直接 `urlopen`） | 现状锁定 + 风险登记（Q-2） |

### L6 集成 `tests/test_integration.py`

| ID | 场景 | 前置 | 预期 |
| --- | --- | --- | --- |
| I-01 | 迁移：MCP 8 工具可发现 | 8000 存活 | 名称集合一致 |
| I-02 | 迁移：真实 `/research` 产出报告 | API 存活 + 凭据有效 | 含分界符、正文长度达标、sources 合法 |
| I-03 | 三服务探活（8000/8080/8501） | 全部启动 | 均可达 |
| I-04 | 真实链路性能：端到端 ≤300s | 同上 | 记录实测耗时（不阻断） |

> I-03 / I-04 属"扩展项"，若本轮未执行，登记到 §7 未验证。

### L7 E2E `tests/test_e2e.py`

| ID | 场景 | 前置 | 预期 |
| --- | --- | --- | --- |
| E-01 | 迁移：容器编排 10 条（三服务运行、0.0.0.0 绑定、openapi、streamlit 首页、容器互通、镜像内无 `.env`、posthog 可导入、MCP URL 注入） | 3 镜像已构建 | 全通过 |
| E-02 | 新增：镜像内 `/app` 存在 8 个业务 `.py` 且无 `src/` 嵌套 | 同上 | 迁移后布局正确 |

### L8 性能 `tests/test_performance.py`

| ID | 场景 | 预期（SLA） |
| --- | --- | --- |
| P-01 | `extract_sources` 处理 100KB 文本（约 500 URL） | P95 ≤ 500ms |
| P-02 | `extract_sources` 时间复杂度近似线性：10KB vs 100KB 耗时比 ≤ 20 倍 | 无平方级退化 |
| P-03 | `/research` 首字节延迟（mock 依赖）≤ 200ms | 心跳先行生效 |
| P-04 | 流式分块：1000 个分块全部透传，不丢块、不乱序 | 吞吐正确性 |
| P-05 | `_content_to_text` 处理 1 万块列表 ≤ 200ms | 拍平开销可接受 |

> 计时类断言统一用"相对阈值 + 宽裕上限"，并在用例内打印实测值，避免在共享机器上误报 flaky。

---

## 5. 覆盖率验收细则

| 对象 | 指标 | 阈值 | 强制方式 |
| --- | --- | --- | --- |
| 整体（`src` 6 模块，399 语句） | 行覆盖 | ≥ 80% | `pytest.ini --cov-fail-under=80` |
| `src/client_server.py` | 行 / 分支 | ≥95% / ≥90% | `.github/scripts/coverage_gate.py` |
| `src/research_server.py` | 行 / 分支 | ≥90% / ≥85% | 同上 |
| 新增函数 | 行 + 分支 | 100% | 人工评审（checklist） |

豁免（写入 `.coveragerc` 并附理由）：`browser_use/*`（vendored）、`src/graph.py`（死代码）、
`src/use_browser.py`（演示脚本，无服务职责）、`tests/*`、`.venv/*`。

---

## 6. 执行记录（执行后回填）

| 时间 | 命令 | 结果 | 输出摘要 |
| --- | --- | --- | --- |
| 2027-01-01 | `.venv/bin/python -m pytest -q`（改造前基线） | 通过 | `62 passed, 11 deselected`，`client_server.py 100%` |
| 2027-01-01 | `.venv/bin/python -m pytest --collect-only -q`（基线） | 通过 | `73` 条收集 |
| 2027-01-01 | 迁移阶段复跑 `pytest -q`（仅搬运、未加新用例） | 通过 | `62 passed, 11 deselected`，与基线完全一致 |
| 2027-01-01 | 迁移阶段 `--collect-only -q` | 通过 | `73` 条，零丢失 |
| 2027-01-01 | `pytest -q -m unit --no-cov` | 通过 | 46 passed |
| 2027-01-01 | `pytest -q -m component --no-cov` | 通过 | 39 passed |
| 2027-01-01 | `pytest -q -m contract --no-cov` | 通过 | 16 passed |
| 2027-01-01 | `pytest -q -m data --no-cov` | 通过 | 37 passed |
| 2027-01-01 | `pytest -q -m security --no-cov` | 通过 | 17 passed |
| 2027-01-01 | `pytest -q -m performance --no-cov -s` | 通过 | 6 passed；实测 `extract_sources(500 url / 20889 bytes)=3.8ms`、线性比 `3.2x`、首字节 `2.5ms`、1000 分块 `missing=0`、`_content_to_text(1 万块)=0.9ms`、空工具输出请求 `2.6ms` |
| 2027-01-01 | `pytest -q`（最终默认集合） | 通过 | `155 passed, 17 deselected in 29.15s`；`TOTAL 96%`；`Required coverage 80% reached` |
| 2027-01-01 | `pytest --collect-only -q` | 通过 | `155/172 tests collected`（基线 172：单元 46 + 组件 39 + 契约 16 + 数据 37 + 安全 17 + 集成 2 + E2E 9 + 性能 6） |
| 2027-01-01 | `coverage json` + `coverage_gate.py` | 通过 | `client_server 100%/100%`、`research_server 100%/100%`，exit 0 |
| 2027-01-01 | `compileall -q src` / `ruff check .` / `mypy` | 通过 | 无输出 / All checks passed / Success |
| — | `pytest -q -m integration --no-cov` | **未验证** | 需真实 MCP+API 与有效凭据，本轮未启动服务 |
| — | `pytest -q -m e2e --no-cov` | **未验证** | 需重建 3 个镜像 |

### 6.1 覆盖率实测（`pytest -q` 的 term-missing 输出）

| 模块 | 语句 | 未覆盖 | 分支 | 分支未覆盖 | 覆盖率 |
| --- | --- | --- | --- | --- | --- |
| `src/client_server.py` | 91 | 0 | 20 | 0 | 100% |
| `src/research_server.py` | 111 | 0 | 10 | 0 | 100% |
| `src/read_link.py` | 35 | 0 | 10 | 0 | 100% |
| `src/search_api.py` | 21 | 0 | 0 | 0 | 100% |
| `src/translate_api.py` | 10 | 0 | 0 | 0 | 100% |
| `src/streamlit_app.py` | 131 | 17 | 36 | 2 | 89% |
| **TOTAL** | **399** | **17** | **76** | **2** | **96%** |

> `src/graph.py`（死代码）与 `src/use_browser.py`（演示脚本）按 `.coveragerc` 豁免，不计入 TOTAL。

---

## 7. 未验证登记

| 项 | 未验证原因 | 解除条件 | 风险影响 |
| --- | --- | --- | --- |
| L7 E2E（容器，9 条） | src 迁移后未重建镜像（20~25 分钟 + 磁盘压力）；本轮容器已 `docker compose down` | `docker compose build` 后 `-m e2e` | 迁移后的容器布局只能靠静态断言保护 |
| L6 集成（2 条） | 需真实 MCP(8000)+API 与有效凭据，本轮未启动服务 | 提供 `.env` 且服务重启到最新代码 | 真实链路回归依赖人工 |
| L8 性能 CI 标定 | 计时断言在本机跑通（首字节 2.5ms / 上限 200ms），未在 CI runner 上标定 | CI 实跑一次 | 阈值余量约 80 倍，误报风险低 |

## 8. 已知不通过项 / 本轮新发现的缺陷

| ID | 状态 | 现象 | 证据 | 是否本次引入 |
| --- | --- | --- | --- | --- |
| Q-2 `read_link` 无协议白名单 | 未修复（仅锁定现状） | `file://` 被直接 `urlopen`，可读本机文件；内网地址同理 | `tests/test_security.py::test_read_link_should_open_file_scheme` | 否（存量） |
| Q-3 `read_link` 丢正文 | 未修复（仅锁定现状） | `<meta>` 是 void 元素，进入忽略态后无同名 endtag 清除，导致 meta 之后正文全部丢失（真实网页几乎都带 meta） | `tests/test_data.py::test_read_link_drops_all_text_after_void_meta_tag` | 否（存量） |
| Q-4 错误信息未脱敏 | 未修复（仅锁定现状） | 异常分支 `str(e)` 原样回传，上游报错含敏感片段时会透到 UI | `tests/test_security.py::test_error_branch_forwards_upstream_message_verbatim` | 否（存量） |

> 三条缺陷均**只记录不修改**（用户明确选择"不重构，测试侧规避"）。
> 修复时的做法：先改对应用例为"期望正确行为"（红），再改 `src/read_link.py` / `src/client_server.py` 使其转绿。
