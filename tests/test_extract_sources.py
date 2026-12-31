r"""`extract_sources()` 纯函数级用例（P1 边界）。

覆盖：空输入、无 URL、非 http(s) 协议、大小写、尾随斜杠、查询参数、锚点、尾随标点、
      端口、重复与顺序稳定、幂等性。

不覆盖（业务规则未裁决，见 spec.md §7）：http/https 合并、www 前缀合并、
      路径大小写合并、来源条数上限。
"""

import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

os.environ.setdefault("DeepSeek_R1_0528", "fake-model-for-test")
os.environ.setdefault("OPENAI_API_KEY", "sk-test-placeholder")
os.environ.setdefault("OPENAI_BASE_URL", "http://127.0.0.1:1/v1")

from client_server import extract_sources  # noqa: E402


def _urls(text: str) -> list[str]:
    return [item["url"] for item in extract_sources(text)]


def test_empty_and_whitespace_input() -> None:
    assert extract_sources("") == []
    assert extract_sources("   \n\t  ") == []
    assert extract_sources(None) == []  # type: ignore[arg-type]


def test_text_without_url() -> None:
    assert _urls("这段文本没有任何链接，只有中文和 english。") == []


def test_non_http_schemes_are_ignored() -> None:
    text = "ftp://files.example.com/a.zip mailto:someone@example.com file:///tmp/x"
    assert _urls(text) == []


def test_trailing_punctuation_trimmed() -> None:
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
    assert _urls("HTTPS://Example.COM/Path/To/Page") == ["https://example.com/Path/To/Page"]


def test_trailing_slash_and_query_fragment_removed() -> None:
    text = "https://example.com/docs/?utm_source=x&page=2#section"
    assert _urls(text) == ["https://example.com/docs"]


def test_root_path_trailing_slash_removed() -> None:
    assert _urls("https://example.com/") == ["https://example.com"]


def test_port_preserved() -> None:
    assert _urls("http://127.0.0.1:8089/openapi.json") == ["http://127.0.0.1:8089/openapi.json"]


def test_variants_collapse_to_one() -> None:
    text = (
        "https://example.com/a "
        "https://Example.com/a/ "
        "https://example.com/a?x=1 "
        "https://example.com/a#frag "
        '"https://example.com/a",'
    )
    assert _urls(text) == ["https://example.com/a"]


def test_order_follows_first_occurrence() -> None:
    text = "https://b.example.com/1 https://a.example.com/2 https://b.example.com/1"
    assert _urls(text) == ["https://b.example.com/1", "https://a.example.com/2"]


def test_many_duplicates_collapse() -> None:
    text = "https://example.com/same " * 100
    assert _urls(text) == ["https://example.com/same"]


def test_idempotent_on_repeated_calls() -> None:
    text = 'https://Example.com/a/?q=1 "https://example.com/b",'
    first = extract_sources(text)
    second = extract_sources(text)
    assert first == second
    assert first == [{"url": "https://example.com/a"}, {"url": "https://example.com/b"}]


def test_output_has_only_url_field() -> None:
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
