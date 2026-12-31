# tasks — 20261231-env-rebuild

| ID | 任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T1 | 创建 `.venv` | `.venv/bin/python -V` 输出 3.12.x | 无 | `[~]` |
| T2 | 按 requirements 安装依赖 | `pip install` 退出码 0，无 "No matching distribution" | T1 | `[ ]` |
| T3 | 依赖导入矩阵 | 18 个声明的第三方包逐一导入，结果逐条记录 | T2 | `[ ]` |
| T4 | 业务模块导入矩阵 | 7 个 `.py` 导入，区分 OK/FAIL 并记录错误类型 | T3 | `[ ]` |
| T5 | 生成占位 `.env` | 从 `.env.example` 派生，不含真实密钥 | T1 | `[ ]` |
| T6 | 启动 `research_server` | 8000 LISTEN，进程存活 | T4 | `[ ]` |
| T7 | 启动 `client_server` | 备用端口 LISTEN（8080 被占） | T4 | `[x]` 8089 LISTEN + openapi 200 |
| T7b | 升级 `mcp` 解冲突并回归 | 7/7 导入 + research_server 不回归 | T4 | `[x]` mcp 1.30.0；8000/SSE 200 |
| T8 | 启动 `streamlit` | 8501 LISTEN | T4 | `[ ]` |
| T9 | 填写 `test-plan.md` 执行记录 | 每个用例三态结论 + 输出摘要 | T3-T8 | `[ ]` |
| T10 | 填写 `checklist.md` 与 `release.md` | 逐条结论，未验证项登记 | T9 | `[ ]` |

## 拆分记录

- 本次无代码改动，不涉及代码提交拆分。
- 文档与本地产物（`.venv`/`.env`）均不入库；如需留存版本快照，另行立项。

## 进度日志

| 时间 | 任务 | 结论 | 证据 |
| --- | --- | --- | --- |
| 2026-12-31 | T1 | 进行中 | 后台执行中 |
