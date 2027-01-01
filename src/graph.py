"""LangGraph 五节点研究流程（**历史死代码，当前未被任何入口调用**）。

重要事实（改动前必读）：
    `client_server.py:34` 有 `research_graph = make_graph()`，但 `/research` 端点
    **走的是 `create_react_agent` 直连**，全仓再无第二处使用 `research_graph`。
    本文件因此被 `.coveragerc` 豁免覆盖率统计（AGENTS.md §1「覆盖率-豁免范围」第 2 条），
    属独立技术债立项项（AGENTS.md §8-4），**不在本次注释变更中重构或删除**。

流程拓扑（`make_graph()` 内编译的图）：
    understand_task → collect_data → analyze_data → generate_report → translate_report → END

与真实链路的差异（读代码时最容易误解的地方）：
    - 真实链路里"采集"由 MCP 工具完成；本图的 `collect_data` 只写入一条
      `"Simulated data collection"` 占位数据，并没有真的取数；
    - 本图每个节点都各自 `model.invoke` 一次，是五次独立的串行 LLM 调用；
      真实链路是「一次 ReAct 采集 + 一次流式写作」；
    - 本图的节点用 `print` 输出完整 prompt（信息泄露风险，AGENTS.md §8-6），
      未接入 `logging`；真实链路的对应代码已改为 DEBUG 级 logger。

结论：本文件只作为"设计草图"保留。要改 `/research` 行为，请看 `client_server.py`，不要改这里。
"""

# graph.py
import os
from datetime import datetime
from typing import Dict, List, Any, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import BaseMessage
from langchain_core.messages import HumanMessage, AIMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END

# Load environment variables
load_dotenv()

# Initialize the LLM
# 与 client_server.py 用同一个模型变量（DeepSeek_R1_0528），保持"若启用本图则行为一致"
model = ChatOpenAI(
    model=os.environ['DeepSeek_R1_0528'],
    api_key=os.environ['OPENAI_API_KEY'],
    base_url=os.environ['OPENAI_BASE_URL'],
)

# 日期在 import 期取一次：进程常驻时不会跨天更新（现状，未修；真实链路同样如此）
current_date = datetime.now().strftime('%Y-%m-%d')

# Define the state
class AgentState(TypedDict):
    """图状态。三个字段贯穿五个节点，节点约定为「原地修改后返回同一个 dict」。"""

    messages: List[BaseMessage]   # 累积的对话消息；每个节点都会 append 一条 AIMessage
    research_data: List[Dict[str, Any]]  # 采集到的资料；本实现只有一条占位数据
    report: str                   # 最终报告正文；由 generate_report / translate_report 写入


def make_graph():
    """构建并编译五节点研究流程图。

    返回：
        编译后的 `CompiledStateGraph`，入口节点为 `understand_task`。
        调用方 `client_server.py` 在 import 期调用一次并缓存在 `research_graph`。

    注意：本函数返回的对象当前无人使用（见模块 docstring）。它会实例化
    五个闭包节点，每个节点都持有模块级 `model` 的引用。
    """

    def understand_task(state: AgentState) -> AgentState:
        """节点一：让模型输出一份研究计划，写入 messages，并重置 research_data。

        输入：`state["messages"]` 的最后一条作为用户需求。
        输出：原地修改 state —— append 一条 AIMessage（研究计划），`research_data` 清空。
        副作用：`print` 完整 prompt（信息泄露风险，见模块 docstring）。
        """
        messages = state["messages"]

        # Get the last user message
        last_message = messages[-1].content if messages else ""

        # Create a prompt for understanding the task
        prompt = f"""
        Current Date: {current_date}
        ----------------------------
        I need to understand the research task and plan my approach. The user has requested:
        
        {last_message}
        
        I should:
        1. Identify the main research topic
        2. Determine key questions to answer
        3. Plan what information sources to use
        4. Outline the structure of the final report
        
        Let me analyze this request and create a research plan.
        """

        print(f"understand_task:{prompt}")

        # Get response from the LLM
        response = model.invoke([HumanMessage(content=prompt)])

        # Update the state
        state["messages"].append(AIMessage(content=response.content))
        state["research_data"] = []

        return state

    def collect_data(state: AgentState) -> AgentState:
        """节点二：以研究计划为输入，输出采集策略，并写入一条**占位**资料。

        输入：`state["messages"]` 的最后一条（上一节点产出的研究计划）。
        输出：原地修改 state —— append 一条 AIMessage，`research_data` 追加一条占位 dict。

        现状：占位数据的 `source` 固定为 `"Simulated data collection"`，
        即本节点并没有真的取数（真实采集在 `client_server.py` 的 ReAct agent 里完成）。
        """
        messages = state["messages"]

        # Get the research plan from the previous step
        research_plan = messages[-1].content if messages else ""

        # Create a prompt for collecting data
        prompt = f"""
        Current Date: {current_date}
        ----------------------------
        Based on my research plan:
        
        {research_plan}
        
        I need to collect relevant data. I should:
        1. Identify key search queries, use `LinkReader` tool to read the content
        2. Determine what specific information to extract
        3. Plan how to organize the collected data
        
        Let me outline my data collection strategy.
        """

        print(f"collect_data:{prompt}")
        # Get response from the LLM
        response = model.invoke([HumanMessage(content=prompt)])

        # Update the state
        state["messages"].append(AIMessage(content=response.content))

        # Simulate collecting data (in a real implementation, this would use the browser_server tools)
        # 占位数据：仅为了让下游 analyze_data 的 prompt 里有一份可读的 research_data
        state["research_data"].append({
            "source": "Simulated data collection",
            "content": "This is where the actual data collection would happen using the browser_server tools."
        })

        return state

    def analyze_data(state: AgentState) -> AgentState:
        """节点三：把 `research_data` 交给模型分析，结果 append 进 messages。

        输入：`state["research_data"]`（本实现为占位数据）。
        输出：原地修改 state —— append 一条 AIMessage（分析结论）。
        """
        research_data = state["research_data"]

        # Create a prompt for analyzing data
        prompt = f"""
        Current Date: {current_date}
        ----------------------------
        I have collected the following research data:
        
        {research_data}
        
        I need to analyze this data to extract key insights. I should:
        1. Identify patterns and trends
        2. Extract key facts and figures
        3. Evaluate the reliability of sources
        4. Synthesize the information
        
        Let me analyze this data and prepare for report generation.
        """
        print(f"analyze_data:{prompt}")
        # Get response from the LLM
        response = model.invoke([HumanMessage(content=prompt)])

        # Update the state
        state["messages"].append(AIMessage(content=response.content))

        return state

    def generate_report(state: AgentState) -> AgentState:
        """节点四：基于上一步的分析生成 Markdown 报告。

        输入：`state["messages"]` 的最后一条（分析结论）。
        输出：原地修改 state —— append 一条 AIMessage，并写入 `state["report"]`。
        """
        messages = state["messages"]

        # Get the analysis from the previous step
        analysis = messages[-1].content if messages else ""

        # Create a prompt for generating the report
        prompt = f"""
        Current Date: {current_date}
        ----------------------------
        Based on my analysis:
        
        {analysis}
        
        I need to generate a comprehensive research report. The report should:
        1. Have a clear structure with sections
        2. Present findings in a logical order
        3. Include supporting evidence
        4. Provide actionable recommendations
        
        Let me create this report in markdown format.
        """

        print(f"generate_report:{prompt}")

        # Get response from the LLM
        response = model.invoke([HumanMessage(content=prompt)])

        # Update the state
        state["messages"].append(AIMessage(content=response.content))
        state["report"] = response.content

        return state
    def translate_report(state: AgentState) -> AgentState:
        """节点五：要求模型翻译报告，并**覆盖**写回 `state["report"]`。

        输入：`state["messages"]` 的最后一条（本节点取到的实际是上一步的报告）。
        输出：原地修改 state —— append 一条 AIMessage，`report` 被替换为翻译结果。

        与真实链路的差异：
            - 真实链路翻译由 MCP `Translator` 工具完成（`translate_api.translate_text`）；
              本节点是让模型"顺便"翻译，没有指定目标语言；
            - 本节点**无条件**执行（图上 `generate_report → translate_report` 是硬边），
              即使用户没要求翻译也会跑一次，这是一处无效开销。
        """
        messages = state["messages"]

        # Get the analysis from the previous step
        analysis = messages[-1].content if messages else ""

        # Create a prompt for generating the report
        prompt = f"""
        Current Date: {current_date}
        ----------------------------
        Based on my analysis:
        
        {analysis}
        
        I need to translate the research report.
        """

        print(f"translate_report:{prompt}")

        # Get response from the LLM
        response = model.invoke([HumanMessage(content=prompt)])

        # Update the state
        state["messages"].append(AIMessage(content=response.content))
        state["report"] = response.content

        return state

    # Create the graph
    workflow = StateGraph(AgentState)

    # Add nodes
    workflow.add_node("understand_task", understand_task)
    workflow.add_node("collect_data", collect_data)
    workflow.add_node("analyze_data", analyze_data)
    workflow.add_node("generate_report", generate_report)
    workflow.add_node("translate_report", translate_report)

    # Add edges
    # 全线性串联、无分支与条件边：任一节点失败即整图失败（LangGraph 默认不重试）
    workflow.add_edge("understand_task", "collect_data")
    workflow.add_edge("collect_data", "analyze_data")
    workflow.add_edge("analyze_data", "generate_report")
    workflow.add_edge("generate_report", "translate_report")
    workflow.add_edge("translate_report", END)

    # Set the entry point
    workflow.set_entry_point("understand_task")

    return workflow.compile()
