# test-plan — 20270101-logging

## 1. 环境前置

| 项 | 要求 | 当前状态 |
| --- | --- | --- |
| Python | `.venv/bin/python`（3.12.12） | 【已验证】 |
| 外网 | 默认集合完全离线；`capsys` / `caplog` 不涉及网络 | 【已验证】 |
| 日志配置 | 测试中不调 `basicConfig`；由 pytest logging 插件与 `caplog.at_level` 控制 | 【已验证】 |

## 2. 用例矩阵

| ID | 类型 | 场景 | 命令 | 预期 | 结果 |
| --- | --- | --- | --- | --- | --- |
| TC-1（S-08a） | 安全 | `web_search` 检索正文不进 stdout/stderr，但仍回给调用方 | `pytest -q tests/test_security.py -k S-08 --no-cov` | 正文在返回值中、不在输出流 | **通过** |
| TC-2（S-08b） | 安全 | `/research` 的提示词与抓取正文不进 stdout/stderr | 同上 | 标记串不出现在输出流 | **通过** |
| TC-3（S-08c） | 安全 | Tavily 原始响应不进 stdout | 同上 | 同理 | **通过** |
| TC-4（S-08d） | 安全 | `LOG_LEVEL=DEBUG` 时正文可见 | 同上 | `caplog` 含标记串 | **通过** |
| TC-5（S-08e） | 安全 | INFO 级别有工具进度、无正文 | 同上 | 含 `web_search`、不含标记串 | **通过** |
| TC-6（S-08f） | 静态护栏 | 6 个生产模块无 `print(`/`pprint(` | 同上 | 无命中 | **通过** |
| TC-7 | 回归 | 默认集合全绿 + 覆盖率 | `pytest -q` + `coverage_gate.py` | 171 passed / ≥96% | **通过**（96.32%） |
| TC-8 | 静态 | 编译与 lint | `compileall -q src`；`ruff check .` | 无输出 / 通过 | **通过** |
| TC-9 | 手工 | 起服务后观察 stdout 是否仍有正文 | `sh run_research_server.sh` + 发一次工具调用 | stdout 无正文 | **未验证**（未起服务） |
| TC-10 | 端到端 | 容器内日志 | `docker compose logs` | 无正文泄露 | **未验证**（未构建镜像） |

## 3. 缺陷复现与红→绿

| 用例 | 改造前（红）实际输出 | 改造后（绿）实际输出 |
| --- | --- | --- |
| S-08a | `AssertionError: 检索正文被 print 到了 stdout` | 通过 |
| S-08b | 提示词含标记串且被打到 stdout | 通过 |
| S-08c | `AssertionError: Tavily 原始响应被 print 到了 stdout` | 通过 |
| S-08d | `AssertionError: DEBUG 级别下也拿不到检索正文，可观测性被删掉了` | 通过 |
| S-08e | `AssertionError: INFO 级别丢失了工具调用进度` | 通过 |
| 合计 | `5 failed, 17 passed in 1.95s` | `6 passed, 17 deselected in 1.35s` |

S-08f 的红状态用 HEAD 版本源码验证（不改工作区）：

```
S-08f 护栏对 HEAD 版本的命中数 = 20（>0 说明该护栏在改造前为红）
```

> 如实说明：S-08f 是在实现完成后才补的静态护栏，因此**没有单独捕获它在实现前的红态**；
> 其对应的行为面已由 S-08a~S-08e 在红态实测覆盖。上表 20 处命中是用
> `git show HEAD:src/<file>` 应用同一扫描逻辑得到的等价证据。

## 4. 未验证登记

| 项 | 未验证原因 | 解除条件 | 风险影响 |
| --- | --- | --- | --- |
| TC-9 真实服务 stdout 观察 | 用户选择仅离线验证，未起服务 | 起 :8000 并发一次工具调用 | 无法确认 uvicorn/FastMCP 自身是否仍有业务正文输出 |
| TC-10 容器日志 | 未构建镜像 | 授权构建 | 容器日志驱动与采集端行为未知 |
| 生产日志采集兼容性 | 依赖部署方式（`spec.md` Q-2 待确认） | 用户提供采集方案 | 若采集只读 stdout，业务日志将"消失" |

## 5. 覆盖率

- 改造前：整体 96.25%（427 语句）。
- 改造后：整体 **96.32%**（436 语句）。
- 各模块：`client_server` 94/100%、`read_link` 37/100%、`research_server` 139/100%、
  `search_api` 22/100%、`translate_api` 11/100%、`streamlit_app` 133/89%。
- 说明：`streamlit_app` 的 17 行未覆盖为既有 UI 渲染分支（33-41 等），非本次引入。

## 6. 执行记录

| 时间 | 命令 | 结果 | 输出摘要 |
| --- | --- | --- | --- |
| 2027-01-01 | `pytest -q tests/test_security.py -k "S or payload or print_prompts or raw_response or progress" --no-cov` | 红 | `5 failed, 17 passed in 1.95s` |
| 2027-01-01 | 对 HEAD 源码执行 S-08f 扫描 | 红（等价证据） | 命中 20 处 |
| 2027-01-01 | `compileall -q src` | 通过 | — |
| 2027-01-01 | `pytest -q tests/test_security.py -k "S-08 ..." --no-cov` | 绿 | `6 passed, 17 deselected in 1.35s` |
| 2027-01-01 | `pytest -q` | 通过 | `171 passed, 18 deselected in 31.88s`，TOTAL 96.32% |
| 2027-01-01 | `coverage_gate.py` | 通过 | 两模块 `[OK]` |
| 2027-01-01 | `ruff check .` | 通过 | `All checks passed!` |
| 2027-01-01 | `grep print( src/*.py`（排除死代码与演示脚本） | 通过 | `生产链路已无 print/pprint` |
| 2027-01-01 | 冷导入复测（P1 未退化） | 通过 | `[1.97, 1.95, 1.89] s`，最小 1.89 s |

## 7. 已知不通过项

| ID | 状态 | 原因 | 是否本次引入 |
| --- | --- | --- | --- |
| — | 无 | 未引入失败用例 | — |
