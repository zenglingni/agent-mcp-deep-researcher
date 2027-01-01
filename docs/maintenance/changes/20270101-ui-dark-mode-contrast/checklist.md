# checklist — 20270101-ui-dark-mode-contrast

> 每条必须给出结论：`通过` / `失败` / `未验证`（未验证需写原因）。

## 1. 事实与范围

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 已读完本次改动的文件及其直接调用方 | 通过 | 已读 `streamlit_app.py` 的 `_CSS` 全文（L39-L282）与侧栏渲染段 |
| 结论已按【已验证】/【推测】/【待确认】分级 | 通过 | spec §2 全部为实测值 |
| 未改动 §4.2「范围外」列出的内容 | 通过 | `git diff` 仅 `streamlit_app.py` 8 行 |
| 未触碰 `requirements.txt` / CI / 部署配置 / `.env` | 通过 | 未编辑 |
| 未改动 `browser_use/` | 通过 | 无改动 |
| 未修改 HTTP 路径 / 分帧 / MCP 工具名 / 环境变量名 | 通过 | 未触碰后端 |

## 2. 文档完整性

| 文档 | 是否存在 | 结论 |
| --- | --- | --- |
| `spec.md` | 是 | 通过 |
| `design.md` | 是 | 通过 |
| `tasks.md`（全部 `[x]`） | 是 | 通过 |
| `test-plan.md` | 是 | 通过（含 TC-7 未验证登记） |
| `release.md` | 是 | 通过（含重启与回滚） |
| `checklist.md` | 是 | 通过（本文件） |

## 3. 测试纪律

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 无断言被删除 / 放宽 / 改为迎合实现 | 通过 | `tests/` 零改动 |
| 无新增 `skip` / `xfail` / 移出收集范围 | 通过 | 未新增 |
| 未以"覆盖率未下降"代替执行结论 | 通过 | 结论以计算样式 + 全量门禁 + 截图为准 |
| 未新增"恒真"断言凑数 | 通过 | 明确说明 AppTest 不支持计算样式，故不加用例 |

## 4. 验证执行结果

| 命令 | 结果 | 输出摘要 |
| --- | --- | --- |
| `.venv/bin/python -m compileall -q src` | 通过 | 无输出 |
| `.venv/bin/python -m pytest -q` | 通过 | 212 passed / 18 deselected |
| `coverage json` + `coverage_gate.py` | 通过 | 97.82%；gate exit=0 |
| `.venv/bin/python -m ruff check src/streamlit_app.py` | 通过 | All checks passed |
| Playwright 深色（含报告列表） | 通过 | radio 三项 `rgb(15,23,42)`；`value.top=-32px` |
| Playwright 浅色对照 | 通过 | 与修复前一致 |
| 真实 8501/8502 目视 | 未验证 | 旧进程未重启（AI 禁止执行 kill） |

## 5. 提交

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 单提交单一主题 | 通过 | `fix(ui)` 仅样式；`docs(maintenance)` 仅文档 |
| 提交信息含 `[why][how][verify][risk]` | 通过 | 见 `git log` |
| `[verify]` 与实际执行一致 | 通过 | 未执行项已写"未验证" |
| `git status` 无 `.env` / 临时脚本 / `__pycache__` | 通过 | 探测脚本均在 `/tmp` |
| 风险等级按影响面判定 | 通过 | `P3`，纯表现层 |

## 6. 剩余风险与未验证项

| # | 项 | 类型 | 影响 | 后续动作 |
| --- | --- | --- | --- | --- |
| 1 | 8501/8502 未重启 | 未验证 | 修复可能未生效 | 用户执行 `kill` + `./run_app.sh` |
| 2 | CSS 无自动化守护 | 风险 | Streamlit 升级后问题可能静默复发 | 下次升级时人工复查计算样式 |
| 3 | 未锁定 Streamlit 主题 | 风险 | 新增控件若含文字仍需补规则 | 遵循 design §2.1 口径 |

## 7. 变更文件清单

| 文件 | 变更类型 | 说明 |
| --- | --- | --- |
| `src/streamlit_app.py` | 修改 | `_CSS` 增 3 条颜色规则 + 1 条位置规则（+8 行） |
| `docs/maintenance/changes/20270101-ui-dark-mode-contrast/spec.md` | 新增 | 现象、根因、范围、验收条件 |
| `.../design.md` | 新增 | 契约、方案取舍（为何不加 config.toml）、风险、回滚 |
| `.../tasks.md` | 新增 | T1~T7 与进度日志 |
| `.../test-plan.md` | 新增 | TC-1~TC-7 与未验证登记 |
| `.../release.md` | 新增 | 重启前置、健康检查、回滚 |
| `.../checklist.md` | 新增 | 本文件 |

## 8. 最终结论

- 结论：`有条件通过`（代码与门禁全部通过；真实端口目视待用户重启后确认）
- 条件：用户重启 8501/8502 后按 release §5 自检一次
- 后续建议：若后续 UI 迭代频繁，可考虑单独立项"锁定浅色主题或引入视觉回归"，需先授权配置文件或新依赖
