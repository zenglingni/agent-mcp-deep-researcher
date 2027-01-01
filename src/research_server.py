# research_server.py
import asyncio
import functools
import importlib
import json
import logging
import os
from datetime import datetime
from typing import Optional

import arxiv
import tiktoken
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_text_splitters import RecursiveCharacterTextSplitter
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel

from read_link import read_link
from search_api import search_by_tavily
from translate_api import translate_text

# 本模块日志器。库模块只取 logger、不做 basicConfig —— 否则会篡夺宿主的日志配置
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 惰性导入（变更 20270101-lazy-import）
#
# 为什么改：docling 冷导入约 6.2s、browser_use 约 2.1s，改动前写在模块顶层，
# 导致本进程启动要 8.5s 才 bind 端口，每个 import 本模块的测试也白付这笔钱。
# 而两者只被两个函数用到：
#     Agent            → web_search() / browse_url()
#     DocumentConverter → get_article_content_str()
# 故改为首次调用时才导入。
#
# 为什么函数体里不能直接写 `Agent(...)`：模块级 __getattr__ 只对
# `research_server.Agent` 这种**属性访问**生效，对函数内的全局名字查找无效，
# 直接写会抛 NameError。所以调用点统一通过 _lazy_attr() 取类。
# ---------------------------------------------------------------------------
_LAZY_IMPORTS: dict[str, tuple[str, str]] = {
    "Agent": ("browser_use", "Agent"),
    "DocumentConverter": ("docling.document_converter", "DocumentConverter"),
}


def _lazy_attr(name: str):
    """按 `_LAZY_IMPORTS` 解析重依赖对象，解析结果写回模块全局（后续调用零导入开销）。

    先查 globals() 的用意：测试用 `monkeypatch.setattr(research_server, "Agent", 替身)`
    注入替身时，替身就是写在模块全局里的，这里必须优先命中它，否则替身会被真实类覆盖。
    """
    cached = globals().get(name)
    if cached is not None:
        return cached
    try:
        module_name, attr_name = _LAZY_IMPORTS[name]
    except KeyError:
        raise AttributeError(
            f"research_server 模块没有属性 {name!r}；已登记的惰性属性：{sorted(_LAZY_IMPORTS)}"
        ) from None
    resolved = getattr(importlib.import_module(module_name), attr_name)
    globals()[name] = resolved
    return resolved


def __getattr__(name: str):
    """PEP 562 模块级属性钩子：让 `research_server.Agent` 这类访问方式继续可用。

    保留这一层是为了不破坏既有测试的注入方式（patch 目标仍是模块属性名），
    也让 `from research_server import Agent` 这种写法在需要时依然成立。
    """
    if name in _LAZY_IMPORTS:
        return _lazy_attr(name)
    raise AttributeError(f"research_server 模块没有属性 {name!r}")


# Initialize MCP server
# host 默认 127.0.0.1 以保持本机行为不变；容器内需监听 0.0.0.0，否则其他容器
# 访问 research-server:8000 会被拒绝（实测 ConnectionRefused）
mcp = FastMCP(
    "Web Browser Provider",
    host=os.environ.get("MCP_HOST", "127.0.0.1"),
    port=8000,
)

# browser_session = BrowserSession()

# Load environment variables
load_dotenv()

# Create a browser agent to perform the search, model should support multi-modal,function call
llm = ChatOpenAI(
    model=os.environ['Doubao_Seed_16'],
    api_key=os.environ['OPENAI_API_KEY'],
    base_url=os.environ['OPENAI_BASE_URL'],
)

current_date = datetime.now().strftime('%Y-%m-%d')


class SearchResult(BaseModel):
    title: str
    url: str
    content: str
    source: str

    def __str__(self):
        return f"Title: {self.title}\nURL: {self.url}\nSource: {self.source}\n\nContent:\n{self.content[:500]}...\n"


@mcp.tool(
    name="web_search",
    description="Search the web for information on a specific topic using browser automation."
)
async def web_search(query: str, num_results: int = 5) -> str:
    """
    Search the web for information on a specific topic.
    
    Args:
        query: The search query
        num_results: Number of results to return (default: 5)
        
    Returns:
        A string containing the search results
    """
    logger.info("web_search 调用：query=%r，num_results=%s", query, num_results)
    # 惰性取类：只有真正走浏览器检索这条兜底路径时，才付 browser_use 的导入代价
    agent = _lazy_attr("Agent")(
        task=(
            f"Search for information about '{query}'. Find {num_results} high-quality sources. "
            "For each source, extract the title, URL, and relevant content. "
            "Return the results as a JSON array with 'title', 'url', 'content', and 'source' fields. "
            "IMPORTANT: Google is unreachable in this environment. Use Baidu (https://www.baidu.com) "
            "as the search engine directly; do not attempt google.com and do not retry a failed engine more than once. "
            "Speed matters: open at most 3 result pages, avoid repeated scrolling, and return as soon as "
            "you have 2 solid sources with title, URL and content."
        ),
        llm=llm,
        # browser_session=browser_session,
    )

    logger.debug("web_search 的 browser agent 对象：%r", agent)

    # Run the agent（max_steps 由 10 降到 6：减少单次检索耗时，见 20261231-faster-research）
    result = await agent.run(max_steps=6)

    # browser-use 的 run() 返回 AgentHistoryList，需取最终文本，否则后续 json.loads 无法解析
    if hasattr(result, "final_result"):
        result = result.final_result()

    # 完整检索正文只进 DEBUG：默认 INFO 下既不泄露内容，也不做无谓的全量字符串拼接
    logger.debug("web_search 返回正文（%d 字符）：%s", len(str(result)), result)

    try:
        # Parse the JSON result
        search_results = []
        parsed_results = json.loads(result) if isinstance(result, str) and result.strip().startswith("[") else []

        for item in parsed_results[:num_results]:
            search_results.append(
                SearchResult(
                    title=item.get("title", "Untitled"),
                    url=item.get("url", ""),
                    content=item.get("content", ""),
                    source=item.get("source", "web search")
                )
            )

        # Format the results as a string
        if not search_results:
            # 模型未返回纯 JSON 数组时（如前置了说明文字），直接回传原始文本，避免检索结果被丢弃
            return str(result)
        return "\n\n---\n\n".join(str(result) for result in search_results)
    except Exception as e:
        return f"Error parsing search results: {str(e)}\n\nRaw result: {result}"


@mcp.tool(
    name="browse_url",
    description="Browse a specific URL and extract its content using browser automation."
)
async def browse_url(url: str) -> str:
    """
    Browse a specific URL and extract its content.
    
    Args:
        url: The URL to browse
        
    Returns:
        A string containing the extracted content
    """

    logger.info("browse_url 调用：url=%s", url)

    agent = _lazy_attr("Agent")(
        task=f"Visit the URL '{url}'. Extract all relevant content including title, main text, and any important data. Format the content in a readable way.",
        llm=llm,
        # browser_session=browser_session,
    )

    logger.debug("browse_url 的 browser agent 对象：%r", agent)

    # Run the agent
    result = await agent.run(max_steps=10)

    # 同上：统一取最终文本，避免把 AgentHistoryList 对象直接返回给 MCP 层
    if hasattr(result, "final_result"):
        result = result.final_result()

    logger.debug("browse_url 抽取正文（%d 字符）：%s", len(str(result)), result)

    return result


class Article(BaseModel):
    title: str
    summary: str
    published_date: str
    pdf_link: Optional[str]

    @classmethod
    def from_arxiv_result(cls, result: arxiv.Result) -> 'Article':
        pdf_links = [str(i) for i in result.links if '/pdf/' in str(i)]
        if len(pdf_links):
            pdf_link = pdf_links[0]
        else:
            pdf_link = None
        return cls(
            title=result.title,
            summary=result.summary,
            published_date=result.published.strftime('%Y-%m-%d'),
            pdf_link=pdf_link
        )

    def __str__(self):
        return f'Title: {self.title}\nDate: {self.published_date}\nPDF Url: {self.pdf_link}\n\n' + '\n'.join(self.summary.splitlines()[:3]) + '\n[...]'


def get_articles_content(query: str, max_results: int) -> list[Article]:
    client = arxiv.Client()
    search = arxiv.Search(query=query, max_results=max_results, sort_by=arxiv.SortCriterion.Relevance)
    articles = map(lambda x: Article.from_arxiv_result(x), client.results(search))
    articles_with_link = filter(lambda x: x.pdf_link is not None, articles)
    return list(articles_with_link)


@mcp.tool(
    name="search_arxiv",
    description="Get `max_results` articles for a given search query on Arxiv."
)
async def get_articles(query: str, max_results: int) -> str:
    """Get `max_results` articles for a given search query on Arxiv."""
    logger.info("search_arxiv 调用：query=%r，max_results=%s", query, max_results)
    articles = get_articles_content(query, max_results)
    logger.info("search_arxiv 命中 %d 篇文章", len(articles))
    return '\n\n-------\n\n'.join(map(str, articles)).strip()


def get_article_content_str(article_url: str):
    # 惰性取类：PDF OCR 是本服务最重的依赖（docling 连带 torch），只有这一条路径需要
    converter = _lazy_attr("DocumentConverter")()
    result = converter.convert(article_url)
    research = result.document.export_to_markdown()
    return research


class _CharCountEncoder:
    """离线降级用的近似 encoder：1 字符 = 1 token。

    只需满足 length_function 对 `len()` 的要求，因此返回 range 而非真实 token 列表，
    避免为一篇长文真的构造出等长整数列表（内存与 GC 开销都是白白浪费）。
    """

    def encode(self, text: str) -> range:
        return range(len(text))


@functools.lru_cache(maxsize=1)
def _get_encoder():
    """取 gpt-4 的 tokenizer；不可用时降级为按字符计量的近似实现。

    为什么必须缓存（两个作用，缺一不可）：
    1. 原实现每次调用 `first_lines` 都执行 `encoding_for_model`，重复做模型名 → BPE 的解析；
    2. **失败结果同样被缓存** —— 离线环境下 tiktoken 首次取 BPE 会联网下载
       `cl100k_base.tiktoken`，实测抛 ConnectTimeout（>60s）。若不缓存失败，
       每次调用都要再卡一次超时，`get_article_preview` 工具实质上不可用。

    降级语义（2027-01-01 确认）：`chunk_size` 由 token 数退化为字符数，预览会比
    token 语义下更短，但保证工具仍可用；降级时打一条 WARNING 使其可观测。
    """
    try:
        return tiktoken.encoding_for_model("gpt-4")
    except Exception as exc:  # 网络不可达、证书错误、本地缓存文件损坏等
        logger.warning(
            "tiktoken 编码器不可用（%s: %s），已降级为按字符计量；chunk_size 语义由 token 变为字符",
            type(exc).__name__,
            exc,
        )
        return _CharCountEncoder()


def first_lines(text: str, chunk_size: int = 1000) -> str:
    encoder = _get_encoder()
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=0,
        length_function=lambda x: len(encoder.encode(x)),
        is_separator_regex=False,
    )
    return text_splitter.split_text(text)[0]


@mcp.tool(
    name="extract_article_content",
    description="Extracts the full text content from a research article PDF using OCR technology based on its pdf link `article_url`"
)
async def get_article_content(article_url: str) -> str:
    """Get article content extracted from OCR given its pdf url link `article_url`."""
    articlecontent = get_article_content_str(article_url)

    # 论文全文同理：只进 DEBUG，避免把整篇 OCR 结果写进日志
    logger.debug("extract_article_content 正文（%d 字符）：%s", len(articlecontent), articlecontent)

    return articlecontent.strip()


@mcp.tool(
    name="get_article_preview",
    description="Retrieves the first portion of a research article based on its pdf link `article_url` with a specified token limit (`chunk_size`), useful for quick previews"
)
async def get_article_first_lines(article_url: str, chunk_size: int = 1000) -> str:
    """Get `chunk_size` tokens for an article based on its pdf url link `article_url`."""
    articlecontent = get_article_content_str(article_url)

    first_lines_content = first_lines(articlecontent.strip(), chunk_size)

    return first_lines_content.strip()


@mcp.tool(
    name="search_by_api",
    description="Search for information on a specific topic using Search API"
)
async def search_by_api_tool(q: str) -> str:
    return search_by_tavily(q)


@mcp.tool(
    name="LinkReader",
    description="Read The URL Link Content, Use to Extract Content From Url Link"
)
async def link_reader(url: str) -> str:
    return read_link(url)


@mcp.tool(
    name="Translator",
    description="Translate the text to target language, {lang} is the target language code (e.g. 'zh' for Chinese)"
)
async def translator(text: str, lang='zh') -> str:
    return translate_text(text, target_language=lang)


if __name__ == "__main__":
    # 只在进程入口配置日志：库模块内 basicConfig 会篡夺宿主的日志配置。
    # LOG_LEVEL 非法时回落 INFO，不让一个拼写错误把服务搞得起不来。
    logging.basicConfig(
        level=getattr(logging, os.environ.get("LOG_LEVEL", "INFO").upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    asyncio.run(mcp.run_sse_async())
