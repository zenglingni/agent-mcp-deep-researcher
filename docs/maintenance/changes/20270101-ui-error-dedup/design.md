# design — 20270101-ui-error-dedup

## 1. 涉及模块与调用链

| 模块 | 职责 | 本次是否改动 |
| --- | --- | --- |
| `streamlit_app.py` | UI、错误展示、流式解析 | **是** |
| `ui_auth.py` | 认证适配层 | 否（`auth_error` 链路不动） |
| `client_server.py` | `POST /research`、异常回传 `error` 字段 | 否（协议不变） |
| `tests/test_component.py` | 组件层用例 | **是** |

改动前（一次连接失败，三条提示）：

```
query_research_api()  ──st.error("无法连接研究服务：{e}")   ← 原文上屏
        │ 返回 None
        └─► 调用方 else: st.error("无法连接研究服务，请确认服务已启动。")
                     + 正文 body_unreachable → "错误：无法连接研究服务"
```

改动后（只有一条提示）：

```
query_research_api() ──► (None, "error_unreachable")   ← 只记 logger 异常类型
        └─► 调用方 else: st.error(UI_TEXT[error_key])
                     + 正文 body_unreachable（固定文案，不含原文）
```

服务端 `error` 字段路径：

```
收到 {"error": "<上游原文>"}
  ├─ session_state.last_server_error = 原文      （仅排障，不展示）
  ├─ logger.warning("...已记录到会话，不展示")   （不写原文）
  └─ st.error("研究服务返回错误，请稍后重试。") + 正文 body_error
```

## 2. 接口契约

| 契约项 | 现状 | 本次 | 说明 |
| --- | --- | --- | --- |
| `POST /research` 请求体 | `{topic,depth,format}` | 不变 | 未触碰 |
| `/research` 响应与分帧 | `text/plain` + `\nENDOFTEXTSTREAM\n{json}` | 不变 | 未触碰 |
| 响应 `error` 字段 | 存在即透出原文 | 内容不变，**展示方式变** | 仅 UI 层处理 |
| MCP 工具名 / 环境变量 / 端口 | 不变 | 不变 | 未触碰 |
| 会话键 | `reports`/`current_report_id`/`auth_*` | **新增 `last_server_error`** | 仅内存，不展示、不落盘 |

### 2.1 函数级契约

| 函数 | 输入 | 输出 | 异常 |
| --- | --- | --- | --- |
| `query_research_api(topic, depth, format)` | 同前 | **`(response, None)` 成功 / `(None, 文案键)` 失败** | 不抛：`RequestException` → `error_unreachable`；其它 → `error_unexpected` |
| 调用方（`submit_button` 分支） | — | 失败时 `st.error(UI_TEXT[error_key])` 一次 + 正文固定文案 | — |

## 3. 数据流

失败信息流：`异常/上游 error` → （只）`logger`（类型）+ `session_state.last_server_error`（原文）；页面只取**固定文案**。

## 4. 错误处理策略

| 场景 | 现状行为 | 本次行为 | 用户可见 |
| --- | --- | --- | --- |
| 连接失败（端口/服务未起） | 两条 `st.error`（其一含原文）+ 正文一条 | 一条固定文案 + 正文一句 | 无法连接研究服务，请确认服务已启动。 |
| 请求层未预期异常 | 原文上屏 | 一条固定文案 | 发生未预期的错误，请重试。 |
| 服务端返回 `error` 字段 | 原文上屏 + 写入正文 | 固定文案；原文进会话 | 研究服务返回错误，请稍后重试。 |
| 读取流中断 | 原文上屏 + 正文带原文 | 固定文案 | 读取报告时连接中断，请重试。 |
| 处理流异常 | 原文上屏 + 正文 | 固定文案 | 处理报告时出错，请重试。 |
| 空响应 | 一条「服务端返回了空响应。」 | 不变 | 不变 |

## 5. 方案与取舍

- **主方案（已采纳）**：`query_research_api` 返回 `(响应, 错误键)`，由调用方统一渲染一条；错误文案表去掉 `{error}` 占位。
  - 优点：一处渲染、单点可测；不引入全局状态；签名变更仅 1 个调用点。
- **备选 A（会话标记 + 原签名）**：用 `st.session_state` 传递错误键。缺点：隐式全局状态，测试更难读，故不采用。
- **备选 B（连同服务端一起脱敏）**：改 `client_server.py` 异常分支。缺点：破坏 `tests/test_security.py::test_error_branch_forwards_upstream_message_verbatim` 锁定的对外行为，属协议变更，需独立立项；用户已裁决本次不做。

## 6. 兼容性与风险

| 风险 | 等级 | 触发条件 | 缓解措施 |
| --- | --- | --- | --- |
| 有用信息被屏蔽（如"模型额度已用尽"不再显示） | P2 | 上游以 `error` 文本返回业务原因 | 原文保留在 `last_server_error`；根治需服务端返回错误码枚举（独立立项） |
| 断言修正被误读为"放宽测试" | P2 | 评审只看 diff | 本文件 §4 与 spec §5 明确"旧行为→新行为"；C-12 仍断言"错误必须透出"，只是不再显示原文 |
| 新增会话键未清理 | P3 | 多次失败后残留旧值 | 仅影响排障显示，不参与业务判断；登出/新建报告不受影响 |

## 7. 回滚方式

- 代码回滚：`git revert <fix(ui) 提交>`，测试提交可单独 revert。
- 配置回滚：无。
- 数据回滚：无持久层。

## 8. 验证策略

| 层次 | 方式 | 是否可在本机执行 |
| --- | --- | --- |
| 静态 | `compileall`、`ruff` | 是（已执行） |
| 组件 | `pytest -q tests/test_component.py --no-cov` | 是（已执行，76 passed） |
| 全量 | `pytest -q` + `coverage json` + `coverage_gate.py` | 是（已执行，214 passed / 98.31% / exit=0） |
| 真实链路 | 重启 UI 后观察错误文案 | 需用户重启（`kill` 受限） |
