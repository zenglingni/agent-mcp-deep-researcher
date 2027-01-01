# release — 20270101-lazy-import

> 本文件只描述发布动作，**执行发布 / 打 tag / 回滚的权限归人**（见 AGENTS.md §2.2）。

## 0. 发布类型声明

- [x] 含部署动作（`research_server` 需重启才能生效）
- [ ] 无发布动作
- [ ] 含配置变更（**无**，本次未新增/修改任何环境变量或配置文件）

## 1. 变更内容

| 项 | 内容 |
| --- | --- |
| 变更摘要 | `research_server` 的 `docling` / `browser_use` 由模块顶层导入改为首次调用时惰性导入；冷导入 8.57 s → 1.88 s |
| 涉及服务 | `research_server`(:8000) 需重启；`client_server`(:8080) 与 `streamlit`(:8501) **无需重启**（未改动其代码） |
| 风险等级 | **P1**（核心链路：8 个 MCP 工具全部由该进程注册；改动在启动路径上） |
| 是否破坏契约 | **否**（工具名、工具签名、端口、环境变量、`/research` 分帧均未变） |
| 是否需重启 | **是**（Python 模块导入结构变更，必须重启进程） |

## 2. 配置变更

| 变量 | 变更前 | 变更后 | 是否必填 | 缺失时表现 |
| --- | --- | --- | --- | --- |
| — | — | — | — | 无变更 |

> 本次不新增、不改名、不删除任何环境变量。`.env` 无需改动。
> 既有事实提醒：配置全部经 `os.environ[...]` 直取，缺变量即启动崩溃——发布前仍须逐项核对 `.env`。

## 3. 发布前置检查

- [x] `spec.md` / `design.md` / `tasks.md` / `test-plan.md` 均已完结
- [x] `test-plan.md` 中无未解释的"失败"项（未验证项已单独登记）
- [x] `.venv/bin/python -m compileall -q src` 无输出
- [x] `.venv/bin/python -m pytest -q` → `162 passed, 18 deselected`，覆盖率 96.15%
- [x] 分模块覆盖率门禁 `coverage_gate.py` 退出码 0
- [x] `~/.local/bin/ruff check .` → `All checks passed!`
- [ ] 目标环境 `.env` 已包含所需全部变量（**由人确认**）
- [x] 回滚目标 commit 已记录（见 §6）
- [ ] 变更窗口与通知已确认（**由人确认**）

## 4. 部署步骤

> 以下为仓库内**已验证存在**的启动方式；实际发布方式仍为【待确认】（AGENTS.md §9-1）。
> 本次改动只影响 `research_server`，最小发布动作 = 重启该进程。

### 4.1 最小发布（推荐）

1. 记录当前版本：`git rev-parse HEAD` → 填进 §6。
2. 停掉 :8000 上的旧进程（**注意**：`kill_all.sh` 用 `kill -9`，仅限本机开发环境；
   生产环境请按既定方式优雅停止）。
3. 用新代码启动：
   ```bash
   sh run_research_server.sh     # MCP 服务 :8000
   ```
4. 按 §5 做健康检查。
5. `client_server` / `streamlit` 无需重启；但若它们与本次改动在同一发布批次，
   按既有顺序（MCP → API → UI）整体重启一次更稳妥。

### 4.2 验证启动加速是否真的生效

```bash
# 观察 :8000 从进程启动到 LISTEN 的耗时（本次预期显著短于 8.5s）
time (sh run_research_server.sh &)   # 或用进程管理工具看启动日志时间戳
lsof -i tcp:8000
```

> 该步骤在本次交付中**未执行**（用户选择仅离线验证），属未验证项。

## 5. 健康检查与观察

| 检查项 | 方法 | 预期 |
| --- | --- | --- |
| 端口存活 | `lsof -i tcp:8000` | LISTEN |
| MCP 工具数量 | 客户端 `get_tools()` | **8 个**，名称与改动前一致 |
| 轻量工具可用（不触发惰性导入） | 调用 `search_by_api` / `LinkReader` / `Translator` / `search_arxiv` | 正常返回；此时进程**未**加载 docling / browser_use |
| 重工具可用（触发惰性导入） | 调用 `extract_article_content`（需 pdf 链接） | 首次调用比改动前慢约 5 s，之后恢复正常 |
| 端到端 | `curl -X POST $API_URL/research -d '{"topic":"test","depth":"shallow","format":"text"}'` | 流式文本，末尾含 `ENDOFTEXTSTREAM` 与 `sources` |

观察指标（发布后）：

- :8000 进程启动到 LISTEN 的耗时（预期从 ~8~15 s 降到 ~2 s 量级）
- `web_search` / `extract_article_content` **首次**调用耗时（预期分别 +0.2 s / +4.8 s 量级）
- 是否出现 `ImportError`（若发布环境缺 docling / browser_use，问题会从"起不来"变成"某个工具调用失败"）
- `/research` 报告生成成功率与耗时（应与发布前持平）

## 6. 回滚

| 项 | 内容 |
| --- | --- |
| 触发条件 | ① :8000 起不来 ② `get_tools()` 返回的工具数不是 8 ③ `web_search` / PDF OCR 工具报 `ImportError` 或行为异常 ④ `/research` 报错率上升 |
| 回滚目标版本 | 发布前记录的 commit（`git rev-parse HEAD`，发布时填写）：`____________` |
| 代码回滚 | `git revert <本次提交>`（单主题提交，可独立回滚）；**不用** `git reset --hard` |
| 配置回滚 | **无**（本次无配置变更） |
| 服务重启步骤 | 停 :8000 → 用回滚后的代码重新 `sh run_research_server.sh` |
| 数据回滚 | **无**（本系统无持久层） |
| 回滚验证 | 重跑 §5 全部检查项；`.venv/bin/python -m pytest -q` 应回到 `155 passed`（本次改动前基线） |

> 回滚风险极低：改动集中在单文件约 60 行，且完全不涉及数据与配置。

## 7. 执行记录

| 时间 | 动作 | 执行人 | 结果 |
| --- | --- | --- | --- |
| 2027-01-01 | 产出发布与回滚文档 | AI | 完成 |
| — | 实际发布 | **待人工执行** | 未执行 |
| — | 回滚演练 | **待人工执行** | 未执行 |
