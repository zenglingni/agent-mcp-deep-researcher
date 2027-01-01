# design — 20270101-code-comments

> 纯注释变更，不涉及接口契约、数据流与部署拓扑的变化。本文件只说明「注释写在哪、写什么、为什么这么切分」。

## 1. 模块职责（改动前后均不变）

| 模块 | 职责 | 本次注释重点 |
| --- | --- | --- |
| `src/research_server.py` | FastMCP SSE 服务，向 LLM 暴露 7 个 MCP 工具；`::` 惰性导入重依赖 | 惰性导入的两层钩子（`_lazy_attr` / `__getattr__`）为何必须成对存在；`_get_encoder` 降级语义 |
| `src/client_server.py` | FastAPI `POST /research`，ReAct agent 采集 + 流式出报告 + 来源抽取 | 流式分帧协议（`ENDOFTEXTSTREAM`）的收发约束；`extract_sources` 的归一化规则 |
| `src/streamlit_app.py` | UI；CSS 注入 + 会话态报告列表 + 流式渲染 | `main()` 的分支骨架；绕过 Streamlit 主题的就地改色为何不建 `config.toml` |
| `src/ui_auth.py` | UI ↔ 托管认证服务适配层 | 错误码映射的「码优先、状态码兜底」策略 |
| `src/read_link.py` | `urllib` 取页 + `HTMLParser` 提纯文本 | `ignore_tags` 与 `current_ignore_tag` 的已知缺陷（AGENTS.md §8-8）现状说明 |
| `src/search_api.py` | Tavily / SerpApi 两个检索后端 | Tavily payload 每个字段的用途；为何 Tavily 是主通道 |
| `src/translate_api.py` | 单函数翻译工具 | 与 `Doubao_Seed_16_Flash` 绑定的关系 |
| `src/graph.py` | LangGraph 五节点流程（**历史死代码**，`/research` 未使用） | 在模块 docstring 显式声明「未被调用」，避免后续维护者误判 |

## 2. 改动前后调用链

无变化。本次只增加注释，调用链与 `spec.md` §2 记录的一致。

## 3. 接口契约

无变化。逐项复核清单：

| 契约 | 位置 | 本次是否触碰 |
| --- | --- | --- |
| `POST /research` 请求体 `{topic, depth, format}` | `client_server.py` `ResearchRequest` | 否（只在其上加 docstring） |
| 流式分帧 `\nENDOFTEXTSTREAM\n{json}` | `client_server.py` 端点末尾 / `streamlit_app.py` `STREAM_MARKER` | 否 |
| 7 个 MCP 工具名 | `research_server.py` `@mcp.tool(name=...)` | 否（由 `test_contract.py` INT-02 锁定） |
| 环境变量名 | 全仓 `os.environ[...]` | 否 |

## 4. 注释写法约定（本变更自定，供后续沿用）

1. **模块 docstring**：首段一句话说职责；随后列「边界（不做什么）」「阅读顺序或关键约束」。
2. **函数 docstring**：以 `"""职责一句话。` 起头；需要时补 `Args:`/`Returns:`/`Raises:`（中文标签，保留英文冒号形式与现有文件一致）；**不复述函数名**。
3. **行内注释**：只写「为什么」，且必须指向可验证的事实（缺陷编号、实测耗时、官方文档、协议约束）。能用代码自解释的地方不写。
4. **缺陷现状**：对 AGENTS.md §8 已登记的技术债，注释里只描述现状并指向登记项，**不在注释里承诺修复**。
5. **禁止**：写成 changelog（"2027-01-01 修改"这种已存在于既有注释里的日期标记保留，新注释不新增日期）；写在代码上方却不描述该行的注释。

## 5. 错误处理策略

无变化；只在既有 `try/except` 上补「为什么这么降级」的说明（如 `read_link` 的两级异常兜底、`research_server._get_encoder` 的失败缓存）。

## 6. 兼容性

- 老客户端 / 老配置：无影响（无行为变化）。
- `browser_use/`：不改。
- 历史注释：**只增不删**。已存在且准确的中文注释（如 `streamlit_app.py` 的配色令牌表、`ui_auth.py` 的错误码表）逐字保留，新增内容与之衔接，不重复表述。

## 7. 风险

| 风险 | 等级 | 缓解 |
| --- | --- | --- |
| 补注释时误删/改动代码行 | P2（若发生则会改行为） | 每文件改完立即 `ruff` + 相关测试；提交前用 `git diff` 逐块确认只有注释行 |
| docstring 里写错事实，反而误导后续维护者 | P3 | 每条事实性描述都对照代码或 `AGENTS.md` 已登记项；不确定的标【推测】或直接不写 |
| 大量文件改动导致 review 困难 | P3 | 按模块拆 6 个提交，每提交单一主题、≤150 行有效变更 |

## 8. 回滚方式

`git revert <单个提交>` 即可，无需数据/配置回滚（纯注释，无运行时副作用）。
