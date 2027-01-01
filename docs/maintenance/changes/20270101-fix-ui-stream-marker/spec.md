# spec — 20270101-fix-ui-stream-marker

## 1. 变更元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20270101-fix-ui-stream-marker` |
| 标题 | 修复报告正文残留协议分界符 `ENDOFTEXTSTREAM` |
| 风险等级 | `P2`（结果质量/可读性缺陷，用户可见；协议与接口均不变） |
| 提出人 / 执行人 | 用户 / AI |
| 日期 | 2027-01-01 |
| 关联提交 | `test(ui)` 红用例、`fix(ui)` 跳过标记行、`docs(maintenance)` |

## 2. 背景与现状证据

- 【已验证】服务端分帧：正常结束时 `yield f"\nENDOFTEXTSTREAM\n{json.dumps(final_metadata)}"`
  （[client_server.py](file:///Users/zengzini/agent/agent-mcp-deep-researcher/src/client_server.py#L264-L265)）；
  异常分支先 yield 错误 JSON，再 yield 同一标记 + 元数据
  （[client_server.py](file:///Users/zengzini/agent/agent-mcp-deep-researcher/src/client_server.py#L272-L276)）。
- 【已验证】客户端按行解析：只有「形如 `{...}`」的行被当作元数据，其余行一律拼进正文
  （[streamlit_app.py](file:///Users/zengzini/agent/agent-mcp-deep-researcher/src/streamlit_app.py#L369-L392)），
  因此 `ENDOFTEXTSTREAM` 这一行会被当作正文内容。
- 【已验证】实测复现（真实分帧驱动 AppTest）：`session_state["reports"][1]["content"]`
  == `'# 标题\n正文。\n\nENDOFTEXTSTREAM\n'`，且该串进入 `st.markdown` 渲染输出。
  证据记录见 `docs/maintenance/changes/20270101-ui-redesign/test-plan.md` §6 D-1。
- 【已验证】影响面：正文展示、`Download Markdown` 导出的文件（导出内容即 `content`）都会带这行大写串。
- 【已验证】异常分支不受影响：错误 JSON 行先被识别为 error 并 `break`，标记行未被读取。

## 3. 目标

1. 正常结束时，渲染出的正文与导出的 Markdown 中不再出现独占一行的 `ENDOFTEXTSTREAM`。
2. 正文其余内容、sources 解析、错误透出、空响应提示、`Clear` 行为全部保持现状。
3. 服务端分帧协议（HTTP 路径、`ENDOFTEXTSTREAM` 作为分界符的位置与次数）保持不变。

## 4. 范围

### 4.1 范围内

| 文件 | 改动性质 |
| --- | --- |
| `src/streamlit_app.py` | 新增 `STREAM_MARKER` 常量；解析循环首行比较并跳过 |
| `tests/test_component.py` | 新增 C-19（真实分帧，含标记）红→绿 |
| `docs/maintenance/changes/20270101-fix-ui-stream-marker/` | 6 份变更文档 |

### 4.2 范围外（本次明确不做）

- 不改 `src/client_server.py` 的任何 `yield`（分帧协议是既有契约，集成用例 INT-02/INT-04 依赖其形态）。
- 不改「JSON 启发式判定」「error 透出」「空流提示」等既有解析语义。
- 不改既有 C-11 用例的简化 fixture（保持其“只验证正文与来源可渲染”的定位）。
- 不做「正文全文用分界符切分」式的重型重写；不引入状态机。
- 不修改依赖、CI、端口、环境变量。

## 5. 可观察验收条件

| # | 验收条件（可观察） | 判定方式 | 对应用例 ID |
| --- | --- | --- | --- |
| AC-1 | 真实分帧（正文 + 空行 + `ENDOFTEXTSTREAM` + 元数据 JSON）下，渲染正文不含该标记 | AppTest 断言 | C-19 |
| AC-2 | 同一输入下，正文仍含报告标题与段落，sources 仍被解析 | AppTest 断言 | C-19 |
| AC-3 | `session_state["reports"][1]["content"]` 不含标记（决定导出文件内容） | AppTest 断言 | C-19 |
| AC-4 | 既有 9 条 UI 用例全部仍通过（错误透出、空流、Clear、示例主题等） | `pytest -m component` | C-09~C-16、C-18 |
| AC-5 | 全量回归通过、覆盖率 ≥80%、分层门禁 exit=0、ruff 通过 | 命令 | TC-1~TC-4 |

## 6. 非功能约束

- [x] 外部契约不变（HTTP 路径、分帧、MCP 工具名、环境变量名）
- [x] 不新增第三方依赖
- [x] 日志不含密钥 / 完整 prompt（本次不新增日志）
- [x] 不引入数据库操作
- [x] 不改配置文件

## 7. 待确认问题

| # | 问题 | 阻塞了什么 | 需谁确认 |
| --- | --- | --- | --- |
| Q-1 | 若某篇报告正文里天然存在独占一行的 `ENDOFTEXTSTREAM`（模型极不可能输出），会被一并丢弃 | 无（接受该风险） | 用户（若要求绝对保真，需改成「只丢弃分界符之后的尾部」方案） |
