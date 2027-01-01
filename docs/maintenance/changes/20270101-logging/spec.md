# spec — 20270101-logging

## 1. 变更元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20270101-logging` |
| 标题 | 生产链路 `print`/`pprint` 统一改为 `logging`，杜绝提示词与检索正文落盘 |
| 风险等级 | **P2**（运行时输出行为变化；不改业务逻辑与契约） |
| 提出人 / 执行人 | 用户（P3 项）/ AI 执行 |
| 日期 | 2027-01-01 |
| 关联提交 | 见 `tasks.md` §提交记录 |

## 2. 背景与现状证据

- 【已验证】改造前 6 个生产模块共有 **20 处** `print` / `pprint`：

  | 文件 | 处数 | 典型内容 |
  | --- | --- | --- |
  | `src/research_server.py` | 9 | 完整检索结果、完整 OCR 正文、`agent` 对象 |
  | `src/client_server.py` | 6 | 完整研究提示词、完整抓取资料、报告生成提示词、MCP 工具清单 |
  | `src/search_api.py` | 3 | Tavily 原始响应全文、SerpApi 结果 |
  | `src/read_link.py` | 1 | 待读取 URL |
  | `src/streamlit_app.py` | 1 | 异常对象 |
  | `src/translate_api.py` | 1 | 翻译自测结果 |

- 【已验证】`src/graph.py` 另有 5 处 `print`，但该文件是**未被 `/research` 调用的死代码**（`.coveragerc` 已豁免），本次明确列为范围外。
- 【已验证】这些问题输出全部走 `stdout`，会进入容器日志/日志采集，等于把**用户研究主题 + 全部检索原文**长期落盘。
- 【已验证】改造前**没有任何测试断言业务 `print` 的输出**：`tests/` 中 `capsys` 仅用于 `.github/scripts/*.py` 的 CLI 输出，`stdout` 只出现在 `test_e2e.py` 的 docker 命令里。即"不泄露"从未被保护。
- 【已验证】既有 `test_security.py::test_source_should_not_print_env_values` 只拦"print 里出现 `os.environ`"，覆盖面不足。

## 3. 目标

1. 6 个生产模块中 `print(` / `pprint(` 数量降为 **0**（由静态护栏用例持续守护）。
2. 默认启动级别下，完整提示词/检索正文/OCR 全文**不出现**在 stdout、stderr 与日志记录中。
3. 降级而非删除可观测性：`LOG_LEVEL=DEBUG` 时仍能看到上述内容。
4. INFO 级别保留"调用了哪个工具、参数是什么"这类进度信息。
5. 异常信息默认只记录异常**类型**；完整堆栈仅在 DEBUG 下输出。

## 4. 范围

### 4.1 范围内

| 文件 | 改动性质 |
| --- | --- |
| `src/research_server.py` | 9 处 print → logger（进度 INFO / 内容 DEBUG） |
| `src/client_server.py` | 6 处 print → logger（内容 DEBUG；异常 ERROR+DEBUG 两级） |
| `src/search_api.py` | 1 处 print + 2 处 pprint → logger |
| `src/read_link.py` | 1 处 print → logger.info |
| `src/translate_api.py` | 1 处 pprint → logger |
| `src/streamlit_app.py` | 1 处 print → logger.warning |
| `src/research_server.py`、`src/client_server.py`、`src/search_api.py`、`src/translate_api.py`、`src/streamlit_app.py` | 各自 `if __name__ == "__main__"` 内新增 `logging.basicConfig`（读 `LOG_LEVEL`） |
| `tests/test_security.py` | 新增 S-08a~S-08f 共 6 条用例 |
| `docs/maintenance/changes/20270101-logging/**` | 本变更 6 份文档 |

### 4.2 范围外（本次明确不做）

- **不**改 `src/graph.py` 的 5 处 `print`（死代码，用户明确选择不改）
- **不**新增日志框架/中间件（不引入结构化日志库、不加 request-id 追踪）
- **不**改日志格式约定之外的内容（不接入采集端、不改容器日志驱动）
- **不**修改任何业务逻辑、提示词内容、工具签名、流式分帧
- **不**新增依赖、不改 `requirements.txt`、不改 CI
- **不**改 `if __name__ == "__main__"` 之外任何位置做 `basicConfig`（避免篡夺宿主配置）

## 5. 可观察验收条件

| # | 验收条件（可观察） | 判定方式 | 对应用例 |
| --- | --- | --- | --- |
| AC-1 | `web_search` 的检索正文只回给调用方，不出现于 stdout/stderr | `capsys` | S-08a |
| AC-2 | `/research` 的提示词与抓取正文不出现于 stdout/stderr | `capsys` | S-08b |
| AC-3 | Tavily 原始响应不出现于 stdout | `capsys` | S-08c |
| AC-4 | `LOG_LEVEL=DEBUG` 时仍能看到检索正文 | `caplog(DEBUG)` | S-08d |
| AC-5 | INFO 级别有工具调用进度、且不含正文 | `caplog(INFO)` | S-08e |
| AC-6 | 6 个生产模块源码中 `print(`/`pprint(` 计数为 0 | 静态扫描 | S-08f |
| AC-7 | 默认集合 171 条全绿，覆盖率不低于 96% | `pytest -q` | TC-6 |

## 6. 非功能约束

- [x] 外部契约不变（MCP 工具名/签名、HTTP 路径、流式分帧）
- [x] 不新增第三方依赖（`logging` 为标准库）
- [x] 配置向后兼容：`LOG_LEVEL` 不设置时默认 INFO，旧 `.env` 可照常启动；取值非法时回落 INFO 而非启动失败
- [x] 不引入数据库操作
- [x] 日志不含密钥：默认级别下不打印提示词/正文/异常原文

## 7. 待确认问题

| # | 问题 | 阻塞了什么 | 需谁确认 |
| --- | --- | --- | --- |
| Q-1 | 新增 `LOG_LEVEL` 环境变量是否可接受（默认 INFO，不填无影响） | 已在本次按"用户选择 B"落地；若不允许新增配置，需改为硬编码 INFO | 用户 |
| Q-2 | 生产环境是否需要 INFO 以上的日志采集配置（如 JSON 格式、采集端解析） | 日志格式是否需调整 | 用户 |
| Q-3 | `graph.py` 的 5 处 print 何时治理 | 技术债闭环 | 用户 |
