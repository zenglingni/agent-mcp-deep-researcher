r"""L2 组件测试：单个服务内部的完整装配（变更 20270101-test-pyramid）。

"组件"= 一个服务进程内部的整体，含框架路由/工具注册/UI 组件，但**进程外依赖全部 mock**：
    - `client_server`：FastAPI `TestClient` + 替身 MCP 客户端 / agent / 流式模型
    - `research_server`：直接调用 MCP 工具函数，替身 Agent / arxiv.Client / DocumentConverter
    - `streamlit_app`：`streamlit.testing.v1.AppTest` 驱动 UI，替身 requests.post

本文件回答的问题是：**服务内部装配与业务语义是否还成立**（来源只取工具输出、空块跳过、
提示词带齐参数、异常不外泄成 500 等）。对外形态属 `test_contract.py`，纯函数属 `test_unit.py`。

迁移说明：A 段 16 条用例来自原 `tests/test_research_stream.py`，
**函数体与断言逐字未改**，只调整存放位置与替身导入来源（tests/_fakes.py）。
"""

import asyncio
import json
import subprocess
import sys
from datetime import datetime

import pytest
from _fakes import (
    REPORT_TEXT,
    _Agent,
    _BareToolMsg,
    _MCP,
    _Model,
    _Msg,
    _post,
    _post_case,
    _split_meta,
)
from fastapi.testclient import TestClient

import client_server

pytestmark = pytest.mark.component


# ============================================================================
# A 段：`/research` 装配与来源抽取语义（迁移自 test_research_stream.py）
# ============================================================================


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


# ============================================================================
# B 段：research_server 的 8 个 MCP 工具（替身 browser-use Agent / arxiv / docling）
#
# 这一段回答「工具内部业务语义是否成立」：
#    - 模型返回纯 JSON 时结构化、返回带前言文本时回退原文（20261231 缺陷回归）
#    - num_results 截断与字段缺省值
#    - 论文结果必须过滤掉没有 pdf 链接的条目
#    - OCR 预览按 chunk_size 截断
#    - 三个薄封装工具的参数透传
# ============================================================================


class _AgentRunResult:
    """替身 browser-use 的 AgentHistoryList：只暴露被测代码调用的 final_result()。"""

    def __init__(self, text: str) -> None:
        self._text = text

    def final_result(self) -> str:
        return self._text


class _FakeBrowserAgent:
    """替身 browser_use.Agent：记录构造参数与 max_steps，返回预设文本。"""

    instances: list["_FakeBrowserAgent"] = []
    next_text: str = "[]"
    raise_exc: Exception | None = None

    def __init__(self, task: str, llm=None, **_kwargs) -> None:
        self.task = task
        self.llm = llm
        self.max_steps: int | None = None
        _FakeBrowserAgent.instances.append(self)

    async def run(self, max_steps: int = 0):
        self.max_steps = max_steps
        if _FakeBrowserAgent.raise_exc is not None:
            raise _FakeBrowserAgent.raise_exc
        return _AgentRunResult(_FakeBrowserAgent.next_text)


@pytest.fixture()
def fake_browser_agent(monkeypatch):
    """把 research_server 里的 Agent 换成替身，并重置类级状态，避免用例互相污染。"""
    import research_server

    _FakeBrowserAgent.instances = []
    _FakeBrowserAgent.raise_exc = None
    monkeypatch.setattr(research_server, "Agent", _FakeBrowserAgent)
    return _FakeBrowserAgent


def test_web_search_should_format_json_results(fake_browser_agent) -> None:
    """C-02a：模型返回纯 JSON 数组时，应结构化为「Title/URL/Source/Content」文本。"""
    import research_server

    fake_browser_agent.next_text = (
        '[{"title": "Alpha", "url": "https://example.com/a", "content": "摘要", "source": "baidu"}]'
    )

    out = asyncio.run(research_server.web_search("MCP"))

    assert "Title: Alpha" in out
    assert "URL: https://example.com/a" in out
    assert "Source: baidu" in out
    # 单条结果不应带多条之间的分隔符
    assert "\n\n---\n\n" not in out


def test_web_search_should_keep_raw_text_when_model_prefixes_prose(fake_browser_agent) -> None:
    """C-02b（20261231 缺陷回归）：JSON 前有说明文字时，不能丢弃结果，必须回退原文。"""
    import research_server

    raw = '我需要先说明一下：\n[{"title": "Beta", "url": "https://example.com/b"}]'
    fake_browser_agent.next_text = raw

    out = asyncio.run(research_server.web_search("MCP"))

    assert out == raw


def test_web_search_should_report_parse_error_with_raw_text(fake_browser_agent) -> None:
    """C-02c：以 [ 开头但不是合法 JSON 时，错误信息要带原始文本，便于定位。"""
    import research_server

    fake_browser_agent.next_text = "[{broken json"

    out = asyncio.run(research_server.web_search("MCP"))

    assert out.startswith("Error parsing search results:")
    assert "Raw result: [{broken json" in out


def test_web_search_should_truncate_to_num_results(fake_browser_agent) -> None:
    """C-03a：num_results 必须生效，不能把模型返回的全部结果都塞给上游。"""
    import research_server

    fake_browser_agent.next_text = json.dumps(
        [
            {"title": f"T{i}", "url": f"https://example.com/{i}", "content": "c", "source": "s"}
            for i in range(3)
        ]
    )

    out = asyncio.run(research_server.web_search("MCP", num_results=2))

    assert out.count("Title:") == 2
    assert "T2" not in out


def test_web_search_should_apply_field_defaults(fake_browser_agent) -> None:
    """C-03b：条目缺 title/source 时用默认值，缺 content 时为空串，不能 KeyError。"""
    import research_server

    fake_browser_agent.next_text = '[{"url": "https://example.com/only-url"}]'

    out = asyncio.run(research_server.web_search("MCP"))

    assert "Title: Untitled" in out
    assert "Source: web search" in out


def test_web_search_should_pass_max_steps_and_task(fake_browser_agent) -> None:
    """C-03c：必须限制 max_steps=6（单次检索耗时约束），且任务里带上查询词。"""
    import research_server

    fake_browser_agent.next_text = "[]"

    asyncio.run(research_server.web_search("量子计算"))

    agent = fake_browser_agent.instances[0]
    assert agent.max_steps == 6
    assert "量子计算" in agent.task


def test_web_search_should_propagate_agent_failure(fake_browser_agent) -> None:
    """C-04：Agent 抛错时不得静默吞掉，应由 MCP 层统一暴露为工具失败。"""
    import research_server

    fake_browser_agent.raise_exc = RuntimeError("browser crashed")

    with pytest.raises(RuntimeError, match="browser crashed"):
        asyncio.run(research_server.web_search("MCP"))


def test_browse_url_should_return_plain_text(fake_browser_agent) -> None:
    """C-05：browse_url 必须返回文本，不能把 AgentHistoryList 对象透传给 MCP 层。"""
    import research_server

    fake_browser_agent.next_text = "页面正文"

    out = asyncio.run(research_server.browse_url("https://example.com"))

    assert out == "页面正文"
    assert fake_browser_agent.instances[0].max_steps == 10
    assert "https://example.com" in fake_browser_agent.instances[0].task


class _PlainStringAgent(_FakeBrowserAgent):
    """替身 Agent：run() 直接返回 str（没有 final_result 属性），用于覆盖兼容分支。"""

    next_text = "[]"

    async def run(self, max_steps: int = 0):
        self.max_steps = max_steps
        return type(self).next_text


def test_web_search_should_accept_plain_string_result(monkeypatch) -> None:
    """C-02d：Agent.run 返回裸字符串时（旧版 browser-use）不得崩溃。"""
    import research_server

    _PlainStringAgent.next_text = '[{"title": "Plain", "url": "https://example.com/plain"}]'
    monkeypatch.setattr(research_server, "Agent", _PlainStringAgent)

    out = asyncio.run(research_server.web_search("MCP"))

    assert "URL: https://example.com/plain" in out


def test_browse_url_should_accept_plain_string_result(monkeypatch) -> None:
    """C-05b：browse_url 同样要兼容 run() 返回裸字符串的情况。"""
    import research_server

    _PlainStringAgent.next_text = "裸字符串正文"
    monkeypatch.setattr(research_server, "Agent", _PlainStringAgent)

    assert asyncio.run(research_server.browse_url("https://example.com")) == "裸字符串正文"


class _FakeArxivResult:
    def __init__(self, has_pdf: bool, index: int) -> None:
        links = [f"https://arxiv.org/abs/{index}"]
        if has_pdf:
            links.append(f"https://arxiv.org/pdf/{index}")
        self.links = links
        self.title = f"论文{index}"
        self.summary = "摘要第一行\n摘要第二行"
        self.published = datetime(2027, 1, 1)


class _FakeArxivClient:
    """替身 arxiv.Client：结果集由类属性注入，不联网。"""

    results_data: list = []

    def results(self, _search):
        return iter(_FakeArxivClient.results_data)


def test_search_arxiv_should_filter_results_without_pdf(monkeypatch) -> None:
    """C-06：没有 pdf 链接的论文必须被过滤（下游 extract_article_content 依赖 pdf 链接）。"""
    import research_server

    _FakeArxivClient.results_data = [_FakeArxivResult(True, 1), _FakeArxivResult(False, 2)]
    monkeypatch.setattr(research_server.arxiv, "Client", _FakeArxivClient)

    out = asyncio.run(research_server.get_articles("MCP", 5))

    assert "论文1" in out
    assert "论文2" not in out
    assert "PDF Url: https://arxiv.org/pdf/1" in out


def test_search_arxiv_should_join_multiple_articles(monkeypatch) -> None:
    import research_server

    _FakeArxivClient.results_data = [_FakeArxivResult(True, 1), _FakeArxivResult(True, 2)]
    monkeypatch.setattr(research_server.arxiv, "Client", _FakeArxivClient)

    out = asyncio.run(research_server.get_articles("MCP", 5))

    assert out.count("\n\n-------\n\n") == 1


class _FakeDocument:
    def __init__(self, markdown: str) -> None:
        self._markdown = markdown

    def export_to_markdown(self) -> str:
        return self._markdown


class _FakeConversion:
    def __init__(self, markdown: str) -> None:
        self.document = _FakeDocument(markdown)


class _FakeConverter:
    markdown: str = "首页\n\n正文内容"

    def convert(self, _url):
        return _FakeConversion(_FakeConverter.markdown)


def test_extract_article_content_should_strip_ocr_output(monkeypatch) -> None:
    """C-07a：OCR 结果前后空白必须去掉，避免污染下游提示词。"""
    import research_server

    _FakeConverter.markdown = "  首页\n正文  "
    monkeypatch.setattr(research_server, "DocumentConverter", _FakeConverter)

    out = asyncio.run(research_server.get_article_content("https://arxiv.org/pdf/1"))

    assert out == "首页\n正文"


def test_get_article_preview_should_respect_chunk_size(monkeypatch) -> None:
    """C-07b：预览必须按 chunk_size 截断，不能整篇返回。"""
    import research_server

    _FakeConverter.markdown = "A" * 500
    monkeypatch.setattr(research_server, "DocumentConverter", _FakeConverter)
    monkeypatch.setattr(research_server.tiktoken, "encoding_for_model", lambda _n: _CharEncoder())

    out = asyncio.run(research_server.get_article_first_lines("https://arxiv.org/pdf/1", chunk_size=50))

    assert 0 < len(out) < 500


class _CharEncoder:
    """一字符一 token 的替身 encoder，避免 tiktoken 首次使用联网下载 BPE。"""

    def encode(self, text: str) -> list[str]:
        return list(text)


def test_thin_wrappers_should_delegate_arguments(monkeypatch) -> None:
    """C-08：三个薄封装必须原样透传参数（改错会导致工具调用静默失效）。"""
    import research_server

    calls: dict = {}

    def _fake_search(q):
        calls["search"] = q
        return "ok"

    def _fake_read_link(url):
        calls["link"] = url
        return "ok"

    def _fake_translate(text, target_language="zh"):
        calls["tr"] = (text, target_language)
        return "ok"

    monkeypatch.setattr(research_server, "search_by_tavily", _fake_search)
    monkeypatch.setattr(research_server, "read_link", _fake_read_link)
    monkeypatch.setattr(research_server, "translate_text", _fake_translate)

    assert asyncio.run(research_server.search_by_api_tool("MCP")) == "ok"
    assert asyncio.run(research_server.link_reader("https://example.com")) == "ok"
    assert asyncio.run(research_server.translator("hello", lang="ja")) == "ok"

    assert calls["search"] == "MCP"
    assert calls["link"] == "https://example.com"
    assert calls["tr"] == ("hello", "ja")


# ----------------------------------------------------------------------------
# C-17 启动期依赖边界（变更 20270101-lazy-import）
#
# 为什么必须在**子进程**里断言：pytest 主进程在 C-02x / C-07x 等用例里已经
# monkeypatch 过 research_server.Agent / DocumentConverter，这两步取旧值就会把
# docling / browser_use 真正导进 sys.modules；在主进程里断言「导入后不含这两个包」
# 必然是假阴性（永远看到"已加载"）。
#
# 本用例只看装配边界，不测耗时——耗时属 L8 性能层的 P-06。
# ----------------------------------------------------------------------------

# 子进程探针代码。用 __SRC__ 占位而非 f-string：探针里有大量 JSON 花括号，
# f-string 需要成对转义，既易错又难读。
_BOOTSTRAP_PROBE = '''
import json
import sys

sys.path.insert(0, __SRC__)

import research_server


def _loaded(prefix):
    """判断某个包（含子模块）是否已进入 sys.modules。"""
    return any(name == prefix or name.startswith(prefix + ".") for name in sys.modules)


print(json.dumps({
    "docling_loaded": _loaded("docling"),
    "browser_use_loaded": _loaded("browser_use"),
    "lazy_names": sorted(getattr(research_server, "_LAZY_IMPORTS", {})),
    "has_module_getattr": callable(getattr(research_server, "__getattr__", None)),
}))
'''


def test_import_should_not_pull_heavy_dependencies(repo_root) -> None:
    """C-17：导入 research_server 不得把 docling / browser_use 拉进内存（启动耗时纪律）。

    这两个包只被 `get_article_content_str()` 与 `web_search()` / `browse_url()` 使用，
    放在模块顶层会让进程启动、以及每个导入它的测试都白付约 8.2 秒。
    """
    probe = _BOOTSTRAP_PROBE.replace("__SRC__", repr(str(repo_root / "src")))

    completed = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )

    assert completed.returncode == 0, f"子进程导入 research_server 失败：{completed.stderr[-2000:]}"
    payload = json.loads(completed.stdout.strip().splitlines()[-1])

    # 核心断言：启动期不得触碰重依赖
    assert payload["docling_loaded"] is False, "导入期就加载了 docling，冷启动会被拖慢约 6 秒"
    assert payload["browser_use_loaded"] is False, "导入期就加载了 browser_use，冷启动会被拖慢约 2 秒"

    # 惰性表必须恰好覆盖这两个名字，否则工具首次调用会 NameError
    assert payload["lazy_names"] == ["Agent", "DocumentConverter"]

    # 模块级 __getattr__ 是"属性访问仍可用"的前提（既有用例靠它注入替身）
    assert payload["has_module_getattr"] is True


# ============================================================================
# C 段：streamlit_app（AppTest 驱动真实 UI 组件，替身 requests.post）
#
# 这一段回答「UI 是否把服务端结果正确呈现给用户」，重点保护 20261231 的
# 「服务端错误被吞成 Empty response」缺陷：错误必须透出到 st.error。
# ============================================================================


class _StreamResponse:
    """替身 requests 流式响应：iter_lines() 逐行产出 bytes。"""

    def __init__(self, lines: list[str]) -> None:
        self._lines = lines

    def raise_for_status(self) -> None:
        return None

    def iter_lines(self):
        for line in self._lines:
            yield line.encode("utf-8")


def _new_report_app(repo_root):
    """打开一个已点过「New Report」的 AppTest 实例（后续用例都从这里开始）。"""
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(repo_root / "src" / "streamlit_app.py"), default_timeout=30)
    at.run()
    at.button(key="new_report_btn").click().run()
    return at


def test_streamlit_should_show_welcome_when_no_report(repo_root) -> None:
    """C-09：首次进入且无报告时，必须给出引导文案 + 可点击示例主题，而不是空白页。

    20270101-ui-redesign 修正：空状态由「一句 st.info 提示」升级为
    「引导文案（st.markdown）+ 3 个示例主题按钮」，故断言从 `at.info` 改为 `at.markdown`
    与按钮集合；同时校验 CSS 注入块确实进入渲染输出。
    20270101-ui-zh-cn-auth 修正：文案中文化，断言由英文 `Pick a starting point` 改为中文
    「选一个起点」（spec §5.1 已登记，红→绿证据见 test-plan.md）。
    """
    import streamlit_app
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(repo_root / "src" / "streamlit_app.py"), default_timeout=30)
    at.run()

    assert not at.exception
    rendered = "\n".join(item.value for item in at.markdown)
    # 样式块注入点存在（只能证明「注入了」，能否在浏览器生效需人工目视）
    assert "stAppViewContainer" in rendered
    # 引导文案以 muted caption 呈现
    assert any("选一个起点" in item.value for item in at.caption)
    # 3 个示例主题必须都可点击（侧栏 New Report 也在 at.button 里，故用包含关系）
    labels = {item.label for item in at.button}
    assert set(streamlit_app.EXAMPLE_TOPICS) <= labels


def test_streamlit_new_report_should_expose_form(repo_root) -> None:
    """C-10：新建报告后必须出现主题输入框与提交/清空按钮。

    20270101-ui-redesign 修正：输入框 label 由 `Research Topic` 改为句首大写的
    `Research topic`；`Clear` 降级为表单外的次操作按钮（key=`clear_btn`）。
    20270101-ui-zh-cn-auth 修正：label 中文化为「研究主题」，按钮为「生成报告」/「清空」。
    """
    at = _new_report_app(repo_root)

    assert not at.exception
    assert [item.label for item in at.text_input] == ["研究主题"]
    labels = [item.label for item in at.button]
    assert "生成报告" in labels
    assert "清空" in labels


def test_streamlit_should_render_report_and_sources(repo_root, monkeypatch) -> None:
    """C-11：正常流应渲染报告正文，并在来源页展示从服务端拿到的 sources。"""
    import requests
    import streamlit_app

    lines = [
        "# 报告标题",
        "正文第一段。",
        '{"report_complete": true, "sources": [{"url": "https://example.com/a"}]}',
    ]
    monkeypatch.setattr(requests, "post", lambda *a, **k: _StreamResponse(lines))
    monkeypatch.setattr(streamlit_app.st, "rerun", lambda: None)

    at = _new_report_app(repo_root)
    at.text_input[0].set_value("MCP 是什么")
    at.button(key="FormSubmitter:research_form-生成报告").click().run()

    assert not at.exception
    # 报告正文与来源列表都以 Markdown 元素呈现（来源在 Sources 标签页内）
    rendered = "\n".join(item.value for item in at.markdown)
    assert "报告标题" in rendered
    assert "https://example.com/a" in rendered


def test_streamlit_should_surface_server_error(repo_root, monkeypatch) -> None:
    """C-12（20261231 缺陷回归）：服务端 error JSON 必须透出为 st.error，不能被当成 sources。"""
    import requests
    import streamlit_app

    lines = ['{"error": "模型额度已用尽", "sources": []}']
    monkeypatch.setattr(requests, "post", lambda *a, **k: _StreamResponse(lines))
    monkeypatch.setattr(streamlit_app.st, "rerun", lambda: None)

    at = _new_report_app(repo_root)
    at.text_input[0].set_value("MCP 是什么")
    at.button(key="FormSubmitter:research_form-生成报告").click().run()

    assert not at.exception
    assert any("模型额度已用尽" in item.value for item in at.error)


def test_streamlit_should_flag_empty_response(repo_root, monkeypatch) -> None:
    """C-13：服务端返回空流时必须显式提示空响应，而不是静默显示空白报告。"""
    import requests
    import streamlit_app

    monkeypatch.setattr(requests, "post", lambda *a, **k: _StreamResponse([]))
    monkeypatch.setattr(streamlit_app.st, "rerun", lambda: None)

    at = _new_report_app(repo_root)
    at.text_input[0].set_value("MCP 是什么")
    at.button(key="FormSubmitter:research_form-生成报告").click().run()

    assert not at.exception
    assert any("空响应" in item.value for item in at.error)


def test_streamlit_should_report_api_connection_failure(repo_root, monkeypatch) -> None:
    """C-14：接口不可达时必须提示连接失败，不能停在 loading 或空白页。"""
    import requests
    import streamlit_app

    def _raise(*_a, **_k):
        raise requests.exceptions.ConnectionError("connection refused")

    monkeypatch.setattr(requests, "post", _raise)
    monkeypatch.setattr(streamlit_app.st, "rerun", lambda: None)

    at = _new_report_app(repo_root)
    at.text_input[0].set_value("MCP 是什么")
    at.button(key="FormSubmitter:research_form-生成报告").click().run()

    assert not at.exception
    messages = [item.value for item in at.error]
    # 中文化后两处文案合并为同一句式，需分别匹配（请求层 / 最终态）
    assert any("无法连接研究服务：" in msg for msg in messages)
    assert any("无法连接研究服务，请确认服务已启动。" in msg for msg in messages)


def test_streamlit_clear_button_should_reset_report(repo_root, monkeypatch) -> None:
    """C-15：Clear 必须清空正文与来源，且回到"请输入主题"的引导态。

    20270101-ui-redesign 修正：`Clear` 由 form_submit_button 降级为表单外的
    `st.button(key="clear_btn")`，避免与主提交按钮同级误触发生成；行为断言不变。
    """
    import requests
    import streamlit_app

    lines = ["# 报告标题", '{"report_complete": true, "sources": [{"url": "https://example.com/a"}]}']
    monkeypatch.setattr(requests, "post", lambda *a, **k: _StreamResponse(lines))
    monkeypatch.setattr(streamlit_app.st, "rerun", lambda: None)

    at = _new_report_app(repo_root)
    at.text_input[0].set_value("MCP 是什么")
    at.button(key="FormSubmitter:research_form-生成报告").click().run()
    assert any(item.value for item in at.markdown)

    at.button(key="clear_btn").click().run()

    assert not at.exception
    assert at.session_state["reports"][1]["content"] == ""
    assert any("输入研究主题" in item.value for item in at.info)


def test_streamlit_example_topic_should_prefill_form(repo_root, monkeypatch) -> None:
    """C-18（新增）：点击空状态示例主题应新建报告并预填主题，且不得触发研究请求。"""
    import requests
    import streamlit_app

    def _explode(*_a, **_k):
        raise AssertionError("点击示例主题只是预填表单，不应发起 /research 请求")

    monkeypatch.setattr(requests, "post", _explode)
    monkeypatch.setattr(streamlit_app.st, "rerun", lambda: None)

    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(repo_root / "src" / "streamlit_app.py"), default_timeout=30)
    at.run()
    at.button(key="example_0").click().run()
    # 点击后状态已变，再跑一次让表单分支渲染出来
    at.run()

    assert not at.exception
    assert at.session_state["reports"], "点击示例主题后必须新建一份报告"
    assert [item.value for item in at.text_input] == [streamlit_app.EXAMPLE_TOPICS[0]]


def test_streamlit_save_report_should_write_utf8(tmp_path) -> None:
    """C-16：save_report 必须按 UTF-8 落盘，中文不能乱码。"""
    import streamlit_app

    target = tmp_path / "report.md"

    assert streamlit_app.save_report("# 中文标题", str(target)) == str(target)
    assert target.read_text(encoding="utf-8") == "# 中文标题"


# client_server.py:265 的线上分帧形态是 `\nENDOFTEXTSTREAM\n{json}`
_MARKER = "ENDOFTEXTSTREAM"


def test_streamlit_should_strip_stream_marker_from_report_body(repo_root, monkeypatch) -> None:
    """C-19（20270101 缺陷回归）：协议分界符不得出现在正文与导出内容里。

    旧实现按「非 JSON 行即正文」拼接，`iter_lines()` 把分界符切成独占一行后就被计入
    content，于是每份报告末尾多一行全大写串，并随 Download Markdown 一起导出。
    """
    import requests
    import streamlit_app

    lines = [
        "# 报告标题",
        "正文第一段。",
        "",
        _MARKER,
        '{"report_complete": true, "sources": [{"url": "https://example.com/a"}]}',
    ]
    monkeypatch.setattr(requests, "post", lambda *a, **k: _StreamResponse(lines))
    monkeypatch.setattr(streamlit_app.st, "rerun", lambda: None)

    at = _new_report_app(repo_root)
    at.text_input[0].set_value("MCP 是什么")
    at.button(key="FormSubmitter:research_form-生成报告").click().run()

    assert not at.exception
    # 正文与来源仍要正常解析（不能为了去标记而吞掉内容）
    rendered = "\n".join(item.value for item in at.markdown)
    assert "报告标题" in rendered
    assert "https://example.com/a" in rendered
    # 分界符不得进入渲染输出，也不得进入会话里的正文（导出文件取的就是它）
    assert _MARKER not in rendered
    assert _MARKER not in at.session_state["reports"][1]["content"]