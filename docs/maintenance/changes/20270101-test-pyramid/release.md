# release — 20270101-test-pyramid

## 0. 发布类型声明

- [ ] 含部署动作
- [x] 无发布动作（原因：仅测试代码 + 质量门禁配置 + 文档；业务运行时零改动）
- [x] 含配置变更（`pytest.ini` / `.coveragerc` / `.github/scripts/coverage_gate.py` / `pr-gate.yml`）

## 1. 变更内容

| 项 | 内容 |
| --- | --- |
| 变更摘要 | 建立 8 层测试体系；覆盖率统计扩到 `src` 并分模块设阈值；CI 增加分层覆盖率门禁 |
| 涉及服务 | 无（不影响 8000/8080/8501 运行时） |
| 风险等级 | `P2` |
| 是否破坏契约 | 否（业务 HTTP / MCP / 环境变量全部不变） |
| 是否需重启 | 否 |

## 2. 配置变更

| 变量 | 变更前 | 变更后 | 是否必填 | 缺失时表现 |
| --- | --- | --- | --- | --- |
| — | 无运行时配置变更 | — | — | — |

工程侧配置（非运行时）：

| 文件 | 变更前 | 变更后 |
| --- | --- | --- |
| `pytest.ini` | `-m "not integration"`；`--cov=client_server --cov-fail-under=95` | `-m "not integration and not e2e and not performance"`；`--cov=src --cov-fail-under=80`；注册 8 个 marker；`pythonpath = . src` |
| `.coveragerc` | omit `graph.py` | omit `src/graph.py`、`src/use_browser.py` |
| `pr-gate.yml` | 仅 `coverage report --fail-under=95` | 追加 `coverage_gate.py` 分模块校验；收集数基线更新 |

## 3. 发布前置检查

- [x] `spec.md` / `design.md` / `tasks.md` / `test-plan.md` 已完结
- [ ] 默认集合全绿且 0 skipped
- [ ] 整体覆盖率 ≥80%，核心模块达标
- [ ] 收集数 ≥ 迁移前 73
- [ ] 未执行层已登记 §7 未验证

## 4. 部署步骤

无部署动作。开发者与 CI 侧动作：

```bash
# 开发者：拉取后无需改动环境（无新依赖）
.venv/bin/python -m pytest -q                     # 默认集合
.venv/bin/python -m pytest -q -m integration --no-cov   # 需真实服务时
```

CI：随 `pr-gate.yml` 自动生效，无需人工步骤。

## 5. 健康检查与观察

| 检查项 | 方法 | 预期 |
| --- | --- | --- |
| 门禁有效性 | 故意改坏一个断言，观察 CI 是否红 | 必须红（防止"门禁空转"） |
| 覆盖率趋势 | 观察 CI 日志中 TOTAL 与分模块数值 | 不下降；跌破阈值即阻断 |
| 执行时长 | 观察 `pytest -q` 耗时 | ≤120s |
| flaky | 连续 3 次执行默认集合 | 结果一致 |

## 6. 回滚

| 项 | 内容 |
| --- | --- |
| 触发条件 | 默认集合在 CI 稳定红且短期无法修复；门禁误杀阻塞合并 |
| 回滚目标版本 | 迁移前测试基线（73 收集 / 62 passed） |
| 代码回滚 | `git revert` 提交 3（门禁配置）可单独恢复旧口径；测试文件回滚按提交 1/2 分别 revert |
| 配置回滚 | `pytest.ini` 单行回退至 `--cov=client_server --cov-fail-under=95` |
| 数据回滚 | 无 |

## 7. 执行记录

| 时间 | 动作 | 执行人 | 结果 |
| --- | --- | --- | --- |
| | | | |
