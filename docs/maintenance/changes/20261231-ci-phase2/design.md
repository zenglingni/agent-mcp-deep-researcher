# design — SDD-2027-004 静态检查与依赖审计接入（Phase 2）

## 1. 涉及模块与调用链

| 模块 | 职责 | 本次是否改动 |
| --- | --- | --- |
| `.github/workflows/pr-gate.yml` | PR 门禁定义 | **是**：新增 3 个 step |
| `.github/scripts/pip_audit_gate.py` | 解析 `pip-audit` JSON 并按 allowlist 判定 | **新增** |
| `.github/scripts/pip-audit-allowlist.txt` | 已判定可放行的漏洞 ID + 理由 | **新增** |
| `ruff.toml` / `mypy.ini` | 静态检查口径配置 | **新增** |
| `requirements-dev.txt` | CI/dev 依赖声明 | **是**：追加 3 行 |
| `client_server.py` 等 5 个脚本 | 业务代码 | **是**：仅 6 处 lint/type 修复，零逻辑变更 |
| `browser_use/` | vendored 第三方 | **否**（在 `ruff.toml` 中排除） |

改动前门禁链路：

```
checkout → setup-python → install deps → pip check → compileall
   → pytest(+coverage) → coverage --fail-under=95 → 收集数守卫 → upload artifacts
```

改动后门禁链路（新增步骤插在 `compileall` 之后、`pytest` 之前，让"便宜的检查先失败"）：

```
checkout → setup-python → install deps → pip check → compileall
   → ruff check (新增①)  → mypy (新增②)  → pip-audit gate (新增③)
   → pytest(+coverage) → coverage --fail-under=95 → 收集数守卫 → upload artifacts
```

顺序理由：ruff（秒级）→ mypy（秒级）→ pip-audit（需外网，最长）→ pytest（最贵）。失败越早，反馈越快。

## 2. 接口契约

| 契约项 | 现状 | 本次 | 说明 |
| --- | --- | --- | --- |
| `POST /research` 请求体 | `{topic, depth, format}` | 不变 | 未触碰 |
| `/research` 响应分帧 | `text/plain`，末尾 `\nENDOFTEXTSTREAM\n{json}` | 不变 | 未触碰 |
| MCP 工具名 | 8 个 | 不变 | 未触碰 |
| 环境变量 | 见 `.env.example` | 不变 | 未新增、未重命名 |
| 运行时依赖 | `requirements.txt` | 不变 | 仅改 `requirements-dev.txt` |
| 覆盖率口径 | `--cov=client_server`、fail-under 95 | 不变 | 未触碰 `pytest.ini` / `.coveragerc` |

### 2.1 函数级契约（仅列改动的 6 处）

| 文件:行 | 改动 | 输入/输出影响 |
| --- | --- | --- |
| `client_server.py:10` | 删除未使用的 `HTTPException` 导入 | 无（该模块内无 `HTTPException` 引用，删除后行为不变） |
| `client_server.py:27` | `api_key=<str>` → 满足 `ChatOpenAI` 类型约束 | 运行时语义不变：仍是同一个密钥字符串；具体写法见 §5 |
| `graph.py:108` | 删除未使用的局部变量 `messages` | 无（该变量赋值后从未读取） |
| `streamlit_app.py:151` | 删除未使用的局部变量 `buffer` | 无（同上） |
| `tests/test_research_stream.py:19` | 删除未使用的 `pytest` 导入 | 无（该文件用 `pytest.mark` 时才需要，需实测确认） |
| `use_browser.py:44` | f-string 去掉多余的 `f` 前缀 | 无（字符串内无占位符） |

> 全部 6 处均为"删除无副作用代码"或"等价改写"，不改变任何输入/输出/异常。

## 3. 数据流

`pip-audit` 门禁的数据流（本次唯一新增逻辑）：

```
requirements.txt
   ↓ pip-audit -r requirements.txt -f json  (需外网：PyPI 解析 + OSV 查询)
JSON: {dependencies:[{name,version,vulns:[{id,fix_versions,description}]}]}
   ↓ .github/scripts/pip_audit_gate.py
   ├─ 收集所有漏洞 ID → 与 .github/scripts/pip-audit-allowlist.txt 比对
   ├─ allowlist 外的 ID → 打印 name/version/id/fix_versions → exit 1
   └─ 全部在 allowlist 内 → 打印摘要 → exit 0
```

- 中间态不落盘（除 CI 的 stdout）；JSON 由管道直传，不写工作区文件。
- 网络不可达时 `pip-audit` 自身退出码非 0 → 门禁 fail（符合"不允许静默通过"）。

## 4. 错误处理策略

| 场景 | 现状行为 | 本次行为 | 用户可见表现 |
| --- | --- | --- | --- |
| ruff 命中 | 无此步骤 | 列出 `文件:行:规则` 并 exit 1 | PR 页面该 step 红 |
| mypy 报错 | 无此步骤 | 输出 error 并 exit 1 | 同上 |
| pip-audit 网络失败 | 无此步骤 | exit 1（不吞异常） | 同上，日志可见 `pip-audit` 原始报错 |
| pip-audit 发现 allowlist 外漏洞 | 无此步骤 | 打印漏洞明细 + exit 1 | 同上，日志含 CVE/GHSA ID |
| allowlist 文件缺失 | 无此步骤 | 视为空 allowlist（更严格），继续判定 | 不会静默跳过 |

## 5. 方案与取舍

### 5.1 ruff：最小规则集而非全量

- **主方案**：`ruff.toml` 中 `select = ["F", "E9"]`（pyflakes + 语法错误），`extend-exclude = ["browser_use"]`。存量仅 5 命中，修完即全绿。
- **备选方案**：启用默认全量（351 errors）→ 需大规模重构，违反"只改该改的"，且极易把真实缺陷混进格式化噪声里。已否决。
- **取舍**：`F` 覆盖未定义名、未使用导入/变量、重复定义——这类错误直接关联运行期故障（如 import 拼错）；`E9` 覆盖语法级错误。二者信号密度最高、误报最低。样式类规则（E501、I001…）留待独立变更。

### 5.2 mypy：白名单单文件而非全量基线

- **主方案**：`mypy.ini` 中 `files = client_server.py`、`ignore_missing_imports = True`、`follow_imports = silent`。实测该组合仅剩 1 error。
- **备选方案 1**：全量 153 errors + 基线快照比对。覆盖广，但行号漂移会造成假阳性，且基线文件本身成为"合法掩盖"入口。
- **备选方案 2**：本轮不接 mypy。工作量最小，但规则 4 的静态类型步骤继续空缺。
- **取舍**：`client_server.py` 是 P0 链路（`/research` 入口）且存量仅 1 error，投入产出比最高；`follow_imports=silent` 让 `graph.py`（死代码）不参与报错，避免为死代码引入豁免节。

### 5.3 pip-audit：JSON + allowlist（因无 severity 参数）

- **主方案**：`pip-audit -f json` + `pip_audit_gate.py` 按 allowlist 过滤。allowlist 每行 `ID  # 理由`，人工判定"非高危 / 无修复版本"。
- **备选方案 1**：`pip-audit` 直接阻断任意漏洞 → 因 `requirements.txt` 未锁版本，存量几乎必然有漏洞，门禁会长期红且修复须升级依赖（当前禁区）。已否决。
- **备选方案 2**：只产出报告不阻断 → 重演"门禁看起来存在、实际是空"。已否决。
- **取舍**：allowlist 把"严重级判定"显式化为可 diff、可评审的文本，比脚本里硬编码 CVE 更可审计；代价是需人工维护（登记为 Q-1）。

## 6. 兼容性与风险

| 风险 | 等级 | 触发条件 | 缓解措施 |
| --- | --- | --- | --- |
| 删除 `client_server.py` 的 `HTTPException` 导入后，运行期仍需该异常 | P2 | 若某分支实际引用（静态检查误判不会发生，但改动需复核） | 改动前 `grep HTTPException client_server.py` 确认零引用；`pytest` 56 条覆盖 `/research` 全分支 |
| `ChatOpenAI(api_key=...)` 改写影响密钥读取 | P2 | 改法不当导致鉴权失败 | 采用"用 `SecretStr` 包装同一个字符串"的等价改写；改后跑单测 + 真实端到端【推测】 |
| pip-audit 依赖外网，网络抖动导致门禁误红 | P2 | GitHub runner 到 OSV/PyPI 超时 | 显式 `--timeout`；失败即红不做重试隐藏（宁可误红不可误绿） |
| allowlist 退化为"永久放行" | P2 | 长期无人复核 | Q-1 约定复核节奏；allowlist 每行强制写理由 |
| mypy 白名单只覆盖 1 个文件，给人"类型已全绿"的错觉 | P3 | 读者误解 | `mypy.ini` 内注释写明"白名单模式，其余文件未纳入" |

## 7. 回滚方式

- 代码回滚：本变更拆为多个单一主题提交（见 `tasks.md`），可按提交粒度 `git revert`：
  - 回滚 ruff/type 修复 → 还原业务代码 6 处
  - 回滚门禁 → 还原 `pr-gate.yml`，删除 `ruff.toml` / `mypy.ini` / `.github/scripts/`
- 配置回滚：`requirements-dev.txt` 删除新增 3 行（不影响运行时，`requirements.txt` 未动）
- 数据回滚：无（无持久层）

## 8. 验证策略

| 层次 | 方式 | 是否可在本机执行 |
| --- | --- | --- |
| 静态 | `.venv/bin/python -m ruff check .`、`.venv/bin/python -m mypy` | 是（已实测基线） |
| 门禁逻辑 | `.github/scripts/pip_audit_gate.py` 用构造 JSON 做单测（不入 `tests/` 收集范围需评估） | 是 |
| 单测 | `.venv/bin/python -m pytest -q` | 是（应 56 passed） |
| 流水线 | push 后观察 `quality-gate` 三个新 step | 是（需推送） |
| 端到端 | 不涉及 | 不适用 |
