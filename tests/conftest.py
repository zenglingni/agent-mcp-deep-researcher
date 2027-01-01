r"""全局测试前置（变更 20270101-test-pyramid）。

为什么全部放在 conftest 顶层、而不是 fixture 里：
    7 个业务模块在 **import 期** 就用 `os.environ['X']` 硬取配置并构造 ChatOpenAI。
    import 一旦发生，再设置环境变量就晚了（会先抛 KeyError）。
    conftest.py 由 pytest 在所有测试模块之前导入，是唯一可靠的位置。

三条硬性约束（对应 AGENTS.md §4「默认纯离线」）：
    1. 注入假配置，且用赋值而非 setdefault —— 仓库存在 .env 时 `load_dotenv()` 已把真值写进
       环境变量，setdefault 不会覆盖，测试就会拿真实 Key 打真实端点。
    2. 关闭 browser_use 遥测（`browser_use/telemetry/service.py:47` 读取该变量）。
    3. 不读取、不打印任何真实凭据；日志断言用假值比对（见 test_security.py）。
"""

import asyncio
import inspect
import os
from pathlib import Path

import pytest

# --------------------------------------------------------------------------
# 1) 假配置：业务模块在 import 期即读取这些键，缺失会直接 KeyError
# --------------------------------------------------------------------------
_FAKE_ENV = {
    "DeepSeek_R1_0528": "fake-model-for-test",
    "Doubao_Seed_16": "fake-model-for-test",
    "Doubao_Seed_16_Flash": "fake-model-for-test",
    "OPENAI_API_KEY": "sk-test-placeholder",
    "OPENAI_BASE_URL": "http://127.0.0.1:1/v1",
    "SERPAPI_KEY": "fake-serpapi-key",
    "TAVILY_API_KEY": "fake-tavily-key",
}

for _key, _value in _FAKE_ENV.items():
    os.environ[_key] = _value

# --------------------------------------------------------------------------
# 1.1) 认证配置与开发者本机 .env 解耦（变更 20270101-ui-zh-cn-auth）
#
# 本机 `.env` 可能已配置真实 Supabase（AUTH_ISSUER/AUTH_APP_ID），而
# `streamlit_app.py` 每次脚本运行都会 `load_dotenv()`：仅 delenv 会被立刻灌回，
# 导致 C-27「未配置认证时降级」等用例随开发机环境时红时绿。
# 故统一置为空串（`configured()` 会 strip 后判空），个别用例再用 monkeypatch 显式开启。
# --------------------------------------------------------------------------
for _key in ("AUTH_ISSUER", "AUTH_APP_ID", "AUTH_SESSION_TTL_MIN"):
    os.environ[_key] = ""

# --------------------------------------------------------------------------
# 2) 关闭 vendored browser_use 的匿名遥测，避免测试触发外部上报
# --------------------------------------------------------------------------
os.environ["ANONYMIZED_TELEMETRY"] = "False"

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def repo_root() -> Path:
    """仓库根目录（供需要读取 Dockerfile / .dockerignore 等静态文件的用例使用）。"""
    return REPO_ROOT


@pytest.fixture(scope="session")
def mcp_tool_table() -> dict:
    """离线内省 research_server 注册的 MCP 工具表：{工具名: Tool 对象}。

    不启动服务、不发网络请求：FastMCP 的工具注册表在构造时即已存在，
    `list_tools()` 只是把它读出来（mcp 1.30.0 上是 async 方法）。
    """
    import research_server

    listed = research_server.mcp.list_tools()
    if inspect.isawaitable(listed):
        listed = asyncio.run(listed)
    return {tool.name: tool for tool in listed}


@pytest.fixture(autouse=True)
def _reset_encoder_cache() -> None:
    """每个用例前后清空 `research_server._get_encoder` 的 lru_cache。

    为什么需要：该缓存是为"离线时不重复卡网络超时"而加的，会连**失败结果**一起缓存。
    而多个用例通过 monkeypatch 替换 `tiktoken.encoding_for_model` 注入替身 encoder，
    若不清缓存，第一个用例缓存下来的 encoder 会泄漏给后续用例，
    断言结果就会与执行顺序耦合（单独跑绿、全量跑红）。
    """
    import research_server

    research_server._get_encoder.cache_clear()
    yield
    research_server._get_encoder.cache_clear()


@pytest.fixture(autouse=True)
def _guard_real_network(monkeypatch) -> None:
    """兜底护栏：默认集合里任何真实 socket 连接都直接判失败。

    只拦截 `socket.socket.connect`，不拦截 mock 层（monkeypatch 替换后的对象不经过 socket）。
    需要真实网络的用例属 `integration` / `e2e` 层，它们不走默认组合，因此不受影响。
    """
    import socket

    real_connect = socket.socket.connect

    def _blocked_connect(self, address, *args, **kwargs):  # pragma: no cover - 违规即失败
        raise AssertionError(
            f"默认测试集合试图建立真实网络连接: {address!r}。"
            "离线纪律要求 mock 掉外部依赖；确需联网请加 integration/e2e marker。"
        )

    monkeypatch.setattr(socket.socket, "connect", _blocked_connect)
    yield
    monkeypatch.setattr(socket.socket, "connect", real_connect)
