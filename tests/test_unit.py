r"""L1 单元测试：纯函数级行为（变更 20270101-test-pyramid）。

被测对象只允许有一个：单个函数/单方法，且所有外部依赖可完全 mock 或本就不存在。
当前覆盖 `client_server.extract_sources`、`client_server._content_to_text`。

覆盖：空输入、无 URL、非 http(s) 协议、大小写、尾随斜杠、查询参数、锚点、尾随标点、
      端口、重复与顺序稳定、幂等性、内容块拍平。

不覆盖（业务规则未裁决，见 20261231-fix-sources/spec.md §7）：http/https 合并、
      www 前缀合并、路径大小写合并、来源条数上限。

迁移说明：`extract_sources` 部分来自原 `tests/test_extract_sources.py`（断言逐字未改），
`_content_to_text` 两条来自原 `tests/test_research_stream.py`（同样逐字未改）。
"""

import json
import logging
import os
import re
import urllib.error
import urllib.request
from datetime import datetime

import pytest
import requests

# 源码已迁入 src/（变更 20270101-src-layout）：路径由 pytest.ini 的 `pythonpath = . src` 注入，
# 此处不再各自 sys.path.insert，保证"测试如何找到源码"只有一个真值来源。
# 环境变量现已统一由 tests/conftest.py 注入，本文件不再重复设置。
os.environ.setdefault("DeepSeek_R1_0528", "fake-model-for-test")
os.environ.setdefault("OPENAI_API_KEY", "sk-test-placeholder")
os.environ.setdefault("OPENAI_BASE_URL", "http://127.0.0.1:1/v1")

import client_server  # noqa: E402
import read_link  # noqa: E402
import research_server  # noqa: E402
import search_api  # noqa: E402
import streamlit_app  # noqa: E402
import translate_api  # noqa: E402
from client_server import extract_sources  # noqa: E402

pytestmark = pytest.mark.unit


def _urls(text: str) -> list[str]:
    return [item["url"] for item in extract_sources(text)]


def test_empty_and_whitespace_input() -> None:
    """空串、纯空白与 None 都必须返回空列表，不允许抛异常（sources 为空是合法输入）。"""
    assert extract_sources("") == []
    assert extract_sources("   \n\t  ") == []
    assert extract_sources(None) == []  # type: ignore[arg-type]


def test_text_without_url() -> None:
    """没有任何 URL 的正文不产生来源，防止把普通文字误判成引用。"""
    assert _urls("这段文本没有任何链接，只有中文和 english。") == []


def test_non_http_schemes_are_ignored() -> None:
    """只认 http/https：ftp、mailto、file 一律不计入来源，避免把非网页协议当成可点击引用。"""
    text = "ftp://files.example.com/a.zip mailto:someone@example.com file:///tmp/x"
    assert _urls(text) == []


def test_trailing_punctuation_trimmed() -> None:
    """URL 尾部粘连的 JSON 引号、Markdown 括号与中文标点必须裁掉，否则来源链接点不开。"""
    text = (
        '"https://example.com/a",'
        "(https://example.com/b)。"
        "https://example.com/c；"
        "https://example.com/d」"
    )
    assert _urls(text) == [
        "https://example.com/a",
        "https://example.com/b",
        "https://example.com/c",
        "https://example.com/d",
    ]


def test_host_and_scheme_lowercased_path_case_kept() -> None:
    """归一化只小写 scheme 与 host，路径大小写必须保留——路径在多数站点是大小写敏感的。"""
    assert _urls("HTTPS://Example.COM/Path/To/Page") == ["https://example.com/Path/To/Page"]


def test_trailing_slash_and_query_fragment_removed() -> None:
    """尾随斜杠、查询参数与锚点都从来源里去掉，否则同一页面会被重复计入。"""
    text = "https://example.com/docs/?utm_source=x&page=2#section"
    assert _urls(text) == ["https://example.com/docs"]


def test_root_path_trailing_slash_removed() -> None:
    """根路径的单个斜杠也要去掉：`https://example.com/` 归一化为 `https://example.com`。"""
    assert _urls("https://example.com/") == ["https://example.com"]


def test_port_preserved() -> None:
    """端口属于来源身份的一部分，归一化不得吃掉端口，否则不同服务会被错误合并。"""
    assert _urls("http://127.0.0.1:8089/openapi.json") == ["http://127.0.0.1:8089/openapi.json"]


def test_variants_collapse_to_one() -> None:
    """同一地址的五种写法（大小写、尾斜杠、查询参数、锚点、尾部引号）必须合并成一条。"""
    text = (
        "https://example.com/a "
        "https://Example.com/a/ "
        "https://example.com/a?x=1 "
        "https://example.com/a#frag "
        '"https://example.com/a",'
    )
    assert _urls(text) == ["https://example.com/a"]


def test_order_follows_first_occurrence() -> None:
    """来源顺序按首次出现位置稳定排列，去重不改变顺序。"""
    text = "https://b.example.com/1 https://a.example.com/2 https://b.example.com/1"
    assert _urls(text) == ["https://b.example.com/1", "https://a.example.com/2"]


def test_many_duplicates_collapse() -> None:
    """同一地址重复 100 次只保留一条，锁定去重集合的规模边界。"""
    text = "https://example.com/same " * 100
    assert _urls(text) == ["https://example.com/same"]


def test_idempotent_on_repeated_calls() -> None:
    """同一输入重复调用结果一致：函数无状态，可安全重试。"""
    text = 'https://Example.com/a/?q=1 "https://example.com/b",'
    first = extract_sources(text)
    second = extract_sources(text)
    assert first == second
    assert first == [{"url": "https://example.com/a"}, {"url": "https://example.com/b"}]


def test_output_has_only_url_field() -> None:
    """来源元素只允许有 url 一个字段，业务规则明确不需要 title。"""
    for item in extract_sources("https://example.com/a"):
        assert set(item.keys()) == {"url"}


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("https://example.com/a.", ["https://example.com/a"]),
        ("https://example.com/a,", ["https://example.com/a"]),
        ("https://example.com/a)", ["https://example.com/a"]),
        ("https://example.com/a。", ["https://example.com/a"]),
        ("https://example.com/a]}}", ["https://example.com/a"]),
    ],
)
def test_parametrized_trailing_chars(raw: str, expected: list[str]) -> None:
    """参数化逐一覆盖尾部需裁剪的字符，锁定裁剪字符集的完整范围。"""
    assert _urls(raw) == expected


# ---------------------------------------------------------------- U-16 ~ U-19、SEC-03


def test_should_preserve_parentheses_inside_url() -> None:
    """U-16：URL 路径中的 ASCII 括号属合法字符，不得被字符集排除。"""
    # Arrange
    text = "https://en.wikipedia.org/wiki/Foo_(bar) 是条目"

    # Act
    urls = _urls(text)

    # Assert
    assert urls == ["https://en.wikipedia.org/wiki/Foo_(bar)"]


def test_should_preserve_percent_encoding_in_path() -> None:
    """U-17：路径中的百分号编码需原样保留（查询参数按规则被剥离）。"""
    # Arrange
    text = "https://example.com/a%20b/%E4%B8%AD?q=%E4%B8%AD#frag"

    # Act
    urls = _urls(text)

    # Assert
    assert urls == ["https://example.com/a%20b/%E4%B8%AD"]


def test_should_preserve_unicode_domain() -> None:
    """U-18：Unicode 域名不做 punycode 转换，原样保留。"""
    # Arrange
    text = "参见 https://例子.测试/路径 获取详情"

    # Act
    urls = _urls(text)

    # Assert
    assert urls == ["https://例子.测试/路径"]


def test_should_not_truncate_very_long_url() -> None:
    """U-19：超长 URL（>2000 字符）应完整保留，不截断、不抛异常。"""
    # Arrange
    long_path = "a" * 2000
    text = f"https://example.com/{long_path}"

    # Act
    urls = _urls(text)

    # Assert
    assert len(urls) == 1
    assert urls[0] == text
    assert len(urls[0]) > 2000


def test_should_return_only_url_strings_when_html_injected() -> None:
    """SEC-03：URL 后拼接 HTML/脚本内容时，产出仍是纯 URL 字符串，不携带可执行片段。"""
    # Arrange
    text = 'https://example.com/a<script>alert(1)</script> https://example.com/b"\n<img src=x>'

    # Act
    urls = _urls(text)

    # Assert
    assert urls == ["https://example.com/a", "https://example.com/b"]
    assert all("<" not in url and ">" not in url for url in urls)


def test_should_skip_url_when_host_is_missing() -> None:
    """U-20：缺少主机名的伪 URL（如 http://、https:///path）应被丢弃，不进入 sources。"""
    # Arrange
    text = "http:// 与 https:///path 以及 https://example.com/ok"

    # Act
    urls = _urls(text)

    # Assert
    assert urls == ["https://example.com/ok"]


def test_should_stop_url_at_escaped_newline() -> None:
    """U-21：工具输出常是转义后的 JSON，换行为 `\\` + `n` 两字符，URL 不得跨过它继续吞。"""
    # Arrange
    text = 'https://a.example.com/img.png)\\n\\nNext https://b.example.com/page'

    # Act
    urls = _urls(text)

    # Assert
    assert urls == ["https://a.example.com/img.png", "https://b.example.com/page"]
    assert all("\\" not in url for url in urls)


def test_should_skip_unparseable_url_without_raising() -> None:
    """U-22：方括号主机等不可解析 URL 会让 urlparse 抛 ValueError，须跳过而非中断。"""
    # Arrange
    text = "https://[oops/path 与 https://example.com/ok"

    # Act
    urls = _urls(text)

    # Assert
    assert urls == ["https://example.com/ok"]


def test_should_split_markdown_link_when_urls_merge() -> None:
    """U-23：Markdown 链接 [文字](url) 会把匹配吞成 "url](url)"，须取后段并去掉尾括号。"""
    # Arrange
    text = "来源：[CNBC](https://www.cnbc.com/a.html](https://www.cnbc.com/a.html)"

    # Act
    urls = _urls(text)

    # Assert
    assert urls == ["https://www.cnbc.com/a.html"]


# ------------------------------------- M-1：覆盖率工具不计的推导式分支（迁移自 stream 用例）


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


# ============================================================================
# U-02 `_content_to_text` 类型矩阵
# ============================================================================


def test_content_to_text_should_pass_through_str() -> None:
    """str 原样返回（不做 strip，避免改动工具输出里的空白语义）。"""
    assert client_server._content_to_text("  原样  ") == "  原样  "


def test_content_to_text_should_join_text_blocks_with_newline() -> None:
    """内容块列表按块内 text 用换行拼接。"""
    blocks = [{"type": "text", "text": "第一段"}, {"type": "text", "text": "第二段"}]
    assert client_server._content_to_text(blocks) == "第一段\n第二段"


def test_content_to_text_should_return_empty_for_empty_list() -> None:
    """空内容块列表返回空串而非抛异常，保证无工具输出时链路仍能走完。"""
    assert client_server._content_to_text([]) == ""


def test_content_to_text_should_stringify_scalar_and_mapping() -> None:
    """非 str/非 list 一律走 str()：数字、None、dict 都不能抛异常。"""
    assert client_server._content_to_text(12345) == "12345"
    assert client_server._content_to_text(None) == "None"
    assert client_server._content_to_text({"a": 1}) == "{'a': 1}"


# ============================================================================
# U-03 `Article.from_arxiv_result`（论文摘要 → 可读文本）
# ============================================================================


class _FakeArxivResult:
    """最小化 arxiv.Result 替身：只提供 Article 实际读取的 4 个属性。"""

    def __init__(self, links: list[str], summary: str = "第一行\n第二行\n第三行\n第四行") -> None:
        self.links = links
        self.title = "论文标题"
        self.summary = summary
        self.published = datetime(2027, 1, 1)


def test_article_should_pick_pdf_link() -> None:
    """从 arXiv 返回的混合链接里挑出唯一 PDF 直链，并格式化为 `%Y-%m-%d`。"""
    article = research_server.Article.from_arxiv_result(
        _FakeArxivResult(["http://arxiv.org/abs/1234.5678v1", "http://arxiv.org/pdf/1234.5678v1"])
    )
    assert article.pdf_link == "http://arxiv.org/pdf/1234.5678v1"
    assert article.published_date == "2027-01-01"


def test_article_should_set_none_when_no_pdf_link() -> None:
    """没有 PDF 直链时置 None 交由上层过滤，不允许编造链接。"""
    article = research_server.Article.from_arxiv_result(_FakeArxivResult(["http://arxiv.org/abs/1"]))
    assert article.pdf_link is None


def test_article_str_should_show_only_first_three_summary_lines() -> None:
    """论文渲染只保留摘要前三行，控制多篇串联后占用的上下文。"""
    text = str(research_server.Article.from_arxiv_result(_FakeArxivResult(["http://arxiv.org/pdf/1"])))
    assert "Title: 论文标题" in text
    assert "PDF Url: http://arxiv.org/pdf/1" in text
    assert "第四行" not in text
    assert text.endswith("[...]")


# ============================================================================
# U-04 `first_lines`（tiktoken 分块取首段）
# ============================================================================


class _FakeEncoder:
    """替身 encoder：一个字符算一个 token，避免 tiktoken 首次使用时联网下载 BPE 文件。"""

    def encode(self, text: str) -> list[str]:
        return list(text)


def test_first_lines_should_return_first_chunk(monkeypatch) -> None:
    """预览只返回第一个切片，且 chunk_size 按 token 计量（用替身 encoder 锁定语义）。"""
    monkeypatch.setattr(research_server.tiktoken, "encoding_for_model", lambda _name: _FakeEncoder())
    text = "A" * 50 + "B" * 50

    result = research_server.first_lines(text, chunk_size=20)

    assert result
    assert len(result) <= len(text)
    assert set(result) <= {"A", "B"}


def test_first_lines_should_keep_whole_text_when_chunk_is_large(monkeypatch) -> None:
    """chunk 大于全文时原样返回，切分不得丢失任何字符。"""
    monkeypatch.setattr(research_server.tiktoken, "encoding_for_model", lambda _name: _FakeEncoder())
    assert research_server.first_lines("短文本", chunk_size=1000) == "短文本"


# ============================================================================
# U-05 `read_link`（urllib 取页 + 纯文本抽取）
# ============================================================================


class _FakeResponse:
    """替身 urlopen 返回值：支持上下文管理器与 read()。"""

    def __init__(self, body: str) -> None:
        self._body = body.encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *exc_info) -> None:
        return None

    def read(self) -> bytes:
        return self._body


def test_read_link_should_extract_visible_text_and_drop_script_style(monkeypatch) -> None:
    """只取可见正文：script、style、head 内的内容必须被丢弃。"""
    html = (
        "<html><head><title>T</title></head><body>"
        "<script>var a=1;</script><style>.x{color:red}</style>"
        "<p>第一段</p><div>第二段</div>"
        "</body></html>"
    )
    monkeypatch.setattr(urllib.request, "urlopen", lambda _url: _FakeResponse(html))

    text = read_link.read_link("https://example.com/page")

    assert "第一段" in text
    assert "第二段" in text
    assert "var a=1" not in text
    assert "color:red" not in text


def test_read_link_should_truncate_to_ten_thousand_chars(monkeypatch) -> None:
    """返回长度硬上限 10000 字符，防止整页正文灌爆模型上下文。"""
    html = "<p>" + ("长" * 20000) + "</p>"
    monkeypatch.setattr(urllib.request, "urlopen", lambda _url: _FakeResponse(html))

    text = read_link.read_link("https://example.com/long")

    assert len(text) == 10000


def test_read_link_should_drop_whitespace_only_data(monkeypatch) -> None:
    """纯空白文本节点不得在结果里留下空格碎片（避免下游拼接出大量无意义空白）。"""
    html = "<p>甲</p>   \n\t  <p>乙</p>"
    monkeypatch.setattr(urllib.request, "urlopen", lambda _url: _FakeResponse(html))

    text = read_link.read_link("https://example.com/space")

    assert "甲" in text and "乙" in text
    assert "   " not in text, f"纯空白文本节点未被忽略，结果里出现连续空白: {text!r}"


def test_read_link_should_report_url_error(monkeypatch) -> None:
    """网络层失败返回 `Error reading URL:` 前缀文本而不抛异常，避免单个链接失败中断整轮采集。"""
    def _raise(_url):
        raise urllib.error.URLError("dns fail")

    monkeypatch.setattr(urllib.request, "urlopen", _raise)

    assert read_link.read_link("https://bad.invalid") == "Error reading URL: <urlopen error dns fail>"


def test_read_link_should_report_unexpected_error(monkeypatch) -> None:
    """非网络异常同样兜底为 `Unexpected error:` 文本，不向上抛。"""
    def _raise(_url):
        raise ValueError("boom")

    monkeypatch.setattr(urllib.request, "urlopen", _raise)

    assert read_link.read_link("https://example.com") == "Unexpected error: boom"


# ============================================================================
# U-06 `search_by_tavily`（请求构造与响应透传）
# ============================================================================


def test_search_by_tavily_should_build_request_and_return_raw_text(monkeypatch) -> None:
    """Tavily 请求必须带 Bearer 鉴权头，且响应文本原样返回（不解析、不吞错误）。"""
    captured: dict = {}

    class _Resp:
        text = '{"results": []}'

    def _fake_request(method, url, json=None, headers=None, **_kwargs):  # noqa: A002 - 对齐被测调用签名
        captured.update(method=method, url=url, json=json, headers=headers)
        return _Resp()

    monkeypatch.setattr(requests, "request", _fake_request)

    result = search_api.search_by_tavily("MCP")

    assert result == '{"results": []}'
    assert captured["method"] == "POST"
    assert captured["url"] == "https://api.tavily.com/search"
    assert captured["headers"]["Authorization"] == f"Bearer {search_api.tavily_api_key}"
    assert captured["json"]["query"] == "MCP"
    assert captured["json"]["max_results"] == 2


# ============================================================================
# U-07 `translate_text`（提示词与返回值处理）
# ============================================================================


def test_translate_text_should_send_target_language_and_strip(monkeypatch) -> None:
    """目标语言必须拼进提示词，返回值要去掉模型偶发的前后空白。"""
    captured: dict = {}

    class _Resp:
        content = "  你好  "

    class _LLM:
        def invoke(self, prompt):
            captured["prompt"] = prompt
            return _Resp()

    monkeypatch.setattr(translate_api, "llm", _LLM())

    assert translate_api.translate_text("hello", target_language="zh") == "你好"
    assert "zh" in captured["prompt"]
    assert "hello" in captured["prompt"]


# ============================================================================
# U-08 `search_by_serpapi`（备用检索通道，当前未被 MCP 工具暴露）
# ============================================================================


def test_search_by_serpapi_should_pass_params_and_dump_data(monkeypatch) -> None:
    """SerpApi 参数原样透传，结果序列化成 JSON 字符串返回。"""
    captured: dict = {}

    class _Result:
        data = [{"title": "A", "link": "https://example.com/a"}]

    def _fake_search(params):
        captured.update(params)
        return _Result()

    monkeypatch.setattr(search_api.serpapi, "search", _fake_search)

    out = search_api.search_by_serpapi("MCP")

    assert json.loads(out) == [{"title": "A", "link": "https://example.com/a"}]
    assert captured["q"] == "MCP"
    assert captured["engine"] == "google"
    assert captured["api_key"] == search_api.serpapi_key


# ============================================================================
# U-06 惰性导入机制（变更 20270101-lazy-import）
#
# 目的：把 research_server 的启动耗时从"导入期"挪到"首次调用期"，同时保证
# ① 已缓存的属性不再导入 ② 登记名首次访问按映射导入并写回缓存 ③ 未登记名抛 AttributeError。
#
# 为什么用 fractions 而非真实重依赖：这些是**纯单元用例**，必须离线且毫秒级。
# fractions 是标准库、无副作用，用它验证"导入并写回"这条分支最快也最干净；
# 真实重依赖（docling / browser_use）的边界由 test_component.py 的 C-17 在子进程里验证。
# ============================================================================


def _clear_lazy_probe(name: str) -> None:
    """清掉探针名字在模块全局里的残留，避免污染后续用例。

    `_lazy_attr` 会把解析结果写回模块 globals()（这正是它"只导入一次"的实现方式），
    测试必须自己负责清理；monkeypatch 只能还原它自己设置过的属性，管不到这种写入。
    """
    research_server.__dict__.pop(name, None)


def test_lazy_attr_should_return_cached_global_without_importing(monkeypatch) -> None:
    """U-06a：模块全局已有同名对象时必须直接返回，且一次导入都不许发生。"""
    sentinel = object()
    # raising=False 是必须的：模块级 __getattr__ 对未登记属性会抛 AttributeError，
    # monkeypatch 默认 raising=True 会把这个"属性尚不存在"当成错误。
    monkeypatch.setattr(research_server, "_LAZY_PROBE_CACHED", sentinel, raising=False)

    def _forbidden_import(_name):
        raise AssertionError("命中了缓存分支却仍然执行了 import")

    monkeypatch.setattr("importlib.import_module", _forbidden_import)

    assert research_server._lazy_attr("_LAZY_PROBE_CACHED") is sentinel


def test_lazy_attr_should_import_and_cache_registered_name(monkeypatch) -> None:
    """U-06b：登记名首次访问按映射导入，并把结果写回模块全局（第二次零导入）。"""
    import fractions

    monkeypatch.setitem(research_server._LAZY_IMPORTS, "_LAZY_PROBE_FRACTION", ("fractions", "Fraction"))
    try:
        resolved = research_server._lazy_attr("_LAZY_PROBE_FRACTION")

        assert resolved is fractions.Fraction
        # 写回缓存是"只导入一次"的前提，必须显式断言
        assert research_server.__dict__["_LAZY_PROBE_FRACTION"] is fractions.Fraction

        def _forbidden_import(_name):
            raise AssertionError("第二次访问命中缓存分支，却仍然执行了 import")

        monkeypatch.setattr("importlib.import_module", _forbidden_import)
        assert research_server._lazy_attr("_LAZY_PROBE_FRACTION") is fractions.Fraction
    finally:
        _clear_lazy_probe("_LAZY_PROBE_FRACTION")


def test_lazy_attr_should_reject_unregistered_name() -> None:
    """U-06c：未登记的名字必须立刻失败，不能退化成"随便导点什么"。"""
    with pytest.raises(AttributeError, match="_LAZY_PROBE_UNKNOWN"):
        research_server._lazy_attr("_LAZY_PROBE_UNKNOWN")


def test_module_getattr_should_serve_registered_names(monkeypatch) -> None:
    """U-06d：`research_server.<属性>` 这种访问方式必须仍能取到登记名的真实对象。"""
    import fractions

    monkeypatch.setitem(research_server._LAZY_IMPORTS, "_LAZY_PROBE_ATTR", ("fractions", "Fraction"))
    try:
        assert getattr(research_server, "_LAZY_PROBE_ATTR") is fractions.Fraction
    finally:
        _clear_lazy_probe("_LAZY_PROBE_ATTR")


def test_module_getattr_should_raise_attribute_error_for_unknown() -> None:
    """U-06e：访问未登记属性必须抛 AttributeError，且消息里带属性名，便于排查拼写错误。"""
    with pytest.raises(AttributeError, match="_LAZY_PROBE_MISSING"):
        getattr(research_server, "_LAZY_PROBE_MISSING")


def test_lazy_import_table_should_cover_only_heavy_dependencies() -> None:
    """U-06f：惰性表必须恰好覆盖两个重依赖，且不得把轻依赖也塞进去（避免无谓间接层）。"""
    assert research_server._LAZY_IMPORTS == {
        "Agent": ("browser_use", "Agent"),
        "DocumentConverter": ("docling.document_converter", "DocumentConverter"),
    }


# ============================================================================
# U-07 tiktoken 不可用时的降级行为（变更 20270101-fix-tiktoken-offline）
#
# 缺陷：`first_lines()` 每次调用都执行 `tiktoken.encoding_for_model('gpt-4')`，
#       而该调用首次需要联网下载 cl100k_base.tiktoken。离线/受限网络环境下
#       实测抛 ConnectTimeout，导致 get_article_preview 工具完全不可用。
#
# 要求：① 不可用时不得把异常抛给工具调用方，必须降级返回内容
#       ② 降级只能告警一次且结果被缓存（否则离线时每次调用都卡一次网络超时）
# ============================================================================


def _raise_offline(_name):
    """替身：模拟离线环境下 tiktoken 取编码器失败。"""
    raise ConnectionError("offline: 无法下载 cl100k_base.tiktoken")


def test_first_lines_should_degrade_when_encoder_unavailable(monkeypatch) -> None:
    """U-07a：encoder 取不到时必须降级返回内容，不能让工具整条不可用。"""
    monkeypatch.setattr(research_server.tiktoken, "encoding_for_model", _raise_offline)

    result = research_server.first_lines("A" * 500, chunk_size=20)

    # 降级后仍必须返回非空、且确实只返回首段（不是整篇）
    assert result
    assert 0 < len(result) < 500


def test_first_lines_should_warn_once_and_reuse_degraded_encoder(monkeypatch, caplog) -> None:
    """U-07b：降级只告警一次，且失败结果被缓存——离线时不能每次都卡一次超时。"""
    calls = {"count": 0}

    def _counting_offline(_name):
        calls["count"] += 1
        raise ConnectionError("offline")

    monkeypatch.setattr(research_server.tiktoken, "encoding_for_model", _counting_offline)

    with caplog.at_level(logging.WARNING, logger="research_server"):
        research_server.first_lines("A" * 100, chunk_size=10)
        research_server.first_lines("B" * 100, chunk_size=10)

    assert calls["count"] == 1, "降级结果未缓存：每次调用都重新尝试联网"
    warnings = [record for record in caplog.records if "降级" in record.getMessage()]
    assert len(warnings) == 1, f"降级告警应恰好 1 条，实际 {len(warnings)} 条"


def test_first_lines_should_use_real_encoder_when_available(monkeypatch) -> None:
    """U-07c：encoder 可用时不得降级——在线语义（按 token 计量）必须保持不变。"""
    used = {"fake": False}

    class _RealLikeEncoder:
        def encode(self, text: str) -> list[int]:
            used["fake"] = True
            # 两个字符算一个 token，与"字符降级"的 1:1 语义可区分
            return list(range(len(text) // 2))

    monkeypatch.setattr(research_server.tiktoken, "encoding_for_model", lambda _name: _RealLikeEncoder())

    research_server.first_lines("A" * 200, chunk_size=20)

    assert used["fake"] is True, "encoder 可用时仍走了降级分支"


# ============================================================================
# UI 表现层纯函数（变更 20270101-ui-redesign）
#
# 只测 `streamlit_app._format_source`：把服务端 sources 元素渲染成「域名 · 标题」。
# UI 装配语义属 test_component.py（C 段）。
# ============================================================================


def test_format_source_should_strip_www_prefix() -> None:
    """U-UI-01：`www.` 前缀必须剥离，避免同一站点显示成两种写法。"""
    assert streamlit_app._format_source({"url": "https://www.example.com/a"}) == "example.com"


def test_format_source_should_append_title_when_present() -> None:
    """U-UI-02：有 title 时按「域名 · 标题」展示。"""
    source = {"url": "https://example.com/a", "title": "示例页面"}
    assert streamlit_app._format_source(source) == "example.com · 示例页面"


def test_format_source_should_ignore_blank_title() -> None:
    """U-UI-03：title 为空白串时不得渲染出「域名 · 」这种悬空分隔符。"""
    assert streamlit_app._format_source({"url": "https://example.com/a", "title": "   "}) == "example.com"


def test_format_source_should_fall_back_when_url_unparsable_or_absent() -> None:
    """U-UI-04：无 netloc 时回退原始 url；url 与 title 均缺失时回退占位文案。

    20270101-ui-zh-cn-auth 修正：占位文案中文化，`Unknown source` → 「未知来源」。
    """
    assert streamlit_app._format_source({"url": "not a url"}) == "not a url"
    assert streamlit_app._format_source({}) == "未知来源"


# 允许出现在界面上的英文：专有名词与协议名（方案 §6 白名单）
_LATIN_WHITELIST = {"MCP", "ReAct", "LangGraph", "Markdown", "RAG", "Agent", "Tavily", "arXiv"}


def _english_runs(text: str) -> list[str]:
    """取出文本中「两个及以上连续英文单词」的片段，用于识别英文句子残留。"""
    stripped = re.sub(r"\{[^}]*\}", " ", text)          # 先去掉 format 占位符
    runs = re.findall(r"[A-Za-z][A-Za-z \-]{2,}", stripped)
    return [run.strip() for run in runs if len(run.split()) >= 2]


def test_ui_text_should_contain_no_english_sentences() -> None:
    """U-ZH-01（20270101-ui-zh-cn-auth）：界面文案表不得残留英文句子。

    判据：去掉 format 占位符后，不存在「两个及以上连续英文单词」的片段。
    专有名词（MCP / ReAct / Markdown 等）是单词级，不会命中。
    """
    offenders = {
        key: run
        for key, value in streamlit_app.UI_TEXT.items()
        for run in _english_runs(value)
    }

    assert offenders == {}


def test_example_topics_should_be_chinese() -> None:
    """U-ZH-02：三个示例主题必须是中文，且仍可用于新建报告。"""
    assert len(streamlit_app.EXAMPLE_TOPICS) == 3
    offenders = [topic for topic in streamlit_app.EXAMPLE_TOPICS if _english_runs(topic)]
    assert offenders == []


def test_depth_and_format_labels_should_keep_english_enum_values() -> None:
    """U-ZH-03：显示值中文化，但提交给接口的枚举必须保持英文（方案 §6）。"""
    assert set(streamlit_app.DEPTH_LABELS) == {"shallow", "medium", "deep"}
    assert set(streamlit_app.FORMAT_LABELS) == {"markdown", "text"}
    assert all(not _english_runs(label) for label in streamlit_app.DEPTH_LABELS.values())
    assert streamlit_app.DEPTH_LABELS["medium"] == "中"
    assert streamlit_app.FORMAT_LABELS["text"] == "纯文本"

