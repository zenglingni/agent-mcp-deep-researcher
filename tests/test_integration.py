r"""集成冒烟（真实链路，默认不执行）。

运行前提：
    1. MCP 服务可达（默认 http://localhost:8000/sse，可用 BROWSER_SERVER_URL 覆盖）
    2. API 服务可达（默认 http://localhost:8089，可用 INTEGRATION_API_URL 覆盖）
    3. 环境具备 DeepSeek / Tavily 凭据（见 .env.example）

运行方式：
    .venv/bin/python -m pytest -q -m integration --no-cov

设计约束（与 AGENTS.md §4 一致）：
    - 默认被 pytest.ini 的 -m "not integration" 排除，不影响离线门禁与覆盖率统计
    - 前置条件不满足时直接 fail，**不使用 skip**：skip 会让退出码变绿，
      重演「门禁看起来存在、实际是空」的问题
    - 只覆盖 INT-02（MCP 工具集不变）与 INT-04（真实出报告）的最小面；
      INT-01/03/05~09 仍未实现，缺口登记在 test-plan.md §10.7
"""

import asyncio
import json
import os

import pytest
import requests
from langchain_mcp_adapters.client import MultiServerMCPClient

pytestmark = pytest.mark.integration

STREAM_MARKER = "ENDOFTEXTSTREAM"

# 真实链路单次约 35s（2026-12-31 基线 39s），留足余量；超时即视为链路不可用
REPORT_TIMEOUT_SECONDS = 300

# 与 research_server.py 的 @mcp.tool(name=...) 逐一对应，改名即视为契约破坏
EXPECTED_MCP_TOOLS = {
    "web_search",
    "browse_url",
    "search_arxiv",
    "extract_article_content",
    "get_article_preview",
    "search_by_api",
    "LinkReader",
    "Translator",
}

# 归一化后不应残留的尾部标点（与 client_server.URL_TRAILING_CHARS 的业务口径一致）
TRAILING_JUNK = ('"', "'", ",", ")", "]", "}", "。", "，", "、", "；", "：")


def _mcp_url() -> str:
    return os.environ.get("BROWSER_SERVER_URL", "http://localhost:8000/sse")


@pytest.fixture(scope="module")
def api_base() -> str:
    """探活 API 服务；不可达时 fail 并给出可操作提示，不 skip。"""
    base = os.environ.get("INTEGRATION_API_URL", "http://localhost:8089").rstrip("/")
    try:
        response = requests.get(f"{base}/openapi.json", timeout=5)
    except requests.RequestException as exc:
        pytest.fail(
            f"API 服务不可达（{base}）：{exc}。"
            "请先启动 client_server.py，或用 INTEGRATION_API_URL 指定地址"
        )
    if response.status_code != 200:
        pytest.fail(f"API 探活失败：{base}/openapi.json -> {response.status_code}")
    return base


def test_should_discover_all_mcp_tools() -> None:
    """INT-02：MCP 服务暴露的工具集必须与预期完全一致（改名/丢失即契约破坏）。"""
    # Arrange
    url = _mcp_url()

    async def _fetch_tool_names() -> set[str]:
        client = MultiServerMCPClient({"research": {"url": url, "transport": "sse"}})
        tools = await client.get_tools()
        return {tool.name for tool in tools}

    # Act
    try:
        names = asyncio.run(_fetch_tool_names())
    except Exception as exc:  # 连接失败/SSE 握手失败都属环境不可用，直接判失败
        pytest.fail(f"MCP 服务不可达（{url}）：{type(exc).__name__}: {exc}")

    # Assert
    assert names == EXPECTED_MCP_TOOLS, f"工具集不一致：缺失 {EXPECTED_MCP_TOOLS - names}，多出 {names - EXPECTED_MCP_TOOLS}"


def test_should_generate_real_report(api_base: str) -> None:
    """INT-04：真实检索 + 真实 LLM 必须产出完整报告与归一化来源。"""
    # Arrange
    payload = {"topic": "Python 3.12 的主要新特性", "depth": "shallow", "format": "markdown"}

    # Act
    response = requests.post(f"{api_base}/research", json=payload, timeout=REPORT_TIMEOUT_SECONDS)

    # Assert
    assert response.status_code == 200, f"接口返回 {response.status_code}"

    raw = response.text
    assert raw.count(STREAM_MARKER) == 1, f"分界符数量异常：{raw.count(STREAM_MARKER)}"

    body, meta_text = raw.split(STREAM_MARKER, 1)
    meta = json.loads(meta_text.strip().splitlines()[-1])

    assert meta.get("report_complete") is True, f"报告未完成，error={meta.get('error')!r}"
    assert "error" not in meta, f"异常分支被触发：{meta['error']}"
    assert len(body) > 3000, f"正文过短：{len(body)} 字符（基线约 18000）"

    urls = [item["url"] for item in meta["sources"]]
    assert urls, "真实链路未产出任何来源，检索通道可能全部失败"
    assert len(urls) == len(set(urls)), "sources 存在重复条目"
    for url in urls:
        assert url.startswith(("http://", "https://")), f"非 http(s) 来源：{url}"
        assert url[-1] not in TRAILING_JUNK, f"来源尾部残留标点：{url!r}"
