# spec — 20261231-deepseek-adapt

## 1. 元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20261231-deepseek-adapt` |
| 标题 | 将 LLM 配置适配为 DeepSeek，仅调整环境变量映射 |
| 风险等级 | P2（凭据/端点变更，不改代码） |
| 日期 | 2026-12-31 |

## 2. 背景与现状证据

- 【已验证】业务代码不读 `DEEPSEEK_*`，而是读 `OPENAI_API_KEY` / `OPENAI_BASE_URL` 与历史模型变量名：
  - `research_server.py:32` → `Doubao_Seed_16`
  - `client_server.py:24`、`graph.py:18` → `DeepSeek_R1_0528`
  - `translate_api.py:11` → `Doubao_Seed_16_Flash`
- 【已验证】三者均通过 `os.environ[...]` 硬取，缺变量即 `KeyError`
- 【已验证】上一轮 `.env` 为占位值，`OPENAI_BASE_URL=http://127.0.0.1:9/v1` 导致 `Connection error.`
- 【已验证】8080 被 `com.docker` 占用

## 3. 目标

1. 保留用户提供的 `DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL` / `DEEPSEEK_MODEL` 原值
2. 通过 `.env` 变量映射，使现有代码无需修改即可调用 DeepSeek
3. 打通「服务 → MCP → LLM → DeepSeek」链路并可观测
4. 启动阶段无配置类报错

## 4. 范围

### 4.1 范围内

| 对象 | 改动 |
| --- | --- |
| `.env`（git 忽略） | 新增/替换变量值，纯配置映射 |

### 4.2 范围外

- 不修改任何 `.py`（含硬编码模型名、`ENDOFTEXTSTREAM` 协议、端口默认值）
- 不修改 `requirements.txt` / CI / 容器编排
- 不引入配置文件加载逻辑、不加兼容层
- 不提交 `.env`

## 5. 可观察验收条件

| # | 条件 | 判定方式 |
| --- | --- | --- |
| AC-1 | 变量在进程中可正确解析 | 打印掩码后的 key、base_url、模型值 |
| AC-2 | DeepSeek 端点网络可达 | HTTP 探测返回非网络错误 |
| AC-3 | 鉴权被服务端接受 | 错误码不是 401，而是业务错误 |
| AC-4 | 业务代码路径可发起请求 | `ChatOpenAI(...).invoke()` 产生服务端响应 |
| AC-5 | 三服务可同时启动 | 8000 / 8089 / 8501 均 LISTEN |
| AC-6 | 启动日志无配置类报错 | grep `KeyError|ImportError|ModuleNotFound` 为空 |

## 6. 非功能约束

- [x] 不改代码与契约
- [x] 不新增依赖
- [x] 凭据只存在于 `.env`，不入库

## 7. 待确认问题

| # | 问题 | 状态 |
| --- | --- | --- |
| Q-1 | DeepSeek 账户余额是否可用 | **【已验证】不可用**：返回 `402 Insufficient Balance`，需充值或更换 Key |
| Q-2 | DeepSeek 是否满足 `browser-use` 的模型能力要求（工具调用/多模态） | 【未验证】需在余额可用后实测 `web_search` |
