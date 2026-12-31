# spec — 20261231-fix-sources

## 1. 元信息

| 项 | 值 |
| --- | --- |
| 变更 ID | `20261231-fix-sources` |
| 类型 | Bug 修复 + 局部重构（内联逻辑抽为纯函数） |
| 风险等级 | P1 |
| 关联提交 | `b9d142e`(test) / `926218a`(fix) / 本次(test 补充 + fix 边界) / `docs(maintenance)` |
| 业务规则来源 | 需求方 2026-12-31 书面确认（见 §3） |

## 2. 现状证据（【已验证】）

| 编号 | 事实 | 证据 |
| --- | --- | --- |
| F1 | 真实请求 sources 88 条，真实来源约 10 条 | 20261231-speed-opt/test-plan.md §3 |
| F2 | 存在 `https://...alpha",`、`https://...beta。` 等带标点条目 | 同上 |
| F3 | 原实现为 `re.findall(r'https?://[^\s]+', gathered_information_text + full_report_content)` | client_server.py 修改前 L179 |
| F4 | 正文 URL 被计入 sources | 同 F3 的字符串拼接 |
| F5 | 相邻 URL（JSON 中 `","`）会被吞成一整串 | 本次单测 `test_trailing_punctuation_trimmed` 红灯复现 |

## 3. 业务规则（已确认）

1. 来源只统计**工具输出**中的 URL；报告正文里引用的 URL **不**计入
2. 归一化：忽略大小写、忽略尾随斜杠、忽略查询参数（`?` 之后）与锚点（`#` 之后）
3. sources **不包含** title 字段，仅 `url`

## 4. 目标

sources 集合满足上述三条规则；同输入幂等；不影响报告正文与流式协议。

## 5. 范围

### 范围内
- 抽出纯函数 `extract_sources()` 并用于 `/research`
- 裁剪尾随标点、按规则归一化、去重
- 修正 URL 提取边界（相邻链接粘连）
- 补 P0/P1 自动化用例

### 明确不做
1. 不改 `/research` 请求/响应结构，不改 `ENDOFTEXTSTREAM` 分界协议
2. 不动 `streamlit_app.py` 的解析逻辑
3. 不合并 `http`/`https`、不合并 `www.` 前缀（未裁决）
4. 不设 sources 条数上限（未裁决）
5. 不改依赖、不改端口、不改 MCP 工具

## 6. 验收条件（可观察）

| 编号 | 条件 | 判定 |
| --- | --- | --- |
| AC1 | sources 无尾随标点 | 单测 |
| AC2 | sources 不含正文专有 URL | 单测 |
| AC3 | 归一化后无重复，变体合并 | 单测 |
| AC4 | 相邻 URL 不被粘连 | 单测 |
| AC5 | 输出仅含 `url` 字段 | 单测 |
| AC6 | 同输入两次结果一致 | 单测 |
| AC7 | 异常分支仍带分界符且 `report_complete=false` | 单测 |
| AC8 | 工具输出为空时不崩、sources 为空 | 单测 |
| AC9 | 真实端到端出报告且 `error`=0 | **未验证** |

## 7. 待确认问题

| # | 问题 | 当前实现取值 |
| --- | --- | --- |
| 1 | 路径大小写是否合并？`/Alpha` vs `/alpha` | **不合并**（仅 scheme/host 小写） |
| 2 | `http` 与 `https`、`www.` 前缀是否合并？ | **不合并** |
| 3 | `https://a.com/` 归一为 `https://a.com` 是否符合预期？ | 是（去尾斜杠） |
| 4 | `ftp://`、`mailto:` 是否纳入？ | **不纳入**（正则仅 `https?`） |
| 5 | 是否设 sources 条数上限？ | 未设 |
| 6 | 是否引入覆盖率门禁？ | 未引入（`pytest-cov 7.1.0` 已装） |
