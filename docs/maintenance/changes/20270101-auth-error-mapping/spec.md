# spec — 20270101-auth-error-mapping

## 1. 变更元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20270101-auth-error-mapping`（目录名与之一致） |
| 标题 | 登录错误回包细分映射：`otp` / `verify` 的 `error_code` 不再折叠为同一句文案 |
| 风险等级 | `P2`：仅影响登录失败时的提示文案与排障可观测性，不改协议、不改请求体、不引入鉴权 |
| 提出人 / 执行人 | 用户 / AI（本阶段**只出文档，不写代码**） |
| 日期 | 2027-01-01 |
| 阶段 | S4 实施：T1~T6 已完成（红→绿，全量 212 passed / 覆盖率 97.82% / gate exit=0）；T7 真实链路复测、T8 回填、T9 提交待做 |
| 关联提交 | 待提交（预计 2 个：`test(ui)` 红用例、`feat(ui)` 映射实现） |
| 关联文档 | [design.md](file:///Users/zengzini/agent/agent-mcp-deep-researcher/docs/maintenance/changes/20270101-auth-error-mapping/design.md)、[tasks.md](file:///Users/zengzini/agent/agent-mcp-deep-researcher/docs/maintenance/changes/20270101-auth-error-mapping/tasks.md)、[test-plan.md](file:///Users/zengzini/agent/agent-mcp-deep-researcher/docs/maintenance/changes/20270101-auth-error-mapping/test-plan.md)、[release.md](file:///Users/zengzini/agent/agent-mcp-deep-researcher/docs/maintenance/changes/20270101-auth-error-mapping/release.md)、[checklist.md](file:///Users/zengzini/agent/agent-mcp-deep-researcher/docs/maintenance/changes/20270101-auth-error-mapping/checklist.md) |
| 上游变更 | [20270101-ui-zh-cn-auth](file:///Users/zengzini/agent/agent-mcp-deep-researcher/docs/maintenance/changes/20270101-ui-zh-cn-auth/spec.md)（登录接入，本次只修其错误映射面） |

## 2. 背景与现状证据

- 【已验证】现象：2027-01-01 真实页面登录失败，提示「验证码错误或已过期，请重新获取」，用户无法判断是验证码错、号码格式错、还是发码通道不可用。
- 【已验证】当前 `verify_code()` 把 4 个状态码折叠成同一句文案：

  ```python
  # src/ui_auth.py:225-230
  if response.status_code in (400, 401, 403, 422):
      return ERROR_TEXT["code_wrong"]
  if response.status_code >= 500:
      return ERROR_TEXT["unavailable"]
  if response.status_code >= 400:
      return ERROR_TEXT["blocked"]
  ```

  同理 `send_code()` 把除 429 外的一切 `>=400` 折叠为 `unavailable`（[ui_auth.py#L199-L212](file:///Users/zengzini/agent/agent-mcp-deep-researcher/src/ui_auth.py#L199-L212)）。
- 【已验证】响应体本身就带区分信息，代码完全未读。用真实 Supabase 项目实测（2027-01-01，只记录状态码与 `error_code`，未记录任何 key/token）：

  | 请求 | 状态码 | 响应体关键字段 |
  | --- | --- | --- |
  | `verify` 号码带 `+86`、码 `123456` | 200 | 返回 `access_token` / `user.phone=8618588272091` |
  | `verify` 号码缺 `+86`（11 位） | 403 | `error_code=otp_expired`，`msg=Token has expired or is invalid` |
  | `verify` 号码带 `+86`、码 `000000` | 403 | `error_code=otp_expired`，`msg=Token has expired or is invalid` |
  | `otp` 号码缺 `+86` | 422 | `error_code=sms_send_failed`，`msg` 内含上游 Twilio `20003 invalid username` |
  | `otp` 号码带 `+86`（项目内测试号码） | 200 | `{message_id: ...}` |

- 【已验证】这次实测直接暴露了后果：缺 `+86` 导致的 403 与"验证码输错"的 403 **完全同码同文案**，本轮排障一度把"运行实例是旧代码"误判为"用户输入错误"；最终靠另起实例 + 真实浏览器复测才定性（见 `test-plan.md` §6）。
- 【已验证】上游 `msg` 含供应商内部错误（Twilio 账号信息），**不可原样透出到 UI**（AGENTS.md §8-7 与 `src/ui_auth.py` 文件头「不写日志、不打印完整号码」的既有约束）。
- 【推测】同类折叠还存在于真实生产中会遇到的分支：`signup_disabled`、`over_sms_send_rate_limit`、`validation_failed`（未逐个实测，见 `design.md` §4 映射表标注）。

## 3. 目标

1. `verify` 与 `otp` 的失败文案按**响应体 `error_code`** 细分：至少能区分「验证码错/过期」「发码通道不可用」「该号码不可登录」「号码格式不合法」「限流」五类。
2. 未识别的 `error_code`、无响应体、非 JSON 响应，一律回落到**现有文案**，保证行为不倒退。
3. 现有 `tests/test_component.py` 中 C-23 / C-30 / C-31 / C-32 / C-36 / C-37 / C-41 七条既有断言**不改动**且继续通过。
4. 新增纯函数达到语句 100% + 分支 100%（覆盖率门禁「新增函数」要求）。
5. UI 上任何路径都不出现上游原始 `msg`、`error_code`、项目地址、`apikey`、完整手机号。

## 4. 范围

### 4.1 范围内

| 文件 | 改动性质 |
| --- | --- |
| `src/ui_auth.py` | 新增错误映射纯函数；`send_code()` / `verify_code()` 改用映射结果；`ERROR_TEXT` 增补键 |
| `tests/test_component.py` | 新增 C-45~C-52 用例（离线替身返回真实抓到的 body） |
| `docs/maintenance/changes/20270101-auth-error-mapping/` | 本套文档 |

### 4.2 范围外（本次明确不做）

- **不改**请求体形状、不改 `to_e164()`、不改 `valid_phone()` / `valid_code()` 校验规则。
- **不改** `send_code()` / `verify_code()` 的函数签名与返回值约定（`None` = 成功，`str` = 可直接展示的中文），调用方 `streamlit_app.py` 不改。
- **不新增日志 / `print`**：不把 `error_code`、手机号、验证码写进任何日志（排障信息只进单元测试）。
- **不透出上游文本**：`msg`、供应商错误码、项目域名一律不进 UI。
- 不改 60 秒重发冷却、不改会话 TTL、不改 `start_session()` 的会话模型。
- 不做服务端鉴权（`/research` 仍无 token 校验，`20270101-ui-zh-cn-auth` C-03 待独立立项）。
- 不改 `/research` 协议、MCP 工具名、环境变量名、端口；不引入第三方依赖；不引入数据库。
- 不处理 `403 otp_expired` 在服务端的**语义歧义**本身（服务端对"号码格式错"与"验证码错"回同一 `error_code`，客户端无法区分）——见 §7 Q-1。

## 5. 可观察验收条件

| # | 验收条件（可观察） | 判定方式 | 对应用例 ID |
| --- | --- | --- | --- |
| AC-1 | `verify` 返回 403 `otp_expired` 时，文案与现状**完全一致**：`验证码错误或已过期，请重新获取` | `pytest -q tests/test_component.py -k invalid_code` | C-23（既有，不得改） |
| AC-2 | `otp` 返回 422 `sms_send_failed` 时，文案变为「验证码发送失败，请联系管理员」，且**不出现** `Twilio`、`invalid username`、`20003` | 新增用例 | C-45 |
| AC-3 | `verify` 返回 403 `signup_disabled` / `user_not_found` 时，文案为「该手机号无法登录，请联系管理员」 | 新增用例 | C-46 |
| AC-4 | `verify` 返回 422 `validation_failed` 时，文案为「手机号格式不正确，请检查后重试」 | 新增用例 | C-47 |
| AC-5 | `otp` 返回 429 或 `error_code=over_sms_send_rate_limit` 时，仍为「操作过于频繁，请 1 分钟后再试」 | 既有 C-30 + 新增用例 | C-30（既有）/ C-48 |
| AC-6 | 未知 `error_code`、空 body、非 JSON body 时，回落到现有文案，页面不抛异常 | 既有 C-37 + 新增用例 | C-37（既有）/ C-49 |
| AC-7 | 真实 Supabase 下，缺 `+86` 与错码两条 403 链路**都不透出**上游 `msg` 与项目域名 | 新增用例（断言页面文本不含 `supabase.co` / `Token has expired`） | C-50 |
| AC-8 | 新增映射函数语句 100% / 分支 100%，整体覆盖率不下降 | `.venv/bin/python -m pytest -q` + `coverage json` + `coverage_gate.py` | C-51 |
| AC-9 | 登录成功主链路不受影响：真实浏览器「发码 → 登录 → 侧栏 `185****2091`」仍通过 | 手工 + Playwright | C-52（手工） |
| AC-10 | 失败时把上游 `error_code` 记入 `st.session_state.auth_last_error_code`（仅内存、不展示、退出登录即清） | 新增用例 | C-45 / C-46 / C-48 / C-49 / C-50 |

## 6. 非功能约束

- [x] 外部契约不变（HTTP 路径、请求/响应分帧、MCP 工具名、环境变量名）
- [x] 不新增第三方依赖
- [x] 配置向后兼容（未配置 `AUTH_*` 时仍降级为无登录模式，与现状一致）
- [x] 不引入数据库操作
- [x] 日志不含密钥 / 验证码 / token / 完整手机号 / 上游原始错误文本

## 7. 待确认问题

> 2027-01-01 已全部裁决，裁决结果即下方「结论」列，`design.md` §4 已按结论定稿。

| # | 问题 | 结论（用户裁决） | 对实施的影响 |
| --- | --- | --- | --- |
| Q-1 | `403 otp_expired` 同时表示"码错"与"号码格式错"，是否追加括注 | **不追加**：AC-1 文案零变化，C-23 断言不动 | 服务端歧义留待独立立项，本次只保证"可区分通道/账号/格式三类" |
| Q-2 | 新增文案措辞 | **保守口径**：保留三类细分，但不得披露通道细节。定稿为「验证码发送失败，请联系管理员」「该手机号无法登录，请联系管理员」「手机号格式不正确，请检查后重试」 | 三条新文案即成 AC-2~AC-4 断言文本 |
| Q-3 | 是否在会话里保留最近一次 `error_code` 供排障 | **允许**：写入 `st.session_state.auth_last_error_code`，不展示、不落盘、不写日志，`logout()` 清零 | 新增会话键，纳入 AC-10；退出登录后必须为 `""` |
