# spec — 20270101-ui-zh-cn-auth

## 1. 变更元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20270101-ui-zh-cn-auth` |
| 标题 | UI 全量中文化 + 手机/微信登录（托管认证） |
| 风险等级 | `P1`：中文化为 P3，但登录引入外部认证依赖、会话与鉴权面，整体按 P1 管理 |
| 提出人 / 执行人 | 用户 / AI（本阶段**只出文档，不写代码**） |
| 日期 | 2027-01-01 |
| 阶段 | **S2/S3 文档阶段**，实施待用户批准方案后开始 |
| 关联文档 | [ui-spec.md](file:///Users/zengzini/agent/agent-mcp-deep-researcher/docs/maintenance/changes/20270101-ui-zh-cn-auth/ui-spec.md)、[design.md](file:///Users/zengzini/agent/agent-mcp-deep-researcher/docs/maintenance/changes/20270101-ui-zh-cn-auth/design.md)、[tasks.md](file:///Users/zengzini/agent/agent-mcp-deep-researcher/docs/maintenance/changes/20270101-ui-zh-cn-auth/tasks.md)、[test-plan.md](file:///Users/zengzini/agent/agent-mcp-deep-researcher/docs/maintenance/changes/20270101-ui-zh-cn-auth/test-plan.md) |

## 2. 背景与现状证据

- 【已验证】UI 文案全为英文：页头 `Deep Research`、`New Report`、`Research topic`、`Generate Report`、`Clear`、`Report`/`Sources`、页脚免责声明等，见 [streamlit_app.py](file:///Users/zengzini/agent/agent-mcp-deep-researcher/src/streamlit_app.py#L60-L90)。
- 【已验证】无任何用户体系：全仓无登录、无用户表、无鉴权中间件；`/research` 无鉴权（[client_server.py](file:///Users/zengzini/agent/agent-mcp-deep-researcher/src/client_server.py#L140-L160) 直接处理请求）。
- 【已验证】无数据库依赖（AGENTS.md §0）；报告仅存活在 `st.session_state.reports`，刷新即失。
- 【已验证】按钮的 AppTest key 由 label 派生：`FormSubmitter:research_form-Generate Report`，因此**改按钮文案会连带改 key**，影响 5 处用例定位。
- 【已验证】Streamlit 1.62.0 自带 `st.dialog`、`st.tabs`、`st.image`，扫码与验证码表单可用原生组件；**但无原生 cookie 读写**，会话保持需第三方组件。
- 【已验证】微信开放平台扫码需已备案回跳域名，`localhost` 无法完成真实联调。

## 3. 目标

1. 界面上**不再出现英文句子**（专有名词 MCP / ReAct / Markdown / LangGraph、URL、模型名除外）。
2. 未登录可浏览界面与示例；点「生成报告」时被拦截并弹登录，登录成功后自动回到表单且**保留已输入主题**。
3. 登录支持两种方式：手机号 + 短信验证码；微信开放平台扫码。二者写入同一会话身份。
4. 已登录时侧栏显示脱敏账号与「退出登录」；会话过期时静默降级为未登录并给中文提示。
5. 所有错误、空态、加载态均有明确中文文案（含验证码错误、频率限制、二维码过期、网络失败）。

## 4. 范围

### 4.1 范围内

| 文件 | 改动性质 |
| --- | --- |
| `src/streamlit_app.py` | 文案中文化、`st.dialog` 登录弹窗、拦截逻辑、账号区、会话读取 |
| `.env.example` | 新增认证相关变量（**占位值**，不含真实密钥） |
| `tests/test_component.py` | 修正中文文案相关断言；新增登录拦截/登录成功/退出/过期用例 |
| `docs/maintenance/changes/20270101-ui-zh-cn-auth/` | 本套文档 |

### 4.2 范围外（本次明确不做）

- **不改** `client_server.py` / `research_server.py` / MCP 工具；`/research` 的请求体、分帧、`ENDOFTEXTSTREAM` 协议一律不动。
- **不做**服务端鉴权（`/research` 仍无 token 校验）。UI 登录只是**入口门禁**，可被直接调用 API 绕过——见 §7 Q-3。
- **不引入**数据库、用户表、报告持久化；"我的报告跨设备"不在本期（见 §7 Q-2）。
- 不做密码登录、注册流程、找回密码、账号注销、第三方（除微信）登录。
- 不改备忘录排版视觉规范（配色/字体/栏宽沿用 20270101-ui-redesign）。
- 不新增 CI、不改端口、不改部署方式。
- 不改报告正文语言（正文由模型按主题生成，不在本期强制中文）。

## 5. 可观察验收条件

| # | 验收条件（可观察） | 判定方式 |
| --- | --- | --- |
| AC-1 | 页面上除专有名词外无英文句子；页头、侧栏、表单、空态、报告区、错误提示、页脚全为中文 | 目视 + `pytest -m component` |
| AC-2 | 未登录时点「生成报告」不发起 `/research` 请求，而是弹出登录窗 | AppTest：替身 `requests.post` 为哨兵，断言未调用 |
| AC-3 | 登录成功后自动回到表单，主题输入框仍为登录前输入值 | AppTest |
| AC-4 | 手机号校验：非 11 位 / 非 1 开头时「获取验证码」不可点，并给出行内中文提示 | AppTest + 目视 |
| AC-5 | 「获取验证码」成功后进入 60 秒倒计时，倒计时内按钮禁用且文案为「重新获取(58s)」 | 目视 |
| AC-6 | 微信扫码：二维码 60 秒过期后显示「二维码已过期，点击刷新」，点击可换新码 | 目视（无可自动化断言） |
| AC-7 | 已登录时侧栏显示脱敏手机号或微信昵称 + 「退出登录」；退出后回到未登录态，且**清空当前正文展示**（报告数据保留在内存会话） | AppTest |
| AC-8 | 会话过期后首次操作给出「登录已过期，请重新登录」并弹登录窗 | AppTest（用过期 token 替身） |
| AC-9 | 现有 12 条 UI 用例在文案中文化后全部通过（断言按 §5.1 修正） | `pytest -m component` |
| AC-10 | 全量回归通过、覆盖率 ≥80%、分层门禁 exit=0、ruff 通过 | 命令 |

### 5.1 将被修正的既有断言（旧行为 → 新行为）

> 按 AGENTS.md §4 要求，此处先声明，实施时须附红→绿证据。

| 用例 | 旧断言 | 新断言 | 原因 |
| --- | --- | --- | --- |
| C-09 | `at.caption` 含 `Pick a starting point` | 含 `选一个起点` | 中文化 |
| C-10 | `text_input` label == `Research topic`；按钮含 `Generate Report`、`Clear` | label == `研究主题`；按钮含 `生成报告`、`清空` | 中文化 |
| C-11 / C-12 / C-13 / C-14 / C-15 / C-19 | 点击 key `FormSubmitter:research_form-Generate Report` | key 随 label 变为 `FormSubmitter:research_form-生成报告` | AppTest key 由 label 派生 |
| C-13 | `error` 含 `empty response` | 含 `空响应` | 中文化 |
| C-14 | 含 `Error connecting to API`、`Failed to connect` | 含 `无法连接研究服务` | 中文化（两处文案合并为同一中文句式，断言需按新文案分别匹配） |
| C-15 | `info` 含 `Enter a research topic` | 含 `输入研究主题` | 中文化 |
| C-18 | 引用 `streamlit_app.EXAMPLE_TOPICS[0]` | 断言不变（仍引用常量），仅常量值变中文 | 断言未耦合文案 |
| 登录相关（新增） | — | 见 `test-plan.md` C-20~C-27 | 新功能 |

## 6. 非功能约束

- [x] 外部契约不变（HTTP 路径、请求/响应分帧、MCP 工具名、现有环境变量名不变）
- [ ] **不新增第三方依赖**——本变更预计需要 1 个 cookie 组件（见 design §4），**需用户显式授权**
- [x] 不引入数据库
- [x] 日志不含密钥 / 验证码 / token / 完整 prompt
- [x] 配置向后兼容：未配置认证变量时，UI 应可降级为"无登录模式"（可浏览、可生成，与现状一致）

## 7. 待确认问题（阻塞实施）

| # | 问题 | 阻塞了什么 | 需谁确认 |
| --- | --- | --- | --- |
| Q-1 | 托管认证服务选哪家（Authing / Logto / Supabase Auth / 其他已有采购）——决定 SDK、配置项名与轮询方式 | `design.md` 的配置表与 `tasks.md` 的具体实现路径 | 用户 |
| Q-2 | "登录"是否必须带来"报告跨设备保留"（需服务端存储，本期范围外） | 登录价值定位与后续立项 | 用户 |
| Q-3 | 是否同步做服务端鉴权（`/research` 校验 token）——不做则 UI 登录可被绕过，属安全缺口 | 安全定级与是否拆独立变更 | 用户 |
| Q-4 | 是否授权新增 1 个 cookie 组件依赖（用于刷新后保持登录）；不授权则刷新即退出 | 会话保持方案 | 用户 |
| Q-5 | 是否已有备案域名与微信开放平台网站应用（AppID/AppSecret），可用于 `localhost` 之外的联调 | 扫码链路能否真实验收（AC-6 只能目视） | 用户 |
