# spec — 20270101-ui-dark-mode-contrast

## 1. 变更元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20270101-ui-dark-mode-contrast` |
| 标题 | 修复深色主题下侧栏控件文字不可见，并上移滑杆当前值 |
| 风险等级 | `P3`：纯 CSS 表现层修复，不影响数据、接口与业务流程 |
| 提出人 / 执行人 | 用户 / AI |
| 日期 | 2027-01-01 |
| 阶段 | 已完成（代码 + 验证） |
| 关联提交 | `fix(ui)` 与 `docs(maintenance)` 两个提交 |
| 上游变更 | [20270101-ui-redesign](file:///Users/zengzini/agent/agent-mcp-deep-researcher/docs/maintenance/changes/20270101-ui-redesign/spec.md)、[20270101-ui-zh-cn-auth](file:///Users/zengzini/agent/agent-mcp-deep-researcher/docs/maintenance/changes/20270101-ui-zh-cn-auth/spec.md) |

## 2. 背景与现状证据

- 【已验证】现象（用户截图，2027-01-01）：侧栏「输出格式」的 `Markdown` / `纯文本` 两项文字几乎不可见；报告列表项「报告 1（2027-01-01 16:48）」同样不可见；未选中圆点呈深色；滑杆当前值「中」压在轨道上。
- 【已验证】复现：Playwright 以 `color_scheme=dark` 打开页面，得到与截图一致的渲染（`/tmp/sidebar_dark.png`）。
- 【已验证】根因：`_CSS` 把页面底色强制成浅色（`--paper:#FFFFFF`、侧栏 `--surface:#F4F7FF`），但**未锁定 Streamlit 主题**；系统深色模式下 Streamlit 把控件文字置为 `rgb(250,250,250)`，形成白底白字。

  | 元素 | 深色下计算色（修复前） | 浅色下计算色 |
  | --- | --- | --- |
  | `[data-testid="stRadioOption"] p` | `rgb(250,250,250)` | `rgb(49,51,63)` |
  | `[data-testid="stSliderTickBar"] p` | `rgb(250,250,250)` | 同左 |
  | `[data-testid="stSliderThumbValue"]` | 主题红 `rgb(255,75,75)`，`top:-22.4px` | 同左 |

- 【已验证】「中」的位置：`stSliderThumbValue` 为 `position:absolute; top:-22.4px`（相对滑块），其下沿恰好贴住滑块顶边，视觉上与轨道粘连。

## 3. 目标

1. 深色模式下侧栏所有控件文字（单选项、报告列表项、滑杆刻度、滑杆当前值）与浅色模式一致可读。
2. 滑杆当前值视觉上与轨道分离，不再压住滑块/轨道。
3. 浅色模式下渲染**零变化**（现有外观不回归）。
4. 不引入配置文件、不改业务逻辑、不改既有测试断言。

## 4. 范围

### 4.1 范围内

| 文件 | 改动性质 |
| --- | --- |
| `src/streamlit_app.py` | `_CSS` 内新增 3 条颜色规则 + 1 条位置规则（共 8 行） |
| `docs/maintenance/changes/20270101-ui-dark-mode-contrast/` | 本套文档 |

### 4.2 范围外（本次明确不做）

- **不新增** `.streamlit/config.toml`（`[theme] base="light"` 会影响仓库内所有 Streamlit 应用，且与 `20270101-ui-redesign` "不新增配置文件" 的既有决定冲突）。
- 不改 `streamlit_app.py` 的业务逻辑、文案、组件结构、会话键。
- 不改 `tests/` 任何断言（AppTest 无法断言计算样式，见 `test-plan.md` §4）。
- 不改 `client_server.py` / `research_server.py` / MCP 工具 / 环境变量 / 端口。
- 不升级 `requirements.txt`，不改 `browser_use/`。

## 5. 可观察验收条件

| # | 验收条件（可观察） | 判定方式 | 用例 |
| --- | --- | --- | --- |
| AC-1 | 深色模式下 `Markdown` / `纯文本` / 报告列表项文字计算色为 `rgb(15,23,42)` | Playwright 计算样式 | TC-1 / TC-2 |
| AC-2 | 深色模式下滑杆刻度文字不再为白色 | Playwright 计算样式 | TC-1 |
| AC-3 | 滑杆当前值 `top = -32px`，视觉上与轨道分离 | Playwright 计算样式 + 截图 | TC-4 |
| AC-4 | 浅色模式下计算样式与修复前一致（文字仍为深色、圆点仍为品牌蓝/浅灰） | Playwright 浅色对照 | TC-3 |
| AC-5 | 全量测试、覆盖率门禁、ruff 均通过 | 命令 | TC-5 / TC-6 |

## 6. 非功能约束

- [x] 外部契约不变（HTTP 路径、分帧协议、MCP 工具名、环境变量名）
- [x] 不新增第三方依赖、不新增配置文件
- [x] 配置向后兼容（无配置变更）
- [x] 日志不含密钥 / 完整 prompt（本次不涉及日志）
- [x] 无数据库操作

## 7. 待确认问题

| # | 问题 | 结论 |
| --- | --- | --- |
| Q-1 | 用 CSS 兜底还是新增 `config.toml` 锁定浅色主题 | 用户裁决：**仅改 CSS**（影响面最小，不动全局配置） |
| Q-2 | 当前值上移多少合适 | 取 `-22.4px → -32px`（+约 10px），实测不压轨道；如需更大间距可再调该值 |
