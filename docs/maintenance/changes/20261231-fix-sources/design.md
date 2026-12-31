# design — 20261231-fix-sources

## 1. 问题拆解

原实现一处代码混合了三个职责，且正则无边界控制：

```python
urls_found = re.findall(r'https?://[^\s]+', gathered_information_text + full_report_content)
for url_item in urls_found:
    if url_item not in [src_item['url'] for src_item in sources_list]:
        sources_list.append({"url": url_item})
```

| # | 缺陷 | 机理 |
| --- | --- | --- |
| D1 | 正文 URL 计入来源 | 正则输入拼接了 `full_report_content` |
| D2 | 尾随标点 | `[^\s]+` 只认空白为终止符，`",`、`)。` 被吞入 |
| D3 | 同一 URL 重复 | 去重为字符串全等，变体（大小写/尾斜杠/参数）判为不同 |
| D4 | 相邻 URL 粘连 | 无边界字符集，`","` 相邻时被连成一串（本次单测发现） |
| D5 | O(n²) 去重 | 每次 `in [...]` 重建列表 |

## 2. 方案

抽出纯函数 `extract_sources(text)`，职责单一：只做"文本 → 归一化 URL 列表"。

```python
URL_TRAILING_CHARS = "\"',;:.)]}>。，、；）】」』"
URL_BODY_CHARS = r"""https?://[^\s"'<>。，、；：！？（）《》「」『』【】]+"""
```

| 步骤 | 处理 | 对应缺陷 |
| --- | --- | --- |
| 1 | 调用方只传 `gathered_information_text` | D1 |
| 2 | 正则字符集排除空白、引号、尖括号、全角标点 | D2 / D4 |
| 3 | `rstrip(URL_TRAILING_CHARS)` 裁掉残留的半角标点（`)`、`,`、`.`） | D2 |
| 4 | `urlparse` → scheme/host 小写、`path.rstrip('/')`、query/fragment 置空 | D3 |
| 5 | `set` 记录已见，保序输出 | D3 / D5 |

## 3. 关键决策

### 3.1 为什么路径保留大小写

URL 路径在多数站点大小写敏感（`/Alpha` 与 `/alpha` 可能是不同页面）。全小写会把不同页面错误合并，属"静默数据损坏"，比重复更严重。故只小写 scheme 与 host —— 此点已在 spec §7 列为待确认。

### 3.2 为什么保留 ASCII 括号在字符集内

维基类 URL 合法包含 `(` `)`，如 `/wiki/Foo_(bar)`。若从字符集剔除括号会截断真实 URL，故只在 `rstrip` 阶段裁尾随括号，不做字符集中排除。

### 3.3 为什么仍保留 `rstrip`

正则可排除引号与全角标点，但 `)`、`,`、`.` 等半角字符可能合法出现在 URL 中部，只能在尾部裁剪。两层配合：字符集控边界，`rstrip` 控尾巴。

## 4. 前后对比

| 项 | 修改前 | 修改后 |
| --- | --- | --- |
| 输入 | 工具输出 + 报告正文 | 仅工具输出 |
| `'https://a.com/x",'` | 原样保留 | `https://a.com/x` |
| `'https://A.com/x/?u=1#f'` | 原样保留 | `https://a.com/x` |
| 相邻 `a","(b` | 合并为一串 | 拆为 2 条 |
| 去重 | 全等、O(n²) | 归一化后 set、O(n) |
| 可测性 | 只能走 HTTP 路由 | 纯函数可直测 |

## 5. 兼容性与风险

| 风险 | 说明 | 处置 |
| --- | --- | --- |
| 值变化 | 客户端看到的 URL 被裁剪/小写，可能与原文不一致 | 结构不变，属预期修正 |
| 路径大小写 | 未合并，可能仍有重复 | 待确认后可能改一行 |
| 短链/重定向 | 不做解析，不同短链指向同一页时仍重复 | 未纳入范围 |
| 方括号 `[]` | 字符集未排除，IPv6 字面量 `[::1]` 可正常保留 | 已保留 |

## 6. 回滚

`git revert 926218a` 与本次边界修复提交即可；无配置、无数据、无迁移影响。

## 7. 验证策略

纯函数直测 + 路由级契约测试，全部离线。见 [test-plan.md](./test-plan.md)。
