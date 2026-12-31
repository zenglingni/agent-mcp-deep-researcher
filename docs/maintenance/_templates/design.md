# design — <CHANGE-ID>

> 纯文档/注释类变更可写"不适用"并说明理由，但不得留空。

## 1. 涉及模块与调用链

| 模块 | 职责 | 本次是否改动 |
| --- | --- | --- |
| `streamlit_app.py` | UI、流式解析、会话内报告存储 | |
| `client_server.py` | `POST /research`、ReAct agent、报告流式生成 | |
| `research_server.py` | MCP 工具注册（web_search / browse_url / search_arxiv / search_by_api / LinkReader / Translator / extract_article_content / get_article_preview） | |
| `graph.py` | LangGraph 四段式流程（当前未被 `/research` 调用） | |
| `search_api.py` | Tavily / SerpApi 封装 | |
| `read_link.py` | urllib 取页 + 纯文本抽取 | |
| `translate_api.py` | 翻译工具 | |
| `browser_use/` | vendored 第三方，**禁止改动** | 否 |

改动前调用链：
```
<画出实际路径，标注改动点>
```

改动后调用链：
```
<同上>
```

## 2. 接口契约

> 逐项声明"不变 / 变更"。变更即为破坏性风险，需在 §6 给出兼容方案。

| 契约项 | 现状 | 本次 | 说明 |
| --- | --- | --- | --- |
| `POST /research` 请求体 | `{topic, depth, format}` | 不变 | |
| `/research` 响应 | `text/plain` 流，末尾 `\nENDOFTEXTSTREAM\n{json}` | 不变 | |
| 异常分支响应 | 直接 yield `{"error":..,"sources":[]}` | | 与正常分支分界不一致，改动需评估客户端解析 |
| MCP 工具名 | 8 个，见上表 | 不变 | |
| 环境变量 | 见 `.env.example` | 不变 | |

### 2.1 函数级契约（仅列改动函数）

| 函数 | 输入 | 输出 | 异常 |
| --- | --- | --- | --- |
| | | | |

## 3. 数据流

```
输入 → 处理 → 输出
```

中间态（是否落盘 / 是否留内存）：
- 报告产物：当前仅存 Streamlit `session_state`，不落盘；`output_report/` 为历史样例，非运行时输出目录。

## 4. 错误处理策略

| 场景 | 现状行为 | 本次行为 | 用户可见表现 |
| --- | --- | --- | --- |
| 缺 `.env` 变量 | `KeyError`，进程启动即失败 | | |
| 外部搜索/LLM 超时 | | | |
| LLM 返回非 JSON（`web_search` 解析） | 走 `except`，回传原始 result 字符串 | | |

## 5. 方案与取舍

- **主方案**：
- **备选方案**：
- **取舍理由**（为什么主方案改动面更小 / 更可回滚）：

## 6. 兼容性与风险

| 风险 | 等级 | 触发条件 | 缓解措施 |
| --- | --- | --- | --- |
| | P? | | |

## 7. 回滚方式

- 代码回滚：`git revert <commit>`（单一主题提交，可独立回滚）
- 配置回滚：
- 数据回滚：无（本系统无持久层）；如有新增请写明

## 8. 验证策略

| 层次 | 方式 | 是否可在本机执行 |
| --- | --- | --- |
| 静态 | `python3 -m compileall -q <files>` | 是 |
| 单测 | `python3 -m pytest -q` | 是（需先补用例） |
| 集成 | `python3 -m pytest -q -m integration` | 需外部凭据 |
| 端到端 | `sh run_all.sh` + UI 手工验证 | 【待确认】当前 `.env`/依赖缺失 |
