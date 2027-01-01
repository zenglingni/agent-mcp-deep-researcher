# test-plan — 20270101-fix-ui-stream-marker

## 1. 执行环境

| 项 | 值 |
| --- | --- |
| 执行时间 | 2027-01-01 |
| 解释器 | `.venv/bin/python`（Python 3.12.12） |
| 关键第三方 | streamlit 1.62.0；Playwright 仅用于目视验证（非项目依赖） |
| 离线约束 | 全部自动化用例离线；目视验证用本地 stub `/research` 产出与线上同形态的分帧 |

## 2. 用例矩阵

| 用例 | 类型 | 前置数据 | 预期 | 是否执行 | 结果 |
| --- | --- | --- | --- | --- | --- |
| C-19 分界符不得进入正文 | 组件 | 分帧：`# 报告标题` / `正文第一段。` / 空行 / `ENDOFTEXTSTREAM` / sources JSON | `at.markdown` 含标题与来源链接；不含 `ENDOFTEXTSTREAM`；`session_state.reports[1].content` 不含该串 | 是 | 通过 |
| C-11 正文与来源渲染 | 组件 | 简化分帧（无标记） | 断言逐字未改 | 是 | 通过 |
| C-12 服务端 error 透出 | 组件 | error JSON | `st.error` 含原文 | 是 | 通过 |
| C-13 空流提示 | 组件 | 空流 | 含 `empty response` | 是 | 通过 |
| C-14 连接失败 | 组件 | `requests.post` 抛错 | 两条 error | 是 | 通过 |
| C-15 Clear 复位 | 组件 | 先生成后清空 | 正文空 + 引导文案 | 是 | 通过 |
| C-18 示例主题预填 | 组件 | 点击 `example_0` | 新建报告且不请求接口 | 是 | 通过 |
| 组件层全量 | 组件 | — | 全部通过 | 是 | `42 passed` |
| 默认集合全量 | 单测+组件+契约+数据+安全 | — | 全部通过且覆盖率 ≥80% | 是 | `177 passed / 18 deselected`，96.50% |

## 3. 红 → 绿证据

### 3.1 红（只加用例、未改实现）

```
$ .venv/bin/python -m pytest -q -m component --no-cov -k stream_marker
FAILED tests/test_component.py::test_streamlit_should_strip_stream_marker_from_report_body
  assert 'ENDOFTEXTSTREAM' not in '<style>\n[d...ample.com/a)'
  'ENDOFTEXTSTREAM' is contained here:
    题
    正文第一段。

    ENDOFTEXTSTREAM
    ### Report on: MCP 是什么
    ...
1 failed, 194 deselected in 2.77s
```

### 3.2 绿（加入 `STREAM_MARKER` 与跳过逻辑后）

```
$ .venv/bin/python -m pytest -q -m component --no-cov -k stream_marker
1 passed, 194 deselected

$ .venv/bin/python -m pytest -q -m component --no-cov
42 passed, 153 deselected in 18.01s

$ .venv/bin/python -m pytest -q
177 passed, 18 deselected in 34.06s（覆盖率 96.50%）
```

## 4. 静态检查与门禁

| 项 | 命令 | 结果 |
| --- | --- | --- |
| 语法 | `.venv/bin/python -m compileall -q src` | 无输出 |
| 风格 | `~/.local/bin/ruff check .` | `All checks passed!` |
| 分层覆盖率门禁 | `.venv/bin/python .github/scripts/coverage_gate.py artifacts/coverage.json` | exit=0（`client_server` 100/100、`research_server` 100/100） |

## 5. 目视验证（真实渲染）

方式：本地 stub `/research`（与线上同形态：正文 + `\nENDOFTEXTSTREAM\n` + 元数据 JSON，3 条 sources）
+ `streamlit run` + Playwright 截图（1440×1100 @2x），脚本与截图在 `/tmp/ui_check/`，不入仓。

| 检查点 | 结论 |
| --- | --- |
| 报告页正文末尾不再出现 `ENDOFTEXTSTREAM` | 通过（`REPORT_TAB_HAS_MARKER: False`） |
| 正文标题/段落仍完整渲染 | 通过（截图 03） |
| `Sources` 页仍为 3 条「域名」链接 | 通过（截图 04：anthropic.com / modelcontextprotocol.io / github.com） |

## 6. 未验证 / 已知缺口

| # | 项 | 原因 | 解除条件 |
| --- | --- | --- | --- |
| N-1 | 真实 `/research`（真实模型）链路上的正文收尾 | 目视验证使用 stub，未消耗真实额度 | 三件套启动后跑一次真实主题，检查末尾无标记 |
| N-2 | `Download Markdown` 导出文件内容 | 导出内容即 `session_state.reports[*].content`，已由 C-19 断言覆盖；未在浏览器里实际点下载 | 手工下载一次比对 |
| N-3 | 异常分支（上游报错）下的分帧 | 错误 JSON 先于标记到达并 `break`，标记不会被读取；本次未单独造用例 | 如需锁定，补一条 C-20 |
