# design — 20270101-auth-error-mapping

## 1. 涉及模块与调用链

| 模块 | 职责 | 本次是否改动 |
| --- | --- | --- |
| `streamlit_app.py` | UI、登录卡片渲染、流式解析、会话内报告存储 | 否（只消费 `ui_auth` 返回的文案） |
| `ui_auth.py` | 认证适配层：发码 / 校验 / 会话状态 / 错误文案 | **是** |
| `client_server.py` | `POST /research`、ReAct agent、报告流式生成 | 否 |
| `research_server.py` | MCP 工具注册 | 否 |
| `graph.py` | LangGraph 流程（未被 `/research` 调用，死代码豁免） | 否 |
| `tests/test_component.py` | 登录相关离线用例 | **是**（新增用例） |
| `browser_use/` | vendored 第三方，**禁止改动** | 否 |

改动前调用链（错误路径）：

```
streamlit_app.py:473 点击「登录」
  └─ ui_auth.verify_code(phone, code)                    src/ui_auth.py:215
       ├─ valid_phone / valid_code 本地校验 → 中文文案
       ├─ _auth_post("/auth/v1/verify", ...)              src/ui_auth.py:188
       └─ status_code in (400,401,403,422) → ERROR_TEXT["code_wrong"]   ← 全部折叠
  └─ st.session_state.auth_error = error → st.error(...)
```

改动后调用链：

```
streamlit_app.py:473 点击「登录」                      （调用点不变）
  └─ ui_auth.verify_code(phone, code)                  签名不变、返回值语义不变
       ├─ 本地校验（不变）
       ├─ _auth_post(...)（不变）
       └─ _map_verify_error(response)                   ← 新增纯函数
            ├─ 解析 body.error_code
            ├─ 命中映射表 → 细分中文文案
            └─ 未命中 / 解析失败 → ERROR_TEXT["code_wrong"]（现有兜底）

streamlit_app.py:455 点击「获取验证码」                 （调用点不变）
  └─ ui_auth.send_code(phone)                          签名不变
       └─ _map_otp_error(response)                      ← 新增纯函数
```

## 2. 接口契约

| 契约项 | 现状 | 本次 | 说明 |
| --- | --- | --- | --- |
| `POST /research` 请求体 | `{topic, depth, format}` | 不变 | 本次不触碰 |
| `/research` 响应 | `text/plain` 流，末尾 `\nENDOFTEXTSTREAM\n{json}` | 不变 | 本次不触碰 |
| MCP 工具名 | 8 个 | 不变 | 本次不触碰 |
| 环境变量 | `AUTH_ISSUER` / `AUTH_APP_ID` / `AUTH_SESSION_TTL_MIN` | 不变 | 不新增、不改名 |
| 认证端点路径与请求体 | `/auth/v1/otp` `{phone}`；`/auth/v1/verify` `{phone,token,type}` | 不变 | 只多读响应体字段 |
| `send_code()` / `verify_code()` 签名 | `(phone) -> str \| None`；`(phone, code) -> str \| None` | **不变** | `None`=成功，`str`=可直接展示文案 |
| `ERROR_TEXT` 键集合 | 9 个键 | 只增不删 | 既有键值与文案零改动 |

### 2.1 函数级契约（仅列改动/新增函数）

| 函数 | 输入 | 输出 | 异常 |
| --- | --- | --- | --- |
| `_response_error_code(response)` | `requests.Response` | `str`：`body.error_code`；无 body / 非 JSON / 无该字段 → `""` | 不抛（内部吞 `ValueError`） |
| `_map_otp_error(response)` | `requests.Response` | 中文文案 `str`；`status < 400` → `""`（调用方视为成功） | 不抛 |
| `_map_verify_error(response)` | `requests.Response` | 中文文案 `str`；`status < 400` → `""`（调用方视为成功） | 不抛 |
| `send_code(phone)` | `str` | `None` / 文案（语义不变） | 网络异常 → `network` 文案 |
| `verify_code(phone, code)` | `str, str` | `None` / 文案（语义不变） | 网络异常 → `network` 文案 |

> `_map_*` 只读 `status_code` 与 `body.error_code` 两个输入，**不读 `msg`**，从设计上杜绝上游文本外泄。

## 3. 数据流

```
上游响应 ──► _response_error_code() ──► error_code(str, 可能为空)
                                          │
                        ┌─────────────────┴──────────────────┐
                        │ 命中 ERROR_TEXT 映射表               │ 未命中
                        ▼                                    ▼
                  细分文案（新增键）                   现有兜底文案（按状态码分组）
                        │                                    │
                        └──────────► st.session_state.auth_error ◄──┘
                                              │
                                       st.error(文案)  ← 唯一出口，不含上游原文
```

中间态：
- 新增键只存在于**模块常量** `ERROR_TEXT`（不落盘、不进日志）。
- Q-3 已裁决**允许**：最近一次 `error_code` 存入 `st.session_state.auth_last_error_code`（默认 `""`，仅内存、不展示、不落盘、不写日志；`logout()` 与 `start_session()` 均清空）。它只服务排障与用例断言，任何 UI 元素都不得读取它。

## 4. 错误处理策略

映射优先级：**`error_code` 优先，状态码兜底**。命中即返回；未命中回落现有逻辑，保证行为不倒退。
两条硬性口径：① 文案常量里不得出现任何上游字段；② `verify` 的 429 **带限流错误码**走「操作过于频繁」，**不带错误码**时仍走既有「该手机号暂时无法登录」（C-41 不变）。

### 4.1 `verify` 映射表

| 条件 | 文案键（新增/既有） | 用户可见文案 | 依据 |
| --- | --- | --- | --- |
| `error_code=otp_expired` | `code_wrong`（既有） | 验证码错误或已过期，请重新获取 | 【已验证】真机 403；Q-1 裁决不追加括注 |
| `error_code=signup_disabled` / `user_not_found` / `phone_not_confirmed` | `account_blocked`（新） | 该手机号无法登录，请联系管理员 | 【推测】Supabase 错误码语义，未逐项实测 |
| `error_code=validation_failed` / `invalid_phone` | `phone_malformed`（新） | 手机号格式不正确，请检查后重试 | 【推测】同上 |
| `error_code=over_request_rate_limit` / `over_sms_send_rate_limit` | `too_frequent`（既有） | 操作过于频繁，请 1 分钟后再试 | 新增细分，C-48 |
| `status == 429`（无 `error_code`） | `blocked`（既有） | 该手机号暂时无法登录，请联系管理员 | 保持 C-41 现状 |
| `status >= 500` | `unavailable`（既有） | 登录服务暂时不可用，请稍后重试 | 保持 C-36 |
| 其余 `status >= 400` | `blocked`（既有） | 该手机号暂时无法登录，请联系管理员 | 保持 C-41 兜底 |
| 未命中任何 `error_code` 且 `status in (400,401,403,422)` | `code_wrong`（既有） | 同上第一行 | 保持 C-23，**零变化** |

### 4.2 `otp` 映射表

| 条件 | 文案键（新增/既有） | 用户可见文案 | 依据 |
| --- | --- | --- | --- |
| `error_code=sms_send_failed` / `phone_provider_disabled` / `sms_provider_disabled` | `sms_unavailable`（新） | 验证码发送失败，请联系管理员 | 【已验证】真机 422 `sms_send_failed`；Q-2 保守口径：不披露"通道" |
| `status==429` 或 `error_code=over_sms_send_rate_limit` | `too_frequent`（既有） | 操作过于频繁，请 1 分钟后再试 | 保持 C-30 |
| `error_code=validation_failed` / `invalid_phone` | `phone_malformed`（新） | 手机号格式不正确，请检查后重试 | 【推测】 |
| `status >= 500` | `unavailable`（既有） | 登录服务暂时不可用，请稍后重试 | 保持 C-31 |
| 其余 `status >= 400` | `unavailable`（既有） | 登录服务暂时不可用，请稍后重试 | 保持现状 |

### 4.3 脱敏红线（硬性）

1. 文案常量中**禁止**出现上游 `msg` 片段、`error_code` 原文、供应商名（Twilio/Vonage 等）、项目域名（`*.supabase.co`）、手机号。
2. 新增用例必须包含"页面文本不含上游关键词"的反向断言（AC-7 / C-50）。
3. 不改 `streamlit_app.py` 的异常展示路径；任何 `str(e)` 透传问题属既有技术债（AGENTS.md §8-7），不在本次修复。

## 5. 方案与取舍

- **主方案（按 `error_code` 细分 + 状态码兜底）**：
  - 改动集中在 `src/ui_auth.py` 一个文件的两个调用点，`streamlit_app.py` 零改动，`verify_code`/`send_code` 签名与返回语义不变。
  - 现有 7 条错误路径用例（C-23/30/31/32/36/37/41）断言不用改，风险面最小。
  - 新增 3 个纯函数可 100% 覆盖，符合覆盖率门禁对"新增函数"的要求。
- **备选方案 A（在 UI 层解析并展示 `error_code`）**：
  - 优点：排障信息最全。缺点：把上游错误码暴露给终端用户，与"不透出上游文本"的红线冲突；且 `streamlit_app.py` 需要改展示逻辑，牵连 C-23 一类断言。**不采用**。
- **备选方案 B（维持现状，只在文档里补排障手册）**：
  - 优点：零代码改动。缺点：本次事故的根因（403 同码同文案）没有消除，下一个人排障仍会被误导。**不采用**。
- **取舍理由**：主方案把"区分能力"限定在适配层内部，对外只体现为更准确的中文文案，既消除歧义又不扩大契约面，可用单文件 `git revert` 回滚。

## 6. 兼容性与风险

| 风险 | 等级 | 触发条件 | 缓解措施 |
| --- | --- | --- | --- |
| 映射错位导致误导文案（把"通道不可用"说成"验证码错"，或反之） | P2 | 上游 `error_code` 语义理解错 | 只用【已验证】的两个码做真机对照；其余码仅作细分，未命中一律回落现有文案；新增用例逐条锁定 |
| 上游改版调整 `error_code` 字符串 | P2 | Supabase 版本升级 | 未命中即回落，最坏退化为现状，不会崩 |
| 新文案被误认为承诺（"发送失败"是否暗示产品能力缺陷） | P3 | 面向终端用户展示 | Q-2 已定稿为保守口径：不披露通道/供应商，仅说「验证码发送失败，请联系管理员」 |
| 新增函数分支未覆盖触发门禁失败 | P2 | 漏写用例 | `_map_*` 三个纯函数按"每次命中 + 未命中 + 非 JSON"各写用例，目标语句/分支双 100% |

## 7. 回滚方式

- 代码回滚：`git revert <feat(ui) 提交>`；若同时回滚红用例，再 `git revert <test(ui) 提交>`（两个提交单一主题、可独立回滚）。
- 配置回滚：无配置变更，无需回滚。
- 数据回滚：无（无持久层；会话只存 `st.session_state`）。

## 8. 验证策略

| 层次 | 方式 | 是否可在本机执行 |
| --- | --- | --- |
| 静态 | `.venv/bin/python -m compileall -q src` | 是 |
| 单测/组件 | `.venv/bin/python -m pytest -q -m component --no-cov` | 是（离线替身，不连真实认证） |
| 全量门禁 | `.venv/bin/python -m pytest -q` → `coverage json` → `.github/scripts/coverage_gate.py` | 是 |
| 集成 | 不在本次范围：真实认证链路用一次性手工探测（见 `test-plan.md` §6），不新增 `integration` 用例 | 需 `.env` 真实配置 |
| 端到端 | 重启 Streamlit 后用浏览器复测「发码 → 登录 → 侧栏脱敏号码」 | 是（需先重启 UI） |
