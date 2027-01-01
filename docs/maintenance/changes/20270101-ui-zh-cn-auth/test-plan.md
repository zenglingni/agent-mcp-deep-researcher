# test-plan — 20270101-ui-zh-cn-auth

> 状态：**C-20~C-44 已执行并通过**（离线替身 + 真实 Supabase 两层）；未验证项集中登记在 §9。

## 1. 受中文化影响的既有断言（已修正）

| 用例 | 位置 | 现断言 | 需要改成 |
| --- | --- | --- | --- |
| C-09 | [test_component.py](file:///Users/zengzini/agent/agent-mcp-deep-researcher/tests/test_component.py#L715) | `caption` 含 `Pick a starting point` | 含 `选一个起点` |
| C-10 | [test_component.py](file:///Users/zengzini/agent/agent-mcp-deep-researcher/tests/test_component.py#L731-L734) | label `Research topic`；按钮 `Generate Report` / `Clear` | label `研究主题`；按钮 `生成报告` / `清空` |
| C-11/C-12/C-13/C-14/C-15/C-19 | 多处 | `button(key="FormSubmitter:research_form-Generate Report")` | `button(key="FormSubmitter:research_form-生成报告")` |
| C-13 | [L791](file:///Users/zengzini/agent/agent-mcp-deep-researcher/tests/test_component.py#L791) | `error` 含 `empty response`（小写匹配） | 含 `空响应` |
| C-14 | [L811-L812](file:///Users/zengzini/agent/agent-mcp-deep-researcher/tests/test_component.py#L811-L812) | 含 `Error connecting to API` 与 `Failed to connect` | 含 `无法连接研究服务：` 与 `无法连接研究服务，请确认服务已启动。` |
| C-15 | [L837](file:///Users/zengzini/agent/agent-mcp-deep-researcher/tests/test_component.py#L837) | `info` 含 `Enter a research topic` | 含 `输入研究主题` |
| C-18 | 引用 `EXAMPLE_TOPICS[0]` | 不受影响（断言引用常量） | 无需改 |

> 纪律：先在测试里改成中文断言（此时必红，因为实现仍是英文），再改实现转绿，红→绿输出必须贴进本文件 §4。

## 2. 新增登录用例（离线，替身认证客户端）

| ID | 用例 | 类型 | 前置数据 | 预期 | 结果 |
| --- | --- | --- | --- | --- | --- |
| C-20 | 未登录点「生成报告」不发起研究请求 | 组件 | 认证替身未登录；`requests.post` 为抛错哨兵 | 出现登录卡片；`/research` 未被调用；`auth_pending_topic` 记录主题 | 通过 |
| C-21 | 登录成功后主题保留并回到表单 | 组件 | 替身发码 + 校验成功 | 卡片关闭；`text_input` 值 == 被拦截前的主题；`auth_user.phone_masked == 138****0000` | 通过 |
| C-22 | 手机号格式非法时不能获取验证码 | 组件 | 输入 `12345` | 提示 `请输入 11 位手机号`；发码接口未被调用 | 通过 |
| C-23 | 验证码错误时透出中文文案 | 组件 | 替身返回 400 + `otp_expired` | 出现 `验证码错误或已过期，请重新获取`；仍为未登录 | 通过 |
| C-24 | 已登录时不弹登录卡片且正常请求 | 组件 | 预置已登录会话 + 正常流 | `/research` 调用 1 次；无登录卡片 | 通过 |
| C-25 | 退出登录清 `auth_*` 但不清 `reports` | 组件 | 已登录 + 已有 1 份报告 | `auth_user/auth_token` 为 None；`reports` 仍 1 条、`current_report_id` 不变 | 通过 |
| C-26 | 会话过期（401）时提示重新登录 | 组件 | 替身 `/research` 返回 401 | 出现 `登录已过期，请重新登录`；清凭证；重新出现登录卡片 | 通过 |
| C-27 | 未配置认证时降级为无登录 | 组件 | `AUTH_*` 置空（conftest 统一处理） | 无登录入口；点生成直接发请求 | 通过 |
| C-28 | 会话有效期取 `AUTH_SESSION_TTL_MIN=45` | 组件 | 登录成功 | `expires_at - now ≈ 2700s` | 通过 |
| C-29 | 非法 TTL 回退默认 120 分钟 | 组件 | `AUTH_SESSION_TTL_MIN=半小时` | `expires_at - now ≈ 7200s`，不报错 | 通过 |
| C-30 | 发码限流（429） | 组件 | 替身 otp 返回 429 | 出现 `操作过于频繁，请 1 分钟后再试`；`auth_code_sent_at == 0`（不进入倒计时） | 通过 |
| C-31 | 发码 5xx | 组件 | 替身 otp 返回 503 | 出现 `登录服务暂时不可用，请稍后重试` | 通过 |
| C-32 | 发码网络异常 | 组件 | 替身抛 `ConnectionError` | 出现 `网络异常，请检查连接后重试`，不抛页面异常 | 通过 |
| C-33 | 手机号为空时点登录 | 组件 | 未填号码 + 已勾协议 | 出现 `请输入 11 位手机号`；校验接口未被调用 | 通过 |
| C-34 | 验证码位数非法 | 组件 | 输入 `12` | 出现 `请输入 6 位验证码`；校验接口未被调用 | 通过 |
| C-35 | 未勾选协议 | 组件 | 号码/验证码合法但未勾选 | 出现 `请先阅读并同意用户协议与隐私政策`；校验接口未被调用 | 通过 |
| C-36 | 校验接口 5xx | 组件 | 替身 verify 返回 502 | 出现 `登录服务暂时不可用，请稍后重试`；保持未登录 | 通过 |
| C-37 | 校验返回非 JSON | 组件 | 替身 verify 200 但响应体不可解析 | 出现服务不可用文案；不崩溃 | 通过 |
| C-38 | 非中国大陆号码脱敏降级 | 组件 | `user.phone = +12025550123` | `phone_masked == ***`，页面不回显原号码 | 通过 |
| C-39 | 本地会话到期需重新登录 | 组件 | `expires_at` 已过期 | 清凭证；`/research` 未被调用；出现登录卡片 | 通过 |
| C-40 | 校验时网络异常 | 组件 | 替身 verify 抛 `Timeout` | 出现 `网络异常，请检查连接后重试`；不建立会话 | 通过 |
| C-41 | 校验返回风控类状态 | 组件 | 替身 verify 返回 429 | 出现 `该手机号暂时无法登录，请联系管理员` | 通过 |
| C-42 | 请求体符合官方文档（E.164 + 无多余字段） | 组件 | 记录请求体 | otp 体 == `{"phone": "+8613800000000"}`；verify 体 == `{"phone","token","type"}` | 通过（真实链路缺陷回归） |
| C-43 | 校验响应只有 token（无 `user`） | 组件 | 替身按官方文档形状返回 | 登录成功；`phone_masked` 用本地号码；`id == ""` | 通过 |
| C-44 | 校验返回 E.164 号码时脱敏正确 | 组件 | `user.phone = +8618588272091` | `phone_masked == 185****2091`，页面不回显原号码 | 通过（真实链路缺陷回归） |
| U-ZH-01 | 中文文案常量不含英文句子 | 单元 | 扫描 `UI_TEXT` | 除专有名词外无连续英文单词 | 通过 |

## 3. 手工/目视验证（自动化覆盖不到）

| # | 步骤 | 期望 | 结果 |
| --- | --- | --- | --- |
| M-1 | 全站走查（空态/表单/报告/来源/错误） | 无英文句子残留 | 通过（P1 阶段，见 §7.4） |
| M-2 | 获取验证码后等待 60 秒 | 倒计时文案逐秒变化；到期恢复可点 | 部分通过：倒计时**出现**且按钮禁用已目视确认；「逐秒递减/到期恢复」未连续观测（单次截图无法证明），登记 §9 |
| M-3 | 微信扫码 | 二维码可扫；三态正确 | **不做**（C-09 裁决，本期无微信通道） |
| M-4 | 刷新页面（方案 B） | 仍保持登录 | **不适用**：C-02 未授权 cookie → 方案 A，刷新即退出；已在卡片内明示 |
| M-5 | 真实链路：登录 → 生成真实报告 | 报告正常产出；正文无 `ENDOFTEXTSTREAM` | 通过（真实 Supabase 登录 + stub 报告流，见 §8.2） |

## 4. 红 → 绿证据（待回填）

### 4.1 中文化

```
（待填：先改断言的失败输出）
（待填：实现后通过的输出）
```

### 4.2 认证（C-20~C-44）

**红（用例先落，实现未写）**

```
$ .venv/bin/python -m pytest tests/test_component.py -q --no-cov
FAILED test_streamlit_should_block_generate_when_logged_out - assert 1 == 0（count('/research')）
FAILED test_streamlit_should_keep_topic_and_close_panel_after_login - assert False（登录卡片未出现）
FAILED test_streamlit_should_reject_invalid_phone_before_sending_code - KeyError: 'login_btn'
FAILED test_streamlit_should_map_invalid_code_to_chinese_message - KeyError: 'login_btn'
FAILED test_streamlit_logout_should_clear_auth_but_keep_reports - KeyError: 'logout_btn'
FAILED test_streamlit_should_notice_expired_session_on_401 - assert {...} is None
6 failed, 44 passed in 25.86s
```

> C-24/C-27 当时即绿，属**回归护栏**（改造前本来就没有拦截），不构成红证据。

**绿（适配层 + 拦截接入后）**

```
$ .venv/bin/python -m pytest tests/test_component.py -q --no-cov
62 passed in 36.01s

$ .venv/bin/python -m pytest -q
204 passed, 18 deselected（ui_auth.py 100% 语句 / 100% 分支）
```

**真实链路阶段新增红→绿**

```
# C-42（请求体：create_user 与未转 E.164）
AssertionError: assert {'create_user': True, 'phone': '13800000000'} == {'phone': '+8613800000000'}
1 failed, 1 passed, 64 deselected

# C-44（真实 Supabase 返回 +86 号码 → 脱敏成 ***）
FAILED test_streamlit_should_mask_e164_phone_from_provider - assert '***' == '185****2091'
FAILED test_streamlit_should_mask_nonstandard_phone_from_provider - assert '120****0123' == '***'
2 failed, 65 deselected

# 修复后
205 passed, 18 deselected in 75.58s
```

## 5. 门禁记录（已执行，2027-01-01）

| 项 | 命令 | 实际结果 |
| --- | --- | --- |
| 组件层 | `.venv/bin/python -m pytest -q -m component --no-cov` | 通过（含 C-20~C-44） |
| 全量 | `.venv/bin/python -m pytest -q` | **205 passed / 18 deselected**，TOTAL **97.72%** |
| 关键模块 | 同上 `--cov` 明细 | `ui_auth.py` 123 语句 100% / 34 分支 100%；`client_server`、`research_server` 100% |
| 分层门禁 | `.venv/bin/python .github/scripts/coverage_gate.py artifacts/coverage.json` | **exit=0**（两个核心模块 100/100） |
| 静态检查 | `~/.local/bin/ruff check .` | All checks passed |

## 6. 集成/E2E 影响

- `pytest -m integration`（INT-02/INT-04）校验的是**服务端分帧**，与 UI 文案/登录无关，不受本次影响；本次**未执行**（需真实 MCP + API + 凭据），登记 §9。
- 若后续做服务端鉴权（C-03），INT-04 需补 token 头，届时单独更新该用例并登记。

## 7. P1 中文化执行记录（已执行）

### 7.1 红（只改断言，实现仍是英文）

```
$ .venv/bin/python -m pytest -q -m component --no-cov -k streamlit
FAILED test_streamlit_should_render_report_and_sources - KeyError: 'FormSubmitter:research_form-生成报告'
FAILED test_streamlit_should_surface_server_error - KeyError: 'FormSubmitter:research_form-生成报告'
FAILED test_streamlit_should_flag_empty_response - KeyError: 'FormSubmitter:research_form-生成报告'
FAILED test_streamlit_should_report_api_connection_failure - KeyError: ...
FAILED test_streamlit_clear_button_should_reset_report - KeyError: ...
FAILED test_streamlit_should_strip_stream_marker_from_report_body - KeyError: ...
FAILED test_streamlit_should_show_welcome_when_no_report - 断言「选一个起点」未命中
FAILED test_streamlit_new_report_should_expose_form - label 仍为 Research topic
8 failed, 2 passed, 185 deselected in 9.44s
```

### 7.2 绿（落地 `UI_TEXT` 文案表后）

```
$ .venv/bin/python -m pytest -q -m component --no-cov -k streamlit
10 passed, 185 deselected in 9.00s

$ .venv/bin/python -m pytest -q -m unit --no-cov -k "ui_text or example_topics or depth_and_format or format_source"
7 passed, 191 deselected in 1.53s

$ .venv/bin/python -m pytest -q
180 passed, 18 deselected in 35.90s（覆盖率 96.52%）
```

### 7.3 静态与门禁

| 项 | 命令 | 结果 |
| --- | --- | --- |
| 语法 | `compileall -q src` | OK |
| 风格 | `ruff check .` | All checks passed |
| 分层门禁 | `coverage_gate.py artifacts/coverage.json` | exit=0（两个核心模块 100/100） |

### 7.4 目视（stub 分帧 + Playwright 1440×1000@2x）

| 检查点 | 结论 |
| --- | --- |
| 页头「深度研究 / 为任意主题生成带来源的研究备忘」 | 通过 |
| 侧栏「新建报告 / 设置 / 研究深度（中·浅·深）/ 输出格式（Markdown·纯文本）」 | 通过 |
| 表单「研究主题 / 生成报告 / 清空」 | 通过 |
| 报告区「研究报告：{主题} / N 条来源 / 报告·来源 / 下载 Markdown」 | 通过 |
| 页脚中文免责声明 | 通过 |
| 英文句子残留 | 0（U-ZH-01 用例同时对常量表把关） |

### 7.5 未验证

| # | 项 | 原因 |
| --- | --- | --- |
| N-4 | 「输入研究主题后点击「生成报告」。」在真实无报告路径下的观感 | 浏览器路径需先清空报告；已由 C-15 断言覆盖文案 |
| N-5 | 生成期间 spinner 中文文案 | 真实链路约 40s，未在浏览器抓取 |
| N-6 | 深度/格式中文显示值是否影响真实请求体 | 由 U-ZH-03 锁定枚举键；真实请求未抓包比对 |

## 8. 真实 Supabase 链路联调（2027-01-01 执行）

环境：真实 Supabase 项目（`.env` 内 `AUTH_ISSUER`/`AUTH_APP_ID`，未入库）+ 测试号码
`8618588272091` + 固定验证码 `123456`（Dashboard → Phone → Test Phone Numbers）。

### 8.1 端点实测

| 步骤 | 命令/入口 | 实际结果 |
| --- | --- | --- |
| 发码 | `POST /auth/v1/otp` body `{"phone":"+8618588272091"}` | **200**，字段 `['message_id']`；未配 SMS 供应商也能发（测试号码生效） |
| 校验 | `POST /auth/v1/verify` body `{"type":"sms","phone":"+8618588272091","token":"123456"}` | **200**，字段 `access_token / expires_at / expires_in=3600 / refresh_token / token_type / user` |
| 真实 UI 装配 | AppTest 驱动 `streamlit_app.py`（真实网络） | `auth_user = {id: <uuid>, phone_masked: 185****2091, provider: phone}`，`at.exception` 为空 |

### 8.2 真实浏览器目视（Playwright 1440×1000@2x，12/12 通过）

| 检查点 | 结果 |
| --- | --- |
| 侧栏「未登录」+「登录」入口 | 通过 |
| 未登录点生成 → 登录卡片、`/research` 零请求 | 通过（stub 侧只收到 `/research` 一次，且发生在登录之后） |
| 「已为你保留主题…」回显 | 通过 |
| 非法号码 `12345` → `请输入 11 位手机号` | 通过 |
| 发码 → `验证码已发送至 185****2091` + `重新获取(60秒)` 禁用 | 通过 |
| 登录成功 → 卡片关闭、侧栏 `已登录：185****2091`、出现「退出登录」 | 通过 |
| 主题输入框保留原值 | 通过 |
| 登录后点生成 → 请求 `/research` 且报告渲染 | 通过 |

截图：`/tmp/ui_check/real-01-blocked.png`、`real-02-code-sent.png`、`real-03-logged-in.png`、`real-04-report.png`
（一次性目视产物，不入仓）。

### 8.3 该阶段发现并修复的 3 个缺陷

| # | 缺陷 | 修复 | 用例 |
| --- | --- | --- | --- |
| D-A | E.164 号码被脱敏成 `***` | `mask_phone()` 剥离 `86` 前缀后按 CN 规则脱敏 | C-44（红→绿）、C-38 断言修正 |
| D-B | 请求体夹带未文档化字段 `create_user` | 收敛为 `{"phone": ...}` | C-42 |
| D-C | 号码未转 E.164，真实发码必失败 | 新增 `to_e164()` | C-42 |
| D-D | 本机 `.env` 配置认证后，C-27 降级用例变红 | `conftest.py` 统一置空 `AUTH_*` | C-27 |

## 9. 未验证项（不得视为通过）

| # | 项 | 原因 | 解除条件 |
| --- | --- | --- | --- |
| N-7 | 微信通道（扫码/轮询/三态） | C-09 裁决不做；Supabase 无内建微信 provider | 需 OIDC + 已备案域名，另行立项 |
| N-8 | 真实短信下发（非测试号码）与 `+86` 可达性 | 未配 SMS 供应商（Twilio/Vonage/MessageBird/TextLocal） | 配置供应商后用真实号码发一次 |
| N-9 | token 过期后的 refresh | 本期无 refresh；`expires_in=3600` vs 本地 TTL 120min | C-03 服务端鉴权立项时一并做 |
| N-10 | 倒计时逐秒递减与 60 秒后恢复可点 | 目视只截到「重新获取(60秒)」禁用态 | 连续观测 60 秒 |
| N-11 | `pytest -m integration`（INT-02/INT-04） | 需真实 MCP(8000)+API+凭据，本次未跑 | 启动三件套后执行 |
| N-12 | 昵称为空的展示 | 实测 `user_metadata` 无 nickname，仅显示脱敏号码 | 真实用户带昵称再验 |
| N-13 | 登录卡片内「登录」按钮品牌蓝样式 | `type="primary"` 未被现有 CSS 覆盖（P3） | 补 1 条 CSS 规则后目视 |


