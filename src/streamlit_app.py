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
# 表现层（变更 20270101-ui-redesign / 20270101-ui-vivid）
#
# 设计取向：明亮通透的年轻化配色 + 紧致间距；组件结构与信息架构不变，只调色彩与间距。
# 只通过 CSS 注入实现，不新增 .streamlit/config.toml（避免影响仓库其他 Streamlit 应用），
# 也不引入任何依赖（不 @import 外部字体，靠系统字体栈回退）。
# 选择器基于 data-testid / data-baseweb，Streamlit 大版本改名时样式会静默降级，功能不受影响。
#
# 【20270101-ui-vivid 变更】本块内所有色值与间距都收敛到 :root 的令牌，
# 每个令牌后用注释标出「旧值 → 新值」，便于逐项回滚与对照。
# ---------------------------------------------------------------------------
_CSS = """
<style>
:root {
  /* ── 配色令牌：旧值 → 新值 ───────────────────────────────── */
  --paper: #FFFFFF;        /* 页面底色：#FBFAF7 → #FFFFFF（更通透） */
  --surface: #F4F7FF;      /* 侧栏/输入区底：#FBFAF7 → #F4F7FF（冷调浅蓝） */
  --tint: #EFF4FF;         /* 提示框/悬停底：#F2F0EA → #EFF4FF */
  --ink: #0F172A;          /* 正文：#1A1C1E → #0F172A（更深、对比更高） */
  --muted: #4B5563;        /* 次要文字：#6B7075 → #4B5563（对比 7.5:1） */
  --rule: #E2E8F6;         /* 分隔线/边框：#E3E1DC → #E2E8F6（冷调） */
  --brand: #2F5BFF;        /* 唯一主强调色：#1F5F5F → #2F5BFF（电光蓝，白字 5.2:1） */
  --brand-strong: #1B3FD8; /* 主按钮悬停/按压：#174A4A → #1B3FD8 */
  --brand-soft: #EAF0FF;   /* 次级按钮悬停底：新增 */
  --pop: #FF5C7A;          /* 活力装饰色（仅做色块/描边，绝不用作正文色） */
  --danger: #C41E12;       /* 错误竖条/错误文字：#8C2F2F → #C41E12（红色底上 5.42:1，满足 AA） */
  --danger-tint: #FEF2F2;  /* 错误提示底：新增 */

  /* ── 间距令牌：整体收紧一档 ─────────────────────────────── */
  --sp-1: 4px;             /* 原 0.25rem 不变 */
  --sp-2: 8px;             /* 原 0.5rem 不变 */
  --sp-3: 12px;            /* 原 0.75rem 不变 */
  --sp-4: 16px;            /* 原 1rem 不变 */
  --sp-5: 20px;            /* 原 1.75rem → 20px（页头下间距） */
  --sp-6: 28px;            /* 原 2.5rem → 28px（内容区上内边距） */
  --sp-7: 40px;            /* 原 4rem → 40px（内容区下内边距） */
  --radius: 4px;           /* 按钮/输入框圆角：2px → 4px（更年轻，仍不使用卡片圆角） */

  --sans: -apple-system, "Segoe UI", "PingFang SC", "Hiragino Sans GB", sans-serif;
  --serif: "Source Serif 4", Georgia, "Songti SC", serif;
}

/* 页面底：纯白 + 两处极浅高光，营造「明亮通透」但正文区仍为近白（不影响对比度） */
[data-testid="stAppViewContainer"] {
  background:
    radial-gradient(880px 360px at 82% -10%, #E7EEFF 0%, rgba(231,238,255,0) 62%),
    radial-gradient(680px 300px at 4% 2%, #FFF0F3 0%, rgba(255,240,243,0) 58%),
    var(--paper);
}
[data-testid="stHeader"] { background: transparent; }

[data-testid="stSidebar"] {
  background: var(--surface);
  border-right: 1px solid var(--rule);
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { font-family: var(--sans); }

/* 正文限宽 68ch 并居中：长报告逐行阅读宽度收敛（保留原有排版约束） */
[data-testid="stMainBlockContainer"], .block-container {
  max-width: 68ch !important;
  margin-left: auto;
  margin-right: auto;
  padding-top: var(--sp-6);                 /* 2.5rem → 28px */
  padding-bottom: var(--sp-7);              /* 4rem → 40px */
  padding-left: clamp(14px, 3vw, 24px);     /* 窄屏自适应，避免贴边 */
  padding-right: clamp(14px, 3vw, 24px);
}

html, body, [data-testid="stAppViewContainer"] {
  font-family: var(--sans);
  color: var(--ink);
}

/* 全局纵向元素间隙收紧：Streamlit 默认 1rem → 10px */
[data-testid="stVerticalBlock"] { gap: 10px; }
[data-testid="stHorizontalBlock"] { gap: 8px; }

[data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] li,
[data-testid="stMarkdownContainer"] blockquote {
  font-family: var(--serif);
  font-size: 1.0625rem;
  line-height: 1.65;                        /* 1.7 → 1.65（行距收紧但保留舒适度） */
  color: var(--ink);
}
[data-testid="stMarkdownContainer"] p { margin: 0.45em 0; }   /* 新增：段落间距收紧 */

[data-testid="stMarkdownContainer"] h1,
[data-testid="stMarkdownContainer"] h2,
[data-testid="stMarkdownContainer"] h3,
[data-testid="stMarkdownContainer"] h4 {
  font-family: var(--serif);
  font-weight: 600;
  letter-spacing: -0.01em;
  color: var(--ink);
}
[data-testid="stMarkdownContainer"] h1 { font-size: 1.6rem; }              /* 1.75rem → 1.6rem */
[data-testid="stMarkdownContainer"] h2 { font-size: 1.3rem; margin-top: 1.35rem; }  /* 1.375rem/2rem → 1.3rem/1.35rem */

/* 强调色只给链接（品牌蓝，白底 5.2:1，满足 AA） */
[data-testid="stMarkdownContainer"] a {
  color: var(--brand);
  text-decoration: underline;
  text-underline-offset: 2px;
}

[data-testid="stCaptionContainer"] p,
[data-testid="stWidgetLabel"] p {
  font-family: var(--sans);
  font-size: 0.8125rem;
  color: var(--muted);                      /* #6B7075 → #4B5563 */
}
[data-testid="stCaptionContainer"] { margin: 0; }   /* 新增：说明文字不再撑开额外空白 */

/* 按钮/单选项里的文字属于 UI 而非正文：必须显式覆盖上面的衬线正文规则 */
button [data-testid="stMarkdownContainer"] p,
[data-testid="stRadioOption"] [data-testid="stMarkdownContainer"] p {
  font-family: var(--sans);
  font-size: 0.875rem;
  color: inherit;
}

/* 原生控件的强调色默认取 Streamlit 主题红（#FF4B4B），与配色冲突。
   主题只能在 config.toml 里改（本次不新增配置文件），故用结构选择器就地改色；
   Streamlit 升级若改动 DOM 结构，这里会静默回退成默认红——功能不受影响。 */
[data-testid="stRadioOption"] > div > div > div:first-child { background-color: #C7D2E8 !important; }  /* #C9C6BE → #C7D2E8 */
[data-testid="stRadioOption"][data-selected="true"] > div > div > div:first-child { background-color: var(--brand) !important; }
[data-testid="stRadioOption"] { padding: 1px 0; }               /* 新增：选项行更紧凑 */
[data-testid="stRadioOption"] p { margin: 0; }                  /* 新增 */
/* 滑杆：滑块置品牌蓝、内圈与纸色一致；轨道默认「左红右灰」渐变，直接换成中性色 */
[data-testid="stSlider"] div:has(> [data-testid="stSliderThumbValue"]) { background-color: var(--brand) !important; }
[data-testid="stSlider"] div:has(> [data-testid="stSliderThumbValue"]) > div:first-child { background: var(--paper) !important; }
[data-testid="stSlider"] div:has(> div > [data-testid="stSliderThumbValue"]) > div:first-child {
  background: #DCE4F5 !important;          /* #E3E1DC → #DCE4F5 */
  background-image: none !important;
}
/* 当前选中刻度值自带一条主题红下划线（视觉上像把文字划掉），改为品牌蓝 */
[data-testid="stSliderThumbValue"] { border-bottom-color: var(--brand) !important; }
[data-testid="stSlider"] [data-testid="stMarkdownContainer"] { border-bottom-color: var(--brand) !important; }

/* 提示框：浅色底 + 左侧 2px 强调竖条（info 用品牌蓝，error 用危险红） */
[data-testid="stAlertContainer"] {
  border-radius: var(--radius) !important;  /* 2px → 4px */
  border: 1px solid var(--rule) !important;
  border-left: 2px solid var(--brand) !important;
  background: var(--tint) !important;       /* #F2F0EA → #EFF4FF */
  padding: 10px 14px !important;            /* 0.75rem 1rem → 10px 14px */
}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) {
  border-left-color: var(--danger) !important;
  background: var(--danger-tint) !important;
}
[data-testid="stAlertContentInfo"], [data-testid="stAlertContentError"],
[data-testid="stAlertContentWarning"], [data-testid="stAlertContentSuccess"] { background: transparent !important; }
[data-testid="stAlertContainer"] p {
  font-family: var(--sans);
  font-size: 0.9375rem;
  color: var(--ink) !important;
  margin: 0;
}

/* 隐藏 Streamlit 自带的部署按钮与主菜单，页面只保留内容本身 */
[data-testid="stAppDeployButton"], [data-testid="stMainMenu"] { display: none; }

hr, [data-testid="stSidebar"] hr { border-color: var(--rule); margin: 8px 0; }   /* 新增：分隔线上下间距收紧 */

.stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] > button {
  font-family: var(--sans);
  font-size: 0.875rem;
  border-radius: var(--radius);             /* 2px → 4px */
  border: 1px solid #D6DEF5;                /* #E3E1DC → #D6DEF5 */
  background: transparent;
  color: var(--ink);
  box-shadow: none;
  padding: 6px 14px;                        /* 新增：按钮内边距收紧 */
}
.stButton > button:hover, .stDownloadButton > button:hover {
  border-color: var(--brand);
  color: var(--brand);
  background: var(--brand-soft);
}
/* 主按钮：Generate Report（品牌蓝实底 + 白字，对比 5.2:1） */
[data-testid="stFormSubmitButton"] > button {
  background: var(--brand);                 /* #1F5F5F → #2F5BFF */
  border-color: var(--brand);
  color: #FFFFFF;
}
[data-testid="stFormSubmitButton"] > button:hover {
  background: var(--brand-strong);          /* #174A4A → #1B3FD8 */
  border-color: var(--brand-strong);
  color: #FFFFFF;
}

[data-testid="stForm"] { border: none; padding: 0; }

.stTextInput input {
  border-radius: var(--radius);
  border: 1px solid #D6DEF5;
  background: var(--surface);               /* #FFFFFF → #F4F7FF */
  color: var(--ink);
  font-family: var(--sans);
  padding: 6px 10px;                        /* 新增：输入框内边距收紧 */
  font-size: 0.9375rem;
}
.stTextInput input:focus { border-color: var(--brand); box-shadow: 0 0 0 2px var(--brand-soft); }

[data-baseweb="tab-list"] { border-bottom: 1px solid var(--rule); gap: 1rem; }   /* 1.5rem → 1rem */
[data-baseweb="tab"] { font-family: var(--sans); font-size: 0.875rem; padding: 6px 0; }
/* 当前页签：本版本 Streamlit 用 stTab 的 border-bottom + react-aria 选择指示器上色，默认主题红 */
[data-testid="stTab"][aria-selected="true"] { border-bottom-color: var(--brand) !important; }
[data-testid="stTab"] .react-aria-SelectionIndicator { background: var(--brand) !important; border-color: var(--brand) !important; }
[data-testid="stTab"] [data-testid="stMarkdownContainer"] { border-bottom-color: var(--brand) !important; }

/* 页头：单行备忘录头，替代 emoji 标题 + 副标题两行 */
.memo-head {
  border-bottom: 2px solid var(--brand);    /* 1px #E3E1DC → 2px 品牌蓝（唯一装饰性强调） */
  padding-bottom: 8px;                      /* 0.75rem → 8px */
  margin-bottom: 16px;                      /* 1.75rem → 16px */
}
.memo-head h1 {
  font-family: var(--serif);
  font-size: 1.375rem;                      /* 1.5rem → 1.375rem */
  font-weight: 600;
  letter-spacing: -0.01em;
  margin: 0;
  color: var(--ink);
}
.memo-head p {
  font-family: var(--sans);
  font-size: 0.8125rem;
  color: var(--muted);
  margin: 2px 0 0;                          /* 0.25rem → 2px */
}
.memo-meta {
  font-family: var(--sans);
  font-size: 0.8125rem;
  color: var(--muted);
  margin: 0 0 10px;                         /* 1rem → 10px */
}

/* 窄屏（≤768px）：进一步收紧内边距与标题字号，避免比例失衡 */
@media (max-width: 768px) {
  [data-testid="stMainBlockContainer"], .block-container {
    padding-top: 18px;
    padding-bottom: 28px;
    padding-left: 14px;
    padding-right: 14px;
  }
  [data-testid="stMarkdownContainer"] h1 { font-size: 1.4rem; }
  [data-testid="stMarkdownContainer"] h2 { font-size: 1.18rem; }
  .memo-head h1 { font-size: 1.2rem; }
  .memo-head { margin-bottom: 12px; }
}
</style>
"""

_HEADER = (
    '<div class="memo-head">'
    "<h1>深度研究</h1>"
    "<p>为任意主题生成带来源的研究备忘</p>"
    "</div>"
)

# 空状态的可点击起点：只用本仓库相关题目，避免空泛示例
EXAMPLE_TOPICS = (
    "MCP 为何成为 Agent 的工具标准",
    "LangGraph 与手写 ReAct 循环的取舍",
    "RAG 评测真正可用的指标",
)

# 界面文案集中表（变更 20270101-ui-zh-cn-auth §6）：中文单语，不引入 i18n 框架（ADR-003）。
# 约定：值为面向用户的成品文案；含 {} 的为 format 模板，参数名写在键名里。
# 专有名词（MCP / ReAct / LangGraph / Markdown / RAG）保留英文，其余一律中文。
UI_TEXT = {
    "page_title": "深度研究",
    "new_report": "新建报告",
    "report_list_label": "选择报告",
    "report_default_title": "报告 {report_id}（{timestamp}）",
    "settings": "设置",
    "depth_label": "研究深度",
    "depth_help": "控制检索与写作的详细程度",
    "format_label": "输出格式",
    "format_help": "报告的呈现格式",
    "empty_title": "#### 开始一份研究备忘",
    "empty_caption": "选一个起点，或从侧栏新建空白备忘。",
    "topic_label": "研究主题",
    "topic_placeholder": "例如：MCP 服务如何向 Agent 暴露工具？",
    "generate": "生成报告",
    "clear": "清空",
    "spinner": "正在检索并生成报告，通常需要几十秒到数分钟…",
    "report_title": "研究报告：{topic}",
    "report_meta": "{timestamp} · {count} 条来源",
    "tab_report": "报告",
    "tab_sources": "来源",
    "download": "下载 Markdown",
    "no_sources": "本次报告未解析到可用来源。",
    "prompt_idle": "输入研究主题后点击「生成报告」。",
    "footer": "报告由语言模型生成，引用前请核实来源。",
    "unknown_source": "未知来源",
    # 错误与异常（error_* 用于 st.error，body_* 写入报告正文）
    "error_connect": "无法连接研究服务：{error}",
    "error_unexpected": "发生未预期的错误：{error}",
    "error_server": "服务端返回错误：{error}",
    "error_empty": "服务端返回了空响应。",
    "error_stream": "读取流式响应失败：{error}",
    "error_process": "处理流式响应失败：{error}",
    "error_unreachable": "无法连接研究服务，请确认服务已启动。",
    "body_error": "错误：{error}",
    "body_empty": "错误：空响应",
    "body_stream": "错误：无法读取报告流。{error}",
    "body_unreachable": "错误：无法连接研究服务",
}

# 显示值 → 提交值分离：界面显示中文/品牌写法，请求体仍是英文枚举（方案 §6）
DEPTH_LABELS = {"shallow": "浅", "medium": "中", "deep": "深"}
FORMAT_LABELS = {"markdown": "Markdown", "text": "纯文本"}


def _format_source(source: dict) -> str:
    """把 sources 元素渲染成「域名 · 标题」标签（无标题时仅域名）。

    契约见 docs/maintenance/changes/20270101-ui-redesign/design.md §3.1：
    不抛异常——来源字段来自服务端，畸形值只能降级展示，不允许整页报错。
    """
    url = str(source.get("url") or "")
    host = urlparse(url).netloc
    domain = host[4:] if host.startswith("www.") else host
    label = domain or url or UI_TEXT["unknown_source"]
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
        st.error(UI_TEXT["error_connect"].format(error=e))
        return None
    except Exception as e:
        st.error(UI_TEXT["error_unexpected"].format(error=e))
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
        "title": UI_TEXT["report_default_title"].format(report_id=new_id, timestamp=timestamp),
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
        page_title=UI_TEXT["page_title"],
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
        if st.button(UI_TEXT["new_report"], key="new_report_btn"):
            _start_report()

        # Display list of reports
        report_options = {
            str(report_id): report_data["title"]
            for report_id, report_data in st.session_state.reports.items()
        }

        if report_options:
            selected_report = str(st.session_state.current_report_id or list(report_options.keys())[0])
            selected_report = st.radio(
                UI_TEXT["report_list_label"],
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
        st.caption(UI_TEXT["settings"])
        research_depth = st.select_slider(
            UI_TEXT["depth_label"],
            options=list(DEPTH_LABELS),
            value="medium",
            format_func=lambda value: DEPTH_LABELS[value],
            help=UI_TEXT["depth_help"],
        )

        output_format = st.radio(
            UI_TEXT["format_label"],
            options=list(FORMAT_LABELS),
            index=0,
            format_func=lambda value: FORMAT_LABELS[value],
            help=UI_TEXT["format_help"],
        )

    # Main content area
    if not st.session_state.reports:
        # 空状态：一行引导 + 三个可点击起点，替掉原来只有一句 st.info 的空页
        st.markdown(UI_TEXT["empty_title"])
        st.caption(UI_TEXT["empty_caption"])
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
                UI_TEXT["topic_label"],
                value=st.session_state.draft_topic,
                placeholder=UI_TEXT["topic_placeholder"],
                key=f"topic_input_{st.session_state.current_report_id}",
            )
            submit_button = st.form_submit_button(UI_TEXT["generate"], type="primary", width="stretch")

        clear_button = st.button(UI_TEXT["clear"], key="clear_btn")


        if submit_button and topic:
            report_placeholder = st.empty() # Placeholder for streaming the report
            current_report_content = ""
            current_report_sources = []
            
            with st.spinner(UI_TEXT["spinner"]):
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
                                        st.error(UI_TEXT["error_server"].format(error=server_error))
                                        current_report_content = UI_TEXT["body_error"].format(error=server_error)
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
                            st.error(UI_TEXT["error_empty"])
                            current_report_content = UI_TEXT["body_empty"]
                            report_placeholder.markdown(current_report_content)

                    except requests.exceptions.RequestException as e:
                        st.error(UI_TEXT["error_stream"].format(error=e))
                        current_report_content = UI_TEXT["body_stream"].format(error=e)
                        report_placeholder.markdown(current_report_content)
                    except Exception as e:
                        st.error(UI_TEXT["error_process"].format(error=e))
                        current_report_content = UI_TEXT["body_error"].format(error=e)
                        report_placeholder.markdown(current_report_content)

                    # Update the current report in session state
                    current_report["content"] = current_report_content
                    current_report["sources"] = current_report_sources
                    current_report["title"] = UI_TEXT["report_title"].format(topic=topic)
                    current_report["timestamp"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
                    st.session_state.reports[st.session_state.current_report_id] = current_report
                    st.rerun() # Rerun to update the display properly after spinner
                else:
                    st.error(UI_TEXT["error_unreachable"])
                    current_report["content"] = UI_TEXT["body_unreachable"]
                    report_placeholder.markdown(current_report["content"])

        if clear_button:
            current_report["content"] = ""
            current_report["sources"] = []
            st.session_state.reports[st.session_state.current_report_id] = current_report

        # Display the report
        if current_report["content"]:
            st.markdown(f"### {current_report['title']}")
            st.markdown(
                f'<p class="memo-meta">{UI_TEXT["report_meta"].format(timestamp=current_report["timestamp"], count=len(current_report["sources"]))}</p>',
                unsafe_allow_html=True,
            )

            # Display tabs for report and sources
            tab1, tab2 = st.tabs([UI_TEXT["tab_report"], UI_TEXT["tab_sources"]])

            with tab1:
                st.markdown(current_report["content"])

                # Download button
                report_filename = f"report_{st.session_state.current_report_id}_{datetime.datetime.now().strftime('%Y%m%d_%H%M')}.md"
                st.download_button(
                    label=UI_TEXT["download"],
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
                    st.info(UI_TEXT["no_sources"])
        else:
            st.info(UI_TEXT["prompt_idle"])

    # Footer：去掉技术栈字样，只留必要的使用提醒
    st.caption(UI_TEXT["footer"])


if __name__ == "__main__":
    # Streamlit 以 __main__ 方式执行本脚本，这里是唯一的入口配置点
    logging.basicConfig(
        level=getattr(logging, os.environ.get("LOG_LEVEL", "INFO").upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    main()
