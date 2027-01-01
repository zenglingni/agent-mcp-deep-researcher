"""检索后端（MCP `search_by_api` 工具的实现后端）。

职责：
    - 提供两个互不相同的 web 检索实现，供 `research_server` 包成 MCP 工具；
      `search_by_tavily` 是当前主通道（约 2s），`search_by_serpapi` 为历史遗留实现。

为什么 Tavily 是主通道（变更 20261231-speed-opt）：
    改造前主通道是 `research_server.web_search()`（browser_use 驱动真实浏览器），
    单次实测约 4.5 分钟，无法满足 5 分钟端到端预算；Tavily 直接返回已抽取正文，
    端到端耗时由 380s（超时未完成）降至 39s。故 `/research` 提示词要求
    优先 `search_by_api`，`web_search` 仅作兜底。

两个后端的返回形态差异（调用方需注意）：
    - Tavily 返回**原始响应文本**（JSON 字符串，未做任何解析）；
    - SerpApi 返回 `json.dumps(results.data)`，同样是 JSON 字符串。
    两者都刻意不做解析：由 LLM 直接读 JSON，解析失败也不会中断整轮采集。

配置：`SERPAPI_KEY`、`TAVILY_API_KEY` 在 import 期硬取（缺失即 KeyError）。
"""

import json
import logging
import os

import serpapi
from dotenv import load_dotenv

# 库模块只取 logger、不做 basicConfig：否则会篡夺宿主的日志配置
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# 两个 Key 都在 import 期硬取：缺失时进程起不来比跑到一半报错更易暴露配置问题
# （现状见 AGENTS.md §8-3，未做容错改造）
serpapi_key = os.environ["SERPAPI_KEY"]
tavily_api_key = os.environ["TAVILY_API_KEY"]


def search_by_tavily(q) -> str:
    """调用 Tavily Search API，返回原始响应文本。

    参数：
        q: 检索词。原样放进 payload 的 `query` 字段，不做改写。

    返回：
        Tavily 的 HTTP 原始响应体（JSON 字符串）。**不做状态码判断**：
        失败时同样是文本（含错误信息的 JSON），交给下游模型判断。

    异常：
        `requests` 的连接/超时异常向上抛；`requests.request` 未设超时，
        极端网络下会长时间阻塞（现状，未修）。

    实现注意（局部 import）：`requests` 写在函数体内，使本模块在只被内省
    （如测试静态读取函数签名）时不必加载 `requests` 的整套依赖。
    """
    import requests

    url = "https://api.tavily.com/search"

    # payload 逐项说明（Tavily 官方 Search API 字段）：
    payload = {
        "query": q,                  # 检索词
        "topic": "general",          # 通用网页检索（另一档是 news）
        "search_depth": "basic",     # basic 比 advanced 快且省额度；本研究场景够用
        "chunks_per_source": 3,      # 每个来源返回 3 个相关片段，控制单源体积
        "max_results": 2,            # 只取 2 条：配合"总工具调用 ≤4 次"的预算约束
        "time_range": None,          # 不限时间范围（历史主题也能检索到）
        "days": 7,                   # 仅在 topic=news 且 time_range 为 None 时有意义
        "include_answer": True,      # 让 Tavily 附带一段聚合答案，供模型快速判断相关性
        "include_raw_content": True,  # 带原始正文，供报告引用与来源抽取
        "include_images": False,     # 报告是纯文本，图片无用且会撑大响应
        "include_image_descriptions": False,
        "include_domains": [],       # 空数组 = 不限站点（保留字段便于后续按需收紧）
        "exclude_domains": [],
        "country": None              # 不做国别过滤
    }
    headers = {
        # Tavily 用 Bearer token 鉴权，Key 来自环境变量，不进代码
        "Authorization": f"Bearer {tavily_api_key}",
        "Content-Type": "application/json"
    }

    response = requests.request("POST", url, json=payload, headers=headers)

    # 完整响应正文只进 DEBUG：默认 INFO 下既不泄露检索原文，也不做多余 IO
    logger.debug("Tavily 原始响应（%d 字符）：%s", len(response.text), response.text)

    return response.text


def search_by_serpapi(q) -> str:
    """调用 SerpApi（Google 引擎），返回 JSON 字符串。

    参数：
        q: 检索词。

    返回：
        `json.dumps` 后的 SerpApi 数据。

    现状说明：本函数**未被任何 MCP 工具引用**（`research_server` 只用
    `search_by_tavily`），仅保留在模块里作为历史实现与自测入口。保留原因：
    SerpApi 的 Google 结果质量高于 Tavily basic，需要精检索时可临时切换。
    """
    params = {
        # 搜索关键词
        "q": q,
        # 获取API密钥（需在SerpAPI官网: https://serpapi.com/ 注册免费账号）
        "api_key": serpapi_key,
        "engine": "google",  # 搜索引擎类型
        "google_domain": "google.com",
        "gl": "us",          # 地区：美国
        "hl": "en"           # 界面语言：英文
    }

    # https://serpapi.com/search-api
    results = serpapi.search(params)

    logger.debug("SerpApi 结果：%r", results.data)

    # 统一返回字符串：MCP 工具返回非字符串会被序列化成不友好的结构
    return json.dumps(results.data)


if __name__ == '__main__':
    # 自测入口：这里必须 basicConfig，否则 INFO/DEBUG 默认不输出，脚本会"什么都不打印"
    logging.basicConfig(
        level=getattr(logging, os.environ.get("LOG_LEVEL", "INFO").upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    q = 'Model Context Protocol'

    # results = search_by_serpapi(q)
    # 默认走 Tavily：它会真实消耗额度，手工自测时注意用量
    results = search_by_tavily(q)

    logger.info("自测结果：%s", results)
