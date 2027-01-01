# release — 20270101-fix-ui-stream-marker

## 1. 变更内容

`src/streamlit_app.py`：新增模块常量 `STREAM_MARKER`，解析循环遇到该行时 `continue`。

## 2. 配置变更项

**无。** 未新增/改名环境变量，未新增配置文件。

## 3. 部署步骤

1. `git pull`。
2. 重启 UI 进程（Streamlit 不强加载已运行脚本）：
   ```bash
   .venv/bin/python -m streamlit run src/streamlit_app.py
   ```
3. 无需重启 `client_server`(8089) 与 `research_server`(8000)：仅客户端展示逻辑变化。

## 4. 健康检查

| 检查 | 期望 |
| --- | --- |
| 生成一份真实报告 | 正文末尾无 `ENDOFTEXTSTREAM` 大写串 |
| 报告正文与来源 | 正文完整；`Sources` 页仍列出域名列表 |
| 上游报错（如额度用尽） | 仍透出服务端错误文案，不出现空白报告 |
| 下载 Markdown | 文件末尾无分界符 |

## 5. 回滚步骤

1. `git revert <fix(ui) 提交>`。
2. 重启 Streamlit 进程。
3. 回滚后报告末尾会重新出现分界符（缺陷状态），无其他副作用。

## 6. 影响面与观察指标

| 项 | 说明 |
| --- | --- |
| 影响面 | 仅 UI 解析与展示；服务端分帧、`/research` 契约、MCP 工具均未变 |
| 观察指标 | 报告末尾是否仍有协议串；正文长度是否与修复前一致（不应缩短，仅少一行） |
| 风险等级 | `P2`：结果可读性缺陷修复，无数据/协议副作用 |
