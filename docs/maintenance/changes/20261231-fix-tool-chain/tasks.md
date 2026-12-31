# tasks — 20261231-fix-tool-chain

| ID | 任务 | 验收标准 | 状态 |
| --- | --- | --- | --- |
| T1 | 复现三处故障 | 三条错误均有日志/响应证据 | `[x]` |
| T2 | 修 content 类型拍平 | `_content_to_text` 三类输入均正确 | `[x]` |
| T3 | 修浏览器 devtools 透传 | 不再出现该 TypeError 阻断 | `[x]` |
| T4 | 修 run() 返回值类型 | 工具返回非空文本 | `[x]` |
| T5 | 修非纯 JSON 解析回退 | 检索结果不再被丢弃 | `[x]` |
| T6 | 端到端复测 | `/research` error 数为 0 | `[x]` |
| T7 | 记录文档 | spec/test-plan/checklist/release/tasks 齐备 | `[x]` |

## 进度日志

| 时间 | 任务 | 结论 |
| --- | --- | --- |
| 2026-12-31 | T2 | 完成（24 行） |
| 2026-12-31 | T3 | 首次改 profile.py 无效（devtools 是 args 模型字段），改为 session.py 的 `model_dump` 排除 |
| 2026-12-31 | T4-T5 | 完成（research_server 3 处） |
| 2026-12-31 | T6 | 通过：9743B / error 0 / sources 6（非 arxiv 6） |
