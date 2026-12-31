# tasks — 20261231-fix-stream-marker

| ID | 任务 | 验收标准 | 状态 |
| --- | --- | --- | --- |
| T1 | 定位断言失败根因 | 确认异常分支缺分界符 | `[x]` |
| T2 | 异常分支补分界符 | 故障注入后分界符存在 | `[x]` |
| T3 | 异常分支标记 `report_complete: false` | meta 解析为 false | `[x]` |
| T4 | `web_search` 指定百度 | 提示词含明确引擎约束 | `[x]` |
| T5 | 正常分支回归 | error 0、sources 非空 | `[x]` |
| T6 | 记录文档 | spec/design/tasks/test-plan/release/checklist 齐备 | `[x]` |
