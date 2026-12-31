# design — 20261231-env-rebuild

## 1. 处理策略

不采用"在全局环境里补装缺失包"的做法，理由：
- 全局 miniforge 已被多次 `pip install` 覆盖，`fastapi/starlette` 撕裂无法定位根因；
- 全局安装会牵连其他项目；
- 复现性要求：需要一个可丢弃、可重建的环境。

因此：`.venv` + `pip install -r requirements.txt`，让解析器自行满足 `fastapi → starlette>=1.6.0`。

## 2. 调用链（不受影响）

```
streamlit_app.py :8501 --HTTP--> client_server.py :8080 --MCP SSE--> research_server.py :8000 --> 外部服务
```

本次不改任何链接点，仅改变"用哪个解释器跑"。

## 3. 环境契约

| 项 | 取值 | 说明 |
| --- | --- | --- |
| 解释器 | `.venv/bin/python`（3.12.x） | 与容器 3.11 不一致，见 §6 风险 |
| 依赖来源 | [requirements.txt](../../../requirements.txt) | 未锁版本，本次安装结果为一次性快照 |
| 环境变量 | `.env`（由 [.env.example](../../../.env.example) 派生） | 占位值，仅用于通过启动检查 |

## 4. 错误处理策略

| 场景 | 处理 |
| --- | --- |
| 某包安装失败 | 记录包名与报错，继续其余验证，结论标"未验证"，不擅自换版本 |
| 导入仍失败 | 区分：缺包 / 版本不兼容 / 代码缺陷（`compileall` 已过，倾向环境问题） |
| 端口被占用 | 不改代码端口，改用 `uvicorn --port <备用>` 临时验证，并登记为环境约束 |

## 5. 方案与取舍

- **主方案**：全新建 `.venv`，从 `requirements.txt` 完整安装。
- **备选方案**：`.venv --system-site-packages` 复用已装好的 torch/docling，仅补 `fastapi/starlette/serpapi/patchright`。
- **取舍**：主方案下载量大、耗时长，但结果干净可复现；备选快，但继承全局环境的不确定性，无法证明"依赖声明本身可用"。选主方案。

## 6. 兼容性与风险

| 风险 | 等级 | 缓解 |
| --- | --- | --- |
| `requirements.txt` 未锁版本，本次装到的版本可能与历史运行版本不同，行为差异 | P2 | 记录实际安装版本快照，作为后续锁定依据 |
| Python 3.12 与容器 3.11 差异 | P2 | 结论标注"仅本机 3.12 验证" |
| `browser_use/` 内嵌副本可能与新装依赖不兼容 | P1 | 导入级验证先行；真实浏览器任务标"未验证" |
| 占位 `.env` 导致服务"能启动但不能工作"，被误判为可用 | P2 | 结论区分"启动通过"与"外部调用未验证" |

## 7. 8080 冲突处置

`com.docker` 占用 8080。**不改 `client_server.py` 的端口**（属契约），验证时用：

```bash
.venv/bin/python -m uvicorn client_server:app --host 127.0.0.1 --port 8089
```

该命令只改变本次验证的绑定端口，不落盘、不改代码。

## 8. 回滚

- 环境回滚：删除 `.venv` 目录即可（已在 `.gitignore` 中，不影响版本库）
- 配置回滚：删除 `.env`（从未提交）
- 代码回滚：无代码改动
