# spec — 20270101-ui-redesign

## 1. 变更元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20270101-ui-redesign` |
| 标题 | Streamlit UI 视觉重构：技术备忘录排版 |
| 风险等级 | `P3`（纯表现层，无接口 / 协议 / 配置变更；但会修正 3 条既有 UI 断言） |
| 提出人 / 执行人 | 用户 / AI |
| 日期 | 2027-01-01 |
| 关联提交 | `test(ui)` 修正 UI 断言、`feat(ui)` CSS 注入与结构重排、`docs(maintenance)` 变更文档 |

## 2. 背景与现状证据

- 【已验证】现象：`src/streamlit_app.py` 为框架默认外观，`layout="wide"` 下正文横跨整个视口，长行阅读困难。
- 【已验证】证据：
  - [streamlit_app.py](file:///Users/zengzini/agent/agent-mcp-deep-researcher/src/streamlit_app.py#L53-L60)：`layout="wide"` + `st.title("📚 ...")` + `st.subheader(...)` 两行标题，emoji 进主标题。
  - [streamlit_app.py](file:///Users/zengzini/agent/agent-mcp-deep-researcher/src/streamlit_app.py#L73-L125)：侧栏三层标题 `Navigation` / `### Your Reports` / `Settings`，与下方控件语义重复。
  - [streamlit_app.py](file:///Users/zengzini/agent/agent-mcp-deep-researcher/src/streamlit_app.py#L136-L142)：`Generate Report` 与 `Clear` 同为 `form_submit_button`，主次不分。
  - [streamlit_app.py](file:///Users/zengzini/agent/agent-mcp-deep-researcher/src/streamlit_app.py#L242-L244)：来源直接展示裸 URL。
  - [streamlit_app.py](file:///Users/zengzini/agent/agent-mcp-deep-researcher/src/streamlit_app.py#L251)：页脚出现技术栈字样（browser-use / LangGraph / MCP）。
  - 全文件无任何 CSS 注入点，无 `.streamlit/config.toml`（已确认不存在）。
- 【已验证】现状调用链：`streamlit_app.py` → `POST /research`(`client_server.py`) → MCP 工具(`research_server.py`) → 外部服务。本次不触碰该链路的任何环节。
- 【推测】成因：初版为快速验证功能，未做表现层设计，非缺陷。

## 3. 目标

1. 正文阅读宽度收敛到 **68ch 居中**，正文使用衬线字体、行高 1.7，长报告可正常逐行阅读。
2. 头部由两行（emoji 标题 + 副标题）改为单行头部，不再出现 emoji 主标题。
3. 侧栏只保留 `New Report`、报告列表、两个设置控件，删除 `Navigation` / `### Your Reports` / `Settings` 三处重复标题。
4. 主按钮（`Generate Report`）与次操作（`Clear`）在视觉与语义上区分：`Clear` 不再是 form submit 按钮。
5. 来源列表由裸 URL 改为「域名 · 标题」（无标题时仅域名）的可点击列表。
6. 空状态提供 3 个可点击示例主题，点击后新建报告并预填主题。
7. 页脚移除技术栈字样。

## 4. 范围

### 4.1 范围内

| 文件 | 改动性质 |
| --- | --- |
| `src/streamlit_app.py` | 新增常量级 CSS 注入块；`main()` 内结构与文案重排；新增纯函数 `_format_source()` |
| `tests/test_component.py` | 修正 C-09 / C-10 / C-15 断言；新增 C-18（示例主题点击） |
| `tests/test_unit.py` | 新增 `_format_source()` 的 L1 用例（含分支覆盖） |
| `docs/maintenance/changes/20270101-ui-redesign/` | 6 份变更文档 |

### 4.2 范围外（本次明确不做）

- 不修改 `query_research_api()` 的请求构造、超时、异常分支语义。
- 不修改流式解析逻辑（`iter_lines()` 循环、`ENDOFTEXTSTREAM` 之后的行为、sources JSON 判定）。
- 不修改 `session_state` 三个键（`reports` / `current_report_id` / `next_report_id`）的语义与初始值。
- 不新增 `.streamlit/config.toml`（主题只走 CSS 注入）。
- 不新增任何依赖（含 streamlit-extras、自定义组件、外部字体 `@import`）。
- 不修改 `src/client_server.py`、`src/research_server.py` 及 8 个 MCP 工具。
- 不修改 `requirements.txt`、`browser_use/`、CI、端口、环境变量名。
- 不改 UI 文案语言（保持英文），避免大面积断言漂移。
- 不做深色模式适配、不做响应式断点以外的移动端专项优化。

## 5. 可观察验收条件

| # | 验收条件（可观察） | 判定方式 | 对应用例 ID |
| --- | --- | --- | --- |
| AC-1 | 首次进入无报告时，页面出现引导文案 + 3 个示例主题按钮，无异常 | `pytest -q -m component` / 目视 | C-09、C-18 |
| AC-2 | 新建报告后出现 1 个主题输入框（label `Research topic`）与 `Generate Report`、`Clear` 两个按钮 | AppTest 断言 | C-10 |
| AC-3 | 生成成功后正文与来源链接均出现在 Markdown 元素中 | AppTest 断言 | C-11 |
| AC-4 | 服务端 error JSON 仍透出为 `st.error` | AppTest 断言 | C-12 |
| AC-5 | 空流仍提示空响应 | AppTest 断言 | C-13 |
| AC-6 | 连接失败仍提示连接失败 | AppTest 断言 | C-14 |
| AC-7 | `Clear` 清空正文与来源并回到「Enter a research topic」引导态 | AppTest 断言 | C-15 |
| AC-8 | `_format_source()` 对「有标题 / 无标题 / www 前缀 / 非法 URL」四种输入均返回非空可读文本 | 单测 | U-UI-01~04 |
| AC-9 | 页面渲染无异常，且注入的 `<style>` 出现在渲染输出中 | AppTest `at.markdown` 含 `stAppViewContainer` 选择器 | C-09 |
| AC-10 | 全量回归 171+ 条用例通过，覆盖率不低于 80%，`coverage_gate.py` exit=0 | `pytest -q` + gate 脚本 | TC-1、TC-2 |

> 追加（实施中补入，仍属表现层）：原生控件（radio / slider）的默认强调色是 Streamlit 主题红，
> 与配色规范冲突，本次通过结构选择器就地改色；提示框（`st.info` / `st.error`）由默认蓝/红块
> 改为纸色底 + 左侧竖条；隐藏 Streamlit 自带 `Deploy` 按钮与主菜单。三项均只改外观，无行为变化。

### 5.1 【重要】被修正的既有断言（旧行为 → 新行为）

| 用例 | 旧行为（断言） | 新行为（断言） | 修正理由 |
| --- | --- | --- | --- |
| C-09 | 空状态文案在 `st.info`，`"Welcome" in info.value` | 空状态引导改为 `st.caption`（`"Pick a starting point"`）+ 3 个示例主题按钮 | 空状态从「一句话提示」升级为「可点击示例入口」，`st.info` 无法承载按钮 |
| C-10 | 输入框 label == `"Research Topic"` | label == `"Research topic"`（句首大写） | 统一句首大写文案风格，去 Title Case 标签 |
| C-15 | Clear 按钮 key == `FormSubmitter:research_form-Clear` | Clear 变为表单外 `st.button`，key == `clear_btn` | `Clear` 与主提交按钮同级会误触发生成；降级为次操作 |

其余 UI 用例（C-11 / C-12 / C-13 / C-14 / C-16）**断言逐字不变**，必须继续通过。

## 6. 非功能约束

- [x] 外部契约不变（HTTP 路径、请求/响应分帧、MCP 工具名、环境变量名）
- [x] 不新增第三方依赖（仅用 `urllib.parse` 标准库 + 内联 CSS）
- [x] 配置向后兼容（不改 `.env` 读取方式）
- [x] 不引入数据库操作
- [x] 日志不含密钥 / 完整 prompt（本次不新增日志）

## 7. 待确认问题

| # | 问题 | 阻塞了什么 | 需谁确认 |
| --- | --- | --- | --- |
| Q-1 | 是否需要在真实浏览器里验收字体回退（`Source Serif 4` 未安装时回落 Georgia / Songti SC） | AC-9 的目视部分 | 用户（AppTest 无法验证 CSS 生效；本次已用 Playwright 截图替代，见 `test-plan.md` §4） |
| Q-2 | 空状态示例主题选哪 3 个领域 | 无（已选 MCP / LangGraph / RAG 三个与本仓库相关的题目） | 用户 |
| Q-3 | 报告中残留 `ENDOFTEXTSTREAM` 分界符是否立即修复（`test-plan.md` §6 D-1） | 不阻塞本变更，但影响「报告好看」的最终观感 | 用户：修复点在流式解析循环内，超出本次 spec §4.2 范围，需另行立项 |
