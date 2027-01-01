# design — 20270101-lazy-import

## 1. 涉及模块与调用链

| 模块 | 职责 | 本次是否改动 |
| --- | --- | --- |
| `src/research_server.py` | MCP 工具注册（web_search / browse_url / search_arxiv / search_by_api / LinkReader / Translator / extract_article_content / get_article_preview） | **是** |
| `src/client_server.py` | `POST /research`、ReAct agent、报告流式生成 | 否 |
| `src/streamlit_app.py` | UI、流式解析 | 否 |
| `src/graph.py` | LangGraph 流程（未被 `/research` 调用） | 否 |
| `src/search_api.py` / `read_link.py` / `translate_api.py` | 工具侧轻依赖 | 否 |
| `browser_use/` | vendored 第三方 | 否（仅被延迟导入引用） |

### 改动前调用链

```
进程启动
 └─ import research_server
      ├─ import docling.document_converter   ← 6.16 s（仅 get_article_content_str 需要）
      ├─ import browser_use                  ← 2.09 s（仅 web_search / browse_url 需要）
      └─ 其余轻依赖 + FastMCP 构造 + ChatOpenAI 构造
         合计 8.57 s → 端口才 bind
```

### 改动后调用链

```
进程启动
 └─ import research_server
      └─ 其余轻依赖 + FastMCP 构造 + ChatOpenAI 构造     ← 目标 ≤ 2.5 s → 端口即可 bind
      （docling / browser_use 完全不出现于 sys.modules）

首次调用（按需，进程内只付一次）
 ├─ web_search() / browse_url()
 │    └─ _lazy_attr("Agent") → importlib.import_module("browser_use")
 └─ get_article_content_str()
      └─ _lazy_attr("DocumentConverter") → importlib.import_module("docling.document_converter")
```

## 2. 接口契约

| 契约项 | 现状 | 本次 | 说明 |
| --- | --- | --- | --- |
| `POST /research` 请求体 | `{topic, depth, format}` | 不变 | 未触碰 |
| `/research` 响应分帧 | `text/plain` 流，末尾 `\nENDOFTEXTSTREAM\n{json}` | 不变 | 未触碰 |
| MCP 工具名 | 8 个 | 不变 | 注册代码未动 |
| MCP 工具签名 | 各工具入参/返回值类型 | 不变 | 函数签名未动 |
| 环境变量 | `Doubao_Seed_16` / `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `MCP_HOST` | 不变 | 不新增、不改名 |
| 端口 | 8000（`MCP_HOST` 可覆盖 host） | 不变 | 未触碰 |
| 模块级属性 `research_server.Agent` | 真实类 | **语义不变，时机变化**（首次访问才导入） | 见 §2.1 |
| 模块级属性 `research_server.DocumentConverter` | 真实类 | 同上 | 同上 |

### 2.1 函数级契约（仅列新增/改动）

| 名称 | 输入 | 输出 | 异常 |
| --- | --- | --- | --- |
| `_LAZY_IMPORTS: dict[str, tuple[str, str]]` | — | 惰性属性名 → `(模块名, 属性名)` 的映射表 | — |
| `_lazy_attr(name: str)` | 惰性属性名 | 已解析的对象；解析结果写回模块 `globals()`，后续调用零开销 | 未登记的 `name` → `AttributeError` |
| `__getattr__(name: str)`（PEP 562） | 任意模块属性名 | 登记名 → 调 `_lazy_attr`；未登记 → `AttributeError` | 同上 |

**为什么需要两层（`_lazy_attr` + `__getattr__`）**：

- Python 的模块级 `__getattr__` **只对模块属性访问生效**（`research_server.Agent`），
  对模块内函数里的裸名字查找（`LOAD_GLOBAL`）**无效**。所以函数体不能直接写 `Agent(...)`。
- 函数体内改为 `_lazy_attr("Agent")` 显式取类；同时保留 `__getattr__`，使
  `monkeypatch.setattr(research_server, "Agent", 替身)` 这种既有测试注入方式继续可用。

**既有测试注入点的兼容性（关键）**：
`monkeypatch.setattr(mod, name, value)` 会先 `getattr(mod, name)` 取旧值再替换，
因此替换瞬间会触发一次真实导入 —— 这是可接受的：**正确性不受影响，只是测试进程内仍会
导入一次 docling / browser_use**。函数体用 `globals().get(name)` 取类，能命中
monkeypatch 写入的真实模块属性，从而使用替身而不是真实类。

## 3. 数据流

```
MCP 调用请求
  → 工具函数
     → _lazy_attr(<类名>)  ← 首次触发 importlib.import_module，结果缓存进 globals()
     → 真实类实例化 / 替身实例化
  → 返回文本给 MCP 层
```

中间态：惰性导入结果仅驻留**进程内存**（`sys.modules` + 模块 `globals()`），不落盘、不跨进程共享。

## 4. 错误处理策略

| 场景 | 现状行为 | 本次行为 | 用户可见表现 |
| --- | --- | --- | --- |
| 缺 `.env` 变量 | `KeyError`，进程启动即失败 | 不变 | 不变（导入顺序变化不影响 `os.environ[]` 求值时机：仍在模块顶层） |
| 首次调用 `web_search` 时 `browser_use` 不可用 | `ImportError` 发生在**进程启动**，服务直接起不来 | `ImportError` 推迟到**首次调用**该工具，服务本身可启动 | 其它 6 个工具仍可用；该工具调用返回 MCP 层错误 |
| 访问未登记的模块属性 | `AttributeError` | 不变（`__getattr__` 显式抛 `AttributeError`） | 不变 |
| 多协程并发首次调用 | 不存在该问题（导入在启动期完成） | 可能同时触发两次 `importlib.import_module` 求值；CPython 的 import 锁保证模块只执行一次，**行为安全**，代价是可能重复等待 | 无 |

> 说明：上表"首次调用导入失败"是**行为变化**，且方向对可用性有利（从"整体起不来"变为"局部工具不可用"）。已在 `spec.md` §5 无对应验收项，故不视为缺陷修复，仅记录。

## 5. 方案与取舍

- **主方案（已采用）**：模块级 `_LAZY_IMPORTS` 映射 + `_lazy_attr()` + PEP 562 `__getattr__`。
  - 改动面：`src/research_server.py` 单文件，删除 2 行顶层 import、新增约 40 行、改 3 处调用点。
  - 优点：不触碰任何测试的注入点；`research_server.Agent` 对外语义不变；不需要新增依赖。
  - 代价：函数体从裸 `Agent(` 变为 `_lazy_attr("Agent")(`，可读性略降（已加中文注释说明）。

- **备选方案（未采用）**：把测试注入点改为工厂函数（`_document_converter_factory()` /
  `_agent_factory()`），函数体只依赖工厂，测试 patch 工厂。
  - 优点：测试进程**完全不会**导入 docling / browser_use，测试套件也能提速。
  - 未采用原因：需要改动 5 处既有测试的 patch 目标（`test_component.py:327/452/464/539/551`），
    属于"为优化而改测试"，与 AGENTS.md §1「最小改动、保持既有外部契约」相冲突，且在存量项目里
    增加了评审面。已作为技术债登记在 `spec.md` §7 Q-2。

- **取舍理由**：主方案只改 1 个业务文件、0 处测试断言，回滚只需要 `git revert` 一个提交，
  满足"小步、可验证、可回滚"的硬性要求。

## 6. 兼容性与风险

| 风险 | 等级 | 触发条件 | 缓解措施 |
| --- | --- | --- | --- |
| 有人用 `from research_server import Agent` 语法 | P2 | 存在该写法时，`from ... import` 会走模块 `__getattr__`，仍能取到（不影响），但会立即触发重导入 | 全仓 grep 确认无该写法（见 `checklist.md`） |
| 首次调用工具时多付一次导入延迟 | P2 | 首次 `web_search` 增加约 2 s、首次 PDF OCR 增加约 6 s | 该延迟本来就存在，只是从"启动期"移到"首次调用期"；对 `/research` 主链路（Tavily 优先）无影响 |
| 惰性导入后 `AttributeError` 消息不清晰 | P3 | 拼错属性名 | `__getattr__` 的异常消息中带上未登记属性名与已登记清单 |
| 覆盖率下降（新增分支未被走到） | P2 | 新增 `_lazy_attr` 的两条分支未覆盖 | 新增单元用例覆盖"命中缓存/走导入/未登记"三条路径；分模块门禁 90/85 继续生效 |
| 测试套件耗时未改善 | P3 | 既有用例 patch 真实属性 | 本轮不承诺测试套件提速，实测后如实记录，登记为 Q-2 |

## 7. 回滚方式

- 代码回滚：`git revert <本次提交>`（单主题提交，只含 `src/research_server.py` 与测试/文档，可独立回滚）
- 配置回滚：无（未新增/修改任何环境变量与配置文件）
- 数据回滚：无（本系统无持久层）
- 回滚验证：`git revert` 后重跑 `.venv/bin/python -m pytest -q`，应回到 155 passed / 96%

## 8. 验证策略

| 层次 | 方式 | 是否可在本机执行 |
| --- | --- | --- |
| 静态 | `.venv/bin/python -m compileall -q src` | 是 |
| 静态 | `.venv/bin/ruff check src tests` | 是 |
| 单测/组件/契约/数据/安全 | `.venv/bin/python -m pytest -q` | 是（155 条） |
| 性能（退化保护） | `.venv/bin/python -m pytest -q -m performance --no-cov -s` | 是（离线，含冷导入计时） |
| 覆盖率门禁 | `coverage json` + `.github/scripts/coverage_gate.py` | 是 |
| 服务端口就绪 | `sh run_research_server.sh` 后 `lsof -i tcp:8000` | 可执行，但**本轮不执行**（用户选择仅离线验证）→ 登记未验证 |
| 真实 `/research` 端到端 | 需 `.env` 真凭据 + DeepSeek/Tavily | **不执行** → 登记未验证 |
| 容器 | `docker compose build` | **不执行**（历史实测 20~25 min + 3.4 GB 磁盘）→ 登记未验证 |
