# design — 20270101-fix-tiktoken-offline

## 1. 涉及模块与调用链

| 模块 | 职责 | 本次是否改动 |
| --- | --- | --- |
| `src/research_server.py` | MCP 工具注册；`first_lines` 在此 | **是** |
| `tests/conftest.py` | 统一测试前置 | **是**（新增清缓存 fixture） |
| 其余模块 | — | 否 |

改动前：

```
get_article_preview(article_url, chunk_size)
  → get_article_content_str()          # docling OCR
  → first_lines(text, chunk_size)
       → tiktoken.encoding_for_model('gpt-4')   ← 每次调用都执行；首次联网下载 BPE
       → RecursiveCharacterTextSplitter(...).split_text(text)[0]
```

改动后：

```
get_article_preview(...)
  → get_article_content_str()
  → first_lines(...)
       → _get_encoder()                          ← lru_cache(maxsize=1)
             ├─ 成功：tiktoken 的真实 Encoding
             └─ 异常：WARNING + _CharCountEncoder（1 字符 = 1 token）
       → 其余不变
```

## 2. 接口契约

| 契约项 | 现状 | 本次 | 说明 |
| --- | --- | --- | --- |
| MCP 工具 `get_article_preview` | `(article_url, chunk_size=1000) -> str` | 不变 | 未触碰装饰器与签名 |
| `first_lines(text, chunk_size=1000) -> str` | 返回首段字符串 | 不变 | 签名与返回类型均未变 |
| `chunk_size` 语义 | token 数 | **在线不变；离线退化为字符数** | 唯一的行为变化，已由 WARNING 提示 |
| 环境变量 | 不涉及 | 不变 | 未新增 |

### 2.1 新增函数契约

| 名称 | 输入 | 输出 | 异常 |
| --- | --- | --- | --- |
| `_CharCountEncoder.encode(text)` | `str` | `range(len(text))` | 无 |
| `_get_encoder()`（被 `lru_cache` 装饰） | 无 | tiktoken `Encoding` 或 `_CharCountEncoder` | **不抛**（内部捕获并降级） |

**为什么返回 `range` 而不是真实 token 列表**：调用点只用 `len(encoder.encode(x))`，
构造等长整数列表纯属浪费内存与 GC 时间；`range` 支持 `len()` 且 O(1)。

## 3. 数据流

```
文章全文 → OCR → first_lines
                     ├─ 在线：token 计数切分 → 前 chunk_size 个 token
                     └─ 离线：字符计数切分 → 前 chunk_size 个字符（更短）
```

中间态：encoder 对象驻留进程内存（`lru_cache`），不落盘、不跨进程共享。

## 4. 错误处理策略

| 场景 | 现状行为 | 本次行为 | 用户可见表现 |
| --- | --- | --- | --- |
| tiktoken 联网失败 | `ConnectTimeout` 冒泡到 MCP 层，工具调用失败 | 捕获任意 `Exception` → WARNING + 字符降级 | 工具仍返回内容；服务日志出现 1 条 WARNING |
| 连续多次调用 | 每次都重新尝试联网（每次都卡超时） | 只尝试 1 次（失败结果也被缓存） | 首次慢，之后立即返回 |
| BPE 文件损坏 / 证书错误 | 同上 | 同上（`except Exception` 覆盖） | 同上 |

> 用宽泛的 `except Exception` 是刻意的：这里的目标是"任何导致 encoder 不可用的原因都
> 不应让工具整体不可用"。捕获范围已在此说明，不属于掩盖缺陷。

## 5. 方案与取舍

- **主方案（已采用）**：`lru_cache` + 失败降级为字符计量 encoder。
  - 优点：在线语义零变化；离线可用；失败只付一次代价；改动集中在 1 个函数 + 2 个小工具函数。
  - 代价：离线时预览长度与 `chunk_size` 语义不一致（已告警）。
- **备选方案（未采用）**：彻底去掉 tiktoken，`length_function` 直接改 `len`。
  - 优点：最简单、完全确定、可去掉一条依赖链。
  - 未采用原因：**在线环境的行为也会改变**（同样字符数下预览明显变短），
    属于对所有用户生效的行为变更，比"仅降级时变化"风险更大。
- **取舍理由**：主方案把行为变化限制在"本来就会直接失败的场景"，
  对正常在线运行零影响，符合存量维护的最小改动原则。

## 6. 兼容性与风险

| 风险 | 等级 | 触发条件 | 缓解措施 |
| --- | --- | --- | --- |
| 离线首次调用仍要等约 75 s 网络超时 | **P2** | 离线且进程首次调用该工具 | 已实测确认；进程内只付一次；登记为 `spec.md` Q-1，建议后续做启动预热或词表离线打包 |
| 降级后预览比预期短 | P3 | 离线环境 | WARNING 明示语义变化；预览本身是"快速取样"，短一些不影响主流程 |
| `lru_cache` 导致用例间串味 | P2 | 多个用例 monkeypatch encoder | conftest 新增 autouse fixture，每例前后 `cache_clear()` |
| 宽泛 `except Exception` 掩盖真实编码错误 | P3 | 正常在线但 tiktoken 内部 bug | WARNING 中带异常类型与文本，可见可查 |

## 7. 回滚方式

- 代码回滚：`git revert <本次提交>`（提交只含 1 个业务函数 + 测试 + 文档，可独立回滚）
- 配置回滚：无
- 数据回滚：无（无持久层）
- 回滚验证：`pytest -q` 应回到 162 passed / 96.15%（本变更前基线）

## 8. 验证策略

| 层次 | 方式 | 是否本机可执行 |
| --- | --- | --- |
| 静态 | `compileall -q src`、`ruff check .` | 是 |
| 单测 | `pytest -q tests/test_unit.py -k first_lines --no-cov` | 是 |
| 回归 | `pytest -q`（165 条）+ 覆盖率门禁 | 是 |
| 真实离线降级 | 不 mock，直接调 `first_lines` 观察 WARNING 与返回 | 是（实测 75.17 s，返回 1000 字符） |
| 真实在线语义 | 需能下载 BPE 的网络 | **未验证**（当前离线） |
