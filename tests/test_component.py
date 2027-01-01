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
    """agent 未返回任何工具消息时仍要出完整报告与空来源列表，不能因 join 空序列崩溃。"""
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
    """多篇论文按固定分隔符拼进同一字符串返回，保证模型能一次读全。"""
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
    """C-12（20261231 缺陷回归）：服务端 error JSON 必须透出为 st.error，不能被当成 sources。

    20270101-ui-error-dedup 修正断言：错误**仍必须透出**（旧缺陷是把它吞成空响应），
    但不再显示上游原文，改为固定文案；原文只进 `last_server_error` 供排障。
    """
    import requests
    import streamlit_app

    lines = ['{"error": "模型额度已用尽", "sources": []}']
    monkeypatch.setattr(requests, "post", lambda *a, **k: _StreamResponse(lines))
    monkeypatch.setattr(streamlit_app.st, "rerun", lambda: None)

    at = _new_report_app(repo_root)
    at.text_input[0].set_value("MCP 是什么")
    at.button(key="FormSubmitter:research_form-生成报告").click().run()

    assert not at.exception
    assert [item.value for item in at.error] == ["研究服务返回错误，请稍后重试。"]
    assert "模型额度已用尽" not in _page_text(at)
    assert at.session_state["last_server_error"] == "模型额度已用尽"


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
    # 20270101-ui-error-dedup 修正：同一错误只允许一条提示。
    # 旧行为是「请求层报一次 + 调用方再报一次」，页面上出现两条，且第一条带异常原文。
    assert messages == ["无法连接研究服务，请确认服务已启动。"]
    text = _page_text(at)
    for mark in ("ConnectionError", "connection refused", "port=", "host=", "localhost"):
        assert mark not in text, f"页面上出现了内部信息：{mark}"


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


# ============================================================================
# D 段：手机号登录接入（变更 20270101-ui-zh-cn-auth）
#
# 决策前提（technical-proposal.md §12）：
#   - C-01 认证服务 = Supabase Auth（手机 OTP）；C-02 不新增 cookie 组件依赖
#     → 凭证只存 `st.session_state`，刷新即退出登录（方案 A）；
#   - 微信通道后置，本期不实现（C-09），故本段不含扫码用例。
#
# 这一段回答「登录是否真的挡住了生成入口、凭证与会话状态是否被正确维护」：
#   未登录点生成不得发出 /research；登录成功要回到表单并保留主题；
#   退出只清 `auth_*`；401 要提示过期并重新弹登录卡片；未配置认证时行为与现状一致。
# ============================================================================

_AUTH_ENV = {"AUTH_ISSUER": "https://auth.example.test", "AUTH_APP_ID": "test-app-id"}
_AUTH_PHONE = "13800000000"
_AUTH_REPORT_LINES = [
    "# 报告标题",
    '{"report_complete": true, "sources": [{"url": "https://example.com/a"}]}',
]


class _JsonResponse:
    """替身 requests 响应：认证接口是非流式 JSON。"""

    def __init__(self, status_code: int, payload: dict, json_error: bool = False) -> None:
        self.status_code = status_code
        self._payload = payload
        self._json_error = json_error

    def json(self) -> dict:
        if self._json_error:
            raise ValueError("Expecting value: line 1 column 1 (char 0)")
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            import requests

            raise requests.HTTPError(f"{self.status_code}")


class _AuthStub:
    """按 URL 路由的替身 HTTP 端点：Supabase Auth 两条 + `/research` 一条。"""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.payloads: list[tuple[str, dict]] = []
        self.otp_status = 200
        self.verify_status = 200
        self.research_status = 200
        self.otp_exception: Exception | None = None
        self.verify_exception: Exception | None = None
        self.verify_json_error = False
        # 发码失败的真实回包形状由用例注入（变更 20270101-auth-error-mapping）
        self.otp_payload: dict = {"message_id": "msg-1"}
        self.verify_payload: dict = {
            "access_token": "fake-access-token",
            "refresh_token": "fake-refresh-token",
            "user": {"id": "user-1", "phone": _AUTH_PHONE},
        }

    def post(self, url, **kwargs):
        self.calls.append(url)
        self.payloads.append((url, kwargs.get("json") or {}))
        if url.endswith("/auth/v1/otp"):
            if self.otp_exception is not None:
                raise self.otp_exception
            return _JsonResponse(self.otp_status, self.otp_payload)
        if url.endswith("/auth/v1/verify"):
            if self.verify_exception is not None:
                raise self.verify_exception
            return _JsonResponse(self.verify_status, self.verify_payload, json_error=self.verify_json_error)
        if self.research_status != 200:
            return _JsonResponse(self.research_status, {"error": "unauthorized"})
        return _StreamResponse(_AUTH_REPORT_LINES)

    def count(self, suffix: str) -> int:
        return sum(1 for url in self.calls if url.endswith(suffix))

    def body_for(self, suffix: str) -> dict:
        return next(body for url, body in self.payloads if url.endswith(suffix))


def _enable_auth(monkeypatch) -> None:
    for key, value in _AUTH_ENV.items():
        monkeypatch.setenv(key, value)


def _login_panel_open(at) -> bool:
    """登录卡片是否已渲染：以「获取验证码 / 重新获取(ns)」按钮为标志。"""
    return any(label.startswith(("获取验证码", "重新获取")) for label in (item.label for item in at.button))


def test_streamlit_should_block_generate_when_logged_out(repo_root, monkeypatch) -> None:
    """C-20：未登录点「生成报告」不得发起研究请求，而是弹出登录卡片。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.text_input[0].set_value("MCP 是什么")
    at.button(key="FormSubmitter:research_form-生成报告").click().run()

    assert not at.exception
    assert stub.count("/research") == 0
    assert _login_panel_open(at)
    # 被拦截的主题要先记住，登录成功后才有机会回填
    assert at.session_state["auth_pending_topic"] == "MCP 是什么"


def test_streamlit_should_keep_topic_and_close_panel_after_login(repo_root, monkeypatch) -> None:
    """C-21：手机号登录成功后关闭登录卡片，主题仍留在输入框里。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.text_input[0].set_value("量子计算原理")
    at.button(key="FormSubmitter:research_form-生成报告").click().run()
    assert _login_panel_open(at)

    at.text_input(key="auth_phone").set_value(_AUTH_PHONE)
    at.button(key="auth_send_btn").click().run()
    at.text_input(key="auth_code").set_value("123456")
    at.checkbox(key="auth_terms").check().run()
    at.button(key="auth_login_btn").click().run()

    assert not at.exception
    assert stub.count("/auth/v1/otp") == 1
    assert stub.count("/auth/v1/verify") == 1
    assert at.session_state["auth_user"]["phone_masked"] == "138****0000"
    assert at.session_state["auth_token"]["access"] == "fake-access-token"
    assert not _login_panel_open(at)
    assert at.text_input[0].value == "量子计算原理"


def test_streamlit_should_reject_invalid_phone_before_sending_code(repo_root, monkeypatch) -> None:
    """C-22：手机号格式非法时不得请求发码接口，并给出中文校验提示。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    at.text_input(key="auth_phone").set_value("12345")
    at.button(key="auth_send_btn").click().run()

    assert not at.exception
    assert stub.count("/auth/v1/otp") == 0
    assert any("请输入 11 位手机号" in item.value for item in at.error)


def test_streamlit_should_map_invalid_code_to_chinese_message(repo_root, monkeypatch) -> None:
    """C-23：验证码错误时要透出中文文案，且仍保持未登录。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.verify_status = 400
    stub.verify_payload = {"error_code": "otp_expired", "msg": "Token has expired or is invalid"}
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    at.text_input(key="auth_phone").set_value(_AUTH_PHONE)
    at.button(key="auth_send_btn").click().run()
    at.text_input(key="auth_code").set_value("000000")
    at.checkbox(key="auth_terms").check().run()
    at.button(key="auth_login_btn").click().run()

    assert not at.exception
    assert at.session_state["auth_user"] is None
    assert any("验证码错误或已过期，请重新获取" in item.value for item in at.error)
    assert _login_panel_open(at)


def test_streamlit_should_request_research_when_logged_in(repo_root, monkeypatch) -> None:
    """C-24：已登录时点生成应直接发起请求，且不出现登录卡片。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.session_state["auth_user"] = {"id": "user-1", "phone_masked": "138****0000", "nickname": "", "provider": "phone"}
    at.session_state["auth_token"] = {"access": "fake-access-token", "refresh": "", "expires_at": ""}
    at.run()
    at.text_input[0].set_value("MCP 是什么")
    at.button(key="FormSubmitter:research_form-生成报告").click().run()

    assert not at.exception
    assert not _login_panel_open(at)
    assert stub.count("/research") == 1


def test_streamlit_logout_should_clear_auth_but_keep_reports(repo_root, monkeypatch) -> None:
    """C-25：退出登录只清 `auth_*`，不得动 `reports` 等既有会话键。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.session_state["auth_user"] = {"id": "user-1", "phone_masked": "138****0000", "nickname": "", "provider": "phone"}
    at.session_state["auth_token"] = {"access": "fake-access-token", "refresh": "", "expires_at": ""}
    at.run()
    at.button(key="logout_btn").click().run()

    assert not at.exception
    assert at.session_state["auth_user"] is None
    assert at.session_state["auth_token"] is None
    assert len(at.session_state["reports"]) == 1
    assert at.session_state["current_report_id"] == 1


def test_streamlit_should_notice_expired_session_on_401(repo_root, monkeypatch) -> None:
    """C-26：后端返回 401 时提示「登录已过期，请重新登录」并重新弹出登录卡片。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.research_status = 401
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.session_state["auth_user"] = {"id": "user-1", "phone_masked": "138****0000", "nickname": "", "provider": "phone"}
    at.session_state["auth_token"] = {"access": "expired-token", "refresh": "", "expires_at": ""}
    at.run()
    at.text_input[0].set_value("MCP 是什么")
    at.button(key="FormSubmitter:research_form-生成报告").click().run()

    assert not at.exception
    assert at.session_state["auth_user"] is None
    assert any("登录已过期，请重新登录" in item.value for item in at.error)
    assert _login_panel_open(at)


def test_streamlit_should_degrade_when_auth_not_configured(repo_root, monkeypatch) -> None:
    """C-27：未配置认证时无登录入口，生成行为与改造前完全一致。

    认证变量由 `tests/conftest.py` 统一置空（开发者本机 `.env` 里的真实 Supabase 配置
    会被 `load_dotenv()` 每轮灌回，只 delenv 无法隔离），故此处不再单独处理环境。
    """
    import requests

    stub = _AuthStub()
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    labels = {item.label for item in at.button}
    assert "登录" not in labels
    assert not _login_panel_open(at)

    at.text_input[0].set_value("MCP 是什么")
    at.button(key="FormSubmitter:research_form-生成报告").click().run()

    assert not at.exception
    assert stub.count("/research") == 1


def _login(at, *, phone: str = _AUTH_PHONE, code: str = "123456", agreed: bool = True) -> None:
    """登录卡片已打开时走完一次手机号登录（发码 + 校验）。"""
    at.text_input(key="auth_phone").set_value(phone)
    at.button(key="auth_send_btn").click().run()
    at.text_input(key="auth_code").set_value(code)
    if agreed:
        at.checkbox(key="auth_terms").check().run()
    at.button(key="auth_login_btn").click().run()


def test_streamlit_should_apply_configured_session_ttl(repo_root, monkeypatch) -> None:
    """C-28：本地会话有效期取 `AUTH_SESSION_TTL_MIN`（45 分钟 → 约 2700 秒）。"""
    import time

    import requests

    _enable_auth(monkeypatch)
    monkeypatch.setenv("AUTH_SESSION_TTL_MIN", "45")
    stub = _AuthStub()
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    remaining = at.session_state["auth_token"]["expires_at"] - time.time()
    assert 44 * 60 <= remaining <= 46 * 60


def test_streamlit_should_fall_back_to_default_ttl(repo_root, monkeypatch) -> None:
    """C-29：`AUTH_SESSION_TTL_MIN` 非法时不报错，回退默认 120 分钟。"""
    import time

    import requests

    _enable_auth(monkeypatch)
    monkeypatch.setenv("AUTH_SESSION_TTL_MIN", "半小时")
    stub = _AuthStub()
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    remaining = at.session_state["auth_token"]["expires_at"] - time.time()
    assert 119 * 60 <= remaining <= 121 * 60


def test_streamlit_should_map_rate_limited_send(repo_root, monkeypatch) -> None:
    """C-30：发码被限流（429）要透出中文文案，且不得进入倒计时伪造「已发送」。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.otp_status = 429
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    at.text_input(key="auth_phone").set_value(_AUTH_PHONE)
    at.button(key="auth_send_btn").click().run()

    assert any("操作过于频繁，请 1 分钟后再试" in item.value for item in at.error)
    assert at.session_state["auth_code_sent_at"] == 0


def test_streamlit_should_map_send_service_error(repo_root, monkeypatch) -> None:
    """C-31：发码接口 5xx 时提示服务不可用。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.otp_status = 503
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    at.text_input(key="auth_phone").set_value(_AUTH_PHONE)
    at.button(key="auth_send_btn").click().run()

    assert any("登录服务暂时不可用，请稍后重试" in item.value for item in at.error)


def test_streamlit_should_map_send_network_failure(repo_root, monkeypatch) -> None:
    """C-32：发码请求网络异常时提示网络问题（不得把异常原文抛到页面）。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.otp_exception = requests.ConnectionError("connection refused by stub")
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    at.text_input(key="auth_phone").set_value(_AUTH_PHONE)
    at.button(key="auth_send_btn").click().run()

    assert not at.exception
    assert any("网络异常，请检查连接后重试" in item.value for item in at.error)


def test_streamlit_should_require_valid_phone_on_login(repo_root, monkeypatch) -> None:
    """C-33：手机号为空时点「登录」只做本地校验，不请求校验接口。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    at.checkbox(key="auth_terms").check().run()
    at.button(key="auth_login_btn").click().run()

    assert any("请输入 11 位手机号" in item.value for item in at.error)
    assert stub.count("/auth/v1/verify") == 0


def test_streamlit_should_require_six_digit_code(repo_root, monkeypatch) -> None:
    """C-34：验证码位数不对时不得请求校验接口。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    at.text_input(key="auth_phone").set_value(_AUTH_PHONE)
    at.text_input(key="auth_code").set_value("12")
    at.checkbox(key="auth_terms").check().run()
    at.button(key="auth_login_btn").click().run()

    assert any("请输入 6 位验证码" in item.value for item in at.error)
    assert stub.count("/auth/v1/verify") == 0


def test_streamlit_should_require_terms_agreement(repo_root, monkeypatch) -> None:
    """C-35：未勾选协议时不得登录，也不得请求校验接口。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    at.text_input(key="auth_phone").set_value(_AUTH_PHONE)
    at.text_input(key="auth_code").set_value("123456")
    at.button(key="auth_login_btn").click().run()

    assert any("请先阅读并同意用户协议与隐私政策" in item.value for item in at.error)
    assert stub.count("/auth/v1/verify") == 0


def test_streamlit_should_map_verify_service_error(repo_root, monkeypatch) -> None:
    """C-36：校验接口 5xx 时提示服务不可用，且保持未登录。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.verify_status = 502
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    assert at.session_state["auth_user"] is None
    assert any("登录服务暂时不可用，请稍后重试" in item.value for item in at.error)


def test_streamlit_should_map_unparsable_verify_payload(repo_root, monkeypatch) -> None:
    """C-37：校验返回 200 但响应体不是 JSON 时，按服务不可用处理，不得崩溃。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.verify_json_error = True
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    assert not at.exception
    assert at.session_state["auth_user"] is None
    assert any("登录服务暂时不可用，请稍后重试" in item.value for item in at.error)


def test_streamlit_should_mask_nonstandard_phone_from_provider(repo_root, monkeypatch) -> None:
    """C-38：认证服务返回**非中国大陆**号码时脱敏降级为占位符，绝不回显原值。

    2027-01-01 真实链路修正：原用例用 `+8613800000000` 断言 `***`，但 Supabase 真实返回的
    就是 `+86` 前缀号码，该断言把「正常号码」误判为异常。现改为 +1 号码验证降级，
    `+86` 前缀的正向脱敏由 C-44 覆盖。
    """
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.verify_payload = {
        "access_token": "fake-access-token",
        "refresh_token": "fake-refresh-token",
        "user": {"id": "user-1", "phone": "+12025550123"},
    }
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    assert at.session_state["auth_user"]["phone_masked"] == "***"
    rendered = "\n".join(item.value for item in at.caption) + "\n".join(item.value for item in at.markdown)
    assert "12025550123" not in rendered


def test_streamlit_should_require_login_again_after_local_session_expiry(repo_root, monkeypatch) -> None:
    """C-39：本地会话到期（方案 A 无 cookie）后必须回到未登录，生成入口重新被拦截。"""
    import time

    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.session_state["auth_user"] = {"id": "user-1", "phone_masked": "138****0000", "nickname": "", "provider": "phone"}
    at.session_state["auth_token"] = {"access": "stale", "refresh": "", "expires_at": time.time() - 1}
    at.run()
    at.text_input[0].set_value("MCP 是什么")
    at.button(key="FormSubmitter:research_form-生成报告").click().run()

    assert not at.exception
    assert at.session_state["auth_user"] is None
    assert stub.count("/research") == 0
    assert _login_panel_open(at)


def test_streamlit_should_map_verify_network_failure(repo_root, monkeypatch) -> None:
    """C-40：校验验证码时网络异常要提示网络问题，且不得建立会话。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.verify_exception = requests.Timeout("read timeout by stub")
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    assert not at.exception
    assert at.session_state["auth_user"] is None
    assert any("网络异常，请检查连接后重试" in item.value for item in at.error)


def test_streamlit_should_map_verify_risk_control(repo_root, monkeypatch) -> None:
    """C-41：校验接口返回 429 等风控类状态时提示「暂时无法登录」。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.verify_status = 429
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    assert at.session_state["auth_user"] is None
    assert any("该手机号暂时无法登录，请联系管理员" in item.value for item in at.error)


def test_streamlit_should_send_e164_phone_to_provider(repo_root, monkeypatch) -> None:
    """C-42（2027-01-01 文档核对回归）：Supabase 要求 E.164 号码，请求体不得夹带未文档化字段。

    依据 https://supabase.com/docs/guides/auth/phone-login：
        - `POST /auth/v1/otp`  body 只有 `{"phone": "+8613800000000"}`（无 `create_user`）；
        - `POST /auth/v1/verify` body 为 `{"type": "sms", "phone": "...", "token": "..."}`。
    """
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    otp_body = stub.body_for("/auth/v1/otp")
    assert otp_body == {"phone": "+8613800000000"}
    verify_body = stub.body_for("/auth/v1/verify")
    assert verify_body == {"phone": "+8613800000000", "token": "123456", "type": "sms"}


def test_streamlit_should_login_when_verify_returns_tokens_only(repo_root, monkeypatch) -> None:
    """C-43：官方 verify 响应只有 token 字段（无 user），登录仍须成功并用本地号码脱敏。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.verify_payload = {
        "access_token": "fake-access-token",
        "token_type": "bearer",
        "expires_in": 3600,
        "refresh_token": "fake-refresh-token",
    }
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    assert not at.exception
    assert at.session_state["auth_user"]["phone_masked"] == "138****0000"
    assert at.session_state["auth_user"]["id"] == ""
    assert at.session_state["auth_token"]["access"] == "fake-access-token"
    assert not _login_panel_open(at)


def test_streamlit_should_mask_e164_phone_from_provider(repo_root, monkeypatch) -> None:
    """C-44（2027-01-01 真实链路缺陷回归）：认证服务返回 E.164 号码时仍要正确脱敏。

    真实 Supabase `verify` 返回的 `user.phone` 是 `+8618588272091`（13 位数字），
    旧实现只按「数字长度 == 11」判断，导致正常登录后侧栏显示 `***`，
    用户看不到自己的号码。期望：去掉 +86 前缀后按 CN 手机号脱敏。
    """
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.verify_payload = {
        "access_token": "fake-access-token",
        "refresh_token": "fake-refresh-token",
        "user": {"id": "user-1", "phone": "+8618588272091"},
    }
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    assert at.session_state["auth_user"]["phone_masked"] == "185****2091"
    rendered = "\n".join(item.value for item in at.caption)
    assert "185****2091" in rendered
    assert "18588272091" not in rendered


# ============================================================================
# D2 段：登录错误回包细分映射（变更 20270101-auth-error-mapping）
#
# 背景（2027-01-01 真实 Supabase 实测）：
#   - `verify` 对「号码缺 +86」与「验证码错」**都**回 403 `otp_expired`；
#   - `otp` 对「无可用短信通道」回 422 `sms_send_failed`（`msg` 内含供应商原文）。
# 旧实现把除 429/5xx 外的一切 4xx 折叠成「验证码错误或已过期」，排障无法区分。
#
# 这一段锁定三件事：
#   1) 按响应体 `error_code` 细分文案（三类新增，未知码回落现状）；
#   2) 上游 `msg` / 供应商名 / 项目域名**不得**出现在页面任何可见文本里；
#   3) 最近一次错误码只进会话（`auth_last_error_code`），不展示。
# ============================================================================

# 上游原文特征词：页面可见文本里出现任何一个都算泄漏
_UPSTREAM_LEAK_MARKS = (
    "twilio",
    "20003",
    "Error sending",
    "invalid username",
    "supabase.co",
    "Token has expired",
    "otp_expired",
    "sms_send_failed",
)


def _page_text(at) -> str:
    """拼接页面可见文本，用于「不得透出上游原文」的反向断言。"""
    parts: list[str] = []
    for attr in ("error", "warning", "info", "success", "markdown", "caption"):
        parts.extend(getattr(item, "value", "") or "" for item in getattr(at, attr, ()))
    return "\n".join(parts)


def test_streamlit_should_explain_sms_channel_failure(repo_root, monkeypatch) -> None:
    """C-45：发码通道不可用（422 `sms_send_failed`）不能显示成「服务不可用」。

    真实回包 `msg` 含 Twilio 账号错误，既不能用来判断文案，更不能透到页面。
    """
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.otp_status = 422
    stub.otp_payload = {
        "code": 422,
        "error_code": "sms_send_failed",
        "msg": (
            "Error sending confirmation OTP to provider: Authentication Error - invalid username "
            "More information: https://www.twilio.com/docs/errors/20003"
        ),
    }
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    at.text_input(key="auth_phone").set_value(_AUTH_PHONE)
    at.button(key="auth_send_btn").click().run()

    assert not at.exception
    assert any("验证码发送失败，请联系管理员" in item.value for item in at.error)
    leaked = [mark for mark in _UPSTREAM_LEAK_MARKS if mark in _page_text(at)]
    assert leaked == [], f"页面透出了上游原文：{leaked}"
    assert at.session_state["auth_last_error_code"] == "sms_send_failed"
    # 发码失败不得进入 60 秒倒计时，否则用户被锁住 1 分钟
    assert at.session_state["auth_code_sent_at"] == 0


def test_streamlit_should_explain_disabled_account(repo_root, monkeypatch) -> None:
    """C-46：`verify` 回账号类错误码（`signup_disabled`）时提示号码不可登录。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.verify_status = 403
    stub.verify_payload = {"code": 403, "error_code": "signup_disabled", "msg": "Signups not allowed for this instance"}
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    assert not at.exception
    assert at.session_state["auth_user"] is None
    assert any("该手机号无法登录，请联系管理员" in item.value for item in at.error)
    assert at.session_state["auth_last_error_code"] == "signup_disabled"


def test_streamlit_should_explain_malformed_phone_from_provider(repo_root, monkeypatch) -> None:
    """C-47：`verify` 回格式类错误码（`validation_failed`）时提示检查号码格式。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.verify_status = 422
    stub.verify_payload = {"code": 422, "error_code": "validation_failed", "msg": "Unable to validate phone"}
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    assert not at.exception
    assert at.session_state["auth_user"] is None
    assert any("手机号格式不正确，请检查后重试" in item.value for item in at.error)
    assert at.session_state["auth_last_error_code"] == "validation_failed"


def test_streamlit_should_map_verify_rate_limit_by_error_code(repo_root, monkeypatch) -> None:
    """C-48：`verify` 429 且带限流错误码时按「操作过于频繁」提示。

    与 C-41（429 但无 `error_code`）区分：无错误码时仍走既有兜底文案，
    证明细分是「错误码优先、状态码兜底」，不破坏既有行为。
    """
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.verify_status = 429
    stub.verify_payload = {"code": 429, "error_code": "over_sms_send_rate_limit", "msg": "Too many requests"}
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    assert not at.exception
    assert at.session_state["auth_user"] is None
    assert any("操作过于频繁，请 1 分钟后再试" in item.value for item in at.error)
    assert at.session_state["auth_last_error_code"] == "over_sms_send_rate_limit"


def test_streamlit_should_fallback_on_unknown_error_code(repo_root, monkeypatch) -> None:
    """C-49：未识别的错误码必须回落到现状文案，不得崩溃、不得空白。

    Supabase 改版新增错误码是必然事件；最坏结果只能是「退化为现状」。
    """
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.verify_status = 400
    stub.verify_payload = {"code": 400, "error_code": "brand_new_code_from_upstream", "msg": "something new"}
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    assert not at.exception
    assert at.session_state["auth_user"] is None
    assert any("验证码错误或已过期，请重新获取" in item.value for item in at.error)
    assert at.session_state["auth_last_error_code"] == "brand_new_code_from_upstream"


def test_streamlit_should_not_leak_upstream_message_on_expired_otp(repo_root, monkeypatch) -> None:
    """C-50（安全）：`otp_expired` 链路页面只出现固定中文文案，错误码仅进会话。"""
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.verify_status = 403
    stub.verify_payload = {
        "code": 403,
        "error_code": "otp_expired",
        "msg": "Token has expired or is invalid (project https://example.supabase.co)",
    }
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    assert not at.exception
    assert at.session_state["auth_user"] is None
    assert any("验证码错误或已过期，请重新获取" in item.value for item in at.error)
    leaked = [mark for mark in _UPSTREAM_LEAK_MARKS if mark in _page_text(at)]
    assert leaked == [], f"页面透出了上游原文：{leaked}"
    # Q-3 裁决：错误码可留在会话里供排障，但不得展示
    assert at.session_state["auth_last_error_code"] == "otp_expired"


def test_streamlit_should_fallback_on_unlisted_4xx_status(repo_root, monkeypatch) -> None:
    """C-54：既非 429/5xx、也不在上述集合内的 4xx（如 418）走「暂时无法登录」兜底。

    这条覆盖 `_map_verify_error()` 的最后一条分支，防止新增映射时把兜底路径写死成
    「验证码错误」，那会把"服务方风控/网关异常"误导成"用户输错码"。
    """
    import requests

    _enable_auth(monkeypatch)
    stub = _AuthStub()
    stub.verify_status = 418
    stub.verify_payload = {"message": "teapot"}
    monkeypatch.setattr(requests, "post", stub.post)

    at = _new_report_app(repo_root)
    at.button(key="login_btn").click().run()
    _login(at)

    assert not at.exception
    assert at.session_state["auth_user"] is None
    assert any("该手机号暂时无法登录，请联系管理员" in item.value for item in at.error)
    assert at.session_state["auth_last_error_code"] == ""


# ============================================================================
# D3 段：错误提示去重与脱敏（变更 20270101-ui-error-dedup）
#
# 背景（2027-01-01 用户截图）：一次连接失败在页面上出现三条相同含义的提示，
# 且第一条把 `HTTPConnectionPool(host='localhost', port=8089)` 原样透给终端用户。
# 这一段锁定：单条提示 + 上游原文/内部地址不上屏 + 原文只进会话供排障。
# ============================================================================

_RAW_ERROR_MARKS = ("HTTPConnectionPool", "port=", "host=", "localhost", "8089", "Traceback")


class _BoomStream:
    """替身流式响应：迭代时抛连接异常，用于覆盖「读取报告中断」分支。"""

    def raise_for_status(self) -> None:
        return None

    def iter_lines(self):
        import requests

        raise requests.exceptions.ConnectionError("boom localhost:8089")


def test_streamlit_should_hide_upstream_error_field(repo_root, monkeypatch) -> None:
    """C-55：服务端用 `error` 字段回传真实报错时，页面只显示固定文案，原文进会话。"""
    import requests
    import streamlit_app

    raw = "HTTPConnectionPool(host='localhost', port=8089): Max retries exceeded"
    monkeypatch.setattr(requests, "post", lambda *a, **k: _StreamResponse([f'{{"error": "{raw}", "sources": []}}']))
    monkeypatch.setattr(streamlit_app.st, "rerun", lambda: None)

    at = _new_report_app(repo_root)
    at.text_input[0].set_value("MCP 是什么")
    at.button(key="FormSubmitter:research_form-生成报告").click().run()

    assert not at.exception
    assert [item.value for item in at.error] == ["研究服务返回错误，请稍后重试。"]
    text = _page_text(at)
    for mark in _RAW_ERROR_MARKS:
        assert mark not in text, f"页面上出现了内部信息：{mark}"
    # 原文只保留在会话里供排障，不展示、不落盘
    assert at.session_state["last_server_error"] == raw


def test_streamlit_should_hide_stream_exception_text(repo_root, monkeypatch) -> None:
    """C-56：读取报告流时抛异常，页面只给固定中文提示，异常原文不上屏。"""
    import requests
    import streamlit_app

    monkeypatch.setattr(requests, "post", lambda *a, **k: _BoomStream())
    monkeypatch.setattr(streamlit_app.st, "rerun", lambda: None)

    at = _new_report_app(repo_root)
    at.text_input[0].set_value("MCP 是什么")
    at.button(key="FormSubmitter:research_form-生成报告").click().run()

    assert not at.exception
    assert [item.value for item in at.error] == ["读取报告时连接中断，请重试。"]
    text = _page_text(at)
    for mark in _RAW_ERROR_MARKS + ("boom", "ConnectionError"):
        assert mark not in text, f"页面上出现了内部信息：{mark}"
