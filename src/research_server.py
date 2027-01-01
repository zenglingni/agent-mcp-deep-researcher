"""MCP 工具服务：把检索、取页、论文、翻译能力包装成 7 个 MCP 工具，经 FastMCP 以 SSE 暴露。

职责：
    - 对外（`client_server.py` 里的 ReAct agent）只暴露 **MCP 工具名**，不暴露 Python 函数名。
      工具名属对外契约（`tests/test_contract.py` 锁定），改名等于破坏契约；
    - 工具内部一律返回**字符串**：MCP 层的返回值会被序列化给模型看，返回对象不友好。

工具清单（`@mcp.tool(name=...)` 的 name 即契约名）：

| 工具名 | 实现 | 耗时量级 | 角色 |
| --- | --- | --- | --- |
| `search_by_api` | `search_api.search_by_tavily` | ~2s | web 检索**主通道** |
| `search_arxiv` | `arxiv` 库 | 秒级 | 学术论文检索 |
| `LinkReader` | `read_link.read_link` | 秒级 | 读单个 URL（纯 HTTP，不走浏览器） |
| `extract_article_content` | `docling` OCR | 数十秒 | 论文 PDF 全文 |
| `get_article_preview` | `docling` + `first_lines` | 数十秒 | 论文 PDF 前 N token |
| `web_search` | `browser_use` 驱动真实浏览器 | ~4.5 分钟 | **仅兜底**，提示词限制最多 1 次 |
| `browse_url` | `browser_use` 驱动真实浏览器 | 分钟级 | 兜底读取需 JS 渲染的页面 |
| `Translator` | `translate_api.translate_text` | 秒级 | 翻译 |

启动方式：`python src/research_server.py`，监听 `MCP_HOST`（默认 127.0.0.1）:8000，SSE 传输。

阅读顺序建议：先看「惰性导入」区块（决定本模块的 import 成本），再看工具实现，
最后看 `__main__`（日志配置唯一入口）。
"""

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
# 浏览器工具的决策模型：必须支持函数调用（browser_use 靠它产出动作），
# 故用 Doubao_Seed_16 而非 Flash 档
llm = ChatOpenAI(
    model=os.environ['Doubao_Seed_16'],
    api_key=os.environ['OPENAI_API_KEY'],
    base_url=os.environ['OPENAI_BASE_URL'],
)

# 日期在 import 期取一次并拼进提示词，让模型知道"今天"是哪天；
# 进程常驻跨天后该值不会更新（现状，未修）
current_date = datetime.now().strftime('%Y-%m-%d')


class SearchResult(BaseModel):
    """`web_search` 解析出的一条检索结果。

    字段与 `web_search` 提示词里要求的 JSON 形状一一对应；
    缺字段时由 `item.get(..., 默认值)` 兜底，故四个字段都可以为空串。
    """

    title: str      # 结果标题；模型未给出时为 "Untitled"
    url: str        # 结果地址；后续可能被 `client_server.extract_sources` 归一化
    content: str    # 结果正文片段
    source: str     # 结果来源标记；模型未给出时为 "web search"

    def __str__(self):
        """渲染成给模型读的纯文本。

        `content` 只取前 500 字符：单条结果过长会挤占上下文，且模型只需要判断相关性。
        """
        return f"Title: {self.title}\nURL: {self.url}\nSource: {self.source}\n\nContent:\n{self.content[:500]}...\n"


@mcp.tool(
    name="web_search",
    description="Search the web for information on a specific topic using browser automation."
)
async def web_search(query: str, num_results: int = 5) -> str:
    """用真实浏览器（browser_use）检索并抽取结果，**仅作兜底通道**。

    参数：
        query: 检索词，拼进 browser agent 的任务描述。
        num_results: 期望结果条数，默认 5。同时用于裁剪解析结果切片。

    返回：
        每条结果按 `SearchResult.__str__` 渲染、以 `\n\n---\n\n` 拼接的字符串。
        模型未返回可解析的 JSON 数组时，**回退返回原始文本**——宁可让模型读到
        一坨非结构化文本，也不能把检索结果整段丢弃。

    异常：
        `agent.run` 的异常向上抛（浏览器起不来、超时等），由 MCP 层转为工具错误。

    为什么这么慢还要保留：Tavily 不可用 / 额度耗尽时，这是唯一的检索兜底。
    提示词侧已要求"最多调用 1 次"，且 `max_steps=6` 限步（见 20261231-faster-research）。
    """
    logger.info("web_search 调用：query=%r，num_results=%s", query, num_results)
    # 惰性取类：只有真正走浏览器检索这条兜底路径时，才付 browser_use 的导入代价
    agent = _lazy_attr("Agent")(
        # 任务描述里同时约束三件事：输出形状（JSON 数组）、搜索引擎（百度）、
        # 步数预算（最多开 3 页、拿到 2 条就收工）。这些约束是实测调出来的：
        # Google 在本环境不可达，不加"用百度"会白等一次失败重试。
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
        # 仅当返回值是"以 [ 开头"的字符串时才当 JSON 解析：
        # 模型常在 JSON 前加一句"以下是结果："，此时 json.loads 会抛，交由下面回退原始文本
        parsed_results = json.loads(result) if isinstance(result, str) and result.strip().startswith("[") else []

        # 只取前 num_results 条：模型可能超额返回，超出部分不进入上下文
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
    """用真实浏览器打开单个 URL 并抽取内容，**仅作兜底通道**。

    参数：
        url: 目标地址。与 `LinkReader` 的区别是走浏览器，能处理 JS 渲染的页面，
            代价是分钟级耗时。

    返回：
        browser agent 的最终文本；非字符串时由 MCP 层序列化。

    异常：
        `agent.run` 的异常向上抛，由 MCP 层转为工具错误。

    说明：本工具在 `/research` 提示词中未被点名（提示词推荐 `LinkReader`），
    属可选工具，模型可自行决定是否使用。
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
    """`search_arxiv` 的一条论文信息（只保留报告真正会用到的四要素）。"""

    title: str            # 论文标题
    summary: str          # 摘要原文（可能多段，`__str__` 只取前 3 行）
    published_date: str   # 发布日，格式 `%Y-%m-%d`
    pdf_link: Optional[str]  # 可下载的 PDF 直链；无 PDF 链接的论文会被过滤掉，故实际非 None

    @classmethod
    def from_arxiv_result(cls, result: arxiv.Result) -> 'Article':
        """把 `arxiv.Result` 转成本模型。

        参数：
            result: `arxiv` 库返回的单条结果。

        返回：
            `Article` 实例。PDF 链接取 `result.links` 中第一个含 `/pdf/` 的项，
            取不到则为 `None`（这类记录随后会被 `get_articles_content` 过滤掉）。

        注意：`result.links` 里混有 abstract/doi 等链接，只按 `/pdf/` 子串识别 PDF。
        """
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
        """渲染成给模型读的纯文本：标题 + 日期 + PDF 直链 + 摘要前 3 行。

        摘要截断到 3 行是刻意的：多篇论文串联后总量会迅速逼近上下文上限，
        而模型只需判断"这篇是否相关"，相关后可再调 `extract_article_content` 取全文。
        """
        return f'Title: {self.title}\nDate: {self.published_date}\nPDF Url: {self.pdf_link}\n\n' + '\n'.join(self.summary.splitlines()[:3]) + '\n[...]'


def get_articles_content(query: str, max_results: int) -> list[Article]:
    """按检索词取 arXiv 论文，并过滤掉没有 PDF 直链的结果。

    参数：
        query: arXiv 检索式（arXiv 自己的语法，不是自然语言）。
        max_results: 请求条数上限；实际返回条数 ≤ 本值（无 PDF 的会被丢弃）。

    返回：
        `Article` 列表，按相关性排序。

    为什么过滤无 PDF 的记录：下游 `extract_article_content` / `get_article_preview`
    都以 PDF 直链为入参，留着无法继续处理的条目只会浪费上下文。
    """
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
    """`search_arxiv` 工具实现：返回 `max_results` 篇 arXiv 论文的文本清单。

    参数：
        query: arXiv 检索式。
        max_results: 请求条数上限。

    返回：
        每篇按 `Article.__str__` 渲染、以 `\n\n-------\n\n` 拼接并 strip 的字符串。
        无命中时返回空串（模型会看到空结果并自行换策略）。
    """
    logger.info("search_arxiv 调用：query=%r，max_results=%s", query, max_results)
    articles = get_articles_content(query, max_results)
    logger.info("search_arxiv 命中 %d 篇文章", len(articles))
    return '\n\n-------\n\n'.join(map(str, articles)).strip()


def get_article_content_str(article_url: str):
    """用 docling 对论文 PDF 做 OCR 并导出为 Markdown。

    参数：
        article_url: PDF 直链（通常来自 `Article.pdf_link`）。

    返回：
        Markdown 全文。**未截断**，长文可达数万字符。

    异常：
        docling 的下载/转换异常向上抛，由 MCP 层转为工具错误。

    注意：本函数是**同步阻塞**的，调用它的两个 MCP 工具都是 `async def` 却直接调它，
    因此 OCR 期间会占住事件循环（现状，未修）。
    """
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
        """返回与文本"等长"的 range，仅为满足 `len()` 计量接口。

        参数：
            text: 待计量文本。

        返回：
            `range(len(text))`；调用方只用 `len()` 的结果，不会遍历它。
        """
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
    """取文本的第一个切片，按 `chunk_size` 计量。

    参数：
        text: 待切分的全文（通常是 PDF OCR 结果）。
        chunk_size: 切片大小，语义取决于 encoder —— 正常是 **token 数**，
            离线降级后是 **字符数**（见 `_get_encoder`）。

    返回：
        第一个切片。切分器是 `RecursiveCharacterTextSplitter`，会优先在段落/句子边界断开，
        故返回的是"语义上完整的开头"，不会把句子截半。

    实现注意：
        - `chunk_overlap=0`：预览不需要重叠；
        - 直接取 `[0]`：空文本时 `split_text` 返回空列表，这里会抛 `IndexError`。
          现状未做守卫（调用方 `get_article_first_lines` 传入的是 OCR 结果，极少为空）。
    """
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
    """`extract_article_content` 工具实现：返回论文 PDF 的 Markdown 全文。

    参数：
        article_url: PDF 直链。

    返回：
        `get_article_content_str` 的结果，已 strip。
    """
    articlecontent = get_article_content_str(article_url)

    # 论文全文同理：只进 DEBUG，避免把整篇 OCR 结果写进日志
    logger.debug("extract_article_content 正文（%d 字符）：%s", len(articlecontent), articlecontent)

    return articlecontent.strip()


@mcp.tool(
    name="get_article_preview",
    description="Retrieves the first portion of a research article based on its pdf link `article_url` with a specified token limit (`chunk_size`), useful for quick previews"
)
async def get_article_first_lines(article_url: str, chunk_size: int = 1000) -> str:
    """`get_article_preview` 工具实现：返回论文 PDF 的开头切片，用于快速判断相关性。

    参数：
        article_url: PDF 直链。
        chunk_size: 切片大小（token；离线降级后为字符）。

    返回：
        第一个切片，已 strip。

    为什么需要它：`extract_article_content` 会返回数万字符的全文，
    模型想"先看一眼再决定要不要全文"时用本工具，避免一次性吃满上下文。
    """
    articlecontent = get_article_content_str(article_url)

    first_lines_content = first_lines(articlecontent.strip(), chunk_size)

    return first_lines_content.strip()


@mcp.tool(
    name="search_by_api",
    description="Search for information on a specific topic using Search API"
)
async def search_by_api_tool(q: str) -> str:
    """`search_by_api` 工具实现：Tavily 检索（主通道，约 2s）。

    参数：
        q: 检索词。

    返回：
        Tavily 原始响应文本（JSON 字符串），不做解析——由模型直接读。

    说明：函数名带 `_tool` 后缀，是为了避免与已导入的同名函数 `search_by_tavily`
    以及未来可能的 `search_by_api` 冲突；**对外工具名是 `search_by_api`**。
    """
    return search_by_tavily(q)


@mcp.tool(
    name="LinkReader",
    description="Read The URL Link Content, Use to Extract Content From Url Link"
)
async def link_reader(url: str) -> str:
    """`LinkReader` 工具实现：纯 HTTP 取页并剥成纯文本（不走浏览器）。

    参数：
        url: 目标地址。**无协议白名单**（见 `read_link` 模块 docstring 的已知缺陷二）。

    返回：
        纯文本或错误文本（`read_link` 内部吞异常，不会抛）。

    说明：函数名是 snake_case，**对外工具名是 `LinkReader`**（驼峰），两者不一致是历史原因。
    """
    return read_link(url)


@mcp.tool(
    name="Translator",
    description="Translate the text to target language, {lang} is the target language code (e.g. 'zh' for Chinese)"
)
async def translator(text: str, lang='zh') -> str:
    """`Translator` 工具实现：把文本翻译成 `lang` 指定的语言。

    参数：
        text: 待翻译文本。
        lang: 目标语言代码，默认 `zh`。工具描述里以 `{lang}` 形式告知模型。

    返回：
        翻译结果（已 strip）。

    异常：
        模型调用异常向上抛，由 MCP 层转为工具错误。
    """
    return translate_text(text, target_language=lang)


if __name__ == "__main__":
    # 只在进程入口配置日志：库模块内 basicConfig 会篡夺宿主的日志配置。
    # LOG_LEVEL 非法时回落 INFO，不让一个拼写错误把服务搞得起不来。
    logging.basicConfig(
        level=getattr(logging, os.environ.get("LOG_LEVEL", "INFO").upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    asyncio.run(mcp.run_sse_async())
