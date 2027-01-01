# spec — 20270101-ui-error-dedup

## 1. 变更元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20270101-ui-error-dedup` |
| 标题 | 错误提示去重，并停止把异常原文与内部地址透出到页面 |
| 风险等级 | `P2`：改变用户可见错误文案，且修正两条既有断言；不影响接口协议与数据 |
| 提出人 / 执行人 | 用户 / AI |
| 日期 | 2027-01-01 |
| 阶段 | 已完成（代码 + 测试 + 门禁） |
| 关联提交 | `fix(ui)` / `test(ui)` / `docs(maintenance)` 待提交 |
| 关联技术债 | AGENTS.md §8-7（异常分支原文回传）、§8-6（日志泄露风险） |

## 2. 背景与现状证据

- 【已验证】现象（用户截图 2027-01-01）：点「生成报告」后页面同时出现三条同义提示——
  ① 红色竖条 `无法连接研究服务：HTTPConnectionPool(host='localhost', port=8089): Max retries exceeded ...`；
  ② 红色竖条 `无法连接研究服务，请确认服务已启动。`；
  ③ 报告正文标题 `错误：无法连接研究服务`。
- 【已验证】成因（三处独立渲染同一个失败）：
  1. [streamlit_app.py#L403-L405](file:///Users/zengzini/agent/agent-mcp-deep-researcher/src/streamlit_app.py) `query_research_api` 内部 `st.error("…{e}")`，**异常原文上屏**；
  2. 调用方 `else` 分支再 `st.error(error_unreachable)`（第二条）；
  3. 同处把 `body_unreachable` 写进报告正文（第三条）。
- 【已验证】另有两处原文透出：服务端 `error` 字段被 `st.error(...format(error=server_error))` 原样显示并写入正文；流式 `except` 用 `error_stream/error_process.format(error=e)`。
- 【已验证】两条既有用例锁定了旧行为：`C-12`（断言`模型额度已用尽`可见）、`C-14`（断言两条连接文案**同时存在**）。
- 【已验证】本次修复前该链路已确认可用（直连 `:8080/research` 返回完整报告），故截图中的 `Connection refused` 属 `.env` 端口配置问题，已单独修正，不在本变更范围。

## 3. 目标

1. 一次失败在页面上只出现**一条** `st.error`。
2. 页面上不出现异常类名、`host=`/`port=`、内网地址、堆栈、上游 `error` 原文。
3. 失败原因仍可区分：连接失败 / 服务端返回错误 / 读取中断 / 处理出错，各给固定中文文案。
4. 上游原文仍可排障：写入 `st.session_state.last_server_error`（不展示、不落盘），异常只以**类型**写 logger。
5. 既有"错误不能被吞成空响应"的保护不退化（C-12 的意图保留）。

## 4. 范围

### 4.1 范围内

| 文件 | 改动性质 |
| --- | --- |
| `src/streamlit_app.py` | `query_research_api` 改为返回 `(响应, 错误文案键)`；错误分支文案去参数化；服务端 `error` 原文改为只进会话 |
| `tests/test_component.py` | 修正 C-12 / C-14 断言；新增 C-55 / C-56 |
| `docs/maintenance/changes/20270101-ui-error-dedup/` | 本套文档 |

### 4.2 范围外（本次明确不做）

- **不改** `client_server.py`：响应里的 `error` 字段内容与协议不变（服务端脱敏需独立立项，会破坏 `tests/test_security.py` 现有锁定用例）。
- 不改 `/research` 请求体、流式分帧、MCP 工具名、环境变量名、端口。
- 不改 `.env`（端口修正已单独完成，不混入本次提交）。
- 不改登录/认证相关文案与逻辑（`ui_auth` 的 `auth_error` 链路不动）。
- 不新增依赖、不引入日志落盘或日志级别变更。

## 5. 可观察验收条件

| # | 验收条件（可观察） | 判定方式 | 用例 |
| --- | --- | --- | --- |
| AC-1 | 连接失败时 `at.error` 恰好 1 条，且为 `无法连接研究服务，请确认服务已启动。` | AppTest | C-14（断言已修正） |
| AC-2 | 上述场景页面文本不含 `ConnectionError` / `port=` / `host=` / `localhost` | AppTest + `_page_text` 反向断言 | C-14 |
| AC-3 | 服务端 `error` 字段场景：1 条固定文案，原文只进 `last_server_error` | AppTest | C-12（修正）/ C-55 |
| AC-4 | 读取流中断：1 条固定文案，异常原文不上屏 | AppTest | C-56 |
| AC-5 | 全量门禁、覆盖率、ruff 通过 | 命令 | 门禁 |

## 6. 非功能约束

- [x] 外部契约不变（HTTP 路径、分帧、MCP 工具名、环境变量名）
- [x] 不新增第三方依赖
- [x] 不引入数据库
- [x] 日志只记异常类型，不含手机号 / 验证码 / token / 完整 prompt / 上游原文
- [x] 配置向后兼容

## 7. 待确认问题

| # | 问题 | 结论 |
| --- | --- | --- |
| Q-1 | 脱敏做在 UI 还是同时改服务端 | 用户裁决：**只修 UI 展示层**，不动后端协议 |
| Q-2 | 上游 `error`（如"模型额度已用尽"）是有用信息，屏蔽后是否损失可读性 | 接受损失：原文留在 `last_server_error`；如后续需要分类提示，应改为服务端返回**枚举错误码**再映射（独立立项） |
