r"""L3 契约测试：`POST /research` 的对外承诺（变更 20270101-test-pyramid）。

本层只回答一个问题：**对外形态有没有变**。因此断言集中在
    1. 请求侧：缺字段是否被请求模型拦截（422）
    2. 响应侧：`text/plain` 流、`ENDOFTEXTSTREAM` 分界符、末尾元数据的键集合
    3. 分帧时序：心跳是否**增量**下发（整体缓冲会让长耗时请求被判空响应）
    4. 客户端兼容：旧客户端「逐行找 JSON」的启发式仍能解析

不覆盖：内部装配细节与来源抽取语义（属 test_component.py）、真实链路（属 test_integration.py）。

迁移说明：本文件 8 条用例来自原 `tests/test_research_stream.py`，
**函数体与断言逐字未改**，只调整存放位置与替身导入来源（tests/_fakes.py）。
"""

import asyncio
import json
import threading

import pytest
from _fakes import (
    STREAM_MARKER,
    _Agent,
    _MCP,
    _Model,
    _Msg,
    _post,
    _post_case,
    _split_meta,
)
from fastapi.testclient import TestClient

import client_server

pytestmark = pytest.mark.contract


# --------------------------------------------------------------- 正常路径与分帧


def test_success_path_contract(monkeypatch) -> None:
    """成功帧的对外形状：report_complete 为 True、无 error 字段、来源按归一化规则去重。"""
    tool_output = '[{"url": "https://Example.com/a/?q=1"}, {"url": "https://example.com/a"}]'
    body, meta = _split_meta(_post(monkeypatch, _Agent([_Msg(tool_output, "tool")])))

    assert meta["report_complete"] is True
    assert "error" not in meta
    assert meta["sources"] == [{"url": "https://example.com/a"}]
    assert "报告标题" in body


def test_error_branch_keeps_marker_and_flags_incomplete(monkeypatch) -> None:
    """异常分支也必须发分界符并把 report_complete 置 False，否则客户端无法识别失败。"""
    _body, meta = _split_meta(_post(monkeypatch, _Agent(exc=RuntimeError("boom"))))

    assert meta["report_complete"] is False
    assert meta.get("error")
    assert "boom" in meta["error"]
    assert meta["sources"] == []


def test_should_emit_heartbeat_before_report_content(monkeypatch) -> None:
    """CTR-06：响应首字节为心跳换行，其后才是正文与分界符（组件层等价验证）。"""
    # Arrange
    messages = [_Msg("https://example.com/a", "tool")]

    # Act
    raw = _post_case(monkeypatch, messages=messages)

    # Assert
    assert raw.startswith("\n"), "首字节应为心跳换行"
    assert raw.index("报告标题") > 0, "正文应在心跳之后"
    assert raw.index(STREAM_MARKER) > raw.index("报告标题"), "分界符应在正文之后"


def test_should_stay_parseable_by_legacy_client_heuristic(monkeypatch) -> None:
    """CTR-07：沿用旧客户端「逐行找 JSON」的启发式，归一化后的响应仍可解析。"""
    # Arrange
    messages = [_Msg("https://Example.com/a/?q=1", "tool")]
    raw = _post_case(monkeypatch, messages=messages)

    # Act
    parsed_sources = None
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            parsed_sources = json.loads(stripped).get("sources")

    # Assert
    assert parsed_sources == [{"url": "https://example.com/a"}]


# --------------------------------------------- M-4：对外契约的字段集合（成功/失败）


def test_should_expose_exact_metadata_keys_on_success(monkeypatch) -> None:
    """成功元数据必须恰为 report_complete 与 sources 两键，多一个少一个都属契约变更。"""
    # Arrange
    agent = _Agent([_Msg("https://example.com/a", "tool")])

    # Act
    _body, meta = _split_meta(_post(monkeypatch, agent))

    # Assert
    assert set(meta) == {"report_complete", "sources"}
    assert all(set(item) == {"url"} for item in meta["sources"])


def test_should_expose_exact_metadata_keys_on_error(monkeypatch) -> None:
    """异常元数据必须恰为 report_complete、error、sources 三键。"""
    # Arrange
    agent = _Agent(exc=RuntimeError("boom"))

    # Act
    _body, meta = _split_meta(_post(monkeypatch, agent))

    # Assert
    assert set(meta) == {"report_complete", "error", "sources"}


# --------------------------------------------- M-6：请求侧边界


def test_should_reject_request_without_topic(monkeypatch) -> None:
    """缺 topic 时必须由请求模型拦截为 422，不得进入流式分支。"""
    # Arrange
    monkeypatch.setattr(client_server, "MultiServerMCPClient", _MCP)

    # Act
    with TestClient(client_server.app) as client:
        response = client.post("/research", json={"depth": "shallow"})

    # Assert
    assert response.status_code == 422


# --------------------------------------------- M-5：心跳必须增量下发，而非整体缓冲


def test_should_flush_heartbeat_before_agent_finishes(monkeypatch) -> None:
    """M-5：agent 收集资料期间客户端必须已能读到心跳换行，否则长耗时请求会被判空响应。"""
    # Arrange
    gate = threading.Event()

    class _BlockingAgent:
        """一直挂起，直到测试放行，用于模拟耗时数分钟的资料收集。"""

        async def ainvoke(self, payload, config=None):
            while not gate.is_set():
                await asyncio.sleep(0.01)
            return {"messages": []}

    monkeypatch.setattr(client_server, "MultiServerMCPClient", _MCP)
    monkeypatch.setattr(client_server, "create_react_agent", lambda bound_model, tools: _BlockingAgent())
    monkeypatch.setattr(client_server, "model", _Model())
    # 兜底放行：即使断言失败或响应被缓冲，也不会让用例挂死
    safety = threading.Timer(3.0, gate.set)
    safety.start()

    try:
        with TestClient(client_server.app) as client:
            with client.stream(
                "POST",
                "/research",
                json={"topic": "t", "depth": "shallow", "format": "markdown"},
            ) as response:
                raw_iter = response.iter_raw()
                # Act
                first_chunk = next(raw_iter)

                # Assert：心跳先到，且此时 agent 仍未返回
                assert first_chunk == b"\n"
                assert not gate.is_set(), "心跳到达时 agent 仍未返回，说明响应被整体缓冲而非增量下发"

                gate.set()
                rest = b"".join(raw_iter)
    finally:
        safety.cancel()
        gate.set()

    assert STREAM_MARKER in rest.decode()


# ============================================================================
# K-02 ~ K-08：契约快照（请求模型、响应头、分帧唯一性、MCP 工具表与参数）
# ============================================================================


def test_research_request_should_have_contract_defaults() -> None:
    """K-02a：请求模型的缺省值属对外契约，UI 与第三方都依赖它。"""
    request = client_server.ResearchRequest(topic="t")

    assert request.topic == "t"
    assert request.depth == "shallow"
    assert request.format == "markdown"


def test_research_request_should_require_topic() -> None:
    """K-02b：缺 topic 必须在模型层报错（HTTP 层表现为 422）。"""
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        client_server.ResearchRequest()


def test_response_should_be_plain_text_stream(monkeypatch) -> None:
    """K-03：响应必须是 text/plain 流；改成 application/json 会直接破坏现有客户端。"""
    monkeypatch.setattr(client_server, "MultiServerMCPClient", _MCP)
    monkeypatch.setattr(client_server, "create_react_agent", lambda bound_model, tools: _Agent([]))
    monkeypatch.setattr(client_server, "model", _Model())

    with TestClient(client_server.app) as client:
        response = client.post("/research", json={"topic": "t"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")


def test_marker_should_appear_exactly_once_on_success(monkeypatch) -> None:
    """K-04a：分界符只能出现一次；出现两次会让客户端提前截断正文。"""
    raw = _post(monkeypatch, _Agent([_Msg("https://example.com/a", "tool")]))

    assert raw.count(STREAM_MARKER) == 1


def test_marker_should_appear_exactly_once_on_error(monkeypatch) -> None:
    """K-04b：异常分支同样只能有一个分界符，且其后是单行合法 JSON。"""
    raw = _post(monkeypatch, _Agent(exc=RuntimeError("boom")))

    assert raw.count(STREAM_MARKER) == 1
    _body, meta = _split_meta(raw)
    assert meta["report_complete"] is False


# 与 research_server.py 的 @mcp.tool(name=...) 一一对应；改名/删参即视为契约破坏
EXPECTED_TOOL_CONTRACTS: dict[str, tuple[set[str], set[str], dict]] = {
    "web_search": ({"query", "num_results"}, {"query"}, {"num_results": 5}),
    "browse_url": ({"url"}, {"url"}, {}),
    "search_arxiv": ({"query", "max_results"}, {"query", "max_results"}, {}),
    "extract_article_content": ({"article_url"}, {"article_url"}, {}),
    "get_article_preview": ({"article_url", "chunk_size"}, {"article_url"}, {"chunk_size": 1000}),
    "search_by_api": ({"q"}, {"q"}, {}),
    "LinkReader": ({"url"}, {"url"}, {}),
    "Translator": ({"text", "lang"}, {"text"}, {"lang": "zh"}),
}


def test_mcp_tool_names_should_match_contract(mcp_tool_table) -> None:
    """K-06：工具名集合必须精确等于 8 个，且每个都有非空描述（LLM 靠描述选工具）。"""
    assert set(mcp_tool_table) == set(EXPECTED_TOOL_CONTRACTS)
    for name, tool in mcp_tool_table.items():
        assert tool.description, f"工具 {name} 缺少 description，模型无法判断何时调用"


def test_mcp_tool_parameters_should_match_contract(mcp_tool_table) -> None:
    """K-07：参数名、必填性与默认值快照；这些是调用方（LLM 与人工脚本）的直接契约。"""
    for name, (expected_params, expected_required, expected_defaults) in EXPECTED_TOOL_CONTRACTS.items():
        schema = mcp_tool_table[name].inputSchema

        assert set(schema["properties"]) == expected_params, f"{name} 参数集合发生变化"
        assert set(schema.get("required", [])) == expected_required, f"{name} 必填参数发生变化"
        for param, default in expected_defaults.items():
            assert schema["properties"][param].get("default") == default, f"{name}.{param} 默认值发生变化"


def test_sources_items_should_only_carry_url(monkeypatch) -> None:
    """K-08：sources 元素只有 url 一个键；新增 title 等字段属契约变更，需显式决策。"""
    tool_output = '[{"title": "Alpha", "url": "https://example.com/a"}, {"url": "https://example.com/b"}]'
    _body, meta = _split_meta(_post(monkeypatch, _Agent([_Msg(tool_output, "tool")])))

    assert meta["sources"] == [{"url": "https://example.com/a"}, {"url": "https://example.com/b"}]
    assert all(list(item) == ["url"] for item in meta["sources"])
