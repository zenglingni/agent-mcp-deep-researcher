# release — 20270101-ui-redesign

## 1. 变更内容

`src/streamlit_app.py` 表现层重构：CSS 注入 + 页头/侧栏/表单/来源/页脚结构调整。
无接口、无协议、无配置、无依赖变化。

## 2. 配置变更项

**无。** 未新增 `.streamlit/config.toml`，未新增/重命名环境变量（仍读 `API_URL`）。

## 3. 部署步骤

1. 拉取代码（`git pull`）。
2. 重启 UI 进程（Streamlit 不倒带已加载的脚本，CSS 常量与结构调整需重启才生效）：
   ```bash
   # 与既有启动方式一致，未改变端口
   .venv/bin/python -m streamlit run src/streamlit_app.py
   ```
3. 无需重启 `client_server`(8089) 与 `research_server`(8000)：本次未触碰。

## 4. 健康检查

| 检查 | 期望 |
| --- | --- |
| 打开 `http://127.0.0.1:8501` | 页面无 `Traceback`，出现单行页头 `Deep Research` |
| 首次进入 | 出现 `Start a research memo` + 3 个示例主题按钮 |
| 点 `New Report` | 出现 `Research topic` 输入框、深青 `Generate Report`、描边 `Clear` |
| 生成一次真实报告 | 正文为衬线、宽度约 68ch 居中；`Sources` 页为「域名」列表，无裸 URL |
| 点 `Clear` | 正文与来源清空，出现 `Enter a research topic ...` 提示 |

## 5. 回滚步骤

1. `git revert <feat(ui) 提交>`（或还原 `src/streamlit_app.py` 到上一版本）。
2. 重启 Streamlit 进程。
3. 无需数据/配置回滚：本变更不写任何持久化状态（`session_state` 仅新增可选键 `draft_topic`，回滚后自然失效）。

> `test(ui)` 与 `feat(ui)` 是独立提交：若只想撤销实现而保留测试，可只 revert `feat(ui)`，
> 此时 C-09/C-10/C-15/C-18 与 4 条单测会红——属预期，不代表环境故障。

## 6. 影响面与观察指标

| 项 | 说明 |
| --- | --- |
| 影响面 | 仅 UI 进程；`/research` 契约、MCP 工具、流式分帧均未变 |
| 观察指标 | 页面首屏渲染时间（CSS 注入为内联 `<style>`，无外部字体请求，预期无增量）、生成后正文可读性、来源列表可点击性 |
| 兼容性风险 | Streamlit 大版本升级导致选择器失效时，页面回退为默认外观，功能不受影响 |

## 7. 风险等级

`P3`：纯表现层，可独立回滚，无数据与外部契约影响。
