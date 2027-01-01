# design — 20270101-logging

## 1. 涉及模块与调用链

| 模块 | 职责 | 本次是否改动 |
| --- | --- | --- |
| `research_server.py` | MCP 工具注册（8 个工具） | **是**（9 处输出） |
| `client_server.py` | `POST /research`、ReAct agent、流式报告 | **是**（6 处输出） |
| `search_api.py` | Tavily / SerpApi 封装 | **是**（3 处输出） |
| `read_link.py` | urllib 取页 + 纯文本抽取 | **是**（1 处输出） |
| `translate_api.py` | 翻译工具 | **是**（1 处输出） |
| `streamlit_app.py` | UI | **是**（1 处输出） |
| `graph.py` | 死代码，未被 `/research` 调用 | **否**（范围外） |

调用链未变化，只把"输出的落点"从 `stdout` 换成 logger：

```
改动前：业务代码 → print()      → stdout（进容器日志，含全文）
改动后：业务代码 → logger.info / logger.debug
                     ├─ __main__ 里 basicConfig(LOG_LEVEL, 默认 INFO)
                     ├─ INFO  ：工具调用进度（不含正文）
                     └─ DEBUG ：完整提示词 / 检索正文 / OCR 全文
```

## 2. 接口契约

| 契约项 | 现状 | 本次 | 说明 |
| --- | --- | --- | --- |
| MCP 工具名与签名 | 8 个 | 不变 | 未触碰装饰器 |
| `POST /research` 请求/响应 | `{topic,depth,format}` / text/plain 流 | 不变 | 未触碰 |
| `ENDOFTEXTSTREAM` 分帧 | 末尾 `\nENDOFTEXTSTREAM\n{json}` | 不变 | 未触碰 |
| 异常字段 | `{"error": str(e), "sources": []}` | **不变** | 仍原样透传（S-05 已锁定现状，属既有技术债） |
| 环境变量 | 见 `.env.example` | **新增 `LOG_LEVEL`（可选，默认 INFO）** | 纯增量，不填行为不变 |
| 进程 stdout | 承载业务日志 | **不再承载业务日志** | 这是本次的目标变化 |

### 2.1 日志级别契约

| 内容类型 | 级别 | 理由 |
| --- | --- | --- |
| 工具被调用、参数（query/url/count） | `INFO` | 运维需要知道"发生了什么"，且不含正文 |
| 完整提示词、检索正文、OCR 全文、MCP 工具清单、SerpApi/Tavily 原始响应 | `DEBUG` | 排查时才需要，默认不落盘 |
| 流式失败 | `ERROR`（只记异常类型）+ `DEBUG`（含堆栈） | 上游异常文本可能含密钥片段（AGENTS.md §8-7） |
| UI 查询异常 | `WARNING`（只记异常类型） | `st.error` 已经向用户展示详情 |

## 3. 数据流

```
MCP 调用 / HTTP 请求
  → 业务函数
     → logger.info("xxx 调用：query=...")        # 始终计算（参数本身很便宜）
     → logger.debug("正文（%d 字符）：%s", len(x), x)  # 惰性格式化：不满足级别时不做字符串拼接
  → 返回值不受影响
```

**为什么用 `%s` 占位而不是 f-string**：logging 的惰性格式化只在记录真正输出时才拼接；
写成 f-string 会在默认 INFO 级别下也把整段正文拼出来一次，等于把要消除的开销又付了一次。

## 4. 错误处理策略

| 场景 | 现状行为 | 本次行为 | 用户可见表现 |
| --- | --- | --- | --- |
| `/research` 流式生成抛异常 | `print` 完整 `str(e)` 到 stdout，并把 `str(e)` 放进响应 | `ERROR` 只记异常类型；完整堆栈进 `DEBUG`；响应体**不变** | 对用户无变化；日志不再含可能的密钥片段 |
| `LOG_LEVEL` 取值非法 | — | `getattr(logging, name, logging.INFO)` 回落 INFO | 服务照常启动 |
| 未配置任何日志 | Python 默认 root=WARNING | INFO/DEBUG 静默，ERROR/WARNING 仍输出到 stderr | 生产默认安静，异常仍可见 |
| streamlit 异常分支 | `st.error` + `print(e)` | `st.error` 不变 + `WARNING` 只记类型 | 用户看到的内容不变 |

## 5. 方案与取舍

- **主方案（已采用）**：各模块只取 `logger = logging.getLogger(__name__)`；
  `basicConfig` 仅放在各进程入口的 `if __name__ == "__main__"` 块，级别读 `LOG_LEVEL`。
  - 优点：库模块不篡夺宿主配置（测试、被 import 时行为可控）；级别可外部调节；
    内容类输出仍以 DEBUG 保留，排查能力不丢。
  - 代价：跨 6 个文件、改动面较宽（但每处都是等价替换，语义风险低）。
- **备选方案（未采用）**：不新增 `LOG_LEVEL`，内容类输出直接删除。
  - 优点：改动更小、泄露面绝对为零。
  - 未采用原因：线上排查将完全失去上下文（拿不到实际提示词与检索内容），
    而"能临时打开 DEBUG"正是本次既要安全又要可运维的平衡点。用户已选择主方案。
- **取舍理由**：主方案在"默认不泄露"与"可按需排查"之间取得平衡，
  且不新增依赖、不改契约。

## 6. 兼容性与风险

| 风险 | 等级 | 触发条件 | 缓解措施 |
| --- | --- | --- | --- |
| 依赖 stdout 采集日志的现有运维流程看不到业务日志 | **P2** | 生产按 stdout 采集 | 日志默认输出到 stderr；`basicConfig` 可用 `stream` 调整；发布前需确认采集方式（`release.md` §5） |
| DEBUG 被误开到生产导致正文落盘 | P2 | 有人设 `LOG_LEVEL=DEBUG` | `release.md` 明示仅排障临时开启；`spec.md` Q-2 待确认采集侧是否需过滤 |
| 用 f-string 导致惰性格式化失效 | P3 | 后续新增代码 | 本次全部使用 `%s` 占位；`checklist.md` §3 记录该约定 |
| `graph.py` 仍有 5 处 print | P3 | 有人启用该图 | 该文件未被调用；已登记为范围外技术债 |
| 新增 `LOG_LEVEL` 违反"不新增配置"的直觉 | P3 | 评审 | 纯增量、默认 INFO、非法值回落，已在 `spec.md` Q-1 声明 |

## 7. 回滚方式

- 代码回滚：按提交粒度 `git revert`（本次拆为 4 个实现提交 + 1 测试 + 1 文档）
- 配置回滚：删除 `LOG_LEVEL` 即可（不设时行为等同于 INFO）
- 数据回滚：无
- 回滚验证：`pytest -q` 应回到 165 passed / 96.25%

## 8. 验证策略

| 层次 | 方式 | 是否本机可执行 |
| --- | --- | --- |
| 静态 | `compileall -q src`、`ruff check .` | 是 |
| 安全（L5） | `pytest -q tests/test_security.py -k S-08 --no-cov` | 是 |
| 回归 | `pytest -q`（171 条）+ 覆盖率门禁 | 是 |
| 静态护栏 | S-08f 扫描 6 个模块无 print/pprint | 是 |
| 真实服务日志观察 | 起服务后看 stdout/stderr 是否仍有正文 | **未验证**（未起服务） |
| 容器内日志 | `docker compose logs` | **未验证** |
