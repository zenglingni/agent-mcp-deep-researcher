# streamlit_app.py
import datetime
import logging
import os
from urllib.parse import urlparse

import requests
import streamlit as st
import json
from dotenv import load_dotenv

# 本模块日志器。Streamlit 会把脚本当 __main__ 执行，故 basicConfig 放在文件末尾的入口块里
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# API endpoint
API_URL = os.environ.get("API_URL", "http://localhost:8080")

# 流式响应分界符：与 client_server.py:265 的 `yield f"\nENDOFTEXTSTREAM\n{json}"` 必须一致。
# 不 import client_server 共享该字面量——那会把 fastapi / langchain / MCP 客户端拉进 UI 进程。
# 该行只用于分帧，不属于报告内容，解析时必须跳过。
STREAM_MARKER = "ENDOFTEXTSTREAM"

# ---------------------------------------------------------------------------
# 表现层（变更 20270101-ui-redesign）
#
# 设计取向：技术备忘录排版——纸色底、衬线正文、单一深青强调色、无卡片/阴影/渐变。
# 只通过 CSS 注入实现，不新增 .streamlit/config.toml（避免影响仓库其他 Streamlit 应用），
# 也不引入任何依赖（不 @import 外部字体，靠系统字体栈回退）。
# 选择器基于 data-testid / data-baseweb，Streamlit 大版本改名时样式会静默降级，功能不受影响。
# ---------------------------------------------------------------------------
_CSS = """
<style>
[data-testid="stAppViewContainer"] { background: #FBFAF7; }
[data-testid="stHeader"] { background: transparent; }

[data-testid="stSidebar"] {
  background: #FBFAF7;
  border-right: 1px solid #E3E1DC;
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { font-family: -apple-system, "Segoe UI", "PingFang SC", sans-serif; }

/* 正文限宽 68ch 并居中：长报告逐行阅读宽度收敛 */
[data-testid="stMainBlockContainer"], .block-container {
  max-width: 68ch !important;
  margin-left: auto;
  margin-right: auto;
  padding-top: 2.5rem;
  padding-bottom: 4rem;
}

html, body, [data-testid="stAppViewContainer"] {
  font-family: -apple-system, "Segoe UI", "PingFang SC", "Hiragino Sans GB", sans-serif;
  color: #1A1C1E;
}

[data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] li,
[data-testid="stMarkdownContainer"] blockquote {
  font-family: "Source Serif 4", Georgia, "Songti SC", serif;
  font-size: 1.0625rem;
  line-height: 1.7;
  color: #1A1C1E;
}

[data-testid="stMarkdownContainer"] h1,
[data-testid="stMarkdownContainer"] h2,
[data-testid="stMarkdownContainer"] h3,
[data-testid="stMarkdownContainer"] h4 {
  font-family: "Source Serif 4", Georgia, "Songti SC", serif;
  font-weight: 600;
  letter-spacing: -0.01em;
  color: #1A1C1E;
}
[data-testid="stMarkdownContainer"] h1 { font-size: 1.75rem; }
[data-testid="stMarkdownContainer"] h2 { font-size: 1.375rem; margin-top: 2rem; }

/* 唯一强调色只给链接 */
[data-testid="stMarkdownContainer"] a {
  color: #1F5F5F;
  text-decoration: underline;
  text-underline-offset: 2px;
}

[data-testid="stCaptionContainer"] p,
[data-testid="stWidgetLabel"] p {
  font-family: -apple-system, "Segoe UI", "PingFang SC", sans-serif;
  font-size: 0.8125rem;
  color: #6B7075;
}

/* 按钮/单选项里的文字属于 UI 而非正文：必须显式覆盖上面的衬线正文规则 */
button [data-testid="stMarkdownContainer"] p,
[data-testid="stRadioOption"] [data-testid="stMarkdownContainer"] p {
  font-family: -apple-system, "Segoe UI", "PingFang SC", sans-serif;
  font-size: 0.875rem;
  color: inherit;
}

/* 原生控件的强调色默认取 Streamlit 主题红（#FF4B4B），与备忘录配色冲突。
   主题只能在 config.toml 里改（本次不新增配置文件），故用结构选择器就地改色；
   Streamlit 升级若改动 DOM 结构，这里会静默回退成默认红——功能不受影响。 */
[data-testid="stRadioOption"] > div > div > div:first-child { background-color: #C9C6BE !important; }
[data-testid="stRadioOption"][data-selected="true"] > div > div > div:first-child { background-color: #1F5F5F !important; }
/* 滑杆：滑块置为信号色、内圈与纸色一致；轨道默认「左红右灰」渐变，直接换成中性灰，
   取值靠滑块位置 + 下方刻度表达 */
[data-testid="stSlider"] div:has(> [data-testid="stSliderThumbValue"]) { background-color: #1F5F5F !important; }
[data-testid="stSlider"] div:has(> [data-testid="stSliderThumbValue"]) > div:first-child { background: #FBFAF7 !important; }
[data-testid="stSlider"] div:has(> div > [data-testid="stSliderThumbValue"]) > div:first-child {
  background: #E3E1DC !important;
  background-image: none !important;
}

/* 提示框：去掉默认蓝色块，改为纸色底 + 左侧信号色竖条 */
[data-testid="stAlertContainer"] {
  border-radius: 2px !important;
  border: 1px solid #E3E1DC !important;
  border-left: 2px solid #1F5F5F !important;
  background: #F2F0EA !important;
  padding: 0.75rem 1rem !important;
}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) { border-left-color: #8C2F2F !important; }
[data-testid="stAlertContentInfo"], [data-testid="stAlertContentError"],
[data-testid="stAlertContentWarning"], [data-testid="stAlertContentSuccess"] { background: transparent !important; }
[data-testid="stAlertContainer"] p {
  font-family: -apple-system, "Segoe UI", "PingFang SC", sans-serif;
  font-size: 0.9375rem;
  color: #1A1C1E !important;
  margin: 0;
}

/* 隐藏 Streamlit 自带的部署按钮与主菜单，页面只保留内容本身 */
[data-testid="stAppDeployButton"], [data-testid="stMainMenu"] { display: none; }

hr, [data-testid="stSidebar"] hr { border-color: #E3E1DC; }

.stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] > button {
  font-family: -apple-system, "Segoe UI", "PingFang SC", sans-serif;
  font-size: 0.875rem;
  border-radius: 2px;
  border: 1px solid #E3E1DC;
  background: transparent;
  color: #1A1C1E;
  box-shadow: none;
}
.stButton > button:hover, .stDownloadButton > button:hover {
  border-color: #1F5F5F;
  color: #1F5F5F;
}
/* 主按钮：Generate Report */
[data-testid="stFormSubmitButton"] > button {
  background: #1F5F5F;
  border-color: #1F5F5F;
  color: #FFFFFF;
}
[data-testid="stFormSubmitButton"] > button:hover {
  background: #174A4A;
  border-color: #174A4A;
  color: #FFFFFF;
}

[data-testid="stForm"] { border: none; padding: 0; }

.stTextInput input {
  border-radius: 2px;
  border: 1px solid #E3E1DC;
  background: #FFFFFF;
  color: #1A1C1E;
  font-family: -apple-system, "Segoe UI", "PingFang SC", sans-serif;
}

[data-baseweb="tab-list"] { border-bottom: 1px solid #E3E1DC; gap: 1.5rem; }
[data-baseweb="tab"] { font-family: -apple-system, "Segoe UI", "PingFang SC", sans-serif; font-size: 0.875rem; }
[data-baseweb="tab-highlight"] { background: #1F5F5F; }

/* 页头：单行备忘录头，替代 emoji 标题 + 副标题两行 */
.memo-head { border-bottom: 1px solid #E3E1DC; padding-bottom: 0.75rem; margin-bottom: 1.75rem; }
.memo-head h1 {
  font-family: "Source Serif 4", Georgia, "Songti SC", serif;
  font-size: 1.5rem;
  font-weight: 600;
  letter-spacing: -0.01em;
  margin: 0;
  color: #1A1C1E;
}
.memo-head p {
  font-family: -apple-system, "Segoe UI", "PingFang SC", sans-serif;
  font-size: 0.8125rem;
  color: #6B7075;
  margin: 0.25rem 0 0;
}
.memo-meta { font-family: -apple-system, "Segoe UI", "PingFang SC", sans-serif; font-size: 0.8125rem; color: #6B7075; margin: 0 0 1rem; }
</style>
"""

_HEADER = (
    '<div class="memo-head">'
    "<h1>Deep Research</h1>"
    "<p>Generate a sourced research memo on any topic</p>"
    "</div>"
)

# 空状态的可点击起点：只用本仓库相关题目，避免空泛示例
EXAMPLE_TOPICS = (
    "Why MCP became the tool standard for agents",
    "LangGraph vs. a plain ReAct loop",
    "Metrics that actually work for RAG evaluation",
)


def _format_source(source: dict) -> str:
    """把 sources 元素渲染成「域名 · 标题」标签（无标题时仅域名）。

    契约见 docs/maintenance/changes/20270101-ui-redesign/design.md §3.1：
    不抛异常——来源字段来自服务端，畸形值只能降级展示，不允许整页报错。
    """
    url = str(source.get("url") or "")
    host = urlparse(url).netloc
    domain = host[4:] if host.startswith("www.") else host
    label = domain or url or "Unknown source"
    title = str(source.get("title") or "").strip()
    return f"{label} · {title}" if title else label



def query_research_api(topic, depth="medium", format="markdown"):
    """Query the research API with the given parameters and stream the response"""
    try:
        response = requests.post(
            f"{API_URL}/research",
            headers={"accept": "application/json", "Content-Type": "application/json"},
            json={"topic": topic, "depth": depth, "format": format},
            stream=True  # Enable streaming
        )
        response.raise_for_status() # Raise an exception for bad status codes
        # For streaming, we will process the response line by line or chunk by chunk
        # The actual processing will happen where this function is called.
        return response
    except requests.exceptions.RequestException as e:
        st.error(f"Error connecting to API: {e}")
        return None
    except Exception as e:
        st.error(f"An unexpected error occurred: {e}")
        # 只记异常类型：异常文本可能含接口地址等信息，默认级别不落盘
        logger.warning("查询研究接口时发生异常：%s", type(e).__name__)
        return None


def save_report(report, filename):
    """Save the report to a file"""
    with open(filename, "w", encoding="utf-8") as f:
        f.write(report)
    return filename


def _start_report(draft_topic=""):
    """新建一份空报告并设为当前报告；draft_topic 仅作为表单输入框初值。"""
    new_id = st.session_state.next_report_id
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    st.session_state.reports[new_id] = {
        "title": f"Report {new_id} ({timestamp})",
        "content": "",
        "sources": [],
        "timestamp": timestamp
    }
    st.session_state.current_report_id = new_id
    st.session_state.next_report_id += 1
    st.session_state.draft_topic = draft_topic
    st.rerun()


def main():
    # Set up the page
    st.set_page_config(
        page_title="Deep Research",
        page_icon="📚",
        layout="wide"
    )

    # 先注入样式与页头，后续所有元素都落在限宽正文栏内
    st.markdown(_CSS, unsafe_allow_html=True)
    st.markdown(_HEADER, unsafe_allow_html=True)

    # Initialize session state
    if "reports" not in st.session_state:
        st.session_state.reports = {}

    if "current_report_id" not in st.session_state:
        st.session_state.current_report_id = None

    if "next_report_id" not in st.session_state:
        st.session_state.next_report_id = 1

    if "draft_topic" not in st.session_state:
        st.session_state.draft_topic = ""

    # Sidebar: 只有「新建 / 报告列表 / 设置」三块，不再各自加标题
    with st.sidebar:
        # New report button
        if st.button("New Report", key="new_report_btn"):
            _start_report()

        # Display list of reports
        report_options = {
            str(report_id): report_data["title"]
            for report_id, report_data in st.session_state.reports.items()
        }

        if report_options:
            selected_report = str(st.session_state.current_report_id or list(report_options.keys())[0])
            selected_report = st.radio(
                "Select a report:",
                options=list(report_options.keys()),
                format_func=lambda x: report_options[x],
                label_visibility="collapsed",
                index=list(report_options.keys()).index(selected_report) if selected_report in report_options else 0
            )

            if int(selected_report) != st.session_state.current_report_id:
                st.session_state.current_report_id = int(selected_report)
                st.rerun()

        # Settings
        st.divider()
        st.caption("Settings")
        research_depth = st.select_slider(
            "Research depth",
            options=["shallow", "medium", "deep"],
            value="medium",
            help="Controls how detailed the research will be"
        )

        output_format = st.radio(
            "Output format",
            options=["markdown", "text"],
            index=0,
            help="Format of the generated report"
        )

    # Main content area
    if not st.session_state.reports:
        # 空状态：一行引导 + 三个可点击起点，替掉原来只有一句 st.info 的空页
        st.markdown("#### Start a research memo")
        st.caption("Pick a starting point below, or create a blank memo from the sidebar.")
        example_columns = st.columns(len(EXAMPLE_TOPICS))
        for index, (column, example_topic) in enumerate(zip(example_columns, EXAMPLE_TOPICS)):
            with column:
                if st.button(example_topic, key=f"example_{index}", width="stretch"):
                    _start_report(example_topic)
    else:
        # Show the current report
        current_report = st.session_state.reports[st.session_state.current_report_id]

        # Input form：Submit 才是主操作；Clear 放到表单外，避免与主按钮同级误触发
        with st.form("research_form"):
            topic = st.text_input(
                "Research topic",
                value=st.session_state.draft_topic,
                placeholder="e.g. How do MCP servers expose tools to an agent?",
                key=f"topic_input_{st.session_state.current_report_id}",
            )
            submit_button = st.form_submit_button("Generate Report", type="primary", width="stretch")

        clear_button = st.button("Clear", key="clear_btn")


        if submit_button and topic:
            report_placeholder = st.empty() # Placeholder for streaming the report
            current_report_content = ""
            current_report_sources = []
            
            with st.spinner("Researching and generating report... This may take a few minutes."):
                response_stream = query_research_api(topic, research_depth, output_format)

                if response_stream:
                    try:
                        # Iterate over the stream line by line
                        # The server sends text chunks for the report, and a final JSON string for sources
                        for line_bytes in response_stream.iter_lines():
                            line = line_bytes.decode('utf-8')
                            # 分界符是协议帧，不是报告内容：跳过它，否则会渲染成正文最后一行
                            if line.strip() == STREAM_MARKER:
                                continue
                            # Try to parse as JSON. If it's the sources dict, it will parse.
                            try:
                                # Check if the line is the JSON object for sources
                                # A simple heuristic: does it look like a JSON object?
                                if line.strip().startswith('{') and line.strip().endswith('}'):
                                    sources_data = json.loads(line)
                                    # 服务端异常分支会返回带 error 字段的 JSON，需把真实错误透出，
                                    # 否则会被当作 sources 处理后只剩一句 "Empty response"
                                    if isinstance(sources_data, dict) and sources_data.get("error"):
                                        server_error = str(sources_data["error"])
                                        st.error(f"服务端返回错误：{server_error}")
                                        current_report_content = f"Error: {server_error}"
                                        break
                                    if isinstance(sources_data, dict) and 'sources' in sources_data:
                                        current_report_sources = sources_data.get("sources", [])
                                        # Once sources are received, we assume the report text stream is complete
                                        break # Exit the loop after processing sources
                                    else:
                                        # Not the sources JSON, append to report content
                                        current_report_content += line + "\n"
                                else:
                                    current_report_content += line + "\n"
                            except json.JSONDecodeError:
                                # Not a JSON line, so it's part of the report content
                                current_report_content += line + "\n"
                            
                            report_placeholder.markdown(current_report_content) # Update placeholder with new content
                        
                        # Ensure the final content is displayed if loop finished before sources were found
                        # or if sources were the very last thing.
                        report_placeholder.markdown(current_report_content)

                        if not current_report_content and not current_report_sources:
                            st.error("Received empty response from server.")
                            current_report_content = "Error: Empty response."
                            report_placeholder.markdown(current_report_content)

                    except requests.exceptions.RequestException as e:
                        st.error(f"Error during streaming: {e}")
                        current_report_content = f"Error: Could not stream report. {e}"
                        report_placeholder.markdown(current_report_content)
                    except Exception as e:
                        st.error(f"Error processing streamed response: {e}")
                        current_report_content = f"Error: {e}"
                        report_placeholder.markdown(current_report_content)

                    # Update the current report in session state
                    current_report["content"] = current_report_content
                    current_report["sources"] = current_report_sources
                    current_report["title"] = f"Report on: {topic}"
                    current_report["timestamp"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
                    st.session_state.reports[st.session_state.current_report_id] = current_report
                    st.rerun() # Rerun to update the display properly after spinner
                else:
                    st.error("Failed to connect to the research API.")
                    current_report["content"] = "Error: Could not connect to API."
                    report_placeholder.markdown(current_report["content"])

        if clear_button:
            current_report["content"] = ""
            current_report["sources"] = []
            st.session_state.reports[st.session_state.current_report_id] = current_report

        # Display the report
        if current_report["content"]:
            st.markdown(f"### {current_report['title']}")
            st.markdown(
                f'<p class="memo-meta">{current_report["timestamp"]} · {len(current_report["sources"])} sources</p>',
                unsafe_allow_html=True,
            )

            # Display tabs for report and sources
            tab1, tab2 = st.tabs(["Report", "Sources"])

            with tab1:
                st.markdown(current_report["content"])

                # Download button
                report_filename = f"report_{st.session_state.current_report_id}_{datetime.datetime.now().strftime('%Y%m%d_%H%M')}.md"
                st.download_button(
                    label="Download Markdown",
                    data=current_report["content"],
                    file_name=report_filename,
                    mime="text/markdown"
                )

            with tab2:
                if current_report["sources"]:
                    # 裸 URL 改为「域名 · 标题」列表，链接目标仍是原始 URL
                    source_lines = [
                        f"- [{_format_source(source)}]({source.get('url', '#')})"
                        for source in current_report["sources"]
                    ]
                    st.markdown("\n".join(source_lines))
                else:
                    st.info("No sources found for this report.")
        else:
            st.info("Enter a research topic and click 'Generate Report' to create a new report.")

    # Footer：去掉技术栈字样，只留必要的使用提醒
    st.caption("Reports are generated by a language model. Verify sources before citing.")


if __name__ == "__main__":
    # Streamlit 以 __main__ 方式执行本脚本，这里是唯一的入口配置点
    logging.basicConfig(
        level=getattr(logging, os.environ.get("LOG_LEVEL", "INFO").upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    main()
