# tasks — 20270101-test-pyramid

> 一条任务 = 一个可独立验证的原子动作。
> 状态：`[ ]` 未开始 / `[~]` 进行中 / `[x]` 完成 / `[!]` 阻塞
> 顺序刚性约束：先建骨架与迁移（T1-T4）→ 再补新增用例（T5-T10）→ **最后**才提高覆盖率阈值（T11），
> 不允许靠先提阈值再补测试的方式"凑绿灯"。实际执行严格遵守了该顺序。

## 任务清单

| ID | 任务 | 验收标准 | 状态 |
| --- | --- | --- | --- |
| T1 | 建 `tests/conftest.py`：假环境变量（覆盖 `.env`）、关闭遥测、公共 fixture、真实网络兜底护栏 | 无 `.env` 环境下不报 `KeyError` | `[x]` |
| T2 | 建 8 个分层文件骨架，各自 `pytestmark` 声明 marker | `--collect-only` 不报未注册 marker | `[x]` |
| T3 | 按映射表迁移 73 条既有用例（断言逐字不变） | `pytest -q` 复跑 `62 passed, 11 deselected`；`--collect-only` 73 条 | `[x]` |
| T4 | 删除 6 个旧测试文件（`test_research_stream.py` 拆分后删除） | 旧文件名不存在；收集数仍 ≥73 | `[x]` |
| T5 | 补 L1 单元新增用例（`_content_to_text` 类型矩阵、`Article`、`first_lines`、`read_link`、`search_by_tavily`、`translate_text`、`search_by_serpapi`） | `pytest -m unit` 46 passed | `[x]` |
| T6 | 补 L2 组件新增用例（research_server 8 工具 + streamlit AppTest 7 条） | `pytest -m component` 39 passed | `[x]` |
| T7 | 补 L3 契约新增用例（请求模型、响应头、分界符唯一性、MCP 工具表与参数快照） | `pytest -m contract` 16 passed | `[x]` |
| T8 | 补 L4 数据用例（等价类表、幂等、HTML 噪声、模型输出 5 形态、脏文本） | `pytest -m data` 37 passed | `[x]` |
| T9 | 补 L5 安全用例（.dockerignore、Dockerfile、硬编码密钥、日志、错误脱敏现状、file:// 现状、门禁脚本自测） | `pytest -m security` 17 passed | `[x]` |
| T10 | 补 L8 性能用例（绝对上限、线性度、首字节、分块守恒、拍平开销） | `pytest -m performance` 6 passed，实测值已打印 | `[x]` |
| T11 | 覆盖率切换：`--cov=src --cov-fail-under=80`，`.coveragerc` 补 `src/use_browser.py` 豁免 | `pytest -q` 通过且 TOTAL 96% | `[x]` |
| T12 | 新增 `.github/scripts/coverage_gate.py` 并本地验证（含自身的 5 条用例） | 正常 exit 0；人为调低时 exit 1；坏文件 exit 2 | `[x]` |
| T13 | 更新 `pr-gate.yml`：覆盖率分层门禁步骤 + 收集数基线 58→172 | 本地复跑 6 步全绿 | `[x]` |
| T14 | 登记未执行层（E2E / 集成 / 性能 CI 标定）到 `test-plan.md` §7 | 每条含原因与解除条件 | `[x]` |
| T15 | 更新 `AGENTS.md`（§0 测试事实、§4 分层落位与覆盖率口径、§8 新增 3 条缺陷） | 文档与配置一致 | `[x]` |
| T16 | 回填 `test-plan.md` 执行记录与 `checklist.md` | 逐条 通过/失败/未验证 | `[x]` |
| T17 | 提交 | 每提交单主题，含 `[why][how][verify][risk]` | `[x]` |

## 执行偏差记录

| 计划 | 实际 | 原因 |
| --- | --- | --- |
| 计划 4 个提交（骨架 / 新增用例 / 门禁 / 文档） | 实际 3 个提交（测试体系 / 门禁配置 / 文档） | 迁移与新增用例写在同一批文件里，无法按文件切分；强行切分会产生"中间提交不可运行"。改为：提交 1 = tests/ 全部，提交 2 = 配置与门禁脚本，提交 3 = 文档 |
| D-01 计划"≥16 组 URL 归一化数据" | 实际 15 组等价类 + 幂等/脏文本/模型输出等 6 组 | 与 `test_unit.py` 的单点规则用例避免重复：单元层管"一条规则一个用例"，数据层管"组合与对抗输入" |
| S-05 计划"断言错误不含密钥" | 改为"锁定现状：错误原样透传"，并登记为缺陷 Q-4 | 实际运行发现 `client_server` 无脱敏层，原断言失败；按"不重构"的约定不能改业务代码，只能锁现状 + 登记 |

## 拆分记录

- 实际改动量：`tests/` 下 8 个分层文件 + `conftest.py` + `_fakes.py`，删除 1 个旧文件、改名 5 个，
  配置 3 个（`pytest.ini` / `.coveragerc` / `pr-gate.yml`）+ 新增 1 个脚本，文档 13 份，共约 2000 行。
- 拆分为 3 个提交：
  1. `test(tests): 建立 8 层分层测试体系并迁移既有用例`（tests/ 全部）
  2. `chore(ci): 覆盖率口径扩至 src 并新增分模块门禁`
  3. `docs(maintenance): 回填分层测试文档并同步 AGENTS.md 约定`

## 进度日志

| 时间 | 任务 | 结论 | 证据 |
| --- | --- | --- | --- |
| 2027-01-01 | T1-T4 | 完成 | 迁移后 `62 passed, 11 deselected` / 73 收集，与基线一致 |
| 2027-01-01 | T5-T10 | 完成 | 各层 46/39/16/37/17/6 passed |
| 2027-01-01 | T11-T13 | 完成 | TOTAL 96%，gate exit 0，collect 172 |
| 2027-01-01 | T14-T16 | 完成 | 文档已回填，3 条缺陷已登记 |
