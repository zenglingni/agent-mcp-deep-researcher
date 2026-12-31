# design — 20261231-deepseek-adapt

## 1. 是否需要设计

**结构性设计：不适用。** 本次为纯环境变量映射，无模块、接口、数据流变化。

理由：代码读取的是固定变量名，DeepSeek 提供 OpenAI 兼容接口，因此只需在 `.env` 内把
`OPENAI_*` 与历史模型变量指向 DeepSeek，即可完成适配，无需改动任何源码。

## 2. 变量映射（核心内容）

| 代码实际读取 | 映射来源 | 取值 |
| --- | --- | --- |
| `OPENAI_API_KEY` | `DEEPSEEK_API_KEY` | `sk-305...42dc` |
| `OPENAI_BASE_URL` | `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` |
| `Doubao_Seed_16`（research_server） | `DEEPSEEK_MODEL` | `deepseek-chat` |
| `DeepSeek_R1_0528`（client_server / graph） | `DEEPSEEK_MODEL` | `deepseek-chat` |
| `Doubao_Seed_16_Flash`（translate_api） | `DEEPSEEK_MODEL` | `deepseek-chat` |
| 其余历史模型变量 | `DEEPSEEK_MODEL` | `deepseek-chat`（保持可解析，避免 KeyError） |

## 3. 服务地址调整

| 变量 | 原值 | 新值 | 原因 |
| --- | --- | --- | --- |
| `API_URL` | `http://localhost:8080` | `http://localhost:8089` | 8080 被 `com.docker` 占用；`client_server` 以 8089 启动，UI 须指向同端口 |

> 该调整只改配置，未改 `client_server.py` 内的默认端口（8080 仍是代码契约默认值）。

## 4. 错误传播路径（用于定位问题归属）

```
POST /research
  → MultiServerMCPClient.get_tools()   # 8000 MCP，正常
  → create_react_agent → ChatOpenAI    # 读 OPENAI_BASE_URL/KEY
  → DeepSeek /chat/completions         # 返回 402
  → except → yield {"error": "...402 Insufficient Balance...", "sources": []}
```

由此可见：配置若未生效，错误会是 `Connection error`（地址不可达）或 `401`（鉴权失败）；
出现 `402` 说明**配置映射正确、请求已到达 DeepSeek 并通过鉴权**。

## 5. 兼容性与风险

| 风险 | 等级 | 说明 |
| --- | --- | --- |
| `browser-use` 对模型能力有要求（工具调用/视觉） | P1 | `deepseek-chat` 仅验证到 Chat Completions 层，浏览器任务未验证 |
| 账户余额 | P0（阻塞） | 402 导致无法产生真实报告 |
| 凭据以明文出现在对话与 `.env` | P1 | `.env` 已 git 忽略；建议测试后轮换 Key |
