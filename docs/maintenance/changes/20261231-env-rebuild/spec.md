# spec — 20261231-env-rebuild

## 1. 变更元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20261231-env-rebuild` |
| 标题 | 重建隔离开发环境，修复依赖版本撕裂，复测服务可启动性 |
| 风险等级 | P2（不改代码，仅本地环境；不影响远程与其他机器） |
| 提出人 / 执行人 | 你 / AI |
| 日期 | 2026-12-31 |

## 2. 背景与现状证据

- 【已验证】`.env` 缺失，业务代码全部 `os.environ['X']` 硬取 → 缺变量即 `KeyError`
- 【已验证】`fastapi 0.165.0` 声明 `starlette>=1.6.0`，实装 `starlette 0.41.3` → `ImportError: cannot import name 'body_limit'`，`client_server.py` 导入失败
- 【已验证】`serpapi` 未安装 → [search_api.py](../../../search_api.py) 导入失败 → 连锁使 `research_server.py` 无法启动
- 【已验证】`patchright` 未安装 → `browser_use` 导入失败 → `research_server.py` 的 `web_search`/`browse_url` 不可用
- 【已验证】端口 8080 被 `com.docker` 占用；8000/8001/8501 空闲
- 【已验证】`uuid7`、`sentence_transformers` 在 requirements 中但业务代码未引用，缺失不影响启动
- 【推测】版本撕裂成因：`requirements.txt` 无版本锁定 + 全局 miniforge 环境被多次 `pip install` 覆盖

## 3. 目标

1. 建立与全局环境隔离的 `.venv`，按 `requirements.txt` 安装，使 7 个业务模块中**可离线导入的部分全部导入成功**
2. 三个服务进程在本机能绑定端口并进入运行态（不要求外部 API 调用成功）
3. 记录每条结论的实测证据，未验证项显式登记

## 4. 范围

### 4.1 范围内

| 对象 | 改动性质 |
| --- | --- |
| `.venv/`（git 已忽略） | 新建隔离环境 |
| `.env`（git 已忽略） | 由 `.env.example` 派生，占位值 |
| `docs/maintenance/changes/20261231-env-rebuild/` | 本次变更文档 |

### 4.2 范围外

- 不修改 `requirements.txt` 版本（依赖锁定作为独立议题）
- 不修改任何 `.py` 业务代码，含端口号
- 不修改 `docker-compose.yml`、Dockerfile、CI
- 不修改 `browser_use/` 内嵌代码
- 不提交 `.env`、不写入真实密钥

## 5. 可观察验收条件

| # | 验收条件 | 判定方式 | 用例 |
| --- | --- | --- | --- |
| AC-1 | `.venv` 存在且 Python 版本可打印 | `.venv/bin/python -V` | TC-1 |
| AC-2 | `read_link`/`search_api`/`translate_api`/`graph`/`client_server`/`research_server`/`streamlit_app` 均可导入 | 导入脚本全 OK | TC-2 |
| AC-3 | `research_server.py` 能监听 8000 | 进程存活 + `lsof` 显示 LISTEN | TC-3 |
| AC-4 | `client_server` 能监听端口（8080 被 `com.docker` 占用，改用 8089 验证） | 进程存活 + `lsof` | TC-12 |
| AC-5 | `streamlit_app.py` 能监听 8501 | 进程存活 + `lsof` | TC-5 |

## 6. 非功能约束

- [x] 不污染全局 miniforge 环境
- [x] 不新增/升级 `requirements.txt` 中的声明（只按其安装）
- [x] 不修改代码契约（端口、路径、工具名、变量名）
- [x] `.env` 不入版本库

## 7. 待确认问题

| # | 问题 | 阻塞了什么 | 需谁确认 |
| --- | --- | --- | --- |
| Q-1 | 真实 `OPENAI_API_KEY` / `OPENAI_BASE_URL` / 三个模型端点取值 | 外部调用类验证（AC 之外的端到端） | 你 |
| Q-2 | 8080 是否必须由 `com.docker` 长期占用 | 是否可用 8089 临时验证 | 本轮已按"临时用 8089"处理，长期占用情况【待确认】 |
