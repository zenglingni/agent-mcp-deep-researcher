# design — 20270101-ui-redesign

## 1. 模块职责

本次只改一个模块的表现层：`src/streamlit_app.py`。

| 单元 | 职责 | 本次是否变化 |
| --- | --- | --- |
| `query_research_api()` | 构造 `POST /research` 并返回流式响应 | **不变** |
| `save_report()` | UTF-8 落盘 | **不变** |
| `_CSS`（新增常量） | 注入到页面的 `<style>` 片段 | 新增 |
| `_format_source()`（新增纯函数） | 把 source dict 渲染成「域名 · 标题」标签 | 新增 |
| `_render_header()`（新增） | 单行头部 HTML | 新增 |
| `main()` | 页面装配：侧栏 / 表单 / 报告 / 来源 / 空状态 / 页脚 | 重排（逻辑分支不变） |

## 2. 改动前后调用链

```
改前：main() → set_page_config → st.title + st.subheader
                → sidebar(header/Navigation, button, radio, header/Settings, slider, radio)
                → 空态 st.info | form(text_input + 2×form_submit_button) → 流式渲染 → tabs → caption(技术栈)

改后：main() → set_page_config → st.markdown(_CSS, unsafe_allow_html=True) → st.markdown(单行头部)
                → sidebar(button, radio[collapsed], caption("Settings"), slider, radio)
                → 空态 st.markdown(引导) + 3×st.button(示例主题)
                → form(text_input + 1×form_submit_button[primary]) + st.button("Clear")
                → 流式渲染（逐字不变）→ markdown 标题/元信息行 → tabs → [来源 markdown 列表] → caption(免责声明)
```

流式循环体（第 `iter_lines()` 到 `st.rerun()` 之间的解析代码）**逐字保留**，仅其外层展示调用变化，避免触碰 20261231 已修复的错误透出缺陷。

## 3. 接口契约

### 3.1 `_format_source(source: dict) -> str`

| 项 | 约定 |
| --- | --- |
| 输入 | `source`：来自服务端 `sources` 元素的 dict，可能只有 `url`，可能有 `title` |
| 输出 | `"域名 · 标题"`；无标题时 `"域名"`；`url` 缺失/不可解析时回退为原始 `url`；两者皆空回退 `"Unknown source"` |
| 异常 | 不抛出。`urlparse()` 对畸形串不抛异常，故不加 try/except（避免造出不可测分支） |
| `www.` 处理 | 前缀剥离，`www.example.com` → `example.com` |

### 3.2 UI 元素契约（被测试依赖的部分，不得再改）

| 元素 | 契约 | 依赖用例 |
| --- | --- | --- |
| `New Report` 按钮 | `key="new_report_btn"` | 全部 C 段 UI 用例 |
| 主题输入框 | label `Research topic` | C-10 |
| 主提交按钮 | label `Generate Report`，`type="primary"` | C-10、C-11 |
| 次操作按钮 | label `Clear`，`key="clear_btn"`，表单外 | C-10、C-15 |
| 空状态引导 | `st.markdown` 含 `Pick a starting point` | C-09 |
| 正文空态 | `st.info` 含 `Enter a research topic` | C-15 |
| 错误透出 | `st.error` 含服务端 `error` 原文 | C-12 |
| 空流提示 | `st.error` 含 `empty response` | C-13 |
| `session_state` | `reports` / `current_report_id` / `next_report_id` 语义不变 | C-11、C-15 |

### 3.3 新增 `session_state` 键

`draft_topic: str`——示例主题点击后写入，仅作为表单输入框初值，**不参与**任何持久化或协议。

## 4. 视觉规格（已确认，不可自行发挥）

| 项 | 值 |
| --- | --- |
| `paper`（页面底色） | `#FBFAF7` |
| `ink`（正文） | `#1A1C1E` |
| `muted`（元信息/说明） | `#6B7075` |
| `rule`（分隔线/边框） | `#E3E1DC` |
| `signal`（唯一强调色） | `#1F5F5F`，仅用于主按钮底色、当前选中项、链接 |
| 正文字体 | `"Source Serif 4", Georgia, "Songti SC", serif`，行高 `1.7`，字号 `1.0625rem` |
| UI 字体 | `-apple-system, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif` |
| 正文栏宽 | `max-width: 68ch`，居中（`.block-container`） |
| 圆角 | 按钮/输入框 `2px`；禁止卡片、阴影、渐变 |
| 标题 | 句首大写，禁止 ALL-CAPS / emoji |

## 5. 错误处理策略

沿用现有分层，不改语义：

1. `query_research_api()` 内 `requests` 异常 → `st.error` 并返回 `None`；`main()` 侧提示 `Failed to connect`。
2. 流内 JSON `error` 字段 → `st.error` 透出原文（20261231 缺陷保护）。
3. 空流 → `st.error("Received empty response from server.")`。
4. `_format_source()` 对畸形输入不抛异常，回退原始文本——UI 不允许因来源格式问题整页崩。

## 6. 兼容性

- 老客户端 / 老配置：无影响（未改接口、未读新环境变量）。
- `session_state`：只新增可选键 `draft_topic`；旧键语义与默认值不变。
- 无 `.streamlit/config.toml`，故主题仅对当前页面生效，不影响其他 Streamlit 应用。
- CSS 选择器基于 `data-testid`（`stAppViewContainer` / `stSidebar` / `stMarkdownContainer` / `stAlertContainer` / `stSliderThumbValue`）、`data-baseweb`（tab）与少量 DOM 结构（radio 圆点、slider 轨道）。**【已验证】** 在 streamlit 1.62.0 上实测生效（Playwright 截图）。**【推测】** 若未来升级大版本导致这些属性或结构改名，样式会静默降级为默认外观，功能不受影响——属可接受退化。

### 6.1 原生控件强调色（实施中补充）

Streamlit 的强调色来自主题配置，CSS 变量未暴露到 `:root`（**【已验证】** 探测 `document.styleSheets` 无 `--primary-color` 类自定义属性），因此只能用结构选择器覆盖：

| 控件 | 选择器 | 处理 |
| --- | --- | --- |
| Radio 圆点 | `[data-testid="stRadioOption"] > div > div > div:first-child` | 未选中 `#C9C6BE`，选中 `#1F5F5F` |
| Slider 滑块 | `[data-testid="stSlider"] div:has(> [data-testid="stSliderThumbValue"])` | 底色 `#1F5F5F`，内圈 `#FBFAF7` |
| Slider 轨道 | 上一行的父节点 `> div:first-child` | 去掉「左红右灰」渐变，统一 `#E3E1DC` |
| 提示框 | `[data-testid="stAlertContainer"]` / `*ContentError` | 纸色底 `#F2F0EA` + 左侧 2px 信号色（error 为 `#8C2F2F`） |
| 工具栏 | `[data-testid="stAppDeployButton"]`、`[data-testid="stMainMenu"]` | `display: none` |
| 按钮文字 | `button [data-testid="stMarkdownContainer"] p` | 覆盖正文衬线规则，`color: inherit`（主按钮继承白色） |

## 7. 风险与回滚

| 风险 | 等级 | 处置 |
| --- | --- | --- |
| CSS 选择器与当前 Streamlit 版本不匹配，样式不生效 | P3 | 功能不受影响；已提供 `at.markdown` 含选择器字符串的断言（证明注入发生），视觉生效需人工目视（Q-1） |
| `Clear` 移出表单后行为变化 | P3 | C-15 覆盖；断言 `session_state["reports"][1]["content"] == ""` |
| 示例主题按钮新增交互带来状态副作用 | P3 | C-18 覆盖：点击后必须新建报告并预填主题，且不触发 API 调用（`requests.post` 替身为抛错哨兵） |
| 68ch 限宽在窄屏挤压 | P3 | `.block-container` 使用 `padding` + `max-width` 双向约束，窄屏自动回落 |

- **回滚**：单提交 `feat(ui)` 反向还原即可回到当前默认外观；无数据迁移、无配置变更、无外部依赖。
- **回滚点**：提交 `test(ui)`（仅测试）与 `feat(ui)`（实现）分离，可只回滚实现保留测试（保留时会红，属预期）。
