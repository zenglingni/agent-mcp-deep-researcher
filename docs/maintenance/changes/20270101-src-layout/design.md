# design — 20270101-src-layout

## 1. 涉及模块与调用链

| 模块 | 职责 | 本次是否改动 |
| --- | --- | --- |
| `src/client_server.py` | `POST /research`、ReAct agent、报告流式生成 | 仅移动 |
| `src/research_server.py` | MCP 8 个工具注册 | 仅移动 |
| `src/streamlit_app.py` | UI、流式解析 | 仅移动 |
| `src/graph.py` | 死代码 LangGraph 流程 | 仅移动 |
| `src/search_api.py` / `src/translate_api.py` / `src/read_link.py` | 工具实现 | 仅移动 |
| `src/use_browser.py` | browser-use 演示脚本（非服务） | 仅移动 |
| `browser_use/` | vendored 第三方 | **否**（留在仓库根） |

改动前调用链（进程启动视角）：

```
sh run_client.sh          -> python client_server.py          # sys.path[0] = 仓库根
sh run_research_server.sh -> python research_server.py        # sys.path[0] = 仓库根
                             ├─ import read_link / search_api / translate_api   (同目录)
                             └─ import browser_use                              (仓库根子目录)
streamlit run streamlit_app.py
docker: COPY xxx.py .      -> /app/xxx.py  + /app/browser_use/  CMD python xxx.py
```

改动后调用链：

```
sh run_client.sh          -> python src/client_server.py       # sys.path[0] = src
sh run_research_server.sh -> PYTHONPATH=<repo> python src/research_server.py
                             ├─ import read_link / search_api / translate_api   (sys.path[0]=src)
                             └─ import browser_use                              (需仓库根在 PYTHONPATH)
streamlit run src/streamlit_app.py
docker: COPY src/ ./       -> /app/xxx.py  + COPY browser_use/ ./browser_use/  CMD python xxx.py
```

## 2. 关键设计决策

### D1 采用扁平模块根 `src/`，不建包（已与用户确认）

- 保持 8 个文件平铺，模块间 `from graph import ...` 等 import **一字不改**。
- 理由：建包需改全部 import + Docker `CMD` + 新增 `pyproject.toml`，属 AGENTS.md 禁改的构建/依赖变更，
  且会引入新的安装步骤；扁平方案把改动面压到"路径字符串"级别，回滚只需 `git revert`。

### D2 `sys.path` 解析（迁移后必须成立的三条）

| 场景 | `sys.path[0]` | 结论 |
| --- | --- | --- |
| `python src/xxx.py` | `src/` | 同目录模块互相 import 成立 |
| `import browser_use` | 需仓库根 | 本机脚本显式 `PYTHONPATH=<repo>`；容器内 `WORKDIR /app` 且 `browser_use/` 拷到 `/app/browser_use`，天然成立 |
| `pytest` | 由 `pythonpath` ini 注入 | 设 `pythonpath = . src`，同时满足"测试导入 src 模块"与"测试导入 browser_use" |

### D3 容器内布局保持不变

`COPY xxx.py .` → `COPY src/ ./`：8 个文件仍落在 `/app` 根，`CMD ["python", "xxx.py"]` 与
`WORKDIR /app` 均不变，因此**镜像运行时行为零变化**（仅构建上下文来源变化）。
`Dockerfile.research` 额外 `COPY browser_use/ ./browser_use/` 保持不变。

### D4 覆盖率口径本轮不动

`--cov=client_server` 在 `pythonpath = . src` 下仍可解析到 `src/client_server.py`（coverage 按模块名查找）。
本轮保持 `--cov-fail-under=95` 不变，避免"迁移提交里顺手降低/放宽门禁"违反 AGENTS.md §4。
扩面到 `--cov=src` 与分层阈值在 `20270101-test-pyramid` 中做。

## 3. 接口契约

| 契约项 | 现状 | 本次 | 说明 |
| --- | --- | --- | --- |
| `POST /research` 请求体 | `{topic, depth, format}` | 不变 | |
| `/research` 响应 | `text/plain` 流，末尾 `\nENDOFTEXTSTREAM\n{json}` | 不变 | |
| MCP 工具名 | 8 个 | 不变 | |
| 环境变量 | `.env.example` 全集 | 不变 | |
| 启动命令 | `sh run_*.sh`、`streamlit run streamlit_app.py` | **变更** | 脚本内部路径改变；对外命令名不变 |
| 容器内文件布局 | `/app/*.py` + `/app/browser_use/` | 不变 | |
| 新增环境变量 `PYTHONPATH` | 无 | **仅 research 启动脚本内注入** | 不写进 `.env`，不新增必填项 |

## 4. 错误处理策略

| 场景 | 现状行为 | 本次行为 |
| --- | --- | --- |
| 从仓库根执行 `python research_server.py` | 可用 | 文件不存在 → `python: can't open file`，属预期（文档已改为 `sh run_research_server.sh`） |
| 脚本在任意 cwd 执行 | 依赖 cwd | 脚本内 `cd` 到仓库根，cwd 无关 |
| `browser_use` 不可导入 | — | 立即 `ModuleNotFoundError: browser_use`，错误信息明确 |

## 5. 方案与取舍

- **主方案**：`git mv` 8 文件 → `src/`；4 个启动脚本改为按脚本自身目录定位仓库根；3 个 Dockerfile 改 COPY 源；
  4 个质量配置改路径；测试改 `sys.path` 注入。
- **备选方案**：建 `src/deep_research/` 包 + `pyproject.toml` 可安装（用户未选：需改全部 import、Docker CMD、新增构建配置）。
- **备选方案 2**：仅在仓库根加 `src/` 软链接（不可行：Windows/git 语义不一致，且不满足"源码集中"）。

## 6. 兼容性与风险

| 风险 | 等级 | 触发条件 | 缓解措施 |
| --- | --- | --- | --- |
| 迁移后 research 服务启动即 ImportError | P1 | `browser_use` 不在 `sys.path` | 脚本内注入 `PYTHONPATH=<repo>`；AC-6 实测启动 |
| 覆盖率门禁因模块名解析失败而误判 | P1 | `--cov=client_server` 找不到模块 | AC-4 实测报告含 `src/client_server.py` |
| CI compile 冒烟仍指向根路径导致红 | P1 | yml 未同步 | AC-5 + 本地复跑同命令 |
| 镜像构建失效 | P1 | Dockerfile COPY 源路径错 | 本轮不重建，登记未验证；文件 diff 人工核对 |
| 收集数守卫（基线 58）与实际收集数不符 | P2 | 用例数变化 | 本轮用例数不变（73），守卫阈值不动 |

## 7. 回滚方式

- 代码回滚：`git revert <refactor(src) 提交>`（纯路径迁移，无数据副作用）。
- 配置回滚：随同一提交回滚，`run_*.sh` / Dockerfile / pytest.ini / .coveragerc / mypy.ini / CI 一并恢复。
- 数据回滚：无（本系统无持久层）。

## 8. 验证策略

| 层次 | 方式 | 是否可在本机执行 |
| --- | --- | --- |
| 静态 | `compileall -q src`、`ruff check .`、`mypy` | 是 |
| 单测 | `.venv/bin/python -m pytest -q` | 是 |
| 启动 | `sh run_research_server.sh` / `run_client.sh` / `run_app.sh` + 端口探活 | 是 |
| 容器 | `docker compose build` + `-m e2e` | 否（本轮不重建，登记未验证） |
