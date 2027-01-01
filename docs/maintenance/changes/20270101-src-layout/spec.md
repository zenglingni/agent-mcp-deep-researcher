# spec — 20270101-src-layout

## 1. 变更元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20270101-src-layout` |
| 标题 | 业务源码统一迁入 `src/`，同步启动脚本、容器、测试与质量配置路径 |
| 风险等级 | `P1`（改错即三服务全部无法启动，核心链路中断） |
| 提出人 / 执行人 | 用户 / AI |
| 日期 | 2027-01-01 |
| 关联提交 | `refactor(src): ...` + `docs(maintenance): ...`（见 tasks.md） |

## 2. 背景与现状证据

- 【已验证】8 个业务脚本平铺在仓库根：`client_server.py`、`research_server.py`、`streamlit_app.py`、
  `graph.py`、`search_api.py`、`translate_api.py`、`read_link.py`、`use_browser.py`（`ls` 实测）。
- 【已验证】根目录同时混放 `browser_use/`（vendored）、`tests/`、`docs/`、`assets/`、`output_report/`、
  `docker/`、4 个 `run_*.sh` 与各类缓存目录，源码与工程配置无边界。
- 【已验证】模块间 import 为**扁平绝对导入**，无包前缀：
  `client_server.py:16 from graph import make_graph`；
  `research_server.py:18-20 from read_link import read_link / from search_api import search_by_tavily / from translate_api import translate_text`；
  `research_server.py:17 from browser_use import Agent`。
- 【已验证】运行方式依赖"脚本所在目录即在 `sys.path[0]`"这一隐式行为：
  `run_*.sh` 直接 `python xxx.py`；`docker/Dockerfile.*` 用 `COPY xxx.py .` 平铺到 `/app`。
- 【已验证】测试导入靠路径注入：`tests/test_extract_sources.py:14-16` 用
  `REPO_ROOT = Path(__file__).resolve().parents[1]` + `sys.path.insert` 才能 `import client_server`。
- 【已验证】质量配置写死根路径：`pytest.ini`（`testpaths = tests`、`--cov=client_server`）、
  `.coveragerc`（`omit = graph.py`）、`mypy.ini`（`files = client_server.py`）、
  `.github/workflows/pr-gate.yml`（compile 冒烟 8 个根路径文件、收集数基线 58）。
- 【已验证】当前测试基线：`pytest -q` → **62 passed / 11 deselected / 73 collected**，`client_server.py` 覆盖率 100%。
- 【推测】迁入 `src/` 后唯一新增的隐性依赖是 `browser_use` 的可导入性：`python src/research_server.py`
  会让 `sys.path[0]` 变成 `src/`，仓库根的 `browser_use/` 不再自动可导入。验证方法见 design.md §2。

## 3. 目标

1. 8 个业务脚本全部位于 `src/`，仓库根不再有业务 `.py` 文件（`browser_use/` 除外）。
2. 迁移后 `pytest -q` 结果与迁移前**逐项一致**：62 passed / 11 deselected / 73 collected，覆盖率仍 100%。
3. 迁移后三个服务仍能用仓库内脚本以原命令启动成功（端口 8000/8080/8501 行为不变）。
4. 迁移后 `ruff check .`、`mypy`、`compileall` 三条静态检查仍全部通过。
5. 不产生任何业务逻辑改动：迁移前后 `git diff --stat` 中所有业务 `.py` 均为 100% rename。

## 4. 范围

### 4.1 范围内

| 文件 | 改动性质 |
| --- | --- |
| `src/{client_server,research_server,streamlit_app,graph,search_api,translate_api,read_link,use_browser}.py` | 纯移动（`git mv`），内容零改动 |
| `run_app.sh` / `run_client.sh` / `run_research_server.sh` / `run_all.sh` | 启动路径改为 `src/`，research 脚本补 `PYTHONPATH` |
| `docker/Dockerfile.client` / `Dockerfile.research` / `Dockerfile.streamlit` | `COPY src/ ./` 保持镜像内 `/app` 平铺，`CMD` 不变 |
| `pytest.ini` | 增加 `pythonpath = . src`；覆盖率口径本轮不变 |
| `.coveragerc` | `omit` 中 `graph.py` → `src/graph.py` |
| `mypy.ini` | `files = client_server.py` → `files = src/client_server.py` |
| `.github/workflows/pr-gate.yml` | compile 冒烟路径 → `src`；其余口径不变 |
| `tests/*.py`（6 个） | 仅改路径注入方式，断言零改动 |
| `AGENTS.md` §0/§4 事实基线中的文件路径 | 文档同步（独立 docs 提交） |

### 4.2 范围外（本次明确不做）

- 不改任何业务逻辑、函数签名、提示词、分帧协议、端口、MCP 工具名、环境变量名。
- 不改模块间 import 语句（保持扁平绝对导入，不引入包前缀）。
- 不新增 `pyproject.toml` / `__init__.py` / 可安装包形态。
- 不移动 `browser_use/`（vendored，禁止改动）、`assets/`、`output_report/`、`docker/`、`docs/`。
- 不改 `requirements.txt` / `requirements-dev.txt` 任何版本，不新增依赖。
- 不改 `pytest.ini` 的覆盖率阈值（仍 `--cov=client_server --cov-fail-under=95`）；扩面到全量 `src` 属
  `20270101-test-pyramid` 变更，不在本变更内顺手改。
- 不重建 Docker 镜像做验证（耗时 20~25 分钟且磁盘压力大），容器验证登记为"未验证"，见 test-plan.md §4。
- 不改 `kill_all.sh`（仅含端口号，无路径依赖）。

## 5. 可观察验收条件

| # | 验收条件（可观察） | 判定方式 | 对应用例 ID |
| --- | --- | --- | --- |
| AC-1 | 仓库根无业务 `.py`，`src/` 下 8 个文件齐全 | `ls *.py` 为空（`browser_use/` 除外）；`ls src/*.py` 计 8 | TC-A1 |
| AC-2 | 静态导入冒烟通过 | `.venv/bin/python -m compileall -q src` 输出为空 | TC-A2 |
| AC-3 | 测试结果与迁移前逐项一致 | `pytest -q` → `62 passed, 11 deselected`；`--collect-only` → `73` | TC-A3 |
| AC-4 | 覆盖率不下降且门禁仍生效 | 报告含 `src/client_server.py 100%` 且 `Required test coverage of 95% reached` | TC-A3 |
| AC-5 | 静态检查通过 | `ruff check .` 无输出；`mypy` 输出 `Success` | TC-A4 |
| AC-6 | MCP 服务可按脚本启动并暴露 8 个工具 | `sh run_research_server.sh` 后监听 8000，工具列表 8 项 | TC-A5 |
| AC-7 | API 服务可按脚本启动 | `sh run_client.sh` 后 `curl /openapi.json` 返回 200 | TC-A5 |
| AC-8 | UI 服务可按脚本启动 | `sh run_app.sh` 后 8501 LISTEN | TC-A5 |
| AC-9 | 业务代码零逻辑改动 | `git log --stat -1` 中 8 个 `.py` 显示为 rename，`git diff` 业务行数为 0 | TC-A1 |

## 6. 非功能约束

- [x] 外部契约不变（HTTP 路径、流式分帧、MCP 工具名、环境变量名）
- [x] 不新增第三方依赖
- [x] 配置向后兼容（旧 `.env` 可直接沿用，变量名不变）
- [x] 不引入数据库操作
- [x] 日志不含密钥 / 完整 prompt

## 7. 待确认问题

| # | 问题 | 阻塞了什么 | 需谁确认 |
| --- | --- | --- | --- |
| Q-1 | 是否需要重建 3 个镜像做容器回归验证 | AC 的容器侧证据 | 用户（已确认：本轮不重建，登记未验证） |
| Q-2 | `.github/workflows/pr-gate.yml` 属 AGENTS.md §2.2 禁改项，本次因路径失效必须改 | CI 能否继续绿 | 用户（需求即含 src 迁移，视为隐含授权；已在 release.md 登记） |
