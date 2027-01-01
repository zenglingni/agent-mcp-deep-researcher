# checklist — 20270101-ui-error-dedup

## 1. 事实与范围

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 已读完改动文件及其调用方 | 通过 | `streamlit_app.py` 的 `query_research_api`、`submit_button` 分支、流式解析段；`tests/test_component.py` C 段与 D2 段 |
| 结论已按【已验证】/【推测】/【待确认】分级 | 通过 | spec §2 全部带行号与实测结果 |
| 未改动 §4.2 范围外内容 | 通过 | `git diff` 仅 `streamlit_app.py` + `test_component.py` |
| 未触碰 `client_server.py` / 依赖 / CI / `.env` | 通过 | 未编辑（`.env` 端口修正属另一次操作） |
| 未改 HTTP 路径 / 分帧 / MCP 工具名 / 环境变量名 | 通过 | 仅 UI 展示层 |

## 2. 文档完整性

| 文档 | 结论 |
| --- | --- |
| `spec.md` | 通过 |
| `design.md` | 通过 |
| `tasks.md` | 通过（T1~T7 `[x]`，T8 待批准） |
| `test-plan.md` | 通过（含断言修正声明与未验证登记） |
| `release.md` | 通过 |
| `checklist.md` | 通过（本文件） |

## 3. 测试纪律

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 断言修正已显式声明旧行为→新行为 | 通过 | test-plan §3 声明块；C-12 保留"错误必须透出"的意图 |
| 无断言被放宽为恒真 | 通过 | C-12/C-14 改为精确相等断言（`== ["…"]`），比原 `any(...)` 更严格 |
| 无新增 `skip` / `xfail` | 通过 | 未新增 |
| 未以覆盖率替代执行结论 | 通过 | 结论以用例 + 反向断言为准 |

## 4. 验证执行结果

| 命令 | 结果 | 摘要 |
| --- | --- | --- |
| `.venv/bin/python -m compileall -q src` | 通过 | 无输出 |
| `.venv/bin/python -m pytest -q tests/test_component.py --no-cov` | 通过 | 76 passed |
| `.venv/bin/python -m pytest -q` | 通过 | 214 passed / 18 deselected |
| `coverage json` + `coverage_gate.py` | 通过 | 98.31% / exit=0 |
| `ruff check` | 通过 | All checks passed |
| 真实页面目视 | 未验证 | 需重启 8501（AI 禁止 `kill`） |

## 5. 提交

| 检查项 | 结论 |
| --- | --- |
| 三提交单一主题（test / fix / docs） | 通过（待用户批准执行） |
| `git status` 无 `.env` / 临时脚本 | 通过（探测脚本均在 `/tmp`） |
| 风险等级按影响面判定 | 通过（`P2`：用户可见文案变化 + 断言修正） |

## 6. 剩余风险与未验证项

| # | 项 | 类型 | 影响 | 后续动作 |
| --- | --- | --- | --- | --- |
| 1 | 上游业务原因（额度/限流）被屏蔽 | 风险 | 用户只看到通用文案 | 服务端返回错误码枚举后做分类映射（独立立项） |
| 2 | 真实页面未目视 | 未验证 | 布局可能仍需微调 | 重启后复现一次连接失败 |
| 3 | `last_server_error` 只存在内存 | 风险 | 刷新即失，排障需复现现场 | 如需长期留存需引入日志/持久化（独立立项） |

## 7. 变更文件清单

| 文件 | 变更类型 | 说明 |
| --- | --- | --- |
| `src/streamlit_app.py` | 修改 | `query_research_api` 返回 `(响应, 错误键)`；文案去参数化；服务端 `error` 原文只进会话 |
| `tests/test_component.py` | 修改 | C-12 / C-14 断言修正；新增 C-55 / C-56 |
| `docs/maintenance/changes/20270101-ui-error-dedup/*` | 新增 | 6 份变更文档 |

## 8. 最终结论

- 结论：`有条件通过`（代码、测试、门禁全绿；真实页面目视待重启后确认）
- 条件：重启 8501 后按 release §5 自检一次连接失败场景
- 建议后续独立立项：服务端错误码枚举 + UI 分类映射（既保留可读性又可脱敏）、错误日志留存
