r"""/research 流式契约用例（P0/P1）。

覆盖：
- P0 正常流程：分界符存在、report_complete=true、sources 归一化、正文完整
- P0 正文 URL 不进入 sources
- P1 异常流程：agent 抛错时必须仍带分界符且 report_complete=false、error 非空
- P1 工具输出为空时不崩，sources 为空

不覆盖：真实 MCP/LLM 链路（属集成用例，须显式开启）。
"""

import asyncio
import json
import os
import sys
import threading
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

os.environ.setdefault("DeepSeek_R1_0528", "fake-model-for-test")
os.environ.setdefault("OPENAI_API_KEY", "sk-test-placeholder")
os.environ.setdefault("OPENAI_BASE_URL", "http://127.0.0.1:1/v1")

import client_server  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

STREAM_MARKER = "ENDOFTEXTSTREAM"
REPORT_TEXT = "# 报告标题\n\n正文第一段。\n正文第二段。\n"


class _Chunk:
    def __init__(self, content: str) -> None:
        self.content = content


class _Msg:
    def __init__(self, content: str, type_: str) -> None:
        self.content = content
        self.type = type_


class _Model:
    def __init__(self, chunks: list[str] | None = None) -> None:
        self._chunks = chunks if chunks is not None else [REPORT_TEXT]
        # 记录每次 astream 收到的提示词，供 R-12 断言「工具输出被拼进报告提示词」
        self.prompts: list[str] = []

    def astream(self, prompt: str):
        self.prompts.append(prompt)

        async def _gen():
            for piece in self._chunks:
                yield _Chunk(piece)

        return _gen()


class _Agent:
    def __init__(self, messages=None, exc: Exception | None = None) -> None:
        self._messages = messages or []
        self._exc = exc
        # 记录每次 ainvoke 的入参，供 R-11 断言 recursion_limit 与提示词内容
        self.calls: list[tuple[dict, dict | None]] = []

    async def ainvoke(self, payload: dict, config: dict | None = None):
        self.calls.append((payload, config))
        if self._exc:
            raise self._exc
        return {"messages": self._messages}


class _MCP:
    def __init__(self, *_a, **_k) -> None:
        pass

    async def get_tools(self):
        return []


def _post(
    monkeypatch,
    agent: _Agent,
    model=None,
    sink: dict | None = None,
    payload: dict | None = None,
) -> str:
    # sink 用于捕获 create_react_agent 的入参，供 R-12 断言 model/tools 的绑定顺序
    captured = sink if sink is not None else {}

    def _make_agent(bound_model, tools):
        captured["model"] = bound_model
        captured["tools"] = tools
        return agent

    request_body = payload if payload is not None else {"topic": "t", "depth": "shallow", "format": "markdown"}

    monkeypatch.setattr(client_server, "MultiServerMCPClient", _MCP)
    monkeypatch.setattr(client_server, "create_react_agent", _make_agent)
    monkeypatch.setattr(client_server, "model", model or _Model())
    with TestClient(client_server.app) as client:
        response = client.post("/research", json=request_body)
    assert response.status_code == 200
    return response.text


def _split_meta(raw: str) -> tuple[str, dict]:
    assert STREAM_MARKER in raw, f"缺少分界符，流式协议被破坏:\n{raw[:300]}"
    body, meta_text = raw.split(STREAM_MARKER, 1)
    return body, json.loads(meta_text.strip().splitlines()[-1])


def test_success_path_contract(monkeypatch) -> None:
    tool_output = '[{"url": "https://Example.com/a/?q=1"}, {"url": "https://example.com/a"}]'
    body, meta = _split_meta(_post(monkeypatch, _Agent([_Msg(tool_output, "tool")])))

    assert meta["report_complete"] is True
    assert "error" not in meta
    assert meta["sources"] == [{"url": "https://example.com/a"}]
    assert "报告标题" in body


def test_body_urls_not_counted_as_sources(monkeypatch) -> None:
    """R-02：正文中出现的 URL 不得计入 sources，sources 只来自工具输出。"""
    # Arrange
    tool_url = "https://example.com/from-tool"
    body_only_url = "https://report-only.example.org/gamma"
    report = f"# 报告标题\n\n工具结论见 {tool_url}，另参考 {body_only_url}。\n"

    # Act
    body, meta = _split_meta(_post(monkeypatch, _Agent([_Msg(tool_url, "tool")]), model=_Model([report])))

    # Assert
    urls = [s["url"] for s in meta["sources"]]
    assert urls == [tool_url]
    assert not any("report-only" in url for url in urls)
    # 反证：正文确实带了该 URL，否则上面的断言无法证明「正文 URL 被排除」
    assert body_only_url in body


def test_error_branch_keeps_marker_and_flags_incomplete(monkeypatch) -> None:
    _body, meta = _split_meta(_post(monkeypatch, _Agent(exc=RuntimeError("boom"))))

    assert meta["report_complete"] is False
    assert meta.get("error")
    assert "boom" in meta["error"]
    assert meta["sources"] == []


def test_should_skip_empty_chunks_when_model_returns_blank_pieces(monkeypatch) -> None:
    """R-10：模型返回 content 为空的块时应跳过，不污染正文，也不影响分帧协议。"""
    # Arrange
    tool_msg = _Msg("https://example.com/from-tool", "tool")
    model = _Model(["", REPORT_TEXT, ""])

    # Act
    body, meta = _split_meta(_post(monkeypatch, _Agent([tool_msg]), model=model))

    # Assert
    assert meta["report_complete"] is True
    # 结构固定为：心跳换行 + 正文 + 分界符前导换行；
    # 空块必须被跳过，不得在正文中留下额外空串或换行
    assert body == "\n" + REPORT_TEXT + "\n"


def test_empty_tool_output_does_not_crash(monkeypatch) -> None:
    body, meta = _split_meta(_post(monkeypatch, _Agent([])))

    assert meta["report_complete"] is True
    assert meta["sources"] == []
    assert "报告标题" in body


# ------------------------------------------------- R-05 ~ R-08、CTR-06/07、DCN-01


def _post_case(monkeypatch, messages=None, chunks=None) -> str:
    """可变输入的 POST 封装：支持多条消息与自定义报告片段。"""
    monkeypatch.setattr(client_server, "MultiServerMCPClient", _MCP)
    monkeypatch.setattr(client_server, "create_react_agent", lambda *_a, **_k: _Agent(messages or []))
    monkeypatch.setattr(client_server, "model", _Model(chunks))
    with TestClient(client_server.app) as client:
        response = client.post("/research", json={"topic": "t", "depth": "shallow", "format": "markdown"})
    assert response.status_code == 200
    return response.text


def test_should_merge_urls_from_multiple_tool_messages(monkeypatch) -> None:
    """R-05：多条 tool 消息中的 URL 应全部收集。"""
    # Arrange
    messages = [_Msg("https://example.com/first", "tool"), _Msg("https://example.com/second", "tool")]

    # Act
    _body, meta = _split_meta(_post_case(monkeypatch, messages=messages))

    # Assert
    assert sorted(s["url"] for s in meta["sources"]) == [
        "https://example.com/first",
        "https://example.com/second",
    ]


def test_should_ignore_urls_from_non_tool_messages(monkeypatch) -> None:
    """R-06：human/ai 类型消息中的 URL 不属于工具输出，不得计入 sources。"""
    # Arrange
    messages = [
        _Msg("https://example.com/from-tool", "tool"),
        _Msg("https://example.com/from-human", "human"),
        _Msg("https://example.com/from-ai", "ai"),
    ]

    # Act
    _body, meta = _split_meta(_post_case(monkeypatch, messages=messages))

    # Assert
    assert [s["url"] for s in meta["sources"]] == ["https://example.com/from-tool"]


def test_should_extract_url_when_tool_content_is_block_list(monkeypatch) -> None:
    """R-07：tool 消息 content 为内容块列表（[{"type":"text","text":...}]）时仍能抽取。"""
    # Arrange
    blocks = [{"type": "text", "text": "结果见 https://example.com/from-blocks"}]
    messages = [_Msg(blocks, "tool")]

    # Act
    _body, meta = _split_meta(_post_case(monkeypatch, messages=messages))

    # Assert
    assert [s["url"] for s in meta["sources"]] == ["https://example.com/from-blocks"]


def test_should_return_all_sources_when_report_is_large(monkeypatch) -> None:
    """R-08：正文 50KB、工具输出含 20 个不同来源时，sources 不被截断。"""
    # Arrange
    tool_urls = [f"https://example.com/page-{i}" for i in range(20)]
    messages = [_Msg(" ".join(tool_urls), "tool")]
    big_report = ["# 大报告\n\n", "正文段落。" * 20000]

    # Act
    body, meta = _split_meta(_post_case(monkeypatch, messages=messages, chunks=big_report))

    # Assert
    assert len(body) > 50000
    assert len(meta["sources"]) == 20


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


def test_should_keep_sources_subset_of_tool_output(monkeypatch) -> None:
    """DCN-01：sources ⊆ 工具输出中出现的 URL 归一化集合。"""
    # Arrange
    tool_urls = {"https://example.com/one", "https://example.com/two"}
    messages = [_Msg(" ".join(tool_urls) + ' "https://example.com/two/",', "tool")]

    # Act
    _body, meta = _split_meta(_post_case(monkeypatch, messages=messages))

    # Assert
    collected = {s["url"] for s in meta["sources"]}
    assert collected == tool_urls


def test_should_tolerate_scalar_tool_content_without_crashing(monkeypatch) -> None:
    """R-09：tool 消息 content 为非 str/非 list（如数字）时不应崩溃，且不产出 sources。"""
    # Arrange
    messages = [_Msg(12345, "tool")]

    # Act
    _body, meta = _split_meta(_post_case(monkeypatch, messages=messages))

    # Assert
    assert meta["report_complete"] is True
    assert meta["sources"] == []


# ---------------------------------------------------------------- R-11、R-12


def test_should_pass_recursion_limit_and_topic_to_agent(monkeypatch) -> None:
    """R-11：agent 调用必须带 recursion_limit=10（曾设为 6 触发 GraphRecursionError）。"""
    # Arrange
    agent = _Agent([_Msg("https://example.com/a", "tool")])

    # Act
    _post(monkeypatch, agent)

    # Assert
    assert agent.calls, "agent 未被调用，说明请求未走到资料收集环节"
    payload, config = agent.calls[0]
    assert config == {"recursion_limit": 10}
    assert "research the following topic: t" in payload["messages"]


def test_should_bind_model_tools_and_inject_gathered_info_into_report_prompt(monkeypatch) -> None:
    """R-12：create_react_agent 必须收到 (model, tools)，且报告提示词必须带上工具输出。"""
    # Arrange
    tool_url = "https://example.com/from-tool"
    agent = _Agent([_Msg(tool_url, "tool")])
    model = _Model()
    sink: dict = {}

    # Act
    _post(monkeypatch, agent, model=model, sink=sink)

    # Assert
    assert sink["model"] is model
    assert sink["tools"] == []
    assert model.prompts, "报告提示词未被生成"
    assert tool_url in model.prompts[-1]


# ------------------------------------------------- M-1：覆盖率工具不计的推导式分支


def test_should_flatten_mixed_block_list() -> None:
    """_content_to_text：内容块列表混入非 dict 项时应逐项转文本，不抛异常。"""
    # Arrange
    blocks = [{"type": "text", "text": "A"}, "raw", 42]

    # Act
    text = client_server._content_to_text(blocks)

    # Assert
    assert text == "A\nraw\n42"


def test_should_treat_block_without_text_key_as_empty() -> None:
    """_content_to_text：内容块缺 text 键时按空串处理，不抛 KeyError。"""
    # Arrange
    blocks = [{"type": "image"}]

    # Act
    text = client_server._content_to_text(blocks)

    # Assert
    assert text == ""


class _BareToolMsg:
    """只有 type、没有 content 属性的消息替身（模拟不完整的 MCP 消息）。"""

    type = "tool"


def test_should_skip_tool_message_without_content_attribute(monkeypatch) -> None:
    """缺 content 属性的消息应被跳过，不影响其他工具来源的收集。"""
    # Arrange
    messages = [_BareToolMsg(), _Msg("https://example.com/ok", "tool")]

    # Act
    _body, meta = _split_meta(_post_case(monkeypatch, messages=messages))

    # Assert
    assert [s["url"] for s in meta["sources"]] == ["https://example.com/ok"]


def test_should_skip_tool_message_with_empty_content(monkeypatch) -> None:
    """content 为空串的 tool 消息应被跳过，不得把空串拼进收集结果。"""
    # Arrange
    messages = [_Msg("", "tool"), _Msg("https://example.com/ok", "tool")]

    # Act
    _body, meta = _split_meta(_post_case(monkeypatch, messages=messages))

    # Assert
    assert [s["url"] for s in meta["sources"]] == ["https://example.com/ok"]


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


# --------------------------------------------- M-6：请求侧边界与配置回退


def test_should_reject_request_without_topic(monkeypatch) -> None:
    """缺 topic 时必须由请求模型拦截为 422，不得进入流式分支。"""
    # Arrange
    monkeypatch.setattr(client_server, "MultiServerMCPClient", _MCP)

    # Act
    with TestClient(client_server.app) as client:
        response = client.post("/research", json={"depth": "shallow"})

    # Assert
    assert response.status_code == 422


def test_should_fall_back_to_medium_depth_instruction(monkeypatch) -> None:
    """depth 为非法值时回退 medium 指令，而非抛错或空指令。"""
    # Arrange
    agent = _Agent([_Msg("https://example.com/a", "tool")])

    # Act
    _post(monkeypatch, agent, payload={"topic": "t", "depth": "no-such-depth", "format": "markdown"})

    # Assert
    payload, _config = agent.calls[0]
    assert "comprehensive analysis" in payload["messages"]


def test_should_pass_format_into_report_prompt(monkeypatch) -> None:
    """format 原样进入报告提示词（当前不做枚举校验，属已知弱约束）。"""
    # Arrange
    agent = _Agent([_Msg("https://example.com/a", "tool")])
    model = _Model()

    # Act
    _post(monkeypatch, agent, model=model, payload={"topic": "t", "depth": "shallow", "format": "html"})

    # Assert
    assert "Format: html" in model.prompts[-1]


def test_should_default_mcp_url_when_env_absent(monkeypatch) -> None:
    """未设置 BROWSER_SERVER_URL 时，MCP 连接串回退到 localhost:8000/sse。"""
    # Arrange
    captured: dict = {}

    class _RecordingMCP(_MCP):
        def __init__(self, config=None, **_kwargs) -> None:
            captured["config"] = config

    monkeypatch.delenv("BROWSER_SERVER_URL", raising=False)
    monkeypatch.setattr(client_server, "MultiServerMCPClient", _RecordingMCP)
    monkeypatch.setattr(client_server, "create_react_agent", lambda bound_model, tools: _Agent([]))
    monkeypatch.setattr(client_server, "model", _Model())

    # Act
    with TestClient(client_server.app) as client:
        response = client.post("/research", json={"topic": "t", "depth": "shallow", "format": "markdown"})

    # Assert
    assert response.status_code == 200
    assert captured["config"]["research"]["url"] == "http://localhost:8000/sse"
    assert captured["config"]["research"]["transport"] == "sse"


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

    assert "ENDOFTEXTSTREAM" in rest.decode()
