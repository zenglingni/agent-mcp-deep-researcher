# checklist — 20270101-logging

## 1. 事实与范围

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 已读完本次改动的文件及其调用方 | 通过 | 6 个模块的输出点逐一确认；`_fakes._post` 签名；`test_security.py` 既有断言 |
| 结论已按【已验证】/【推测】/【待确认】分级 | 通过 | `spec.md` §2/§7 |
| 未改动"范围外"内容 | 通过 | `graph.py` 未改；未引入日志框架；未改提示词/签名/分帧 |
| 未触碰 `requirements.txt` / CI / 部署配置 / `.env` | 通过 | `git status` |
| 未修改 MCP 工具名 / HTTP 路径 / 流式分帧 | 通过 | 装饰器与端点未动 |
| 未改动 `browser_use/` | 通过 | 无 diff |

## 2. 文档完整性

`spec.md` / `design.md` / `tasks.md` / `test-plan.md` / `release.md` / `checklist.md`：**全部齐备**。

## 3. 测试纪律

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 先有失败用例，后有实现 | 通过 | S-08a~S-08e 红（`5 failed`）→ 绿（`6 passed`） |
| 无断言被删除 / 放宽 | 通过 | `test_security.py` 既有 17 条未改；仅新增 6 条；`test_security.py` 既有 `capsys` 用例全部仍绿 |
| 无新增 `skip` / `xfail` | 通过 | 收集数 165 → 171（只增） |
| 未以覆盖率代替结论 | 通过 | 结论取自 TC-1~TC-10 |
| 静态护栏已做等价红态验证 | 通过 | 对 HEAD 源码扫描命中 20 处（`test-plan.md` §3 已如实说明非实时红态） |
| 惰性格式化约定已落实 | 通过 | 全部使用 `%s` 占位，未使用 f-string 直接拼正文 |

## 4. 验证执行结果

| 命令 | 结果 | 输出摘要 |
| --- | --- | --- |
| `compileall -q src` | 通过 | 无输出 |
| `pytest -q` | 通过 | `171 passed, 18 deselected in 31.88s`，TOTAL 96.32% |
| `coverage_gate.py` | 通过 | `[OK] client_server 100/100`、`[OK] research_server 100/100` |
| `ruff check .` | 通过 | `All checks passed!` |
| `grep print( src/*.py`（排除 `graph.py`/`use_browser.py`） | 通过 | `生产链路已无 print/pprint` |
| 冷导入复测 | 通过 | 最小 1.89 s（P1 未退化） |
| 真实服务 stdout 观察 | **未验证** | 未起服务 |
| 容器日志观察 | **未验证** | 未构建镜像 |

## 5. 提交

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 单提交单一主题 | 通过 | `test(tests)` / `fix(server)` / `fix(tools)` / `fix(ui)` / `docs(maintenance)` |
| 提交信息含 `[why][how][verify][risk]` | 通过 | 见提交记录 |
| `[verify]` 与实际一致 | 通过 | 逐字取自 `test-plan.md` §6 |
| `git status` 干净 | 通过 | 仅 `artifacts/`（既有未跟踪产物） |

## 6. 剩余风险与未验证项

| # | 项 | 类型 | 影响 | 后续动作 |
| --- | --- | --- | --- | --- |
| 1 | 日志默认写 stderr，现网若按 stdout 采集会"看不到日志" | 风险（P2） | 运维排障受阻 | 发布前确认采集方式（`release.md` §3） |
| 2 | `LOG_LEVEL=DEBUG` 被误用于生产 | 风险（P2） | 正文重新落盘 | 仅排障临时开启；建议采集侧加过滤 |
| 3 | `graph.py` 仍有 5 处 print | 风险（P3） | 启用该图时会泄露 | 独立立项（`spec.md` Q-3） |
| 4 | 真实服务/容器日志未观察 | 未验证 | 无法排除框架自身输出正文 | 起服务 + 构建镜像后复核 |
| 5 | 生产日志采集格式（JSON 等）未定 | 待确认 | 采集端可能需要适配 | `spec.md` Q-2 |
| 6 | 异常字段仍原样透传 `str(e)` | 风险（既有） | S-05 已锁定，本次未改 | 独立立项（AGENTS.md §8-7） |

## 7. 变更文件清单

| 文件 | 变更类型 | 说明 |
| --- | --- | --- |
| `src/research_server.py` | 修改 | 9 处 print → logger；`__main__` 加 `basicConfig` |
| `src/client_server.py` | 修改 | 6 处 print → logger；异常改两级记录；`__main__` 加 `basicConfig` |
| `src/search_api.py` | 修改 | print/pprint → logger；`__main__` 加 `basicConfig` |
| `src/read_link.py` | 修改 | 1 处 print → logger.info |
| `src/translate_api.py` | 修改 | 1 处 pprint → logger；`__main__` 加 `basicConfig` |
| `src/streamlit_app.py` | 修改 | 1 处 print → logger.warning；`__main__` 加 `basicConfig` |
| `tests/test_security.py` | 修改（+6 条） | S-08a~S-08f |
| `docs/maintenance/changes/20270101-logging/*` | 新增 | 6 份文档 |

## 8. 最终结论

- 结论：**有条件通过**
  - 泄露面目标达成：6 个生产模块 print/pprint 归零（20 → 0），默认级别下提示词与正文不落盘，
    且 DEBUG 下仍可排查（由 S-08d 保证"没有把可观测性一起删掉"）。
  - 条件：发布前需确认生产日志采集是否覆盖 `stderr`；真实服务与容器日志未观察，登记为未验证。
