# test-plan — 20270101-ui-redesign

## 1. 执行环境

| 项 | 值 |
| --- | --- |
| 执行时间 | 2027-01-01 |
| 解释器 | `.venv/bin/python`（Python 3.12.12） |
| 关键第三方 | streamlit 1.62.0、pytest、playwright（仅目视验证用，非项目依赖） |
| 离线约束 | 全部自动化用例纯离线；目视验证用本地 stub `/research`，不连真实模型 |

## 2. 用例矩阵

### 2.1 组件层（`tests/test_component.py`，marker `component`）

| 用例 | 类型 | 前置 | 预期 | 结果 |
| --- | --- | --- | --- | --- |
| C-09 空状态引导 + 3 个示例主题 + CSS 注入 | 组件 | 无 session_state | 无异常；`st.caption` 含 `Pick a starting point`；`st.markdown` 含 `stAppViewContainer`；3 个示例主题按钮存在 | 通过 |
| C-10 新建后出现表单 | 组件 | 点过 `New Report` | 输入框 label `Research topic`；按钮含 `Generate Report` / `Clear` | 通过 |
| C-11 渲染正文与来源 | 组件 | 替身流 | `at.markdown` 含报告正文与 `https://example.com/a` | 通过（断言未改） |
| C-12 服务端 error 透出 | 组件 | error JSON 流 | `st.error` 含服务端原文 | 通过（断言未改） |
| C-13 空流提示 | 组件 | 空流 | `st.error` 含 `empty response` | 通过（断言未改） |
| C-14 连接失败提示 | 组件 | `requests.post` 抛错 | 两条 error 文案齐全 | 通过（断言未改） |
| C-15 Clear 复位 | 组件 | 先生成再点 Clear | `content == ""`；`st.info` 含 `Enter a research topic` | 通过（按钮 key 改为 `clear_btn`） |
| C-16 `save_report` UTF-8 | 组件 | tmp_path | 中文回读一致 | 通过（断言未改） |
| C-18 示例主题预填（新增） | 组件 | `requests.post` 替身为抛错哨兵 | 新建报告 1 份；输入框值等于 `EXAMPLE_TOPICS[0]`；未发起请求 | 通过 |

### 2.2 单元层（`tests/test_unit.py`，marker `unit`）

| 用例 | 输入 | 预期 | 结果 |
| --- | --- | --- | --- |
| U-UI-01 `https://www.example.com/a` | 无 title | `example.com` | 通过 |
| U-UI-02 带 title | `示例页面` | `example.com · 示例页面` | 通过 |
| U-UI-03 title 为空白串 | `"   "` | `example.com` | 通过 |
| U-UI-04 畸形/缺失 url | `not a url` / `{}` | `not a url` / `Unknown source` | 通过 |

### 2.3 全量与门禁

| 项 | 命令 | 结果 |
| --- | --- | --- |
| 默认集合 | `.venv/bin/python -m pytest -q` | **176 passed / 18 deselected**，整体行覆盖 **96.47%**（`streamlit_app.py` 90%） |
| 分层门禁 | `.venv/bin/python .github/scripts/coverage_gate.py artifacts/coverage.json` | exit=0，`client_server` 100/100、`research_server` 100/100 |
| 静态检查 | `~/.local/bin/ruff check .` | `All checks passed!` |
| 语法 | `.venv/bin/python -m compileall -q src` | 无输出 |

## 3. 红 → 绿证据

### 3.1 红（只改测试、未改实现时）

```
# 组件层
FAILED tests/test_component.py::test_streamlit_should_show_welcome_when_no_report
  AssertionError: assert 'Pick a starting point' in '### Your Reports'
FAILED tests/test_component.py::test_streamlit_new_report_should_expose_form
  AssertionError: assert ['Research Topic'] == ['Research topic']
FAILED tests/test_component.py::test_streamlit_clear_button_should_reset_report
  KeyError: 'clear_btn'
FAILED tests/test_component.py::test_streamlit_example_topic_should_prefill_form
  KeyError: 'example_0'
4 failed, 5 passed, 185 deselected

# 单元层
FAILED tests/test_unit.py::test_format_source_should_strip_www_prefix
  AttributeError: module 'streamlit_app' has no attribute '_format_source'
（共 4 条同类失败）
4 failed, 190 deselected
```

### 3.2 绿（实现完成后）

```
.venv/bin/python -m pytest -q -m component --no-cov -k streamlit
9 passed, 185 deselected

.venv/bin/python -m pytest -q -m unit --no-cov -k format_source
4 passed, 190 deselected

.venv/bin/python -m pytest -q
176 passed, 18 deselected in 34.57s（覆盖率 96.47%）
```

## 4. 目视验证（自动化用例无法判定 CSS 是否生效）

方式：本地 stub `/research`（固定分帧，含 `ENDOFTEXTSTREAM` 与 3 条 sources）+ `streamlit run` + Playwright 截图，
视口 1440×1100 @2x。脚本与截图位于 `/tmp/ui_check/`，**不进入仓库**。

| 检查点 | 结论 |
| --- | --- |
| 纸色底 + 衬线正文 + 68ch 居中 | 通过（截图 03） |
| 单行页头 + 分隔线，无 emoji 标题 | 通过（截图 01/03） |
| 侧栏去掉三层重复标题 | 通过（截图 01） |
| 主按钮深青实底白字、Clear 为描边次按钮 | 通过（首轮发现主按钮文字被衬线规则覆盖成墨色，已修；复测为白字） |
| 提示框由默认蓝块改为纸色底 + 左侧竖条 | 通过（截图 02） |
| 来源页为「域名 · 标题」列表、链接深青下划线 | 通过（截图 04） |
| 原生控件强调色由默认红改为深青 | 通过（首轮 radio/slider 仍为红，已用结构选择器覆盖；复测通过） |
| Streamlit 部署按钮与主菜单 | 已隐藏（截图右上角不再出现 `Deploy` 与菜单） |
| 页脚技术栈字样 | 已删除 |

## 5. 未验证 / 已知缺口

| # | 项 | 原因 | 解除条件 |
| --- | --- | --- | --- |
| N-1 | `Source Serif 4` 字体实际命中 | 本机未安装该字体，渲染走 Georgia / Songti SC 回退 | 在装了该字体的机器上目视；不影响布局 |
| N-2 | 真实 `/research` 链路下的报告观感 | 目视验证用 stub 流，未消耗真实模型额度 | 三件套启动后手工跑一次真实主题 |
| N-3 | 窄屏（≤ 768px）表现 | 仅验了 1440 宽视口 | 手机/窄窗口目视 |
| N-4 | Streamlit 大版本升级后的 CSS 兼容 | 选择器依赖 `data-testid` 与 DOM 结构 | 升级后重跑目视清单 |
| N-5 | 深色模式 | 本次未做（spec §4.2 明确范围外） | 独立立项 |

## 6. 本次发现但未修复的缺陷（范围外，需单独立项）

| # | 现象 | 证据 | 影响 |
| --- | --- | --- | --- |
| D-1 | 报告正文末尾会渲染协议分界符 `ENDOFTEXTSTREAM` | 用真实分帧（`# 标题` / 正文 / `ENDOFTEXTSTREAM` / sources JSON）驱动 UI，`session_state["reports"][1]["content"]` 为 `'# 标题\n正文。\n\nENDOFTEXTSTREAM\n'`，且该文本进入 `st.markdown` | 每份报告末尾多一行无意义大写串，直接影响阅读观感；修复点在流式解析循环内，本次 spec §4.2 已声明不改该逻辑。**后续：已由 `20270101-fix-ui-stream-marker` 立项修复（C-19）** |
