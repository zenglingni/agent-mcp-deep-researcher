# spec — 20270101-fix-tiktoken-offline

## 1. 变更元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20270101-fix-tiktoken-offline` |
| 标题 | `first_lines` 的 tiktoken 依赖改为可缓存 + 离线降级，消除工具不可用 |
| 风险等级 | **P2**（`get_article_preview` 工具局部不可用/结果长度变化，不影响 `/research` 主链路） |
| 提出人 / 执行人 | 用户（P2 项）/ AI 执行 |
| 日期 | 2027-01-01 |
| 关联提交 | 见 `tasks.md` §提交记录 |

## 2. 背景与现状证据

- 【已验证】现象：`src/research_server.py` 的 `first_lines()` 每次调用都执行 `tiktoken.encoding_for_model('gpt-4')`。
- 【已验证】实测失败：当前离线环境调用 `first_lines` 直接抛

  ```
  requests.exceptions.ConnectTimeout: HTTPSConnectionPool(
      host='openaipublic.blob.core.windows.net', port=443):
      ... /encodings/cl100k_base.tiktoken
  ```

  即 `get_article_preview` 工具在离线/受限网络环境**完全不可用**。
- 【已验证】影响面：`first_lines` 只被 `get_article_first_lines()`（MCP 工具 `get_article_preview`）调用；`/research` 主链路走 Tavily，不依赖它。
- 【已验证】既有单测通过 monkeypatch 替换 `tiktoken.encoding_for_model` 规避了该问题（`tests/test_unit.py` U-04、`tests/test_component.py` C-07b），因此该缺陷从未被测试暴露。
- 【推测】成因：tiktoken 的 BPE 词表不打进 wheel，首次使用时按需下载并写入本地缓存目录；本机缓存目录没有该文件。

## 3. 目标

1. encoder 不可用时，`first_lines` **不得抛异常**，必须返回可用内容（工具保持可用）。
2. encoder 解析（含失败）在**同一进程内只发生一次**，不得每次调用都重试。
3. encoder 可用时行为与改动前**完全一致**（仍按 token 计量 chunk）。
4. 降级必须可观测：打一条 WARNING，明确说明 `chunk_size` 语义已从 token 变为字符。

## 4. 范围

### 4.1 范围内

| 文件 | 改动性质 |
| --- | --- |
| `src/research_server.py` | 新增 `_CharCountEncoder`、`_get_encoder()`（`lru_cache`）；`first_lines` 改为取缓存 encoder |
| `tests/test_unit.py` | 新增 U-07a/b/c 三条用例 |
| `tests/conftest.py` | 新增 autouse fixture `_reset_encoder_cache`（清 `lru_cache`，防用例间串味） |
| `docs/maintenance/changes/20270101-fix-tiktoken-offline/**` | 本变更 6 份文档 |

### 4.2 范围外（本次明确不做）

- **不**给 BPE 词表做离线打包/预置（会引入数据文件资产与体积膨胀，属独立议题）
- **不**限制 tiktoken 内部 HTTP 请求的超时（需侵入第三方库内部，脆弱）
- **不**改 `chunk_size` 的默认值、不改 `RecursiveCharacterTextSplitter` 的切分策略
- **不**改 `get_article_preview` 的工具名、参数与返回类型
- **不**动 `docling` / `browser_use` 的惰性导入（属 `20270101-lazy-import`，已完成）
- **不**新增依赖、不改 `requirements.txt`

## 5. 可观察验收条件

| # | 验收条件（可观察） | 判定方式 | 对应用例 |
| --- | --- | --- | --- |
| AC-1 | `encoding_for_model` 抛异常时，`first_lines` 返回非空且长度小于原文 | 单测 | U-07a |
| AC-2 | 连续两次调用只触发 1 次 `encoding_for_model`，WARNING 恰好 1 条 | 单测（计数 + caplog） | U-07b |
| AC-3 | encoder 可用时不走降级分支 | 单测 | U-07c |
| AC-4 | 默认集合 165 条全绿，覆盖率不低于 96%，`research_server` 仍 100%/100% | `pytest -q` + 门禁 | TC-4 |
| AC-5 | 真实离线环境下工具返回内容而非抛异常 | 手动脚本 | TC-5 |

## 6. 非功能约束

- [x] 外部契约不变（工具名 `get_article_preview`、参数 `article_url`/`chunk_size`、返回 `str`）
- [x] 不新增第三方依赖（`functools` 为标准库）
- [x] 配置向后兼容（不新增环境变量）
- [x] 不引入数据库操作
- [x] 日志不含密钥 / 完整 prompt（降级日志只含异常类型与异常文本）

## 7. 待确认问题

| # | 问题 | 阻塞了什么 | 需谁确认 |
| --- | --- | --- | --- |
| Q-1 | 离线首次调用仍要等约 75 s 网络超时（`tiktoken` 内部请求无超时设置），是否可接受 | 决定是否需要"启动期预热"或"词表离线打包" | 用户 |
| Q-2 | 降级后 `chunk_size` 的语义是字符数，调用方（LLM）是否需要知道 | 影响提示词措辞 | 用户 |
