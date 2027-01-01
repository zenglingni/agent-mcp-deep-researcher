import logging
import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

# 库模块只取 logger、不做 basicConfig：否则会篡夺宿主的日志配置
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

llm = ChatOpenAI(
    model=os.environ['Doubao_Seed_16_Flash'],
    api_key=os.environ['OPENAI_API_KEY'],
    base_url=os.environ['OPENAI_BASE_URL'],
)

def translate_text(text, target_language='zh') -> str:
    """
    Translate text to a specified language using OpenAI's GPT-3.5-turbo model.
    Args:
        text (str): The text to be translated.
        target_language (str): The target language code (e.g., 'zh' for Chinese).
    Returns:
        str: The translated text.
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
