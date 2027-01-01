# design — 20270101-test-pyramid

## 1. 涉及模块与调用链

| 模块 | 被哪一层覆盖 | 覆盖手段 |
| --- | --- | --- |
| `src/client_server.py` | L1（`extract_sources`/`_content_to_text`）、L2（`/research` 装配）、L3（契约） | 纯函数直调 + `TestClient` + monkeypatch `MultiServerMCPClient`/`create_react_agent`/`model` |
| `src/research_server.py` | L1（`Article`/`first_lines`）、L2（8 个工具）、L3（工具表） | monkeypatch `Agent`/`arxiv.Client`/`DocumentConverter`/下游函数 |
| `src/streamlit_app.py` | L2 | `streamlit.testing.v1.AppTest` + monkeypatch `requests.post` |
| `src/read_link.py` | L1 / L4 | monkeypatch `urllib.request.urlopen` |
| `src/search_api.py` | L1 / L2 | monkeypatch `requests.request`、`serpapi.search` |
| `src/translate_api.py` | L1 | monkeypatch `llm.invoke` |
| `src/graph.py` | 不覆盖 | 死代码，继续豁免 |
| `browser_use/` | 不覆盖 | vendored，禁止改动 |

测试执行调用链（默认集合）：

```
pytest → tests/conftest.py（注入假环境变量 + 关闭遥测）→ 各层模块 import src/*
        → monkeypatch 替换进程外依赖 → 断言 → coverage 汇总 → coverage_gate.py
```

## 2. 关键设计决策

### D1 一类型一文件 + 模块级 `pytestmark`

每个文件顶部 `pytestmark = pytest.mark.unit`（依此类推）。配合 `--strict-markers`：
未注册的 marker 直接报错，忘记声明 marker 的用例会被默认组合过滤掉，不可能"混进默认集合"。

理由：比按目录分层更贴合用户"每个测试项对应一个文件"的要求，也让 `pytest -m <layer>` 与文件一一对应。

### D2 离线纯净由 conftest 统一保障

`tests/conftest.py` 在**导入任何业务模块之前**完成三件事：

1. `os.environ.setdefault(...)` 注入 7 个假变量（`OPENAI_API_KEY=sk-test-placeholder` 等），
   业务模块的 `os.environ['X']` 硬取才不会 `KeyError`；
2. `ANONYMIZED_TELEMETRY=False`，阻止 `browser_use` 打点；
3. 提供公共 fixture：`fake_env`、`repo_root`、`mcp_tool_table`（离线内省 8 个工具）、`captured_stdout`。

不使用 `.env` 真值：`load_dotenv()` 在业务模块 import 时执行，若仓库存在 `.env` 会覆盖假值。
故 conftest 在注入假值后**显式覆盖**关键键（`setdefault` 之后再 `os.environ[...] = ...` 赋值一次），
确保测试不受开发者本地 `.env` 影响。

### D3 分层判定标准（避免"同一用例不知道该放哪"）

| 判定问题 | 归属 |
| --- | --- |
| 只测一个函数，所有外部依赖都能 mock 掉 | L1 单元 |
| 测一个服务内部的完整装配（含框架路由/UI 组件） | L2 组件 |
| 测"对外承诺"的形态：请求/响应 schema、分帧标记、工具名与参数 | L3 契约 |
| 测"数据形态"：脏数据、编码、边界值、归一化数据集 | L4 数据 |
| 测"不该泄露/不该被绕过"：密钥、脱敏、依赖漏洞、构建上下文 | L5 安全 |
| 必须真实进程/真实网络 | L6 集成 |
| 必须完整编排（多容器） | L7 E2E |
| 断言的是耗时/吞吐 | L8 性能 |

### D4 覆盖率口径切换与门禁脚本

- `--cov=src`：迁移后所有业务文件都在 `src/`，新增文件自动纳入，不需要每次改 `--cov=`。
- 整体阈值 `--cov-fail-under=80` 写在 `pytest.ini`（唯一真值来源，CI 不重复声明）。
- 核心模块的分模块阈值只能靠脚本：`pytest-cov` 的 `fail-under` 是全局单值。
  `.github/scripts/coverage_gate.py` 读 `coverage json`，按 `{文件: (行阈值, 分支阈值)}` 校验，
  失败时打印实际值与差值并 `exit 1`。**不做 allowlist 逃逸**（不允许把模块列进"跳过"）。

### D5 计时类断言的稳定性

用"宽裕上限 + 打印实测值"而不是紧阈值：例如 100KB 文本抽取上限 500ms（实测预期 <30ms），
线性度检查用"耗时比 ≤20 倍"而非绝对时间。避免共享机器/CI runner 抖动导致 flaky。

## 3. 接口契约

| 契约项 | 本次变化 |
| --- | --- |
| 业务 HTTP / MCP 契约 | 不变（本变更不碰业务代码） |
| 测试执行入口 | `pytest -q` 语义变化：默认只跑 5 层离线用例（原为除 integration 外全部） |
| marker 集合 | 新增 `unit/component/contract/data/security/e2e/performance`，`integration` 保留 |
| 覆盖率报告路径 | `client_server.py` → `src/client_server.py` |
| CI 门禁 | 新增覆盖率分层门禁步骤；收集数基线更新 |

## 4. 错误处理策略（测试侧）

| 场景 | 策略 |
| --- | --- |
| 集成/E2E 前置不满足 | `pytest.fail` 并给出可执行的补救命令；**禁止 skip**（skip 会让退出码变绿） |
| 计时断言偶发超阈值 | 用例打印实测值；不加重试掩盖，若在 CI 稳定失败则调整上限并在 test-plan 记录 |
| `research_server` 导入 9s | 单文件内复用模块级导入（pytest 天然只导入一次），不重复 import |
| streamlit `AppTest` 不稳定 | 只用 `AppTest` 公共 API（`at.button[..].click().run()`），不触碰私有属性 |

## 5. 方案与取舍

- **主方案**：8 文件分层 + conftest 统一环境 + `--cov=src`（80%）+ 分模块门禁脚本。
- **备选方案**：`tests/{unit,component,...}/` 目录分层（更易扩展，但每层会变成多文件，违背"一类型一文件"）。
- **备选方案 2**：不迁既有用例，只新增 8 个分层文件（会造成同一断言两处维护、覆盖率统计重复，弃用）。
- **取舍理由**：迁移既有用例能保证"零丢失"可验证（收集数守恒），也让每层的语义边界清晰。

## 6. 兼容性与风险

| 风险 | 等级 | 触发条件 | 缓解措施 |
| --- | --- | --- | --- |
| 迁移过程丢用例 | P2 | 复制粘贴遗漏 | 收集数守恒守卫 + 映射表逐条核对 |
| `--cov=src` 后整体覆盖率不足 80% 导致门禁红 | P2 | streamlit/research_server 覆盖不足 | 先按层补齐再切门禁：**先补测试、后提阈值**，不得反向操作 |
| monkeypatch 覆盖面过大使断言变空 | P2 | 只断言"没抛异常" | 每条组件用例必须断言至少一个业务值（提示词内容、工具入参、元数据键） |
| streamlit `AppTest` 与版本耦合 | P3 | streamlit 升级 | 只用公共 API；版本已在 requirements.txt 内（未锁，登记技术债） |
| CI 时间变长 | P3 | 新增用例 | 默认集合预算 ≤120s，超出则把重用例移到 `performance`/`integration` |

## 7. 回滚方式

- 代码回滚：按提交粒度 `git revert`；迁移提交与新增用例提交可分开回滚。
- 门禁回滚：`pytest.ini` 的 `--cov=src --cov-fail-under=80` 单行回退即可恢复旧口径。
- 数据回滚：无。

## 8. 验证策略

| 层次 | 方式 | 是否可在本机执行 |
| --- | --- | --- |
| 默认集合 | `pytest -q` | 是 |
| 分层执行 | `pytest -m unit/component/contract/data/security` | 是 |
| 覆盖率 | `pytest -q --cov-report=json` + `coverage_gate.py` | 是 |
| 收集守恒 | `pytest --collect-only -q` ≥73 | 是 |
| 集成 | `pytest -m integration --no-cov` | 需真实服务 |
| E2E | `pytest -m e2e --no-cov` | 否（需重建镜像） |
| 性能 | `pytest -m performance --no-cov` | 是 |
