# test-plan — 20270101-ui-error-dedup

## 1. 环境前置

| 项 | 要求 | 当前状态 |
| --- | --- | --- |
| Python | `.venv/bin/python` | 【已验证】 |
| 外网 | 不需要（全部替身 `requests.post`） | 【已验证】 |
| 服务 | 组件用例不依赖真实服务 | 【已验证】 |

## 2. 用例矩阵

| ID | 类型 | 场景 | 前置 / 替身 | 预期 | 结果 |
| --- | --- | --- | --- | --- | --- |
| C-12 | 组件（断言已修正） | 服务端返回 `{"error": "模型额度已用尽"}` | `_StreamResponse` | `at.error` 恰 1 条 = `研究服务返回错误，请稍后重试。`；页面不含原文；`last_server_error` == 原文 | 通过 |
| C-14 | 组件（断言已修正） | 请求抛 `ConnectionError` | `requests.post` 抛错 | `at.error` 恰 1 条 = `无法连接研究服务，请确认服务已启动。`；页面不含 `ConnectionError`/`host=`/`port=`/`localhost` | 通过 |
| C-55 | 组件（新增） | 服务端 `error` 字段含内网地址 | 替身返回 `HTTPConnectionPool(host='localhost', port=8089)…` | 1 条固定文案；无 `HTTPConnectionPool`/`port=`/`8089`；原文进 `last_server_error` | 通过 |
| C-56 | 组件（新增） | 读取报告流时抛异常 | `_BoomStream.iter_lines` 抛 `ConnectionError` | 1 条 = `读取报告时连接中断，请重试。`；无 `boom`/`ConnectionError` | 通过 |
| C-13 | 组件（既有） | 空流 | 替身返回空行 | 仍提示 `服务端返回了空响应。` | 通过（未改断言） |
| TC-7 | 全量 | 回归与门禁 | — | `pytest -q` 全绿；gate exit=0 | 通过（214 passed / 98.31% / exit=0） |
| TC-8 | 静态 | 语法与风格 | — | `compileall` 无输出；`ruff` 通过 | 通过 |

## 3. 缺陷复现用例

| 缺陷 | 用例 | 修复前 | 修复后 | 摘要 |
| --- | --- | --- | --- | --- |
| 一次失败出现三条提示 | C-14 | 断言"两条连接文案同时存在"即锁定重复 | 通过 | `at.error == ["无法连接研究服务，请确认服务已启动。"]` |
| 异常原文上屏 | C-14 / C-55 / C-56 | `无法连接研究服务：HTTPConnectionPool(host='localhost', port=8089)…` | 通过 | 页面文本零命中内部特征词 |
| 上游 `error` 原文上屏 | C-12 / C-55 | `模型额度已用尽` 直接可见 | 通过 | 固定文案 + `last_server_error` 留存原文 |

> 断言修正声明（AGENTS §4）：
> - C-12：旧断言 `any("模型额度已用尽" in st.error)` → 新断言"固定文案 + 原文进会话 + 原文不上屏"。意图（错误必须透出、不能被吞成空响应）保留。
> - C-14：旧断言"两条连接文案都在" → 新断言"只有一条，且不含内部信息"。

## 4. 未验证登记

| 项 | 原因 | 解除条件 | 风险 |
| --- | --- | --- | --- |
| 真实页面目视（重启后错误样式） | 8501/8502 旧进程需重启，AI 禁止执行 `kill` | 用户重启后复现一次连接失败 | 文案层叠样式可能与截图不同（不影响逻辑） |
| 服务端 `error` 字段的真实内容分布 | 未在真实上游触发 `error` 字段（额度/限流等） | 真实触发或后端补错误码枚举 | 屏蔽后用户只能看到通用文案 |

## 5. 覆盖率

- 全量：214 passed / 18 deselected；整体行覆盖 **98.31%**；`coverage_gate.py` exit=0。
- `streamlit_app.py` 覆盖率较前一版本下降 0 语句（新增分支均被 C-12/C-14/C-55/C-56 覆盖）。

## 6. 执行记录

| 时间 | 命令 | 结果 | 摘要 |
| --- | --- | --- | --- |
| 2027-01-01 | `compileall -q src` | 通过 | 无输出 |
| 2027-01-01 | `pytest -q tests/test_component.py --no-cov` | 通过 | 76 passed |
| 2027-01-01 | `pytest -q` + `coverage json` + `coverage_gate.py` | 通过 | 214 passed / 98.31% / exit=0 |
| 2027-01-01 | `ruff check src/streamlit_app.py tests/test_component.py` | 通过 | All checks passed |

## 7. 已知不通过项

| ID | 状态 | 原因 | 是否本次引入 |
| --- | --- | --- | --- |
| — | 无 | — | — |
