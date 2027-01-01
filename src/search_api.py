import json
import logging
import os

import serpapi
from dotenv import load_dotenv

# 库模块只取 logger、不做 basicConfig：否则会篡夺宿主的日志配置
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

serpapi_key = os.environ["SERPAPI_KEY"]
tavily_api_key = os.environ["TAVILY_API_KEY"]


def search_by_tavily(q) -> str:
    import requests

    url = "https://api.tavily.com/search"

    payload = {
        "query": q,
        "topic": "general",
        "search_depth": "basic",
        "chunks_per_source": 3,
        "max_results": 2,
        "time_range": None,
        "days": 7,
        "include_answer": True,
        "include_raw_content": True,
        "include_images": False,
        "include_image_descriptions": False,
        "include_domains": [],
        "exclude_domains": [],
        "country": None
    }
    headers = {
        "Authorization": f"Bearer {tavily_api_key}",
        "Content-Type": "application/json"
    }

    response = requests.request("POST", url, json=payload, headers=headers)

    # 完整响应正文只进 DEBUG：默认 INFO 下既不泄露检索原文，也不做多余 IO
    logger.debug("Tavily 原始响应（%d 字符）：%s", len(response.text), response.text)

    return response.text


def search_by_serpapi(q) -> str:
    params = {
        # 搜索关键词
        "q": q,
        # 获取API密钥（需在SerpAPI官网: https://serpapi.com/ 注册免费账号）
        "api_key": serpapi_key,
        "engine": "google",  # 搜索引擎类型
        "google_domain": "google.com",
        "gl": "us",
        "hl": "en"
    }

    # https://serpapi.com/search-api
    results = serpapi.search(params)

    logger.debug("SerpApi 结果：%r", results.data)

    return json.dumps(results.data)


if __name__ == '__main__':
    # 自测入口：这里必须 basicConfig，否则 INFO/DEBUG 默认不输出，脚本会"什么都不打印"
    logging.basicConfig(
        level=getattr(logging, os.environ.get("LOG_LEVEL", "INFO").upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    q = 'Model Context Protocol'

    # results = search_by_serpapi(q)
    results = search_by_tavily(q)

    logger.info("自测结果：%s", results)
