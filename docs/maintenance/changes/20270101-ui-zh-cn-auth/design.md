# design — 20270101-ui-zh-cn-auth

> 只描述设计，不含实现代码。配套界面细节见 [ui-spec.md](file:///Users/zengzini/agent/agent-mcp-deep-researcher/docs/maintenance/changes/20270101-ui-zh-cn-auth/ui-spec.md)。

## 1. 模块职责

| 单元 | 职责 | 本次变化 |
| --- | --- | --- |
| `streamlit_app.py` 文案层 | 全部展示文案 | 英文 → 中文（`ui-spec.md` §3） |
| `streamlit_app.py` 展示层 | 页头/侧栏/表单/报告/来源 | 新增登录态入口与账号区；其余不变 |
| `streamlit_app.py` 拦截层（新增） | 生成前校验登录态 | 新增 |
| `streamlit_app.py` 认证适配层（新增） | 调托管服务的发码/校验/扫码轮询/退出、读写会话 | 新增 |
| `client_server.py` / `research_server.py` | 研究链路 | **完全不变** |

## 2. 认证方案（托管模式）

```
浏览器（Streamlit）
  │  ① 手机号/微信 → 调托管服务的登录 API（前端只看结果）
  │  ② 微信扫码：取二维码 URL → st.image 展示 → 每 2s 轮询状态
  │  ③ 拿到会话凭证（token + 用户信息）
  ▼
托管认证服务（Authing / Logto / Supabase Auth，Q-1 待定）
  │  校验短信验证码、代持微信开放平台的回调与 code→openid 换取
  └─ 回跳域名由托管服务承载（**本仓库不需要新增回调端点**）
```

关键收益：微信开放平台的 `code → openid`、短信下发与风控、短信模板报备全部由托管服务承担，本仓库不新增后端路由、不引数据库。

### 2.1 为什么用轮询而不是本仓回调

Streamlit 脚本是"一次运行一次渲染"的无状态模型，无法注册 HTTP 回调路由。托管服务完成 OAuth 后，前端主动轮询「本次 state 是否 confirmed」即可拿到凭证，避免在 `client_server` 里开后门路由（也符合 §4.2 不改服务端的边界）。

## 3. 会话保持（两种方案，取决于 Q-4）

| 方案 | 做法 | 优点 | 代价 |
| --- | --- | --- | --- |
| **A. 会话内（零依赖）** | 凭证只放 `st.session_state` | 不新增任何依赖，符合 AGENTS.md | 刷新/重开浏览器即退出登录，体验差 |
| **B. Cookie 保持（推荐）** | 用 1 个 cookie 组件把 refresh token 写入浏览器（httpOnly 由托管服务策略决定，本地以加密串存最小字段） | 刷新后仍登录，符合"登录"的用户预期 | **需授权新增 1 个前端组件依赖**（如 `streamlit-cookies-controller`）；需处理过期与登出清理 |

> 无论 A/B：**token 绝不写日志、不进 URL 查询串**（避免代理与历史记录泄漏）。

## 4. 依赖与配置

### 4.1 新增依赖（需授权，见 spec Q-4）

| 依赖 | 用途 | 若拒绝 |
| --- | --- | --- |
| cookie 组件（1 个） | 方案 B 刷新后保持登录 | 退回方案 A，刷新即退出 |

其余能力均用 Streamlit 原生组件：`st.dialog`（弹窗）、`st.tabs`（双页签）、`st.image`（二维码）、`st.text_input`（手机号/验证码）、`st.checkbox`（协议）、`st.button`（倒计时按钮）。

### 4.2 新增配置项（`.env.example` 只放占位值）

| 变量 | 说明 | 缺失时行为 |
| --- | --- | --- |
| `AUTH_ISSUER` | 托管服务的 base URL | 进入**降级模式**：不显示登录、不拦截生成 |
| `AUTH_APP_ID` | 应用/客户端 ID | 同上 |
| `AUTH_REDIRECT_URI` | 托管服务回跳地址（本应用地址） | 同上 |
| `AUTH_SESSION_TTL_MIN` | 本地会话有效期（默认 120 分钟） | 用默认值 |

> `APP_SECRET` 一类密钥**只应存在于托管服务侧**，若方案必须使用，则不得在 UI 进程读取、不得打印、不得进 `.env.example` 的真实值位。

## 5. 接口契约（UI ↔ 托管服务）

| 动作 | 请求（示意） | 返回（示意） | 失败处理 |
| --- | --- | --- | --- |
| 发送验证码 | phone, scene=login | 202 / 429 | 429 → 「操作过于频繁…」 |
| 验证码登录 | phone, code | access_token, refresh_token, user{id, phone, nickname} | 4xx → 按 `ui-spec.md` §4.5 映射 |
| 生成微信二维码 | state, redirect_uri | qr_url, state, expires_in=60 | 5xx → 「登录服务暂时不可用…」 |
| 轮询扫码状态 | state | waiting / scanned / confirmed(token) / expired | 同上网关错误 |
| 刷新会话 | refresh_token | 新 token 或 401 | 401 → 「登录已过期，请重新登录」 |
| 退出 | token | 204 | 本地清理优先，失败也视为已退出 |

> 具体字段名以 Q-1 选定的服务商文档为准；上表是**契约形状**，实施时必须逐字段核对，不得凭记忆编写。

## 6. 登录态数据模型（`st.session_state`）

| 键 | 类型 | 说明 |
| --- | --- | --- |
| `auth_user` | `dict \| None` | `{id, phone_masked, nickname, provider}`；`None` 表示未登录 |
| `auth_token` | `dict \| None` | `{access, refresh, expires_at}`；不参与任何展示 |
| `auth_pending_topic` | `str` | 被拦截时暂存的主题，登录成功后回填 |
| `auth_error` | `str \| None` | 登录弹窗内展示的错误 |

**既有三键 `reports` / `current_report_id` / `next_report_id` 语义不变**，登录/退出不清空它们（退出只清 `auth_*`）。

## 7. 拦截点设计

```
点「生成报告」 → if AUTH_ENABLED and not logged_in:
                     auth_pending_topic = topic
                     open_login_dialog()
                     stop()            # 不发起 /research
                 else: 走原有流式逻辑（逐字不改）
```

- 拦截只加在**提交分支入口**，流式解析循环、错误分支、`session_state` 写入一行不动。
- 降级模式（未配置认证）下条件恒假，行为与现状完全一致 → 老环境可启动。

## 8. 安全约束

| 面 | 约束 |
| --- | --- |
| 日志 | 不打印手机号全量、验证码、token；手机号统一脱敏 `138****0000` |
| 注入 | 用户名/昵称来自外部，渲染时必须经 Streamlit 默认转义；**不得**拼进 `unsafe_allow_html` |
| 会话 | token 只存 `session_state`（方案 A）或加密 cookie（方案 B），不进 URL |
| 绕过 | UI 登录**不构成** `/research` 鉴权；直接调 API 仍可用（spec Q-3） |
| 频率 | 验证码按钮 60 秒禁用，且服务端 429 文案透出，不在前端伪造"已发送" |

## 9. 兼容性与回滚

- 未配置认证变量 → 降级模式，UI 与现状一致（仅中文文案差异）。
- 中文文案是破坏性 UI 变更，但**不改任何接口/协议/CLI**；外部无消费方依赖 UI 文案。
- 回滚：认证相关代码与文案改造**拆成两个提交**——只回滚认证提交可保留中文化；只回滚文案提交可保留登录（此时测试断言需相应回滚）。

## 10. 风险

| # | 风险 | 等级 | 处置 |
| --- | --- | --- | --- |
| R-1 | 微信开放平台需已备案域名，`localhost` 无法真实扫码联调 | P1 | 需 Q-5 确认域名；否则 AC-6 只能以托管服务测试号验证 |
| R-2 | UI 登录可被直接调用 `/research` 绕过 | P1 | 需 Q-3 决定是否同步做服务端鉴权（建议独立立项） |
| R-3 | 短信成本与短信轰炸（恶意刷验证码） | P2 | 依赖服务端频控 + 图形验证码（服务商能力，实施时确认） |
| R-4 | AppTest 的按钮 key 由 label 派生，中文化后 5 处定位失效 | P3 | 已在 spec §5.1 登记，实施时同步修正并留红→绿证据 |
| R-5 | cookie 组件依赖游离于 AGENTS.md"不新增依赖"之外 | P2 | 需 Q-4 授权；不授权则退方案 A |
| R-6 | 中文行高/字体栈调整导致长报告观感变化 | P3 | 沿用 68ch 与配色，仅小幅调行高，目视验收 |
