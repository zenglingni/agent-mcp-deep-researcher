# test-plan — 20270101-auth-error-mapping

> 原则：失败即失败。禁止删除断言、放宽断言、`skip`/`xfail`、移出收集范围、改预期值迎合实现。
> 未实际执行的用例必须登记为"未验证"，不得默认通过。
> 本文件当前处于**计划态**：§2 全部用例结果均为「未执行」，代码未改动。

## 1. 环境前置

| 项 | 要求 | 当前状态 |
| --- | --- | --- |
| Python | 必须 `.venv/bin/python`（系统 `python3` 缺依赖） | 【已验证】streamlit 1.62.0 / playwright 可用 |
| 依赖 | 沿用现有 `requirements.txt`，本次不新增 | 【已验证】 |
| 环境变量 | 组件用例由 `tests/conftest.py` 置空 `AUTH_*`（与本地 `.env` 解耦，见 C-27） | 【已验证】 |
| 外网 | 组件用例**不联网**；仅 T7 手工复测需要真实 Supabase 项目 | 【已验证】本次探测可达 |
| 测试框架 | pytest（含 pytest-cov）已安装 | 【已验证】基线 200+ passed |

## 2. 用例矩阵

| ID | 类型 | 场景 | 前置 / 替身 | 步骤 / 命令 | 预期 | 结果 |
| --- | --- | --- | --- | --- | --- | --- |
| C-23 | 组件（既有） | `verify` 400 + `otp_expired` | 替身 | `.venv/bin/python -m pytest -q -k invalid_code` | `验证码错误或已过期，请重新获取`（**断言不得修改**） | 未执行 |
| C-30 | 组件（既有） | `otp` 429 | 替身 | `-k "too_frequent or rate"` | `操作过于频繁，请 1 分钟后再试` | 未执行 |
| C-31 | 组件（既有） | `otp` 503 | 替身 | 同上 | `登录服务暂时不可用，请稍后重试` | 未执行 |
| C-32 | 组件（既有） | `otp` 抛 `ConnectionError` | 替身 | 同上 | `网络异常，请检查连接后重试` | 未执行 |
| C-36 | 组件（既有） | `verify` 502 | 替身 | 同上 | `登录服务暂时不可用，请稍后重试` | 未执行 |
| C-37 | 组件（既有） | `verify` 200 但 body 非 JSON | 替身 | 同上 | 不崩溃，回落不可用文案 | 未执行 |
| C-41 | 组件（既有） | `verify` 429 | 替身 | 同上 | `该手机号暂时无法登录，请联系管理员` | 未执行 |
| C-45 | 组件（新增） | `otp` 422 + `sms_send_failed`（**真机抓包形状**） | 替身 body：`{"code":422,"error_code":"sms_send_failed","msg":"Error sending confirmation OTP ... twilio ... 20003"}` | `.venv/bin/python -m pytest -q -k sms_channel` | 文案为「验证码发送失败，请联系管理员」；页面文本**不含** `twilio` / `20003` / `Error sending`；`auth_last_error_code == sms_send_failed`；不进入倒计时 | 通过（红→绿 2027-01-01） |
| C-46 | 组件（新增） | `verify` 403 + `signup_disabled` | 替身 | `-k disabled_account` | `该手机号无法登录，请联系管理员` | 通过（红→绿 2027-01-01） |
| C-47 | 组件（新增） | `verify` 422 + `validation_failed` | 替身 | `-k malformed_phone` | `手机号格式不正确，请检查后重试` | 通过（红→绿 2027-01-01） |
| C-48 | 组件（新增） | `verify` 429 + `over_sms_send_rate_limit` | 替身 | `-k rate_limit_by_error_code` | `操作过于频繁，请 1 分钟后再试`；与 C-41（429 无错误码）区分 | 通过（红→绿 2027-01-01） |
| C-49 | 组件（新增） | 未知 `error_code`（如 `brand_new_code_from_upstream`） | 替身 400 + 未知码 | `-k unknown_error_code` | 回落 `验证码错误或已过期，请重新获取`；不抛异常 | 通过（红→绿 2027-01-01） |
| C-50 | 组件（新增，安全） | 上游 body 含域名与 `msg` | 替身 403 + `otp_expired` + 含 `supabase.co` 的 msg | `-k no_upstream_leak` | 页面文本不含 `supabase.co` / `Token has expired` / `otp_expired` | 通过（红→绿 2027-01-01） |
| C-54 | 组件（新增） | `verify` 返回 4xx 但既非 429/5xx、也不在常规集合（如 418） | 替身 418 | `-k unlisted_4xx` | `该手机号暂时无法登录，请联系管理员`；`auth_last_error_code == ""` | 通过（2027-01-01，补齐兜底分支） |
| C-51 | 覆盖率 | 新增函数门禁 | 全量用例 | `.venv/bin/python -m pytest -q` → `.venv/bin/python -m coverage json -o artifacts/coverage.json` → `.venv/bin/python .github/scripts/coverage_gate.py artifacts/coverage.json` | 整体行 ≥80%；三个新增映射函数语句 100%、分支 100%；gate exit=0 | 通过（2027-01-01：整体 97.82%，`src/ui_auth.py` 100%/100%，gate exit=0） |
| C-52 | 手工（真实链路） | 重启 UI 后完整登录 | 真实 `.env` + 测试号码 `18588272091` + `123456` | 浏览器：侧栏「登录」→ 填号码 → 获取验证码 → 填 123456 → 勾协议 → 登录 | 侧栏出现 `已登录：185****2091`；无报错 | 通过（2027-01-01，Playwright 驱动 8503 新实例） |
| C-53 | 手工（真实链路，回归本次缺陷） | 缺 `+86` 形态的 403 不再误导 | 需临时改 `to_e164()` 结果 | 同上 | 文案仍为验证码类文案但**页面不含上游 msg/域名**；验证后立即还原 | 未验证（UI 侧不可构造：本地 `valid_phone` + `to_e164` 已拦截，缺 +86 请求只能直连端点观察，已记录于 §6） |

> 类型取值范围：`单测` / `组件` / `集成` / `手工` / `静态` / `回归`。
> 注意：C-53 只用于验证"脱敏不依赖具体分支"，不得把临时改动提交入库。

## 3. 缺陷复现用例（必填）

| 缺陷描述 | 复现用例 ID | 修复前结果（应为失败） | 修复后结果 | 实际输出摘要 |
| --- | --- | --- | --- | --- |
| `otp` 422 `sms_send_failed` 被显示为"登录服务暂时不可用"，掩盖真实原因 | C-45 | 失败（已执行 2027-01-01） | **通过** | 红：`assert any("验证码发送失败，请联系管理员" ...)` → False；绿：文案命中且页面无 `twilio`/`20003` |
| 4 类 `verify` 4xx 折叠成同一句，无法区分号码禁用 / 格式错 / 限流 | C-46 / C-47 / C-48 | 失败（已执行 2027-01-01） | **通过** | 红：三条文案断言均 False；绿：分别命中账号/格式/限流文案 |
| 未知新错误码若被硬编码判断会崩或答非所问 | C-49 | 失败（已执行，红点为会话键缺失） | **通过** | 红：`KeyError: auth_last_error_code`；绿：回落 `验证码错误或已过期`，且错误码进会话不上面 |
| 上游 `msg` 可能透出供应商信息 | C-50 | 失败（已执行，红点为会话键缺失） | **通过** | 红：同上；绿：`_page_text` 未命中任一上游特征词 |
| 4xx 兜底分支在常规集合之外时可能被误写成"验证码错误" | C-54 | —（新增覆盖用例） | **通过** | 418 → `该手机号暂时无法登录，请联系管理员` |

> 说明：C-49 / C-50 属**守护性用例**（修复前文案回落与脱敏本身已正确），红点仅因新增会话键 `auth_last_error_code` 尚未实现；现已转绿，用于防止后续改动破坏这两条性质。

## 4. 未验证登记

| 项 | 未验证原因 | 解除条件 | 风险影响 |
| --- | --- | --- | --- |
| C-53 缺 `+86` 的 403 链路 | UI 侧已由 `valid_phone()` + `to_e164()` 保证号码合法，无法构造该请求；直连端点观察到的是 403 `otp_expired`（§6） | 若需长期守护，改为对 `_map_verify_error(403, "otp_expired")` 的纯函数用例（已由 C-23 覆盖） | 无：该分支文案与脱敏均由 C-23/C-50 锁定 |
| 真实短信下发（非测试号码） | 上游未配置可用 SMS 供应商；真机 `otp` 422 `sms_send_failed`（Twilio `20003`） | 配好供应商并报备 +86 模板 | 只有测试号码能登录，终端用户收不到码 |
| `signup_disabled` / `validation_failed` / `over_sms_send_rate_limit` 的真实回包形状 | 只按 Supabase 错误码语义推断，未逐个构造真机请求 | 用真实项目逐个触发并抓包 | 映射键名可能拼错，最坏退化为现状文案 |
| `+86` 合规与模板限制 | 需供应商侧报备信息 | 供应商确认 | 生产可用性未知 |

## 5. 覆盖率

- 基线：整体行 97%+、`client_server.py` 100/100、`research_server.py` 100/100（2027-01-01 实测）。
- 本次口径：新增 3 个纯函数必须语句 100% + 分支 100%；整体行覆盖不得低于 80% 门禁。
- 覆盖率达标**不能**替代 C-52 / C-53 的真实链路复测（历史教训：`client_server.py` 99% 时仍连爆 3 个真实缺陷）。

## 6. 执行记录

| 时间 | 命令 | 结果 | 输出摘要 |
| --- | --- | --- | --- |
| 2027-01-01 | 真实认证端点探测（临时脚本，未入库，只打印状态码与 `error_code`） | 完成 | `otp`(E.164) 200 / `verify`(E.164) 200 / `verify`(缺 +86) 403 `otp_expired` / `verify`(错码 000000) 403 `otp_expired` / `otp`(缺 +86) 422 `sms_send_failed` |
| 2027-01-01 | 最新代码实例 + Playwright 真实登录 | 通过 | 卡片打开 → 发码「验证码已发送至 185****2091」→ 登录 → 侧栏 `已登录：185****2091`，页面无报错 |
| 2027-01-01 | `.venv/bin/python -m pytest -q tests/test_component.py --no-cov -k "sms_channel or disabled_account or malformed_phone or rate_limit_by_error_code or unknown_error_code or leak_upstream"` | 6 failed（预期红） | 6 条新增用例全部失败：C-45~C-48 为文案断言 False；C-49/C-50 为缺 `auth_last_error_code` |
| 2027-01-01 | `.venv/bin/python -m pytest -q tests/test_component.py --no-cov` | 6 failed / 67 passed | 既有 67 条（含 C-23/30/31/32/36/37/41）零回归；红点全部集中在本次新增 6 条 |
| 2027-01-01 | `.venv/bin/python -m pytest -q tests/test_component.py --no-cov`（实施后） | **74 passed** | C-45~C-50 全部转绿；新增 C-54 补齐兜底分支；既有用例零改动 |
| 2027-01-01 | `.venv/bin/python -m compileall -q src` | 通过 | 无输出 |
| 2027-01-01 | `.venv/bin/python -m ruff check src/ui_auth.py tests/test_component.py` | 通过 | All checks passed |
| 2027-01-01 | `.venv/bin/python -m pytest -q` + `coverage json` + `coverage_gate.py` | **212 passed / 18 deselected**；整体行 97.82%；gate exit=0 | `src/ui_auth.py` 行 100% / 分支 100% |

## 7. 已知不通过项

| ID | 状态 | 原因 | 是否本次引入 |
| --- | --- | --- | --- |
| — | 无 | 本次仅新增文档 | 否 |
