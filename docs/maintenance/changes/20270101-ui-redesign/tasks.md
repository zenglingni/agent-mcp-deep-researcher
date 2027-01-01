# tasks — 20270101-ui-redesign

## 任务清单

| ID | 任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T1 | 落 spec / design 文档 | 6 份文档就位，spec 含「断言修正」声明 | 无 | `[x]` |
| T2 | 修正 C-09 / C-10 / C-15 断言，新增 C-18（红） | 4 条 UI 用例失败，失败信息指向「旧文案/旧 key」 | T1 | `[x]` |
| T3 | 新增 `_format_source()` 的 L1 用例（红） | 4 条单测 AttributeError | T1 | `[x]` |
| T4 | 实现：CSS 常量 + 单行头部 | 注入的 `<style>` 出现在 `at.markdown`，页面无异常 | T2、T3 | `[x]` |
| T5 | 实现：侧栏去重标题、表单主次按钮拆分 | C-10 转绿 | T4 | `[x]` |
| T6 | 实现：空状态示例主题 + `draft_topic` | C-09、C-18 转绿 | T5 | `[x]` |
| T7 | 实现：`_format_source()` 与来源列表、页脚改写 | U-UI-01~04 转绿，C-11 保持绿 | T6 | `[x]` |
| T8 | 全量回归 + 覆盖率门禁 + ruff | 176 passed / 96.47% / gate exit=0 / ruff OK | T7 | `[x]` |
| T9 | 回填 test-plan / checklist / release | 逐条给出 通过/失败/未验证 | T8 | `[x]` |
| T10 | 拆分为 3 个提交 | `test(ui)`、`feat(ui)`、`docs(maintenance)` 各自单一主题 | T9 | `[x]` |
| T11 | 真实渲染目视验证（Playwright + stub `/research`） | 4 张截图覆盖空态/表单/报告/来源，配色与排版符合设计规格 | T7 | `[x]` |

## 拆分记录

- 原始改动量：`4 文件 / 约 230 行`
- 拆分为：
  1. `test(ui)`：`tests/test_component.py` + `tests/test_unit.py`（新断言，先红）
  2. `feat(ui)`：`src/streamlit_app.py`（CSS + 结构）
  3. `docs(maintenance)`：6 份变更文档

## 进度日志

| 时间 | 任务 | 结论 | 证据 |
| --- | --- | --- | --- |
| 2027-01-01 | T1 | 完成 | 本目录 6 份文档 |
| 2027-01-01 | T2、T3 | 完成（红） | `4 failed, 5 passed`（组件）；`4 failed`（单元，AttributeError） |
| 2027-01-01 | T4~T7 | 完成 | 组件 9 passed / 单元 4 passed |
| 2027-01-01 | T8 | 完成 | `176 passed`、96.47%、gate exit=0、ruff OK |
| 2027-01-01 | T11 | 完成 | `/tmp/ui_check/01-empty.png`~`04-sources.png`；两轮目视修正（主按钮文字色、原生控件强调色） |
| 2027-01-01 | T9 | 完成 | test-plan / release / checklist 回填 |
