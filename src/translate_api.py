"""翻译工具（MCP `Translator` 工具的实现后端）。

职责：
    - 用 OpenAI 兼容端点上的轻量模型做单次文本翻译；
    - 对外只暴露 `translate_text(text, target_language)` 一个纯同步函数，
      由 `research_server.translator()` 包成 MCP 工具。

边界（本模块不做的事）：
    - 不做语言检测：目标语言由调用方给出，模型自行判断源语言；
    - 不做分段/长文截断：整段进模型，超长时由上游模型侧报错；
    - 不重试、不降级：一次 `invoke` 失败即向上抛，由 MCP 层转成工具错误。

模型选择：固定使用 `Doubao_Seed_16_Flash` 环境变量指向的模型。翻译是高频、低难度调用，
选 Flash 档是为了控成本与延迟；模型名从环境变量取，不硬编码（换端点只改 `.env`）。
"""

import logging
import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

# 库模块只取 logger、不做 basicConfig：否则会篡夺宿主的日志配置
logger = logging.getLogger(__name__)

# Load environment variables
# 说明：三个 `os.environ[...]` 是硬取（缺失即抛 KeyError），由 `load_dotenv()` 先行加载；
# 这是 AGENTS.md §8-3 已登记的现状，本次不做容错改造。
load_dotenv()

llm = ChatOpenAI(
    model=os.environ['Doubao_Seed_16_Flash'],
    api_key=os.environ['OPENAI_API_KEY'],
    base_url=os.environ['OPENAI_BASE_URL'],
)

def translate_text(text, target_language='zh') -> str:
    """把文本翻译成目标语言。

    参数：
        text: 待翻译的文本。整段直接进提示词，不做切分。
        target_language: 目标语言代码（如 `zh`、`en`），默认 `zh`。直接拼进提示词，
            因此必须是模型能理解的 ISO 代码，不做取值校验。

    返回：
        翻译结果字符串，已 `strip()` 掉模型偶发的前后空白。

    异常：
        `llm.invoke` 的网络/鉴权/限流异常原样向上抛，由 MCP 工具层统一转为工具错误。

    取舍：提示词只给一句指令、不给术语表与风格约束 —— 该工具当前仅作为
    `/research` 提示词里可选的一步（"Translate the report using the `Translator` tool"），
    过度约束反而会限制报告体裁。
    """
    prompt = f"Translate the following text to {target_language}:\n\n{text}"
    response = llm.invoke(prompt)
    return response.content.strip()


if __name__ == '__main__':
    # 自测入口：这里必须 basicConfig，否则 INFO 默认不输出，脚本会"什么都不打印"
    logging.basicConfig(
        level=getattr(logging, os.environ.get("LOG_LEVEL", "INFO").upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    q = 'Model Context Protocol'

    # results = search_by_serpapi(q)
    results = translate_text(q)

    logger.info("自测结果：%s", results)
