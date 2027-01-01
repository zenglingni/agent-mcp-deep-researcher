"""研究报告 API：`POST /research`，把"采集 → 写作 → 出源"整条链路收在一个流式响应里。

职责：
    - 接收 `{topic, depth, format}`，用一个 ReAct agent 通过 MCP 工具采集资料；
    - 再用 `model.astream` 把报告**边生成边吐**给客户端（`text/plain` 流）；
    - 最后从**工具输出**里抽出来源 URL，作为流末尾的元数据帧发出。

流式协议（对外契约，改动等于破坏兼容）：
    响应体 = 报告正文若干片段 + `"\\nENDOFTEXTSTREAM\\n"` + 一段 JSON。
    末尾 JSON 形如 `{"report_complete": true, "sources": [{"url": ...}]}`；
    异常分支同样会发这个分界符，只是 `report_complete` 为 false 且带 `error` 字段
    —— 否则客户端无法区分"正常结束"与"中途失败"。

为什么不用 SSE 的 `text/event-stream`：
    当前客户端（`streamlit_app.py`）按行读 `iter_lines()` 并用启发式判断 JSON，
    media_type 仍是 `text/plain`。改成真 SSE 属独立立项，不在注释变更范围内。

关键实现约束（改代码前必读）：
    - `recursion_limit` 必须 ≥ 10：提示词允许 4 次工具调用，调小会触发
      `GraphRecursionError` 让整次请求失败；
    - 首字节必须先 `yield "\\n"`：采集阶段可能耗时数十秒，不先返回会让客户端/代理
      判定为空响应而断开；
    - 工具消息的 `content` 可能是**内容块列表**而非字符串，必须先拍平成文本。

启动方式：`python src/client_server.py`，uvicorn 监听 0.0.0.0:8080。
"""

import logging
import os
import re
from datetime import datetime
from typing import Dict, List, Optional
from urllib.parse import urlparse, urlunparse

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent
from pydantic import BaseModel, SecretStr

from graph import make_graph

# 本模块日志器。库模块只取 logger、不做 basicConfig —— 否则会篡夺宿主的日志配置
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Initialize FastAPI app
app = FastAPI(title="Deep Research Report API")

# Initialize LLM
model = ChatOpenAI(
    model=os.environ['DeepSeek_R1_0528'],
    api_key=SecretStr(os.environ['OPENAI_API_KEY']),
    base_url=os.environ['OPENAI_BASE_URL'],
)

current_date = datetime.now().strftime('%Y-%m-%d')

# Initialize LangGraph
research_graph = make_graph()


class ResearchRequest(BaseModel):
    """`POST /research` 的请求体。

    三个字段都参与提示词拼装；`depth` 与 `format` 是**可选**的，
    缺省时分别回落 `"shallow"` / `"markdown"`，保证老客户端只传 `topic` 也能用。
    """

    topic: str
    depth: Optional[str] = "shallow"  # "shallow", "medium", "deep"
    format: Optional[str] = "markdown"  # "markdown", "text"


class ResearchResponse(BaseModel):
    """非流式场景下的响应形状（报告 + 来源）。

    现状：端点已改为 `StreamingResponse`，本模型**未被任何代码引用**，
    仅保留作为"响应语义"的声明式文档（`@app.post` 上的 `response_model` 已移除）。
    """

    report: str
    sources: List[Dict[str, str]]


from fastapi.responses import StreamingResponse
import json # Add this import for json.dumps


def _content_to_text(content) -> str:
    """把工具消息的 content 统一成字符串。

    MCP 工具经 langchain 适配后，content 可能是 str，也可能是内容块列表
    （如 [{"type": "text", "text": "..."}]），层叠 join 时需要先拍平。
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in content
        )
    return str(content)


# URL 匹配结果末尾可能粘上的标点（JSON 的 `",`、Markdown 链接的 `)。`、中文句号等），需统一裁掉
URL_TRAILING_CHARS = "\"',;:.)]}>。，、；）】」』"

# URL 主体允许的字符：遇到空白、引号、反斜杠、尖括号、全角标点即终止。
# 若仅用 [^\s]+，相邻的两个 URL（如 JSON 中的 `","`）会被吞成一整串；
# 工具输出常是「转义后的 JSON 字符串」，其换行为两个字符 `\` + `n`，
# 不属空白，故必须把反斜杠也作为终止符，否则 URL 会跨行粘连。
URL_BODY_CHARS = r"""https?://[^\s"'\\<>。，、；：！？（）《》「」『』【】]+"""


def extract_sources(text: str) -> List[Dict[str, str]]:
    """从工具输出文本中抽取来源 URL。

    业务规则（2026-12-31 确认）：
    1. 只统计工具输出中的 URL，报告正文里引用的 URL 不计入 —— 故调用方只传入工具输出
    2. 归一化：忽略大小写（scheme 与 host）、忽略尾随斜杠、忽略查询参数与锚点
    3. 仅输出 url 字段，不含 title

    说明：归一化只对 scheme 与 host 做小写处理，路径保留原始大小写，
    因为 URL 路径在多数站点是大小写敏感的，全小写会把不同页面错误合并。
    """
    sources: List[Dict[str, str]] = []
    seen = set()
    for raw_url in re.findall(URL_BODY_CHARS, text or "", flags=re.IGNORECASE):
        # Markdown 链接 [文字](url) 会让匹配吞成 "url](url)"，取最后一个 "](" 之后的片段
        cleaned = raw_url.rsplit("](", 1)[-1]
        # 尾部逐字符裁剪标点；若遇到与已出现 "(" 配对的 ")" 则保留，
        # 否则维基类 URL（/wiki/Foo_(bar)）的闭括号会被误裁。
        while cleaned and cleaned[-1] in URL_TRAILING_CHARS:
            if cleaned[-1] == ")" and cleaned.count("(") >= cleaned.count(")"):
                break
            cleaned = cleaned[:-1]
        try:
            parsed = urlparse(cleaned)
        except ValueError:
            # 形如 https://x[bad 的方括号主机不可解析（urlparse 抛 Invalid IPv6 URL），
            # 必须跳过单条 URL，不能让其冒泡中断整个流式请求。
            continue
        if not parsed.netloc:
            continue
        normalized = urlunparse((
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/"),
            "",  # params
            "",  # query
            "",  # fragment
        ))
        if normalized in seen:
            continue
        seen.add(normalized)
        sources.append({"url": normalized})
    return sources


@app.post("/research") # Removed response_model for StreamingResponse
async def research(request: ResearchRequest):
    """生成研究报告，以 `text/plain` 流式返回正文，并在流末尾追加元数据帧。

    参数：
        request: `ResearchRequest`，含 `topic` / `depth` / `format`。

    返回：
        `StreamingResponse`，分帧格式见模块 docstring。

    异常：
        端点本身**不抛**：所有异常都在内层生成器里被捕获，转成
        `{"report_complete": false, "error": ...}` 的结束帧。
        原因是在生成器里 `raise HTTPException` 已经太晚（响应头已发出），
        客户端只会看到连接中断。

    外层/内层职责划分：
        外层只负责把生成器包成 `StreamingResponse`；
        真正的采集、写作、出源全在内层 `stream_report_content()` 里，
        因为这两步都是长耗时 IO，必须逐步 yield 而不是先算完再返回。
    """
    async def stream_report_content():
        """流式生成器：依次产出占位换行、报告片段、结束元数据帧。

        产出顺序（客户端按此顺序解析，顺序即协议）：
            1. `"\\n"` —— 占位，确保采集阶段也有首字节；
            2. 报告正文片段，逐块 yield；
            3. `"\\nENDOFTEXTSTREAM\\n{json}"` —— 结束帧，含 `report_complete` 与 `sources`。

        异常处理：内部 `try/except` 捕获**全部**异常，转成
        `{"report_complete": false, "error": ...}` 的结束帧继续发出，
        而不是让生成器抛出（此时响应头已发，抛异常客户端只会看到连接中断）。
        """
        try:
            # Connect to MCP servers
            # 只连一个 MCP 服务（8000 端口的 research_server）；URL 从 BROWSER_SERVER_URL 读，
            # 缺省 localhost 仅适合本机开发 —— macOS 会把 localhost 解析成 IPv6，
            # 而服务监听 IPv4 时会连接失败，务必在 .env 里显式写 127.0.0.1。
            mcp_client = MultiServerMCPClient({
                "research": {
                    "url": os.environ.get("BROWSER_SERVER_URL", "http://localhost:8000/sse"),
                    "transport": "sse",
                }
            })

            # Get tools from MCP servers
            # 工具清单完全由对端服务决定：这里不校验、不筛选，
            # 因此 `research_server` 增删工具会直接影响本端点的行为（契约见 test_contract.py）
            tools = await mcp_client.get_tools()
            logger.debug("MCP 工具清单：%r", tools)

            # Create a ReAct agent with the tools
            # 参数顺序固定为 (model, tools)：顺序写反不会报错，但 agent 会拿不到工具
            agent = create_react_agent(model, tools)

            # Prepare the prompt based on the research request
            # 三档深度的差异只体现在"一句话指令"上，不影响工具预算；
            # 未识别的 depth 值回落到 medium（`.get(key, 默认)` 的第二参数）
            depth_instructions = {
                "shallow": "Conduct a brief overview of the topic, focusing on key points.",
                "medium": "Conduct a comprehensive analysis of the topic, including key aspects and some details.",
                "deep": "Conduct an in-depth analysis of the topic, exploring all relevant aspects in detail."
            }

            research_prompt_text = f"""
            Current Date: {current_date}
            ----------------------------
            I need you to research the following topic: {request.topic}
            
            {depth_instructions.get(request.depth, depth_instructions["medium"])}
            
            Please follow these steps:
            1. PREFER `search_by_api` (Tavily, ~2s) as the primary web search tool.
            2. Use `search_arxiv` for academic papers. Use `LinkReader` to read a specific URL (fast, HTTP only).
            3. Use `web_search` (browser automation, VERY SLOW ~4min) ONLY if `search_by_api` fails or returns nothing useful.
            4. After gathering all necessary information, synthesize it into a comprehensive research report.
            5. Translate the report using the `Translator` tool if requested (this part can be enhanced later).
            
            The final report should be in {request.format} format and include:
            - A clear title and summary
            - Well-structured sections covering all aspects of the topic
            - Proper citations and references (extract these from the gathered information)
            - Actionable insights and recommendations
            
            You MUST now gather the information using the available tools. Once you have sufficient information, use the information to generate the final report.

            Efficiency budget (must be obeyed, this run has a strict time limit):
            - Call `search_by_api` first (fast). Call `web_search` at MOST ONCE and only as a fallback.
            - Do not exceed 4 tool calls in total.
            - Stop gathering as soon as you have enough material, then write the report.
            """
            # 提示词与抓取正文只进 DEBUG：默认级别下不落盘（含用户研究主题与检索原文）
            logger.debug("研究阶段提示词（%d 字符）：%s", len(research_prompt_text), research_prompt_text)

            # 先输出换行占位：agent 收集资料可能耗时数分钟，首字节立即返回可避免客户端/代理判定为空响应
            yield "\n"

            # Invoke the agent to gather information
            # 调用预算由提示词约束（最多 1 次 web_search、总调用 ≤3），此处 recursion_limit 保持 10，
            # 过小（如 6）会触发 GraphRecursionError 导致整次请求失败
            agent_response_data = await agent.ainvoke({"messages": research_prompt_text}, {"recursion_limit": 10})
            logger.debug("研究阶段 agent 响应：%r", agent_response_data)

            # Extract gathered information
            # MCP 工具返回的 content 可能是 str，也可能是内容块列表（如 [{"type": "text", "text": "..."}]），
            # 直接 join 会抛 "sequence item 0: expected str instance, list found"，此处统一转为文本。
            gathered_information_text = "\n".join(
                _content_to_text(msg.content)
                for msg in agent_response_data.get('messages', [])
                if hasattr(msg, 'content') and msg.content and msg.type == 'tool'
            )
            if not gathered_information_text:
                gathered_information_text = "No information was gathered by the agent."
            logger.debug("抓取到的资料（%d 字符）：%s", len(gathered_information_text), gathered_information_text)

            # Prepare report generation prompt
            report_generation_prompt_text = f"""
            Based on the following research information:
            --- START OF RESEARCH INFORMATION ---
            {gathered_information_text}
            --- END OF RESEARCH INFORMATION ---

            And the original research request:
            Topic: {request.topic}
            Depth: {request.depth}
            Format: {request.format}

            Please generate a comprehensive research report. The report should be in {request.format} format and include:
            - A clear title and summary
            - Well-structured sections covering all aspects of the topic
            - Proper citations and references (ensure these are based on the research information)
            - Actionable insights and recommendations

            The output should be ONLY the report content in the specified format.
            """
            logger.debug("报告生成提示词（%d 字符）：%s", len(report_generation_prompt_text), report_generation_prompt_text)

            full_report_content = ""
            # Stream the report generation from LLM
            async for chunk in model.astream(report_generation_prompt_text):
                if hasattr(chunk, 'content') and chunk.content:
                    content_piece = chunk.content
                    full_report_content += content_piece
                    yield content_piece # Stream each piece of content
            
            # After streaming all report content, extract sources and send them as a final JSON chunk
            # 只从工具输出中提取来源：正文里引用的 URL 不计入 sources（业务规则）
            sources_list = extract_sources(gathered_information_text)

            # Send a special marker or structure for sources
            # Option 1: Send as a JSON string prefixed by a known marker
            # yield f"\n\n__SOURCES_JSON_START__\n{json.dumps({'sources': sources_list})}\n__SOURCES_JSON_END__\n"
            # Option 2: If client expects newline-delimited JSON, send sources as one such line.
            # This requires client to know how to distinguish report text from this final JSON.
            # For simplicity with streamlit, we might need to adjust how streamlit consumes this.
            # The previous streamlit_app.py was expecting a single JSON at the end.
            # To make it work with current streamlit_app.py (which expects one final JSON for everything after stream=True)
            # we might need to reconsider.
            # However, the request is to make client_server.py use StreamingResponse.
            # Let's assume the client (streamlit_app.py) will be adapted to handle text stream + final JSON for sources.

            # For now, let's send sources as a separate JSON payload. Client needs to handle this.
            # A common way is to send data events if using SSE, or just a specially formatted final chunk.
            # We will yield a JSON string that the client can parse. It's up to the client to detect this.
            # A simple way: client reads until it gets a parsable JSON. This is fragile.
            # Better: client reads text, and then expects a final, separate JSON payload for metadata like sources.
            # The current streamlit_app.py is NOT set up for this. It expects one .json() call on the response.
            # To make this truly stream and then provide sources, streamlit_app.py needs significant changes.

            # Let's send sources as a JSON string. The client will need to parse this separately.
            # This is a common pattern for streaming text and then metadata.

            final_metadata = {"report_complete": True, "sources": sources_list}
            yield f"\nENDOFTEXTSTREAM\n{json.dumps(final_metadata)}"

        except Exception as e:
            # 上游异常文本可能含密钥片段或内网地址（AGENTS.md §8-7），
            # 默认级别只记异常类型，完整堆栈留给 DEBUG 排查
            logger.error("流式生成失败：%s", type(e).__name__)
            logger.debug("流式生成失败详情", exc_info=True)
            # Yield an error message if something goes wrong during the stream
            error_message = json.dumps({"error": str(e), "sources": []})
            yield error_message
            # 异常分支同样输出分帧结束标记：否则客户端拿不到分界符，无法区分"正常结束"与"中途失败"
            yield f"\nENDOFTEXTSTREAM\n{json.dumps({'report_complete': False, 'error': str(e), 'sources': []})}"
            # No raise HTTPException here as we are in a generator

    return StreamingResponse(stream_report_content(), media_type="text/plain") # text/event-stream for SSE


if __name__ == "__main__":
    # 只在进程入口配置日志：库模块内 basicConfig 会篡夺宿主的日志配置
    logging.basicConfig(
        level=getattr(logging, os.environ.get("LOG_LEVEL", "INFO").upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    uvicorn.run(app, host="0.0.0.0", port=8080)
