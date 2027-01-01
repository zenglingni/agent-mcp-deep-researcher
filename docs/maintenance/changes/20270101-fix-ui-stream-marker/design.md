# design — 20270101-fix-ui-stream-marker

## 1. 模块职责

| 单元 | 职责 | 是否变化 |
| --- | --- | --- |
| `client_server.stream_report_content()` | 产出「正文分片 + `\nENDOFTEXTSTREAM\n` + 元数据 JSON」 | **不变**（协议契约） |
| `streamlit_app.STREAM_MARKER`（新增常量） | 与 `client_server.py:265` 的分界符字面量对齐 | 新增 |
| `streamlit_app.main()` 解析循环 | 逐行判定：元数据 JSON / 错误 JSON / 正文 | 增加「跳过标记行」一个分支 |
| 其余 UI 表现层 | 头部/CSS/来源渲染等 | 不变 |

## 2. 改动前后数据流

```
改前：iter_lines
        ├─ 行 == '{...sources...}'   → 解析为 sources 并 break
        ├─ 行 == '{...error...}'     → st.error 并 break
        └─ 其它（含 "ENDOFTEXTSTREAM"）→ 拼进正文 ✗ 缺陷

改后：iter_lines
        ├─ 行.strip() == STREAM_MARKER → continue（不进入正文）
        ├─ 行 == '{...sources...}'   → 解析为 sources 并 break
        ├─ 行 == '{...error...}'     → st.error 并 break
        └─ 其它                     → 拼进正文
```

判定顺序说明：标记判定放在最前，避免先做 JSON 启发式（两者互斥，先判简单串更省且语义清晰）。

## 3. 接口契约

### 3.1 `STREAM_MARKER: str`

| 项 | 约定 |
| --- | --- |
| 值 | `"ENDOFTEXTSTREAM"`，必须与 `src/client_server.py` 中 `yield f"\nENDOFTEXTSTREAM\n{...}"` 的字面量一致 |
| 位置 | `streamlit_app.py` 模块级常量，紧邻表现层常量区 |
| 为什么不在两边共享 | UI 若 `import client_server` 会把 fastapi / langchain / MCP 客户端拉进 UI 进程，违反 20270101-lazy-import 的启动纪律；故各自持有字面量，并在注释中标注对端行号 |
| 比较方式 | `line.strip() == STREAM_MARKER`——容忍 `\r`、行尾空白与服务端可能加的空行缩进；不做大小写归一（协议串大小写敏感） |

### 3.2 行为契约（不得回归）

| 场景 | 期望 |
| --- | --- |
| 正常结束 | 正文完整、无标记；sources 解析成功并 `break` |
| 上游异常 | 先出错误 JSON → `st.error` 透出原文并 `break`（标记行不会被读到） |
| 空流 | `st.error("Received empty response from server.")` + `content = "Error: Empty response."` |
| 正文为空但 has sources | 仍按现有逻辑走（空内容提示只在两者皆空时触发） |

## 4. 错误处理策略

本次不新增错误分支：`continue` 不引入任何异常路径；解析循环原有的 `json.JSONDecodeError` 与 `requests` 异常处理保持不变。

## 5. 兼容性与风险

| 项 | 说明 |
| --- | --- |
| 老服务端 | 分帧形态未变，修复只影响客户端展示；旧行为（显示标记）属缺陷，不做兼容保留 |
| 老客户端 / 其他消费方 | 未改动服务端输出，不受影响 |
| 导出文件 | `Download Markdown` 直接导出 `content`，因此同步修复（AC-3） |
| 误丢风险 | 若正文中出现独占一行的 `ENDOFTEXTSTREAM`，会被丢弃；模型输出该全大写协议串的概率可忽略，且行内包含其他字符时不受影响（仅整行相等才跳过） |
| 覆盖率 | 新增 1 个分支：由 C-19 覆盖「命中标记」路径，既有用例覆盖「未命中」路径；新增函数/分支要求 100%，常量不算语句 |

## 6. 回滚

- 改动为「1 个常量 + 循环内 2 行」，回滚 = revert 单个 `fix(ui)` 提交并重启 Streamlit 进程。
- 无数据、配置、协议副作用；回滚后报告末尾会重新出现标记行（回到缺陷状态）。
