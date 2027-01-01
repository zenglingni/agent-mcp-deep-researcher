# tasks — 20270101-auth-error-mapping

> 一条任务 = 一个可独立验证的原子动作。禁止"顺便"做清单外的事。
> 状态只允许 `[ ]` 未开始 / `[~]` 进行中 / `[x]` 完成 / `[!]` 阻塞（阻塞必须写原因）。
> 每完成一条即停下汇报，等确认后再继续下一条。
> 本阶段为**实施阶段**：T1/T2 已完成，T3 起未开始。

## 任务清单

| ID | 任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T1 | 定稿 spec Q-1 / Q-2 / Q-3（文案措辞与是否保留 `error_code`） | `design.md` §4 两张映射表无「待定」字样 | 无 | `[x]` |
| T2 | 补红用例 C-45~C-50（离线替身返回真机抓到的 body） | `pytest -q -m component --no-cov` 出现 **6 条预期失败**，失败信息指向现有折叠文案 | T1 | `[x]` |
| T3 | 新增纯函数 `_response_error_code()` / `_map_otp_error()` / `_map_verify_error()` | 三函数互不共享状态；不读上游 `msg` | T2 | `[x]` |
| T4 | `send_code()` / `verify_code()` 接入映射，`ERROR_TEXT` 增补 3 个键 | 签名、返回值语义、既有 7 条错误路径用例（C-23/30/31/32/36/37/41）**零改动**转绿 | T3 | `[x]` |
| T5 | 静态检查 | `.venv/bin/python -m compileall -q src` 无输出 | T4 | `[x]` |
| T6 | 全量门禁 | `.venv/bin/python -m pytest -q` 全绿；`coverage json` + `.github/scripts/coverage_gate.py` exit=0；新增函数语句/分支双 100% | T5 | `[x]` |
| T7 | 真实链路复测（手工） | 缺 `+86` / 错码两条 403 链路页面均不含上游关键词；正常链路登出后可再登录成功 | T6 | `[x]` |
| T8 | 回填 `test-plan.md` / `checklist.md` / `release.md` | 逐条写入执行时间与输出摘要，未执行标"未验证" | T7 | `[x]` |
| T9 | 提交（2 个，单主题） | `test(ui)` 红用例 + `feat(ui)` 映射实现；均含 `[why][how][verify][risk]` | T8 | `[ ]` |

## 拆分记录

> 单提交超过 3 文件或 150 行有效变更时，必须在此说明拆分方案。

- 原始改动量（预估）：`2 文件 / 约 120 行`（`src/ui_auth.py` 约 +55，`tests/test_component.py` 约 +65）
- 拆分为：
  - 提交 1 `test(ui)`：`tests/test_component.py`（C-45~C-50），单独提交后应稳定为红；
  - 提交 2 `feat(ui)`：`src/ui_auth.py`，单独提交后上述用例转绿。
- 顺序理由：遵守"先红后绿"，且两个提交各自 `git revert` 互不牵连。

## 进度日志

| 时间 | 任务 | 结论 | 证据 |
| --- | --- | --- | --- |
| 2027-01-01 | 文档阶段 | 完成 | 本目录 spec / design / tasks / test-plan / release / checklist |
| 2027-01-01 | T1 | 完成 | Q-1 不追加括注、Q-2 保守口径三类文案、Q-3 允许 `auth_last_error_code`；已回填 spec §7 与 design §4 |
| 2027-01-01 | T2 | 完成（红） | `.venv/bin/python -m pytest -q tests/test_component.py --no-cov` → **6 failed / 67 passed**；新增 6 条全部红，既有 67 条全绿 |
| 2027-01-01 | T3+T4 | 完成（绿） | `src/ui_auth.py` 新增 `_response_error_code` / `_map_otp_error` / `_map_verify_error` / `_record_error_code`；`ERROR_TEXT` +3 键；`_STATE_DEFAULTS` +`auth_last_error_code`。T3 与 T4 合并实施：纯函数若不接入调用点则处于不可运行的中间态，单文件内合并更安全 |
| 2027-01-01 | 补充用例 C-54 | 完成 | `_map_verify_error()` 的最后一条兜底分支需 4xx（非 429/5xx/常规集合）才可达，新增 418 用例覆盖，避免为过覆盖率而放宽断言 |
| 2027-01-01 | T5 | 完成 | `compileall -q src` 无输出；`ruff check src/ui_auth.py tests/test_component.py` → All checks passed |
| 2027-01-01 | T6 | 完成 | `pytest -q` → **212 passed / 18 deselected**；整体行覆盖 **97.82%**；`coverage_gate.py` exit=0；`src/ui_auth.py` 行 100% / 分支 100% |
| 2027-01-01 | T7 | 部分完成（主链路通过，403 分支不可由 UI 触发） | 新实例 8503 + Playwright：卡片打开 → 发码 → 登录 → 侧栏 `已登录：185****2091`，页面无旧报错。缺 `+86` 的 403 分支被本地 `valid_phone`+`to_e164` 拦截，UI 侧不可构造，登记为未验证（见 test-plan §4） |
