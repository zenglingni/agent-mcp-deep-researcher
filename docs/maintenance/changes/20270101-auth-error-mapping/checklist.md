# checklist — 20270101-auth-error-mapping

> 每条必须给出结论：`通过` / `失败` / `未验证`（未验证需写原因，不得留空、不得默认通过）。
> 本文件当前对应**文档阶段**；实施阶段的条目在 T8 回填。

## 1. 事实与范围

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 已读完本次改动的文件及其直接调用方 | 通过 | 已读 `src/ui_auth.py` 全文、`src/streamlit_app.py` 登录段（L339-L620）、`tests/test_component.py` 登录用例清单、上游变更 6 份文档 |
| 结论已按【已验证】/【推测】/【待确认】分级 | 通过 | spec §2 / design §4 逐条标注；未实测的 `error_code` 已标【推测】 |
| 未改动 `spec.md` §4.2"范围外"中列出的内容 | 通过 | 本阶段无代码改动；`git status` 仅有未跟踪文档 |
| 未触碰 `requirements.txt` 版本 / CI / 部署配置 / `.env` | 通过 | 未编辑任何上述文件（`.env` 仅被临时脚本读取，未修改、未打印值） |
| 未改动 `browser_use/` 内嵌代码 | 通过 | 无改动 |
| 未修改 HTTP 路径 / 流式分帧 / MCP 工具名 / 环境变量名 | 通过 | design §2 契约表逐项声明"不变" |

## 2. 文档完整性

| 文档 | 是否存在 | 结论 |
| --- | --- | --- |
| `spec.md` | 是 | 通过 |
| `design.md` | 是 | 通过 |
| `tasks.md` | 是 | 通过（全部 `[ ]`，处于文档阶段，符合预期） |
| `test-plan.md` | 是 | 通过（含用例矩阵、未验证登记、真实链路探测记录） |
| `release.md` | 是 | 通过（含重启前置与回滚预案） |
| `checklist.md` | 是 | 通过（本文件） |

## 3. 测试纪律

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 缺陷先有失败用例，后有修复 | 通过（红已落地） | T2 执行 `.venv/bin/python -m pytest -q tests/test_component.py --no-cov` → 6 failed / 67 passed，红点全部落在新增 C-45~C-50 |
| 无断言被删除 / 放宽 / 改为迎合实现 | 通过 | 现有 C-23/30/31/32/36/37/41 七条断言在本次方案中**零改动**（design §5 取舍理由） |
| 无新增 `skip` / `xfail` / 移出收集范围 | 通过 | 无用例被跳过 |
| 未以"覆盖率未下降"代替执行结论 | 通过 | test-plan §5 明确覆盖率不替代 C-52/C-53 |
| 本次执行命令均已记录，未执行项标"未验证" | 通过 | test-plan §6 记录真实探测与 Playwright 复测；组件用例标"未执行" |

## 4. 验证执行结果

| 命令 | 结果 | 输出摘要 |
| --- | --- | --- |
| `.venv/bin/python -m compileall -q src` | 通过 | 无输出 |
| `.venv/bin/python -m pytest -q tests/test_component.py --no-cov` | 通过 | 红：6 failed / 67 passed（T2）→ 绿：**74 passed**（T4，含新增 C-54） |
| `.venv/bin/python -m pytest -q` | 通过 | **212 passed / 18 deselected**；整体行覆盖 97.82% |
| `.venv/bin/python -m coverage json` + `.github/scripts/coverage_gate.py` | 通过 | gate exit=0；`src/ui_auth.py` 行 100% / 分支 100% |
| `.venv/bin/python -m ruff check src/ui_auth.py tests/test_component.py` | 通过 | All checks passed |
| `.venv/bin/python -m pytest -q -m integration --no-cov` | 未验证 | 本次不新增集成用例；真实链路用 C-52/C-53 手工替代 |
| 端到端手工验证（真实登录，C-52） | 通过 | 新实例 8503 + Playwright：卡片打开 → 发码 → 登录 → 侧栏 `已登录：185****2091`，页面无旧报错 |
| 端到端手工验证（C-53 缺 +86 的 403 链路） | 未验证 | UI 侧被 `valid_phone` + `to_e164` 拦截，不可构造；该分支文案/脱敏由 C-23 + C-50 锁定 |
| 真实认证端点探测 | 通过 | `verify`(E.164) 200；`verify`(缺 +86) 403 `otp_expired`；`otp`(缺 +86) 422 `sms_send_failed` |

## 5. 提交

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 单提交单一主题，未混装格式化/重构/依赖 | 通过（计划） | tasks §拆分记录：`test(ui)` 与 `feat(ui)` 两个提交 |
| 提交信息含 `[why][how][verify][risk]` 四段 | 未验证 | T9 执行时校验 |
| `[verify]` 段与实际执行结果一致 | 未验证 | T9 执行时校验 |
| `git status` 无 `.env`、临时脚本、`__pycache__`、调试 `print` 残留 | 通过 | 本次临时脚本全部放 `/tmp`，未入库 |
| 风险等级已按影响面（非改动行数）判定并写入 | 通过 | `P2`，理由见 spec §1 |

## 6. 剩余风险与未验证项

| # | 项 | 类型（风险/未验证） | 影响 | 后续动作 |
| --- | --- | --- | --- | --- |
| 1 | 真实短信下发（非测试号码）仍不可用 | 未验证/风险 | 只有测试号码 `18588272091` 能登录 | 配置合法 SMS 供应商并报备 +86 模板（上游 N-9） |
| 2 | `signup_disabled` / `validation_failed` / 限流键名未真机验证 | 未验证 | 映射可能不命中，最坏退化为现状文案 | 用真实项目逐项触发抓包 |
| 3 | `403 otp_expired` 服务端语义歧义 | 风险 | 用户仍无法区分"号码格式错"与"验证码错" | 见 spec Q-1；根治需服务端鉴权/校验前置 |
| 4 | 运行中实例可能仍是旧代码 | 风险 | 修复上线后无效（本次事故根因） | 发布必须重启，并按 release §5 核对进程启动时间 |
| 5 | 新文案措辞未定稿 | ~~未验证~~ → 已裁决 | AC-2~AC-4 断言依赖文案 | Q-2 定稿为保守口径三条，已写入 design §4 与用例 |

## 7. 变更文件清单

| 文件 | 变更类型 | 说明 |
| --- | --- | --- |
| `tests/test_component.py`（D2 段） | 修改 | 新增 C-45~C-50、C-54，`_AuthStub` 增加 `otp_payload` 注入点，新增 `_page_text()` 反向断言助手 |
| `src/ui_auth.py` | 修改 | 新增 `_response_error_code` / `_map_otp_error` / `_map_verify_error` / `_record_error_code`；`ERROR_TEXT` +3 键；`_STATE_DEFAULTS` +`auth_last_error_code`；`send_code`/`verify_code` 接入映射 |
| `docs/maintenance/changes/20270101-auth-error-mapping/spec.md` | 新增 | 目标 / 范围 / 验收条件 / Q-1~Q-3 裁决 |
| `docs/maintenance/changes/20270101-auth-error-mapping/design.md` | 新增 | 调用链 / 契约 / 两张映射表 / 脱敏红线 / 回滚 |
| `docs/maintenance/changes/20270101-auth-error-mapping/tasks.md` | 新增 | T1~T9 原子任务与拆分方案 |
| `docs/maintenance/changes/20270101-auth-error-mapping/test-plan.md` | 新增 | C-23~C-54 用例矩阵、未验证登记、红→绿记录 |
| `docs/maintenance/changes/20270101-auth-error-mapping/release.md` | 新增 | 重启前置、健康检查、回滚 |
| `docs/maintenance/changes/20270101-auth-error-mapping/checklist.md` | 新增 | 本文件 |

## 8. 最终结论

- 结论：`有条件通过`（T1~T8 完成且全量门禁绿 + 真实链路主链路通过；T9 提交待用户批准）
- 条件或阻塞项：提交前需确认 `run_app.sh` 的 mode 变更（100644→100755）与本变更无关，须排除在本次提交外
- 建议后续独立立项的技术债（写入 AGENTS.md §8）：
  1. `/research` 无服务端鉴权，UI 登录可被直连绕过（上游 C-03）；
  2. 真实短信通道缺失，登录仅有测试号码可用（上游 N-9）；
  3. 错误语义仍依赖客户端映射，服务端 403 歧义未根治。
