# 性能对比报告 — 20270101-lazy-import

> 全部数字均为**本机实测**，命令与输出原样记录，无估算、无外推。
> 环境：macOS / Python 3.12.12（`.venv`）/ 同一台机器串行执行，未并行跑其它负载。
> 未测量的指标一律标「未验证」，不写进结论。

## 1. 测量方法（可复现）

```bash
# ① 冷导入耗时：每个样本都是独立进程，避免 import 缓存干扰；取 3 次最小值
for i in 1 2 3; do
  OPENAI_API_KEY=sk-dummy OPENAI_BASE_URL=http://127.0.0.1:1/v1 \
  Doubao_Seed_16=dummy DeepSeek_R1_0528=dummy \
  /usr/bin/time -p .venv/bin/python -c "import sys;sys.path.insert(0,'src');import research_server" 2>&1 | grep '^real'
done

# ② 分依赖归因（改造前）：逐个模块单独导入
/usr/bin/time -p .venv/bin/python -c "import docling.document_converter"
/usr/bin/time -p .venv/bin/python -c "import browser_use"

# ③ 惰性时机与缓存命中
.venv/bin/python -c "..."   # 见 §3 脚本，打印首次/二次访问耗时与 sys.modules 状态

# ④ 测试套件：默认集合（含覆盖率门禁）
.venv/bin/python -m pytest -q

# ⑤ 同口径对比（排除本次新增的 7 条用例，只跑改造前那 155 条）
.venv/bin/python -m pytest -q -k "not lazy and not getattr and not heavy_dependencies"
```

## 2. 主指标：`research_server` 冷导入耗时

| 指标 | 改造前（基线） | 改造后 | 变化 |
| --- | --- | --- | --- |
| 3 次最小值（`/usr/bin/time -p` → `real`） | **8.57 s** | **1.88 s** | **−6.69 s，−78.1%** |
| 3 次最小值（`pytest -m performance -k cold_import` 同口径） | **7.38 s** | **1.96 s** | **−5.42 s，−73.4%** |
| 3 次原始样本（改造后） | — | 2.25 / 1.88 / 1.97 s | 稳定在 2 s 附近 |
| 验收目标 | — | ≤ 2.5 s | **达成**（1.88 s / 1.96 s 两套口径均达标） |

> 两套口径基线不同（8.57 vs 7.38）的原因：前者是首次测量，文件系统缓存冷；
> 后者是 pytest 内连续跑 3 次（第 2、3 次受 OS 页缓存影响）。
> 对比只在**同一口径**内成立，报告同时给出两套数据，不做跨口径混算。

### 2.1 改造前的依赖归因（为什么是两个包）

| 单独导入目标 | 耗时 | 使用它的函数 |
| --- | --- | --- |
| `docling.document_converter` | **6.16 s** | 仅 `get_article_content_str()`（第 204 行） |
| `browser_use` | **2.09 s** | 仅 `web_search()`（第 73 行）/ `browse_url()`（第 139 行） |
| `tiktoken` | 0.05 s | `first_lines()`（保留在顶层，代价可忽略） |
| 合计（= 顶层导入的沉没成本） | 8.25 s ≈ 基线 8.57 s | — |

## 3. 延迟迁移：启动期 → 首次调用期

改造不是"让导入免费"，而是把代价挪到真正需要它的那次调用上。实测：

| 动作 | 改造前 | 改造后 |
| --- | --- | --- |
| `import research_server` | 8.57 s，同时加载 docling + browser_use | **1.88 s**，`docling` / `browser_use` 均**不在** `sys.modules` |
| 首次 `web_search()` / `browse_url()` | 0 s（启动期已付） | **+0.18 s**（首次解析 `Agent`） |
| 首次 `extract_article_content()` / `get_article_preview()` | 0 s（启动期已付） | **+4.76 s**（首次解析 `DocumentConverter`） |
| 同类第二次调用 | — | **0.001 ms**（命中模块全局缓存） |

原始输出：

```
① import research_server: 1.88 s
   docling 已加载? False
   browser_use 已加载? False
② 首次访问 .Agent: 0.18 s -> browser_use.agent.service.Agent
③ 第二次访问 .Agent: 0.001 ms（命中全局缓存）
④ 首次访问 .DocumentConverter: 4.76 s -> docling.document_converter.DocumentConverter
   docling 已加载? True
```

**为什么首次 `.Agent` 只要 0.18 s、而单独导入 `browser_use` 要 2.09 s**：
`research_server` 顶层已经导入了 pydantic / httpx / langchain 等一批公共依赖，
`browser_use` 复用了这些已加载模块，因此单独计时被高估。
这恰好说明**按依赖单独计时会高估**，主指标必须以整模块冷导入为准。

## 4. 副作用指标

| 指标 | 改造前 | 改造后 | 说明 |
| --- | --- | --- | --- |
| 默认测试套件（同 155 条用例） | 28.27 s | **28.40 s** | **基本无变化**（差 0.13 s，在噪声内）。原因见 §4.1 |
| 默认测试套件（全部，含新增 7 条） | 28.27 s / 155 条 | **30.71 s / 162 条** | 新增 7 条用例（其中 C-17 子进程约 3.1 s） |
| 整体行覆盖率 | 96.00%（399 语句） | **96.15%**（414 语句） | 语句总数 +15（新增惰性导入机制） |
| `src/research_server.py` 覆盖率 | 100% / 100% | **100% / 100%**（126 语句 / 14 分支） | 新增函数的分支全部被覆盖 |
| 分模块门禁 `coverage_gate.py` | 通过 | **通过** | `client_server` 100/100、`research_server` 100/100 |
| `ruff check .`（CI 口径 F+E9） | 通过 | **通过** | 本地用 `~/.local/bin/ruff`（venv 内无 ruff） |

### 4.1 为什么测试套件没有变快（如实记录）

既有用例用 `monkeypatch.setattr(research_server, "Agent", 替身)` 注入替身，
而 `monkeypatch.setattr` 会先 `getattr` 取旧值再替换 —— 这一步仍然触发真实导入。
因此**测试进程内依旧会导入一次 docling 与 browser_use**，套件耗时不变。

要把这部分也省掉，需要把注入点改成工厂函数（`design.md` §5 备选方案），
属于改动既有测试的独立立项，已登记为 `spec.md` §7 Q-2。

## 5. 未验证项（不计入任何"提升"结论）

| 项 | 未验证原因 | 解除条件 |
| --- | --- | --- |
| `/research` 端到端首字节 / 总耗时 | 需 `.env` 真凭据 + 启动 8000/8089/8501 三服务；用户本轮选择仅离线验证 | 提供可用凭据与环境 |
| `research_server` **端口就绪**耗时（`lsof` 见到 LISTEN） | 同上，未起服务。本报告只测到"模块导入完成" | 起服务后计时 |
| 容器内冷启动与镜像体积 | 未构建镜像（历史实测 20~25 min、docling 拉 torch 约 3.4 GB） | 需授权并预留磁盘 |
| 真实 `web_search` / PDF OCR 业务耗时 | 依赖真实 LLM 与目标网页，离线不可测 | 集成环境 |
| `mypy` 静态类型 | 本地 `.venv` 未安装 mypy（CI 以 `python -m mypy` + `mypy.ini` 白名单执行，白名单仅 `src/client_server.py`，本次未触碰该文件） | CI 流水线 |

## 6. 结论

1. 冷导入 **8.57 s → 1.88 s（−78.1%）**，达到 `spec.md` AC-2 的 ≤2.5 s 目标；
   导入完成后 docling / browser_use 均不在 `sys.modules`（AC-1 达成）。
2. 代价是首次调用 PDF OCR 路径多付 4.76 s、首次浏览器检索多付 0.18 s，
   均为**一次性**且落在原本就最慢的分支上；`/research` 主链路走 Tavily（`search_by_api`），
   不经过这两条路径，因此主链路不承担该代价（【推测】，需端到端实测确认）。
3. 8 个 MCP 工具名与签名未变，172 条既有用例的注入方式未变，
   `research_server` 覆盖率仍为 100%/100%。
4. **本报告不声称端到端耗时提升** —— 该项未验证。
