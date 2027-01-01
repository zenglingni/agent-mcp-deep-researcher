r"""分层测试共用的离线替身与请求助手（变更 20270101-test-pyramid）。

为什么单独成文件、而不是放进 conftest：
    这里是**类与纯函数**（替身 MCP 客户端 / 替身 agent / 替身流式模型 / POST 封装），
    既要被 `test_component.py` 用，也要被 `test_contract.py` 用。
    做成 fixture 会把「构造替身」与「断言替身入参」耦合，反而更难读。
    文件名为 `_fakes.py`（不以 test_ 开头），pytest 不会把它当测试模块收集。

依赖顺序：本模块 import client_server，因此必须由 conftest.py 先把假环境变量设好。
"""

import json

import client_server
from fastapi.testclient import TestClient

STREAM_MARKER = "ENDOFTEXTSTREAM"
REPORT_TEXT = "# 报告标题\n\n正文第一段。\n正文第二段。\n"


class _Chunk:
    """模拟 LangChain 流式 chunk，只暴露业务代码读取的 content 属性。"""

    def __init__(self, content: str) -> None:
        self.content = content


class _Msg:
    """模拟 agent 消息；type 必须为 'tool' 才会被 gathered_information 逻辑收集。"""

    def __init__(self, content: str, type_: str) -> None:
        self.content = content
        self.type = type_


class _Model:
    """替换 ChatOpenAI：astream 返回预设片段，并记录每次收到的提示词。"""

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
    """替换 create_react_agent 的返回值：返回预设消息，或按需抛异常。"""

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
    """替换 MultiServerMCPClient：不连接 :8000 的 SSE 服务，直接给空工具表。"""

    def __init__(self, *_a, **_k) -> None:
        pass

    async def get_tools(self):
        return []


class _BareToolMsg:
    """只有 type、没有 content 属性的消息替身（模拟不完整的 MCP 消息）。"""

    type = "tool"


def _post(
    monkeypatch,
    agent: _Agent,
    model=None,
    sink: dict | None = None,
    payload: dict | None = None,
) -> str:
    """跑一次被 mock 的 POST /research，返回原始响应文本。

    sink 用于捕获 create_react_agent 的入参，供 R-12 断言 model/tools 的绑定顺序。
    """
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


def _post_case(monkeypatch, messages=None, chunks=None) -> str:
    """可变输入的 POST 封装：支持多条消息与自定义报告片段。"""
    monkeypatch.setattr(client_server, "MultiServerMCPClient", _MCP)
    monkeypatch.setattr(client_server, "create_react_agent", lambda *_a, **_k: _Agent(messages or []))
    monkeypatch.setattr(client_server, "model", _Model(chunks))
    with TestClient(client_server.app) as client:
        response = client.post("/research", json={"topic": "t", "depth": "shallow", "format": "markdown"})
    assert response.status_code == 200
    return response.text


def _split_meta(raw: str) -> tuple[str, dict]:
    """按分界符切出正文与末尾元数据 JSON；缺分界符直接失败（分帧协议被破坏）。"""
    assert STREAM_MARKER in raw, f"缺少分界符，流式协议被破坏:\n{raw[:300]}"
    body, meta_text = raw.split(STREAM_MARKER, 1)
    return body, json.loads(meta_text.strip().splitlines()[-1])
