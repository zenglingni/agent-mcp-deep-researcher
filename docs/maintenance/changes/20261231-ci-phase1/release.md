# release — SDD-2027-001 PR 门禁流水线（Phase 1）

## 1. 变更内容

| 文件 | 类型 | 说明 |
| --- | --- | --- |
| `.github/workflows/pr-gate.yml` | 新增 | PR 门禁（6 步）+ 手动集成任务 |
| `requirements-dev.txt` | 新增 | 测试/CI 依赖，3 个精确版本 |
| `docs/maintenance/changes/20261231-ci-phase1/*.md` | 新增 | SDD 6 份文档 |

**无运行时变更**：`requirements.txt`、业务代码、`pytest.ini`、`.coveragerc`、Dockerfile、compose 均未触碰。

## 2. 配置变更项

| 项 | 变更 | 影响 |
| --- | --- | --- |
| CI 平台配置 | 从"无"到"存在 1 个 workflow" | 首次生效需推送到默认分支 |
| 仓库 Secret | 需配置 `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`DeepSeek_R1_0528`、`TAVILY_API_KEY`（**仅集成任务需要**） | PR 门禁不依赖任何 Secret |
| 仓库 Variable | 需配置 `INTEGRATION_API_URL`、`BROWSER_SERVER_URL`（**待确认**） | 仅集成任务使用 |
| 分支保护 | 建议要求 `pr-gate / quality-gate` 必须通过 | 需仓库管理员操作（**非本次可执行**） |
| compose 服务定义 | `browser-server` → `research-server`；删除 `report-server`；各服务改 `env_file` 注入 | 任何引用旧服务名（`browser-server`/`report-server`）的外部脚本需同步；本地 `run_all.sh` 不受影响 |
| 镜像内容 | 4 个 Dockerfile 不再 `COPY .env` | 部署前必须 `cp .env.example .env` 并填写，否则容器内配置缺失 |
| 构建资源 | 3 个镜像各约 3.98GB，合计需求 ≥15GB 可用磁盘 | 磁盘不足时 daemon 会以 `read-only file system` 报错（本次实测宿主剩 126MB 时触发），属环境问题而非代码问题 |

## 3. 部署步骤

1. 合并本变更到 `main`（workflow 在 `main` 上首次生效）。
2. 打开 Actions 页，手动运行一次 `pr-gate`（`workflow_dispatch`），确认 `quality-gate` 全绿。
3. 检查该次运行的 artifacts 是否含 `junit.xml` 与 `coverage.xml`。
4. （可选，需管理员）在分支保护中把 `pr-gate / quality-gate` 设为必需检查。
5. （可选，需 Q7 确认）配置 Secret/Variable 后手动触发 `integration-smoke`。

## 4. 健康检查方式

| 检查 | 命令/入口 | 期望 |
| --- | --- | --- |
| 门禁是否生效 | 新建一个空提交 PR | 自动触发 `pr-gate` |
| 覆盖率门禁是否真正生效 | 临时把 `--cov-fail-under` 调为 101 并推 PR（**不得合并**） | 流水线必须红（验证门禁不是摆设） |
| 收集数守卫是否生效 | 临时 `git rm tests/test_extract_sources.py` 并推 PR（**不得合并**） | ⑤ 步骤失败并打印实际计数 |
| 归档是否可用 | 运行页下载 artifact | 含两个 XML |

## 5. 回滚步骤

```bash
# 方案 A：单提交回滚（推荐）
git revert <本变更提交 SHA>
git push origin main

# 方案 B：直接删除两个新增文件后提交
git rm .github/workflows/pr-gate.yml requirements-dev.txt
git commit -m "revert(ci): 回滚 Phase 1 门禁流水线"
```

回滚影响：PR 门禁消失，回到纯人工执行 `pytest -q`。**不涉及数据、不涉及已发布制品、不涉及密钥**。

## 6. 影响面与观察指标

| 影响面 | 说明 |
| --- | --- |
| 开发者 | 每次 PR 多一次 ≤10 分钟的等待（重型依赖安装为主） |
| 主分支 | `main` 上的 push 也会触发，属预期 |
| 额度 | 每次运行消耗 GitHub Actions 分钟数（私有仓库计费，Q2 待确认） |

| 观察指标 | 目标 | 异常处置 |
| --- | --- | --- |
| 门禁总耗时 | ≤10 min | 超时则拆"快速门禁 + nightly 慢速" |
| 失败率 | 因真实问题失败，而非环境抖动 | 若高频失败，先定位 setup/依赖解析，禁止加 `continue-on-error` |
| 首次运行结果 | 全绿 | 若红，按 tasks.md T15 逐 step 定位，禁止删断言/降阈值 |

## 7. 发布前检查（人工）

- [ ] Q1（平台）已确认
- [ ] Q2（额度/runner）已确认
- [ ] 已确认本次不含任何 Secret 明文
- [ ] 已确认 `requirements.txt` 无改动
- [ ] 首次 `workflow_dispatch` 运行结果已回填 test-plan §4
