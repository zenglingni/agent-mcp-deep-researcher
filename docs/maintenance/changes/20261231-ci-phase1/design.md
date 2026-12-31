# design — SDD-2027-001 PR 门禁流水线（Phase 1）

## 1. 模块职责

| 组件 | 职责 | 边界 |
| --- | --- | --- |
| `.github/workflows/pr-gate.yml` | 定义 PR/push 门禁与手动集成任务 | 只调用现有命令，不改变任何被测行为 |
| `requirements-dev.txt` | 声明测试与 CI 依赖 | 不影响运行时依赖解析（与 `requirements.txt` 分离安装入口） |
| `pytest.ini` / `.coveragerc` | 覆盖率与 marker 口径（**本次不改**） | 门禁参数唯一来源，workflow 不重复追加 `--cov` |

## 2. 改动前后调用链

**改动前**（全人工）：

```
开发者 → 本地 .venv → pytest -q（人工记得跑）→ 人工判断覆盖率 → 直接 push
```

**改动后**：

```
PR 提交
  └─ quality-gate
       ├─ setup-python 3.11 + pip cache
       ├─ pip install -r requirements.txt -r requirements-dev.txt
       ├─ pip check                     ← ① 依赖完整性
       ├─ compileall（8 脚本）           ← ② 语法冒烟（顶替 lint 空位）
       ├─ pytest -q --junitxml --cov-report=xml   ← ③ 单测 + 覆盖率（门禁在 addopts）
       ├─ coverage report --fail-under=95         ← ④ 基线显式断言
       ├─ collect-only 计数 ≥ 56                  ← ⑤ 反作弊守卫
       └─ upload-artifact（junit + coverage.xml）  ← ⑥ 归档，90 天
  └─ integration-smoke（仅 workflow_dispatch）      ← ⑦ 真实链路，手动
```

## 3. 接口契约

### 3.1 门禁退出码契约

| 步骤 | 通过条件 | 失败表现 |
| --- | --- | --- |
| `pip check` | exit 0 | 依赖冲突，构建中断 |
| `compileall` | exit 0 | 语法错误文件路径打印在 stdout |
| `pytest` | 0 failed 且覆盖率 ≥95% | 非 0；`fail-under` 未达成时提示实际值 |
| `coverage report --fail-under=95` | exit 0 | 打印 `Coverage failure: total of X is less than fail-under=95` |
| 收集数守卫 | `count >= 56` | 打印实际计数并 exit 1 |
| 集成冒烟 | exit 0 | 非 0（**含 exit=5**）一律失败 |

### 3.2 依赖契约

- 运行时：`requirements.txt`（**不改**，仍无版本锁定）
- 测试：`requirements-dev.txt`（新增，三类包，版本与 `.venv` 实测一致）
- 不引入 lock 文件（需独立立项，避免本次变更扩散）

## 4. 数据流

无数据库、无消息中间件、无持久化。本次唯一"数据"是流水线产物：

```
pytest 执行 → .coverage（工作区临时）→ coverage.xml（artifacts/）→ upload-artifact（90 天）
pytest 执行 → junit.xml（artifacts/）→ upload-artifact（90 天）
```

`.coverage` 已被 `.gitignore` 命中，不会入库。

## 5. 错误处理策略

| 场景 | 策略 | 理由 |
| --- | --- | --- |
| 依赖安装失败 | 直接失败，不重试 | 重试会掩盖 requirements 无锁导致的解析不稳定 |
| 覆盖率不足 | 失败，打印实际数值 | 禁止调低阈值（AGENTS.md §4 反作弊条款） |
| 收集数低于基线 | 失败 | 直接对应历史上"用例被误删/移出收集范围"风险 |
| 集成环境不可用 | 失败，不 skip | skip 会让退出码变绿，重演"空门禁" |
| 制品上传失败 | `if: always()` 保证仍尝试上传 | 报告归档不应因测试失败而丢失 |

## 6. 兼容性

| 维度 | 结论 |
| --- | --- |
| 对业务代码 | 零影响（workflow 只调用现有命令） |
| 对本地开发 | 零影响（`pytest -q` 行为不变，`requirements-dev.txt` 不被运行时引用） |
| 对既有覆盖率口径 | 不变（`--cov=client_server`、95% 阈值、omit 清单均未触碰） |
| 对 Python 版本 | CI 用 3.11，与本地 3.12 并存；差异登记为 Q3 |
| 对 Docker 构建 | 本变更不涉及；已知 compose 构建必失败属 SDD-2027-002 |

## 7. 风险与回滚

| 风险 | 等级 | 缓解 |
| --- | --- | --- |
| 重型依赖（docling/sentence-transformers）导致 CI 超时 | P2 | pip cache + 目标耗时 ≤10min；超时则拆分为"快速门禁 + 慢速 nightly" |
| `secrets.*` 未配置导致集成任务红 | P3 | 集成任务仅手动触发，不影响 PR |
| Python 3.11 下用例与 3.12 行为差异 | P2 | 首次运行即暴露；若出现需单独立项（Q3） |

**回滚方式**：删除 `.github/workflows/pr-gate.yml` 与 `requirements-dev.txt` 两个文件即可，
不涉及任何已发布状态或数据。`git revert` 单提交即可完成。
