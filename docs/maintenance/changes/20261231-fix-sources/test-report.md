# test-report — 20261231-fix-sources

> 执行日期：2026-12-31
> 代码基线：`980603f`（+ 本次新增 2 条用例的工作区改动）
> 环境：本地 macOS，`.venv/bin/python` 3.12.12

---

## 1. 执行结果汇总

```
$ .venv/bin/python -m pytest -q
39 passed in 0.72s

$ .venv/bin/python -m pytest -q --cov=client_server --cov-report=term-missing
client_server.py  90 stmts  1 miss  99%   Missing: 267
TOTAL             90        1       99%
39 passed in 2.32s

$ .venv/bin/python -m compileall -q client_server.py
compileall OK
```

| 项 | 数量 |
| --- | --- |
| 通过 | **39** |
| 失败 | 0 |
| 跳过 | 0 |
| 无法运行 | 0（当前用例全离线） |
| 用例文件 | 3 个（`test_extract_sources.py` 24 / `test_research_stream.py` 12 / `test_sources_extraction.py` 3） |

---

## 2. 覆盖率分析

| 指标 | 数值 | 说明 |
| --- | --- | --- |
| 语句覆盖率（`client_server.py`） | **99%**（89/90） | 本次为一次性测量，**未加入门禁** |
| 未覆盖行 | 第 267 行 `uvicorn.run(app, host="0.0.0.0", port=8080)` | `__main__` 启动入口，测试中不应真正起服务，判定为**合理不覆盖** |
| 其他模块 | 未测量 | `research_server.py`、`graph.py`、`streamlit_app.py`、工具层均无测试，覆盖率接近 0 |

**口径声明**：本次测量仅覆盖 `client_server.py`。不得据此声称"项目覆盖率 99%"。真实项目覆盖率处于极低水平（见 `docs/maintenance/test-baseline.md`）。

【已验证】覆盖率从 97%（37 条用例时，未覆盖 65/99/267 行）提升到 99%，通过补 2 条用例消除 65、99 行。

---

## 3. 缺陷记录

### 3.1 本次修复的缺陷（均已转绿）

| ID | 缺陷 | 等级 | 复现证据 | 修复提交 | 状态 |
| --- | --- | --- | --- | --- | --- |
| D1 | 正文 URL 被计入 sources | P1 | `test_sources_extraction.py` 红灯，实际含 `report-only.example.org` | `926218a` | 已修复 |
| D2 | URL 尾部粘标点（`",`、`)。`、`。`） | P1 | 同上，实际 `'https://example.com/alpha",'` | `926218a` | 已修复 |
| D3 | 同一 URL 因大小写/尾斜杠/参数被判为不同 | P1 | 同上，4 条变体未合并 | `926218a` | 已修复 |
| D4 | 相邻 URL 被吞成一整串 | P1 | `test_trailing_punctuation_trimmed` 红灯，实际 `'...a",(https://...b)。...'` | `d44d3f4` | 已修复 |
| D5 | 去重 O(n²) | P2 | 代码审阅（`in [...]` 每次重建列表） | `926218a` | 已修复 |
| D6 | 平衡括号被当作尾随标点裁掉 | P2 | `test_should_preserve_parentheses_inside_url` 红灯，实际 `'...Foo_(bar'` | `94a8b5f` | 已修复 |

### 3.2 测试自身的错误（测试问题，非业务缺陷）

| ID | 问题 | 处理 |
| --- | --- | --- |
| T1 | `test_should_return_all_sources_when_report_is_large` 断言 `>50000` 但数据仅 25009 字符 | 增加数据量至 `* 20000`，**未下调断言阈值** |
| T2 | 编辑时误删 SEC-03 用例的 docstring | 已恢复，未影响断言 |

### 3.3 未修复 / 未验证

| ID | 内容 | 原因 | 后续 |
| --- | --- | --- | --- |
| I-01 | 真实端到端 sources 质量 | 未启动真实服务 | 需授权后执行 INT-04/05 |
| I-02 | 并发两请求 | 未构造 | INT-09 |
| I-03 | UI 展示 | 未做浏览器交互 | E2E-01/02 |
| I-04 | 日志是否泄露 Key | 需真实运行抓 stdout | SEC-01 |

---

## 4. 回归范围

| 优先级 | 范围 | 执行方式 |
| --- | --- | --- |
| 必跑 | `pytest -q` 全量 39 条 | 自动化，<1 秒 |
| 必跑 | `compileall` 8 个业务脚本 | 自动化 |
| 建议 | 真实 `/research` 端到端 | 手工/脚本，需服务与额度 |
| 发布前 | UI 生成 + 来源列表 | 手工，见 test-plan §3 |

**回归结论**：本次文档与测试改动未触及业务逻辑；代码改动仅限 `extract_sources` 内部，`/research` 契约未变（CTR-01~05 全绿）。

---

## 5. 遗留风险

| # | 风险 | 等级 | 说明 |
| --- | --- | --- | --- |
| 1 | 真实链路未回归 | **P1** | 单测全 mock，线上行为未验证 |
| 2 | 无 CI | **P1** | 无人自动执行，回归可被静默引入 |
| 3 | 归一化口径部分未裁决 | P2 | 路径大小写、http/https、www 前缀 |
| 4 | 无覆盖率门禁 | P2 | 本次 99% 仅覆盖单模块 |
| 5 | `model` 模块级单例 | P2 | 并发场景未验证 |
| 6 | Key 曾在对话明文出现 | P2 | 建议轮换 |

---

## 6. 发布结论

**有条件通过**。

| 维度 | 判定 |
| --- | --- |
| 单元/契约层 | 通过（39/39，覆盖率 99%） |
| 真实链路 | **未验证** |
| 阻断条件 | B1–B6 中 B1/B2/B4 已满足；B3（真实端到端）未执行，**无法判定** |
| 放行条件 | ①在测试环境跑通 INT-04/05/06 ②UI 走一遍 E2E-01/02 ③确认无下游依赖原始 URL 值 |

在 ①②③ 完成前，本变更**不应视为可发布**，仅可判定为"代码层通过、验证不完整"。
