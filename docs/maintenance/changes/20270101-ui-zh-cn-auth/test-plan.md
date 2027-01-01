# test-plan — 20270101-ui-zh-cn-auth

> 状态：**全部用例尚未执行**（本阶段只出文档，未改代码）。执行后在本文件回填「结果」列。

## 1. 受中文化影响的既有断言（必须同步修正）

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
| C-20 | 未登录点「生成报告」不发起研究请求 | 组件 | 认证替身未登录；`requests.post` 为抛错哨兵 | 弹出登录窗；`requests.post` 未被调用 | 未执行 |
| C-21 | 登录成功后主题保留并回到表单 | 组件 | 替身登录成功 | `text_input` 值 == 被拦截前的主题 | 未执行 |
| C-22 | 手机号格式非法时不能获取验证码 | 组件 | 输入 `12345` | 「获取验证码」禁用或提示 `请输入 11 位手机号`；替身发码接口未被调用 | 未执行 |
| C-23 | 验证码错误时透出中文文案 | 组件 | 替身返回 `invalid_code` | 出现 `验证码错误或已过期，请重新获取`；仍为未登录 | 未执行 |
| C-24 | 已登录时不弹登录窗且正常请求 | 组件 | 替身已登录 + 正常流 | 请求被调用；无登录窗 | 未执行 |
| C-25 | 退出登录清 `auth_*` 但不清 `reports` | 组件 | 已登录 + 已生成报告 | `auth_user is None`；`reports` 仍有 1 条 | 未执行 |
| C-26 | 会话过期（401）时提示重新登录 | 组件 | 替身返回 401 | 出现 `登录已过期，请重新登录`；重新弹窗 | 未执行 |
| C-27 | 未配置认证时降级为无登录 | 组件 | 清空 `AUTH_ISSUER` | 无登录入口；点生成直接发请求（与现状一致） | 未执行 |
| U-ZH-01 | 中文文案常量不含英文句子 | 单元 | 扫描 UI 常量表 | 除专有名词白名单外无 `[A-Za-z ]{8,}` 句子 | 未执行 |

## 3. 手工/目视验证（自动化覆盖不到）

| # | 步骤 | 期望 | 结果 |
| --- | --- | --- | --- |
| M-1 | 全站走查（空态/表单/报告/来源/错误） | 无英文句子残留；中英文混排有空格 | 未执行 |
| M-2 | 获取验证码后等待 60 秒 | 倒计时文案逐秒变化；到期恢复可点 | 未执行 |
| M-3 | 微信扫码（需 Q-5 域名） | 二维码可扫；已扫码/过期/刷新三态正确 | 未执行（依赖域名与微信应用审核） |
| M-4 | 刷新页面（方案 B） | 仍保持登录；刷新后账号区正确 | 未执行 |
| M-5 | 真实链路：登录 → 生成真实报告 | 报告正常产出；正文无 `ENDOFTEXTSTREAM`（上一变更回归） | 未执行 |

## 4. 红 → 绿证据（待回填）

### 4.1 中文化

```
（待填：先改断言的失败输出）
（待填：实现后通过的输出）
```

### 4.2 认证

```
（待填）
```

## 5. 门禁记录（待回填）

| 项 | 命令 | 期望 |
| --- | --- | --- |
| 组件层 | `.venv/bin/python -m pytest -q -m component --no-cov` | 全绿（含 C-20~C-27） |
| 全量 | `.venv/bin/python -m pytest -q` | 全绿且覆盖率 ≥80% |
| 分层门禁 | `.venv/bin/python .github/scripts/coverage_gate.py artifacts/coverage.json` | exit=0 |
| 静态检查 | `~/.local/bin/ruff check .` | 通过 |

## 6. 集成/E2E 影响

- `pytest -m integration`（INT-02/INT-04）校验的是**服务端分帧**，与 UI 文案无关，不受本次影响。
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

