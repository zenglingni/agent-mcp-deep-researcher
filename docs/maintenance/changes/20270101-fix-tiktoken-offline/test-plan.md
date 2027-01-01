# test-plan — 20270101-fix-tiktoken-offline

## 1. 环境前置

| 项 | 要求 | 当前状态 |
| --- | --- | --- |
| Python | `.venv/bin/python`（3.12.12） | 【已验证】 |
| 外网 | 默认集合完全离线；本变更的用例全部 mock `encoding_for_model` | 【已验证】 |
| tiktoken 本地缓存 | **无** `cl100k_base.tiktoken`（故真实调用会联网超时） | 【已验证】 |

## 2. 用例矩阵

| ID | 类型 | 场景 | 命令 | 预期 | 结果 |
| --- | --- | --- | --- | --- | --- |
| TC-1（U-07a） | 单测 | encoder 抛异常时降级返回内容 | `pytest -q tests/test_unit.py -k first_lines --no-cov` | 返回非空且短于原文 | **通过** |
| TC-2（U-07b） | 单测 | 连续两次调用只尝试 1 次，WARNING 恰好 1 条 | 同上 | `calls==1`、`warnings==1` | **通过** |
| TC-3（U-07c） | 单测 | encoder 可用时不走降级 | 同上 | 替身 encoder 被调用 | **通过** |
| TC-4 | 回归 | 默认集合全绿 + 覆盖率 | `pytest -q` + `coverage_gate.py` | 165 passed / ≥96% | **通过**（96.25%） |
| TC-5 | 手工 | 真实离线降级（不 mock） | 见 §6 脚本 | 返回内容 + 1 条 WARNING | **通过**（1000 字符 / 75.17 s） |
| TC-6 | 静态 | 编译与 lint | `compileall -q src`；`ruff check .` | 无输出 / 通过 | **通过** |
| TC-7 | 手工 | 真实**在线**按 token 计量 | 需可下载 BPE 的网络 | `chunk_size` 按 token 生效 | **未验证** |
| TC-8 | 集成 | 真实 `get_article_preview` 工具（含 docling OCR） | 需凭据 + arxiv PDF | 返回首段 | **未验证** |

## 3. 缺陷复现与红→绿

| 用例 | 改造前（红）实际输出 | 改造后（绿）实际输出 |
| --- | --- | --- |
| U-07a | `ConnectionError: offline: 无法下载 cl100k_base.tiktoken` | `1 passed` |
| U-07b | `ConnectionError: offline` | `1 passed` |
| U-07c | 通过（本来就走真实分支） | 通过 |
| 合计 | `2 failed, 3 passed, 50 deselected in 1.61s` | `5 passed, 50 deselected in 1.15s` |

真实缺陷复现（不 mock，改造前）：

```
File "src/research_server.py", line 211, in first_lines
    encoder = tiktoken.encoding_for_model('gpt-4')
requests.exceptions.ConnectTimeout: HTTPSConnectionPool(
    host='openaipublic.blob.core.windows.net', port=443) ...
```

## 4. 未验证登记

| 项 | 未验证原因 | 解除条件 | 风险影响 |
| --- | --- | --- | --- |
| 真实在线 token 计量（TC-7） | 当前离线，无法下载 BPE | 可联网环境 | 在线语义可能被误改而不自知（U-07c 已用替身覆盖分支，但未覆盖真实 tiktoken 行为） |
| 真实 `get_article_preview`（TC-8） | 需凭据与真实 PDF | 集成环境 | 未验证 docling + 降级 encoder 的组合路径 |

## 5. 覆盖率

- 改造前：整体 96.15%（414 语句），`research_server` 126 语句 / 14 分支 100%/100%。
- 改造后：整体 **96.25%**（427 语句），`research_server` **139 语句 / 14 分支 100%/100%**。
- 新增函数 `_get_encoder` 的两条分支（成功 / 异常）分别由 U-07c 与 U-07a/b 覆盖；
  `_CharCountEncoder.encode` 由 U-07a 覆盖。

## 6. 执行记录

| 时间 | 命令 | 结果 | 输出摘要 |
| --- | --- | --- | --- |
| 2027-01-01 | 手动调 `first_lines`（改造前） | 失败 | `ConnectTimeout`（见 §3） |
| 2027-01-01 | `pytest -q tests/test_unit.py -k first_lines --no-cov` | 红 | `2 failed, 3 passed` |
| 2027-01-01 | `compileall -q src` | 通过 | — |
| 2027-01-01 | `pytest -q tests/test_unit.py -k first_lines --no-cov` | 绿 | `5 passed, 50 deselected in 1.15s` |
| 2027-01-01 | `pytest -q` | 通过 | `165 passed, 18 deselected in 34.24s`，TOTAL 96.25% |
| 2027-01-01 | `coverage_gate.py` | 通过 | 两模块 `[OK]` |
| 2027-01-01 | `ruff check .` | 通过 | `All checks passed!` |
| 2027-01-01 | 真实离线手动验证（不 mock） | 通过 | `WARNING ... 已降级为按字符计量`；`返回 1000 字符，耗时 75.17s` |

## 7. 已知不通过项

| ID | 状态 | 原因 | 是否本次引入 |
| --- | --- | --- | --- |
| — | 无 | 未引入失败用例；未验证项见 §4 | — |
