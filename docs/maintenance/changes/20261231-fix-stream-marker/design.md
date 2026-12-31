# design — 20261231-fix-stream-marker

## 是否适用

**部分适用**：不涉及模块与数据流重构，仅涉及流式响应收尾协议的一处补齐 + 一处提示词约束。

## 报文结构对比

改动前：

```
正常：<正文chunk...>\nENDOFTEXTSTREAM\n{"report_complete": true,  "sources": [...]}
异常：{"error": "...", "sources": []}                      ← 无分界符
```

改动后：

```
正常：<正文chunk...>\nENDOFTEXTSTREAM\n{"report_complete": true,  "sources": [...]}
异常：{"error": "...", "sources": []}\nENDOFTEXTSTREAM\n{"report_complete": false, "error": "...", "sources": []}
```

## 兼容性

- `streamlit_app.py` 逐行解析，遇到首个形如 `{...}` 且含 `sources` 的行即 `break`；异常时首行仍是该形态，**行为与改前完全一致**
- 新增的末行只对"按分界符解析"的调用方可见，属向后兼容的增量

## 检索约束

`web_search` 任务提示新增：Google 不可达、直接使用百度、失败引擎禁止重复重试。作用是减少无效步骤与耗时长尾，不改变工具入参/出参契约。
