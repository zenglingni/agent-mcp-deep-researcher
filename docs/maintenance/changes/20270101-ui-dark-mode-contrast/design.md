# design — 20270101-ui-dark-mode-contrast

## 1. 涉及模块与调用链

| 模块 | 职责 | 本次是否改动 |
| --- | --- | --- |
| `streamlit_app.py` | UI、CSS 注入、流式解析、会话内报告 | **是**（仅 `_CSS` 字符串） |
| `ui_auth.py` | 认证适配层 | 否 |
| `client_server.py` / `research_server.py` | 后端 | 否 |
| `browser_use/` | vendored 第三方，禁止改动 | 否 |

本变更无调用链变化：`st.markdown(_CSS, unsafe_allow_html=True)` 注入的样式表内容变化，运行时逻辑一行未改。

## 2. 接口契约

| 契约项 | 现状 | 本次 | 说明 |
| --- | --- | --- | --- |
| `POST /research` | 不变 | 不变 | 未触碰 |
| `/research` 流式分帧 | 不变 | 不变 | 未触碰 |
| MCP 工具名 / 环境变量 | 不变 | 不变 | 未触碰 |
| 自建会话键（`reports`/`auth_*`） | 不变 | 不变 | 未触碰 |
| 组件结构（`st.radio` / `st.select_slider`） | 不变 | 不变 | 只改样式 |

### 2.1 样式级契约（仅列改动选择器）

| 选择器 | 输入 | 输出 | 备注 |
| --- | --- | --- | --- |
| `[data-testid="stRadioOption"] [data-testid="stMarkdownContainer"] p` | 任意主题 | `color: var(--ink) !important` | 覆盖深色主题的 `#FAFAFA` |
| `[data-testid="stSliderTickBar"] p` | 任意主题 | `color: var(--muted) !important` | 刻度「浅/深」 |
| `[data-testid="stSliderThumbValue"]` | 任意主题 | `color: var(--ink) !important; top: -32px !important` | 当前值「中」 |
| `[data-testid="stRadioOption"] > div > div > div:first-child`（既有） | 任意主题 | 未选中 `#C7D2E8` / 选中 `var(--brand)` | 本次未改，验证其在深色下同样生效 |

## 3. 数据流

无变化。样式只影响渲染层，不进任何数据路径，不落盘。

## 4. 错误处理策略

CSS 选择器全部基于 `data-testid`。若 Streamlit 升级导致 `data-testid` 改名或结构变化，规则**静默失效**并回退到主题默认色（深色下白字问题会重现），但**不影响任何功能**。当前无自动检测手段，见 §6 风险。

## 5. 方案与取舍

- **主方案（已采纳）**：在 `_CSS` 内对控件文字与滑杆值显式指定颜色/位置。
  - 优点：单文件 8 行、无新增配置文件、不影响仓库其他 Streamlit 应用、可单提交回滚。
  - 缺点：逐条覆盖，未来新增控件若含文字仍需补规则。
- **备选方案（未采纳）**：新增 `.streamlit/config.toml`，`[theme] base="light"` 锁定浅色主题。
  - 优点：从根上消除"跟随系统深色"的分支，一劳永逸。
  - 否决理由：该文件对本仓库所有 Streamlit 应用生效；与 `20270101-ui-redesign` "不新增 `config.toml`（避免影响仓库其他 Streamlit 应用）" 的既有决定冲突；影响面大于本次缺陷。

## 6. 兼容性与风险

| 风险 | 等级 | 触发条件 | 缓解措施 |
| --- | --- | --- | --- |
| Streamlit 升级改 `data-testid`，样式静默失效 | P3 | 依赖升级 | 计算样式断言无法进 AppTest，只能靠人工/一次性 Playwright 探测复查；登记到 `test-plan.md` §4 |
| 新增控件未覆盖，深色下仍白字 | P3 | 后续 UI 迭代 | 本文件 §2.1 记录口径：控件文字一律显式指定颜色 |
| 用户系统为浅色时渲染被意外改变 | P3 | 规则特异性过高 | TC-3 浅色对照实测通过 |

## 7. 回滚方式

- 代码回滚：`git revert <fix(ui) 提交>`（单文件、单主题，可独立回滚）。
- 配置回滚：无配置变更。
- 数据回滚：无持久层。

## 8. 验证策略

| 层次 | 方式 | 是否可在本机执行 |
| --- | --- | --- |
| 静态 | `.venv/bin/python -m compileall -q src`、`ruff check` | 是（已执行） |
| 组件/全量 | `.venv/bin/python -m pytest -q` + `coverage json` + `coverage_gate.py` | 是（已执行） |
| 计算样式 | Playwright 深/浅色各一次，读 `getComputedStyle` | 是（已执行，一次性脚本不入库） |
| 视觉 | 侧栏截图人工确认 | 是（已执行） |
