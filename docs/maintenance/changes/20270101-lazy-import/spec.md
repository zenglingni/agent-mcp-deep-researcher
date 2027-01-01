# spec — 20270101-lazy-import

> 保留分级标记：【已验证】实际执行/读取过 / 【推测】未实测 / 【待确认】需人工判定。

## 1. 变更元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20270101-lazy-import` |
| 标题 | `research_server` 重依赖改为惰性导入，压缩进程冷启动耗时 |
| 风险等级 | **P1**（影响 `research_server` :8000 启动路径与全部 8 个 MCP 工具的可达性；不改契约） |
| 提出人 / 执行人 | 用户提出 / AI 执行（存量维护模式） |
| 日期 | 2027-01-01 |
| 关联提交 | 见 `tasks.md` §提交记录 |

## 2. 背景与现状证据

- 【已验证】现象：`src/research_server.py` 在**模块顶层**导入 `docling.document_converter`（第 10 行）与 `browser_use.Agent`（第 17 行），但两者只被两个函数使用：
  - `DocumentConverter` → 仅 `get_article_content_str()`（第 204 行）
  - `Agent` → 仅 `web_search()`（第 73 行）与 `browse_url()`（第 139 行）
- 【已验证】实测冷导入耗时（本机 `.venv`，逐模块 `/usr/bin/time -p`）：

  | 导入目标 | real |
  | --- | --- |
  | `docling.document_converter` | **6.16 s** |
  | `browser_use` | **2.09 s** |
  | `tiktoken` | 0.05 s |
  | `research_server`（整模块，含上面两者） | **8.57 s** |
  | `client_server`（对照，无这两个依赖） | 2.15 s |

  命令：`.venv/bin/python -c "import sys;sys.path.insert(0,'src');import research_server"`（配齐 4 个假环境变量）。
- 【已验证】调用链：`streamlit_app.py` → `POST /research`(`client_server.py`) → MCP SSE → `research_server.py` 的 8 个工具 → 外部服务。
  其中 `web_search` 是**兜底**通道：`client_server.py` 的 prompt 明确要求优先 `search_by_api`(Tavily, ~2s)，`web_search` 仅在其失败时使用；`extract_article_content` / `get_article_preview` 依赖 docling OCR。
- 【已验证】`tests/test_e2e.py:251` 已记录该现象："docling/torch/browser_use，约 15~25s 才 bind 端口"。
- 【推测】成因：`browser_use` 是 vendored 重依赖（含 playwright 相关栈），`docling` 会连带拉起 torch 等数值栈，二者在 import 期完成大量模块求值。

## 3. 目标

1. `research_server` 模块冷导入的**进程内**耗时从 8.57 s 降到 **≤ 2.5 s**（同一台机器、同一 `.venv`、同一命令测量，取 3 次最小值）。
2. 导入完成后，`docling` 与 `browser_use` **不得**出现在 `sys.modules` 中（子进程内断言，可外部观察）。
3. 8 个 MCP 工具的**首个调用**仍能正常工作：`web_search`/`browse_url` 拿到真实 `browser_use.Agent`，`extract_article_content`/`get_article_preview` 拿到真实 `DocumentConverter`。
4. 现有测试注入点 `research_server.Agent` 与 `research_server.DocumentConverter` **仍可读写**（不破坏 172 条既有用例的 patch 方式）。

## 4. 范围

### 4.1 范围内

| 文件 | 改动性质 |
| --- | --- |
| `src/research_server.py` | 删除 2 个顶层重导入；新增惰性解析入口与模块级 `__getattr__`；2 处调用点改为惰性取类 |
| `tests/test_component.py` | 新增 1 条子进程用例：导入后不得拉入 docling/browser_use |
| `tests/test_unit.py` | 新增 `_lazy_attr` / `__getattr__` 的轻量单元用例 |
| `tests/test_performance.py` | 新增冷导入耗时防退化用例（阈值 5 s，基线 8.57 s） |
| `docs/maintenance/changes/20270101-lazy-import/**` | 本变更 6 份文档 |

### 4.2 范围外（本次明确不做）

> 本节必须非空。未列出的越界改动视为违规。

- **不做** `first_lines()` 的 `tiktoken` 联网问题（用户本轮只勾选 P1；该缺陷继续登记为技术债）
- **不做** `print` → `logging` 改造
- **不做** `read_link` 协议白名单（SSRF）与 `<meta>` 正文丢失修复
- **不修改** `requirements.txt`（用户明确不授权依赖锁定）
- **不修改** `browser_use/` 内嵌代码
- **不修改** CI 配置、不修改容器编排、不新增依赖
- **不重构** `graph.py`、不改目录结构、不做任何格式化全仓扫描
- **不引入** 配置开关或环境变量

## 5. 可观察验收条件

| # | 验收条件（可观察） | 判定方式 | 对应用例 ID |
| --- | --- | --- | --- |
| AC-1 | 冷导入后 `sys.modules` 不含 `docling` / `docling.document_converter` / `browser_use` | 子进程执行并打印结果 | TC-1 |
| AC-2 | 冷导入 3 次取最小值 ≤ 2.5 s | `/usr/bin/time -p` + Python `perf_counter` 子进程 | TC-4 |
| AC-3 | `research_server.Agent` / `research_server.DocumentConverter` 仍可读取，且读取后 `sys.modules` 才出现对应模块 | 子进程断言 | TC-2 |
| AC-4 | `web_search` / `browse_url` 在注入替身后行为与改动前一致（8 条既有用例） | `pytest -m component --no-cov` | TC-5 |
| AC-5 | 默认集合 155 条全绿，覆盖率不低于 96%，分模块门禁通过 | `pytest -q` + `coverage_gate.py` | TC-6 |
| AC-6 | 不存在的惰性属性抛 `AttributeError` | 单元用例 | TC-3 |

## 6. 非功能约束

- [x] 外部契约不变（HTTP 路径、请求/响应分帧、MCP 工具名、环境变量名）——本变更不触碰任何契约面
- [x] 不新增第三方依赖（只用标准库 `importlib`）
- [x] 配置向后兼容（不新增环境变量，旧 `.env` 仍可启动）
- [x] 不引入数据库操作
- [x] 日志不含密钥 / 完整 prompt（本变更不新增任何输出）

## 7. 待确认问题

| # | 问题 | 阻塞了什么 | 需谁确认 |
| --- | --- | --- | --- |
| Q-1 | 真实 `/research` 端到端耗时与 :8000 端口就绪耗时是多少 | 无法给出端到端"提升"结论；本轮按用户选择只做离线验证，登记为未验证 | 用户（需真凭据 + 起服务） |
| Q-2 | `tests` 中 patch `research_server.Agent` 会在 patch 期间触发一次真实导入，测试套件因此仍需付约 2 s + 6 s | 测试套件整体耗时的优化空间；本轮选择不改测试注入点 | 用户（如需进一步提速，需改注入点为工厂函数，属独立立项） |
