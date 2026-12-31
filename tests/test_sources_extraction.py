r"""锁定 Bug：/research 返回的 sources 存在重复条目、尾随标点，且混入正文 URL。

一、缺陷描述
    POST /research 的最终元数据里，sources 数量远大于真实来源数（实测 88 条 vs 约 10 条），
    部分 URL 尾部带有 `",`、`)`、`。` 等标点，且正文中出现的 URL 也被计入来源。

二、根因定位（client_server.py:179-182）
    urls_found = re.findall(r'https?://[^\s]+', gathered_information_text + full_report_content)
    - 输入拼接了 gathered_information_text 与 full_report_content，正文 URL 因此被计入
    - `[^\s]+` 只以空白为终止符，URL 紧跟的 `"` `,` `)` `。` 会被一并吃进匹配结果
    - 去重依赖字符串全等比较，同一 URL 因大小写/尾斜杠/参数/尾随标点不同而被视为不同条目
    - 归一化（去尾随标点、统一小写、去尾斜杠、去查询参数与锚点）完全缺失

三、业务规则（已由需求方确认，2026-12-31）
    1. 来源只统计「工具输出」中的 URL；报告正文里引用的 URL 不计入
    2. 归一化：忽略大小写、忽略尾随斜杠、忽略查询参数（? 之后）与锚点（# 之后）
    3. sources 不包含 title 字段，仅 url

四、最小输入（本测试固定，不含随机数据）
    - 工具原始输出：3 条指向 2 个真实资源的 JSON 记录，其中一条带 ?utm_source= 与 #section，
      一条带尾随斜杠 —— 按规则三者归一后应合并为 2 条
    - 报告正文：包含 1 个工具输出中不存在的 URL（report-only.example.org），以及 alpha 的
      Markdown 链接 —— 这些都不应进入 sources

五、前置条件与操作步骤
    前置：无需网络、无需 MCP 服务、无需 LLM、无需 API Key
    操作：mock 掉 MCP 客户端、ReAct agent、LLM 流式接口后，直接 POST /research 并解析尾部元数据

六、实际结果 vs 期望结果
    实际：sources 条数 > 2，含尾随标点条目，且包含正文专有 URL
    期望：sources 恰为 2 条归一化 URL，无重复、无尾随标点、无正文 URL

七、稳定性说明
    所有外部依赖均以本地替身替换，输入为常量，断言为确定性比较，可稳定复现失败。
"""

import json
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# 必须在导入被测模块前固定环境：client_server 在模块级用 DeepSeek_R1_0528 /
# OPENAI_API_KEY / OPENAI_BASE_URL 构造 ChatOpenAI，本测试不发起任何真实调用。
os.environ.setdefault("DeepSeek_R1_0528", "fake-model-for-test")
os.environ.setdefault("OPENAI_API_KEY", "sk-test-placeholder")
os.environ.setdefault("OPENAI_BASE_URL", "http://127.0.0.1:1/v1")

import client_server  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

STREAM_MARKER = "ENDOFTEXTSTREAM"

# 工具输出：2 个真实资源，3 条记录；分别携带大小写差异、查询参数+锚点、尾随斜杠
TOOL_OUTPUT = json.dumps(
    [
        {"title": "Alpha", "url": "https://example.com/alpha", "content": "alpha 摘要"},
        {"title": "Alpha 变体", "url": "https://Example.COM/alpha/?utm_source=newsletter#section", "content": "alpha 摘要"},
        {"title": "Beta", "url": "https://example.com/beta/", "content": "beta 摘要"},
    ],
    ensure_ascii=False,
)

# 正文：report-only.example.org 只出现在正文，按业务规则不得计入 sources
BODY_ONLY_URL = "https://report-only.example.org/gamma"
REPORT_CHUNKS = [
    "# 测试报告\n\n",
    "来源一见 [Alpha](https://example.com/alpha)。\n",
    "补充参考见 " + BODY_ONLY_URL + "。\n",
]

# 归一化后的期望（小写、去查询参数与锚点、去尾斜杠）
EXPECTED_SOURCES = {"https://example.com/alpha", "https://example.com/beta"}
TRAILING_JUNK = ('"', ",", ")", "]", "}", "。", "、", ";", "'")


class _FakeChunk:
    """模拟 LangChain 流式 chunk，仅暴露被业务代码读取的 content 属性。"""

    def __init__(self, content: str) -> None:
        self.content = content


class _FakeMessage:
    """模拟 agent 消息；type 必须为 'tool' 才会被 gathered_information 逻辑收集。"""

    def __init__(self, content: str, type_: str = "tool") -> None:
        self.content = content
        self.type = type_


class _FakeModel:
    """替换 ChatOpenAI，避免任何网络调用。"""

    def astream(self, _prompt: str):
        async def _gen():
            for piece in REPORT_CHUNKS:
                yield _FakeChunk(piece)

        return _gen()


class _FakeAgent:
    """替换 create_react_agent 的返回值，直接给出固定的工具输出。"""

    async def ainvoke(self, *_args, **_kwargs):
        return {"messages": [_FakeMessage(TOOL_OUTPUT)]}


class _FakeMCPClient:
    """替换 MultiServerMCPClient，避免连接 :8000 的 SSE 服务。"""

    def __init__(self, *_args, **_kwargs) -> None:
        pass

    async def get_tools(self):
        return []


@pytest.fixture()
def sources(monkeypatch) -> list[str]:
    """跑一次被 mock 的 /research，返回响应元数据中的 sources URL 列表。"""
    monkeypatch.setattr(client_server, "MultiServerMCPClient", _FakeMCPClient)
    monkeypatch.setattr(client_server, "create_react_agent", lambda *_a, **_k: _FakeAgent())
    monkeypatch.setattr(client_server, "model", _FakeModel())

    with TestClient(client_server.app) as client:
        response = client.post(
            "/research",
            json={"topic": "sources 重复与尾随标点复现", "depth": "shallow", "format": "markdown"},
        )

    assert response.status_code == 200, f"接口返回 {response.status_code}: {response.text[:300]}"
    raw = response.text
    assert STREAM_MARKER in raw, f"缺少 {STREAM_MARKER} 分界符，流式协议已被破坏:\n{raw[:300]}"

    _body, meta_text = raw.split(STREAM_MARKER, 1)
    meta = json.loads(meta_text.strip().splitlines()[-1])
    assert "error" not in meta, f"进入异常分支，非本用例目标: {meta}"
    assert meta.get("report_complete") is True, f"报告未正常完成: {meta}"

    return [item["url"] for item in meta.get("sources", [])]


def test_sources_no_trailing_punctuation(sources: list[str]) -> None:
    """规则中的隐含要求：URL 不得携带 JSON/Markdown/中文标点尾巴。"""
    dirty = [url for url in sources if url.endswith(TRAILING_JUNK)]
    assert not dirty, (
        "sources 中存在带尾随标点的 URL（正则 [^\\s]+ 未裁剪终止符）：\n"
        + "\n".join(f"  - {url!r}" for url in dirty)
    )


def test_sources_only_from_tool_output(sources: list[str]) -> None:
    """业务规则 1：只统计工具输出中的 URL，报告正文里的 URL 不计入。"""
    leaked = [url for url in sources if "report-only.example.org" in url]
    assert not leaked, (
        f"正文专有 URL 被计入 sources（应仅统计工具输出）: {leaked}\n"
        f"  全部 sources: {sources}"
    )


def test_sources_normalized_and_deduplicated(sources: list[str]) -> None:
    """业务规则 2：大小写/尾斜杠/参数/锚点归一后应合并，最终恰为 2 条。"""
    assert len(sources) == len(set(sources)), (
        "sources 存在完全相同的重复条目：\n"
        + "\n".join(f"  - {url!r}" for url in sources)
    )
    assert sorted(sources) == sorted(EXPECTED_SOURCES), (
        "sources 与归一化后的期望集合不一致。\n"
        f"  期望({len(EXPECTED_SOURCES)} 条): {sorted(EXPECTED_SOURCES)}\n"
        f"  实际({len(sources)} 条): {sources}"
    )
