# release — 20261231-fix-stream-marker

## 0. 声明

- [ ] 含部署动作
- [x] 无生产发布动作（本机开发环境验证）
- [ ] 含配置变更

## 1. 变更内容

| 项 | 内容 |
| --- | --- |
| 摘要 | 异常分支补流式分界符；`web_search` 默认百度、禁止重复重试失败引擎 |
| 涉及服务 | `client_server`（/research 流式收尾）、`research_server`（web_search 提示词） |
| 风险等级 | P2 |
| 是否破坏契约 | 否（新增末行，字面量未变） |
| 是否需重启 | 是 |

## 2. 上线与回滚

- 上线：重启 `research_server` 与 `client_server`
- 回滚：`git revert` 本提交，两个文件独立可回滚
- 验证：故障注入（非法 `OPENAI_BASE_URL`）应返回带分界符且 `report_complete: false`

## 3. 复测注意

本机 8000/8089 可能残留旧后台进程，复测前需先停止，否则会测到旧代码（本次验证期间已出现过 `address already in use`）。
