# checklist — 20270101-ui-redesign

## 1. 验收条件逐条判定

| # | 验收条件 | 结论 | 证据 |
| --- | --- | --- | --- |
| AC-1 | 空状态出现引导文案 + 3 个示例主题按钮，无异常 | 通过 | C-09、C-18；截图 01 |
| AC-2 | 新建后出现 `Research topic` 输入框与 `Generate Report` / `Clear` | 通过 | C-10 |
| AC-3 | 生成后正文与来源链接出现在 Markdown 元素中 | 通过 | C-11（断言未改） |
| AC-4 | 服务端 error JSON 仍透出为 `st.error` | 通过 | C-12（断言未改） |
| AC-5 | 空流仍提示空响应 | 通过 | C-13（断言未改） |
| AC-6 | 连接失败仍提示连接失败 | 通过 | C-14（断言未改） |
| AC-7 | `Clear` 清空正文与来源并回到引导态 | 通过 | C-15 |
| AC-8 | `_format_source()` 四种输入均返回可读文本 | 通过 | U-UI-01~04 |
| AC-9 | 页面无异常且 `<style>` 注入出现在渲染输出 | 通过 | C-09；截图 01~04（浏览器实际生效） |
| AC-10 | 全量回归通过、覆盖率 ≥80%、分层门禁 exit=0 | 通过 | 176 passed / 96.47% / gate exit=0 |

## 2. 纪律自查

| 项 | 结论 |
| --- | --- |
| 已读完改动文件及其调用方（`streamlit_app.py` 全文、C 段用例、`client_server.py` 分帧） | 通过 |
| 未触碰请求构造 / 流式解析 / `session_state` 三键语义 | 通过（diff 仅表现层，流式循环逐字未改） |
| 未新增依赖（仅标准库 `urllib.parse` + 内联 CSS） | 通过 |
| 未新增 `.streamlit/config.toml` | 通过（`git status` 无该文件） |
| 未修改 `client_server.py` / `research_server.py` / `requirements.txt` / `browser_use/` | 通过 |
| 被修正的 3 条断言已在 `spec.md` §5.1 显式登记旧/新行为 | 通过 |
| 未删除、未 skip、未放宽任何断言 | 通过（C-11/12/13/14/16 断言逐字未改） |
| 新增函数 `_format_source()` 语句 + 分支全覆盖 | 通过（4 条用例覆盖 www / title / 空 title / 兜底） |
| 新增 `st.session_state` 键仅 `draft_topic`，不参与协议 | 通过 |
| 提交按主题拆分 | 通过（`test(ui)` / `feat(ui)` / `docs(maintenance)`） |
| 验证命令与结果真实可复现 | 通过（见 `test-plan.md` §3） |
| 未执行项已标「未验证」 | 通过（`test-plan.md` §5：N-1~N-5） |

## 3. 剩余风险

| # | 风险 | 等级 | 处置 |
| --- | --- | --- | --- |
| R-1 | CSS 依赖 Streamlit 1.62 的 `data-testid` 与内部 DOM 结构，升级后可能静默失效 | P3 | 失效只回退外观；升级后按 `test-plan.md` §4 复跑目视清单 |
| R-2 | 隐藏了 Streamlit 自带 `Deploy` 与主菜单 | P3 | 本地工具场景可接受；如需恢复删除对应一行 CSS |
| R-3 | 真实链路报告末尾存在 `ENDOFTEXTSTREAM` 残留（本次范围外，D-1） | P3 | 需独立立项修复流式解析；本次未改 |
| R-4 | 未做窄屏与深色模式 | P3 | 已登记为未验证/范围外 |
