# test-plan — <CHANGE-ID>

> 原则：失败即失败。禁止删除断言、放宽断言、`skip`/`xfail`、移出收集范围、改预期值迎合实现。
> 未实际执行的用例必须登记为"未验证"，不得默认通过。

## 1. 环境前置

| 项 | 要求 | 当前状态 |
| --- | --- | --- |
| Python | 容器 3.11 / 本机 3.12.12（不一致，见 AGENTS.md §8） | 【已验证】 |
| 依赖 | `pip install -r requirements.txt`（未锁版本） | 【待确认】本机 `fastapi` 导入失败、`serpapi`/`patchright` 缺失 |
| 环境变量 | `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`Doubao_Seed_16`、`DeepSeek_R1_0528`、`Doubao_Seed_16_Flash`、`BROWSER_SERVER_URL`、`API_URL`（按需 `SERPAPI_KEY`、`TAVILY_API_KEY`） | 【已验证】`.env` 不存在 |
| 外网 | LLM 端点、Tavily、arXiv、目标网页 | 【待确认】 |
| 测试框架 | pytest 8.3.4 已安装 | 【已验证】 |

## 2. 用例矩阵

| ID | 类型 | 场景 | 前置 | 步骤 / 命令 | 预期 | 结果 |
| --- | --- | --- | --- | --- | --- | --- |
| TC-1 | 单测 | | | `python3 -m pytest -q tests/<file>::<case>` | | 未验证 |
| TC-2 | 静态 | 语法与导入 | 无 | `python3 -m compileall -q client_server.py graph.py research_server.py streamlit_app.py search_api.py translate_api.py read_link.py use_browser.py` | 无输出 | 未验证 |
| TC-3 | 集成 | MCP 工具可注册 | 服务启动 | `sh run_research_server.sh` 后由客户端拉取工具列表 | 返回 8 个工具 | 未验证 |
| TC-4 | 手工 | 端到端报告生成 | 三服务均启动 | Streamlit 输入主题→生成→下载 | 报告流式输出且来源非空 | 未验证 |

> 类型取值范围：`单测` / `集成` / `手工` / `静态` / `回归`。

## 3. 缺陷复现用例（必填）

| 缺陷描述 | 复现用例 ID | 修复前结果（应为失败） | 修复后结果 | 实际输出摘要 |
| --- | --- | --- | --- | --- |
| | TC- | | | |

## 4. 未验证登记

| 项 | 未验证原因 | 解除条件 | 风险影响 |
| --- | --- | --- | --- |
| 端到端启动 | 本机缺 `.env` 与依赖 | 提供可用环境 | 无法排除运行时错误 |

## 5. 覆盖率

- 基线：**无**（仓库当前收集 0 个用例）。
- 本次结论口径：只以"针对性用例是否执行通过"作结论，不以"覆盖率未下降"作结论。
- 若引入覆盖率统计，需先在 `spec.md` 中立项并约定阈值。

## 6. 执行记录

| 时间 | 命令 | 结果 | 输出摘要 |
| --- | --- | --- | --- |
| | `python3 -m pytest --collect-only -q` | 收集 0 项 | `no tests collected` |

## 7. 已知不通过项

| ID | 状态 | 原因 | 是否本次引入 |
| --- | --- | --- | --- |
| | | | |
