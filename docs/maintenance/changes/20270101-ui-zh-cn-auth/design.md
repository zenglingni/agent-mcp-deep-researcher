# design — 20270101-ui-zh-cn-auth

> 只描述设计，不含实现代码。配套界面细节见 [ui-spec.md](file:///Users/zengzini/agent/agent-mcp-deep-researcher/docs/maintenance/changes/20270101-ui-zh-cn-auth/ui-spec.md)。

## 1. 模块职责

| 单元 | 职责 | 本次变化 |
| --- | --- | --- |
| `streamlit_app.py` 文案层 | 全部展示文案 | 英文 → 中文（`ui-spec.md` §3） |
| `streamlit_app.py` 展示层 | 页头/侧栏/表单/报告/来源 | 新增登录态入口与账号区；其余不变 |
| `streamlit_app.py` 拦截层（新增） | 生成前校验登录态 | 新增 |
| `streamlit_app.py` 认证适配层（新增） | 调托管服务的发码/校验/扫码轮询/退出、读写会话 | 新增 |
| `ui_auth.py`（新增，实施时落地） | 认证适配层实际落位：配置懒读、会话键、脱敏、错误映射、E.164 转换 | 新增 |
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

**实际决策（C-02）**：不授权新增 cookie 组件 → 落地方案 A，凭证只存 `st.session_state`，刷新即退出；
UI 在登录卡片内以「登录状态只保存在当前页面，刷新后需要重新登录。」明示。

**实施偏离记录（D-1）**：登录界面由 `st.dialog` 弹窗改为**页内卡片**（`_render_login_panel()`）。
原因：AppTest 无法稳定驱动弹窗内控件，登录主流程会退化成不可自动化；控件、校验与文案仍遵循
`ui-spec.md` §4.3~4.5。卡片固定在正文最上方，被生成拦截、侧栏「登录」、401 过期三种入口共用。

**实施偏离记录（D-2）**：`ui-spec.md` §4.5「降级模式页头显示『登录未配置』」与 §4.6
「行为与当前版本一致」冲突，取 §4.6 —— 未配置认证时**完全隐藏**登录入口与账号区，不给现网加噪音。

其余能力均用 Streamlit 原生组件：`st.text_input`（手机号/验证码）、`st.checkbox`（协议）、
`st.button`（含倒计时禁用态）、`st.info`（被拦截主题回显）。`st.tabs` / `st.image` 属微信通道，
本期不实现（见 §11.3）。

### 4.2 新增配置项（`.env.example` 只放占位值）

| 变量 | 说明 | 缺失时行为 |
| --- | --- | --- |
| `AUTH_ISSUER` | 托管服务的 base URL | 进入**降级模式**：不显示登录、不拦截生成 |
| `AUTH_APP_ID` | 应用/客户端 ID | 同上 |
| `AUTH_REDIRECT_URI` | 托管服务回跳地址（本应用地址） | 同上 |
| `AUTH_SESSION_TTL_MIN` | 本地会话有效期（默认 120 分钟） | 用默认值 |

> `APP_SECRET` 一类密钥**只应存在于托管服务侧**，若方案必须使用，则不得在 UI 进程读取、不得打印、不得进 `.env.example` 的真实值位。

## 5. 接口契约（UI ↔ 托管服务）

**选型结论（C-01）**：Supabase Auth，手机 OTP 通道。端点与报文形状**已按官方文档 + 真实项目实测双向核对**：

| 动作 | 请求 | 返回 | 失败处理 |
| --- | --- | --- | --- |
| 发送验证码 | `POST {AUTH_ISSUER}/auth/v1/otp`，头 `apikey`，体 `{"phone": "+8618588272091"}` | 200 `{"message_id": ...}` | 429 → 「操作过于频繁，请 1 分钟后再试」；≥400 → 「登录服务暂时不可用，请稍后重试」 |
| 验证码登录 | `POST {AUTH_ISSUER}/auth/v1/verify`，头 `apikey`，体 `{"type":"sms","phone":"+86…","token":"123456"}` | 200 `{access_token, token_type, expires_in, refresh_token, expires_at, user}` | 400/401/403/422 → 「验证码错误或已过期，请重新获取」；≥500 → 服务不可用；其余 4xx → 「该手机号暂时无法登录，请联系管理员」 |
| 退出 | 无服务端调用 | 仅清本地 `auth_*` | 本地清理优先，失败也视为已退出 |
| 刷新会话 | **本期不做** | — | 见 §11.4 风险 R-7 |

**E.164 约束**：认证服务只接受带国家码的号码，适配层 `to_e164()` 统一把 11 位号码转成 `+86…`；
默认国家码 `86` 为常量，本期只放行中国大陆手机号（`^1[3-9]\d{9}$`）。

**文档与实测差异（以实测为准）**：官方文档示例称 `verify` 只返回 token 四字段，真实项目实测**还返回
`user` 与 `expires_at`。适配层两种形态都兼容（缺 `user` 时用本地号码脱敏、`id` 留空），
由 C-43 / C-44 双用例锁定。

## 6. 登录态数据模型（`st.session_state`）

| 键 | 类型 | 说明 |
| --- | --- | --- |
| `auth_user` | `dict \| None` | `{id, phone_masked, nickname, provider}`；`None` 表示未登录 |
| `auth_token` | `dict \| None` | `{access, refresh, expires_at}`；不参与任何展示。`expires_at` 是本机 `time.time()` 基准的秒数 |
| `auth_pending_topic` | `str` | 被拦截时暂存的主题，登录成功后回填 `draft_topic` |
| `auth_error` | `str \| None` | 登录卡片内展示的错误（含 401 的「登录已过期，请重新登录」） |
| `auth_panel_open` | `bool` | **实施新增**：登录卡片是否渲染；由拦截、侧栏「登录」、401 三处置 True |
| `auth_code_sent_at` | `float` | **实施新增**：发码时刻，用于 60 秒重发冷却（0 表示未发码） |

**脱敏规则（实测修正）**：`phone_masked` 由 `mask_phone()` 生成。真实 Supabase 的 `user.phone`
是 E.164（`+8618588272091`），故先剥离 `86` 国家码再按 11 位规则脱敏；
剥离后仍非法（如 `+12025550123`）只回 `***`，绝不回显原值。

**既有三键 `reports` / `current_report_id` / `next_report_id` 与 `draft_topic` 语义不变**，
登录/退出不清空它们（退出只清 `auth_*`）。

## 7. 拦截点设计

```
点「生成报告」 → if ui_auth.login_required():
                     ui_auth.begin_login(topic)   # 记住主题 + 置 auth_panel_open
                     st.rerun()                   # 不发起 /research
                 else: 走原有流式逻辑（逐字不改）
```

- 拦截只加在**提交分支入口**（3 行），流式解析循环、401 之外的错误分支、报告写入一行未动。
- 401 处理放在 `query_research_api()` 内、`raise_for_status()` 之前：清凭证 + 写过期文案 +
  `st.rerun()`，直接回到登录卡片。**不**修改生成分支的 `else` 错误提示，
  从而避免落入「无法连接研究服务」的误导文案，也符合「错误分支一行不动」的约束。
- 降级模式（未配置认证）下 `login_required()` 恒 False，行为与现状完全一致 → 老环境可启动。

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
- 回滚：认证相关代码与文案改造**拆成独立提交**——只回滚认证提交可保留中文化；只回滚文案提交可保留登录。
  本次实际拆为 `test(ui)`（D 段用例）/ `feat(ui)`（`ui_auth.py` + 拦截接入）/ `docs(maintenance)` 三个提交，
  回滚认证只需 revert `feat(ui)` 一个提交（此时需同步 revert 其用例提交，否则 C-20~C-44 会红）。

## 10. 风险

| # | 风险 | 等级 | 处置 |
| --- | --- | --- | --- |
| R-1 | 微信开放平台需已备案域名，`localhost` 无法真实扫码联调 | P1 | 需 Q-5 确认域名；否则 AC-6 只能以托管服务测试号验证 |
| R-2 | UI 登录可被直接调用 `/research` 绕过 | P1 | 需 Q-3 决定是否同步做服务端鉴权（建议独立立项） |
| R-3 | 短信成本与短信轰炸（恶意刷验证码） | P2 | 依赖服务端频控 + 图形验证码（服务商能力，实施时确认） |
| R-4 | AppTest 的按钮 key 由 label 派生，中文化后 5 处定位失效 | P3 | 已在 spec §5.1 登记，实施时同步修正并留红→绿证据 |
| R-5 | cookie 组件依赖游离于 AGENTS.md"不新增依赖"之外 | P2 | 需 Q-4 授权；不授权则退方案 A |
| R-6 | 中文行高/字体栈调整导致长报告观感变化 | P3 | 沿用 68ch 与配色，仅小幅调行高，目视验收 |
| R-7 | 实测 `access_token` 有效期 3600s，本地会话按 `AUTH_SESSION_TTL_MIN`（默认 120 分钟）计算 → 本地可能「会话仍在、token 已过期」 | P1（做服务端鉴权后升级为 P0） | 当前 `/research` 无鉴权，暂无影响；C-03 立项时必须补 refresh 或把本地 TTL 收敛到 ≤ token 有效期 |
| R-8 | 开发者本机 `.env` 配置真实认证后，`streamlit_app` 每轮 `load_dotenv()` 会灌回变量，导致降级模式用例随环境变红（实测已发生） | P2 | 已在 `tests/conftest.py` 统一把 `AUTH_*` 置空，用例内用 monkeypatch 显式开启 |
| R-9 | 登录卡片内「登录」按钮未套用品牌蓝实底（`type="primary"` 未被现有 CSS 覆盖） | P3 | 目视已确认，是否补 1 条 CSS 规则待定 |

## 11. 真实链路实测记录（2027-01-01）

环境：真实 Supabase 项目（`AUTH_ISSUER`/`AUTH_APP_ID` 由用户在 `.env` 提供，未入库）+
测试号码 `8618588272091` + 固定验证码 `123456`（Profile → Phone → Test Phone Numbers）。

### 11.1 实测结论【已验证】

| 项 | 结果 |
| --- | --- |
| `POST /auth/v1/otp` | **200**，返回 `{message_id}`。**只配测试号码、未配 SMS 供应商即可发码**（与官方文档「测试号码仍需启用 SMS 供应商」的描述不符，以实测为准） |
| `POST /auth/v1/verify` | **200**，返回 `access_token / token_type / expires_in=3600 / refresh_token / expires_at / user` |
| 真实 UI 登录（AppTest） | `auth_user = {id: <uuid>, phone_masked: 185****2091, provider: phone}`，无页面错误 |
| 真实 UI 登录（Playwright 1440×1000@2x） | 12/12 检查点通过：拦截 → 卡片 → 非法号码 → 发码 → 倒计时 → 登录 → 侧栏账号 → 主题保留 → 登录后才请求 `/research` |

### 11.2 实测暴露并已修复的缺陷

| # | 缺陷 | 修复 | 守护用例 |
| --- | --- | --- | --- |
| D-A | `user.phone` 为 E.164（13 位），旧脱敏按「长度==11」判断 → 侧栏显示 `***` | `mask_phone()` 先剥离 `86` 再按 CN 规则脱敏 | C-44（红→绿）；C-38 改为 +1 号码验证降级 |
| D-B | 请求体曾夹带未文档化字段 `create_user` | 收敛为 `{"phone": ...}` | C-42 |
| D-C | 号码未转 E.164，真实发码必失败 | 新增 `to_e164()` | C-42 |

### 11.3 本期明确不做

- **微信通道**：Supabase 内建 provider 不含微信，需 Custom OIDC + 已备案域名，且本仓库无法承载回调；
  按 C-09 裁决本期只上手机号 OTP，微信页签后置。
- **服务端鉴权**（C-03）：`/research` 仍可被直连绕过，见 §10 R-2。

### 11.4 未验证项

| # | 项 | 原因 |
| --- | --- | --- |
| N-9 | 真实短信下发（非测试号码） | 未配置 SMS 供应商（Twilio/Vonage/MessageBird/TextLocal），`+86` 可达性未知 |
| N-10 | `+86` 号码在生产环境的模板/合规限制 | 需供应商侧报备信息，未调研 |
| N-11 | token 过期后的 refresh 行为 | 本期无 refresh 实现，见 R-7 |
| N-12 | 昵称为空时的展示 | 实测 `user_metadata` 无 nickname，侧栏仅显示脱敏号码 |
