r"""L8 性能测试：SLA 与退化保护（变更 20270101-test-pyramid）。

定位：**不做压测**，只保护"已经被验收过的性能不能被静默改坏"。三类断言：
    1. 绝对上限：单次操作耗时不超过宽裕阈值（比实测值大一个数量级，专挡数量级退化）
    2. 线性度：输入放大 10 倍时耗时不得放大 20 倍以上（专挡 O(n²) 退化）
    3. 吞吐正确性：分块数量必须守恒、顺序不得乱

为什么阈值给得宽：这些用例将来要在共享 CI runner 上跑，紧阈值会变成 flaky。
用例内部会打印实测值（`pytest -q -s` 可见），便于人工判断真实水位。

默认不执行（marker `performance`）：耗时断言不适合放在每次提交的默认门禁里。
运行：`.venv/bin/python -m pytest -q -m performance --no-cov -s`
"""

import subprocess
import sys
import time

import pytest
from _fakes import _Agent, _MCP, _Model, _Msg
from fastapi.testclient import TestClient

import client_server

pytestmark = pytest.mark.performance


def _build_url_text(count: int) -> str:
    """构造 count 条互不相同的 URL 文本，模拟一次检索返回的大段工具输出。"""
    return " ".join(f"https://example.com/page-{i}?utm_source=x" for i in range(count))


def _elapsed(func, *args) -> float:
    start = time.perf_counter()
    func(*args)
    return time.perf_counter() - start


def test_extract_sources_should_finish_100kb_under_budget() -> None:
    """P-01：约 100KB、500 条 URL 的工具输出，抽取耗时上限 500ms（实测通常 < 50ms）。"""
    text = _build_url_text(500)
    assert len(text) > 20000  # 保证确实是"大文本"，否则本用例没有意义

    sources: list = []
    elapsed = _elapsed(lambda: sources.extend(client_server.extract_sources(text)))

    print(f"[perf] extract_sources(500 url, {len(text)} bytes) = {elapsed * 1000:.1f} ms")
    assert len(sources) == 500
    assert elapsed < 0.5, f"抽取大文本耗时 {elapsed * 1000:.1f}ms，超出 500ms 上限"


def test_extract_sources_should_scale_linearly() -> None:
    """P-02：输入放大 10 倍，耗时放大不得超过 20 倍（挡 O(n²) 正则回溯类退化）。"""
    small = _build_url_text(50)
    large = _build_url_text(500)

    small_elapsed = _elapsed(client_server.extract_sources, small)
    large_elapsed = _elapsed(client_server.extract_sources, large)
    # 避免小样本被测量噪声放大：给 1ms 的地板值
    ratio = large_elapsed / max(small_elapsed, 0.001)

    print(f"[perf] 50 url = {small_elapsed * 1000:.2f} ms, 500 url = {large_elapsed * 1000:.2f} ms, ratio={ratio:.1f}x")
    assert ratio < 20, f"耗时放大 {ratio:.1f} 倍，疑似非线性复杂度"


def test_first_byte_should_arrive_before_agent_finishes(monkeypatch) -> None:
    """P-03：首字节（心跳）延迟必须 < 200ms，否则长耗时请求会被网关判成空响应。"""
    monkeypatch.setattr(client_server, "MultiServerMCPClient", _MCP)
    monkeypatch.setattr(client_server, "create_react_agent", lambda bound_model, tools: _Agent([]))
    monkeypatch.setattr(client_server, "model", _Model())

    with TestClient(client_server.app) as client:
        start = time.perf_counter()
        with client.stream("POST", "/research", json={"topic": "t"}) as response:
            # 同一个迭代器读完：httpx 不允许对响应重复 iter_raw()
            raw_iter = response.iter_raw()
            first_chunk = next(raw_iter)
            first_byte_elapsed = time.perf_counter() - start
            b"".join(raw_iter)

    print(f"[perf] first byte = {first_byte_elapsed * 1000:.1f} ms")
    assert first_chunk == b"\n"
    assert first_byte_elapsed < 0.2, f"首字节 {first_byte_elapsed * 1000:.0f}ms，超出 200ms 上限"


def test_streaming_should_not_lose_or_reorder_chunks(monkeypatch) -> None:
    """P-04：1000 个分块必须全部透传且顺序不变（流式实现最容易在这里退化成丢块）。"""
    chunks = [f"块{i:04d}\n" for i in range(1000)]
    monkeypatch.setattr(client_server, "MultiServerMCPClient", _MCP)
    monkeypatch.setattr(client_server, "create_react_agent", lambda bound_model, tools: _Agent([]))
    monkeypatch.setattr(client_server, "model", _Model(chunks))

    with TestClient(client_server.app) as client:
        response = client.post("/research", json={"topic": "t"})

    body = response.text.split("ENDOFTEXTSTREAM", 1)[0]
    missing = [chunk.strip() for chunk in chunks if chunk.strip() not in body]
    positions = [body.index(chunk.strip()) for chunk in chunks if chunk.strip() in body]

    print(f"[perf] chunks={len(chunks)}, missing={len(missing)}")
    assert not missing, f"丢失分块 {len(missing)} 个，前 3 个：{missing[:3]}"
    assert positions == sorted(positions), "分块顺序被打乱"


def test_content_to_text_should_flatten_10k_blocks_under_budget() -> None:
    """P-05：1 万个内容块拍平耗时上限 200ms（工具输出批量拼接的常见规模）。"""
    blocks = [{"type": "text", "text": f"块{i}"} for i in range(10000)]

    result: list[str] = []
    elapsed = _elapsed(lambda: result.append(client_server._content_to_text(blocks)))

    print(f"[perf] _content_to_text(10000 blocks) = {elapsed * 1000:.1f} ms")
    assert result[0].count("\n") == 9999
    assert elapsed < 0.2, f"拍平 1 万块耗时 {elapsed * 1000:.0f}ms，超出 200ms 上限"


def test_empty_tool_output_should_not_add_perf_penalty(monkeypatch) -> None:
    """P-05b：工具输出为空时不应引入额外等待（异常路径无重试放大）。"""
    monkeypatch.setattr(client_server, "MultiServerMCPClient", _MCP)
    monkeypatch.setattr(client_server, "create_react_agent", lambda bound_model, tools: _Agent([_Msg("", "tool")]))
    monkeypatch.setattr(client_server, "model", _Model(["x"]))

    start = time.perf_counter()
    with TestClient(client_server.app) as client:
        client.post("/research", json={"topic": "t"})
    elapsed = time.perf_counter() - start

    print(f"[perf] empty tool output request = {elapsed * 1000:.1f} ms")
    assert elapsed < 0.5


def test_research_server_cold_import_should_stay_under_budget(repo_root) -> None:
    """P-06：`research_server` 冷导入上限 5 s（变更 20270101-lazy-import）。

    基线（改造前实测）：8.57 s，其中 docling 6.16 s、browser_use 2.09 s。
    改造后目标 ≤2.5 s；本用例阈值放到 5 s，原因是 CI runner 普遍更慢，
    紧阈值会变成 flaky。5 s 已足以挡住"有人把重依赖又挪回模块顶层"这类数量级退化。

    为什么用子进程：同一进程里 import 只会发生一次，无法重复计时；
    子进程还能同时保证 sys.modules 干净，测到的就是真实冷启动水位。
    """
    probe = f"import sys; sys.path.insert(0, {str(repo_root / 'src')!r}); import research_server"

    samples: list[float] = []
    for _ in range(3):
        start = time.perf_counter()
        completed = subprocess.run(
            [sys.executable, "-c", probe],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        samples.append(time.perf_counter() - start)
        assert completed.returncode == 0, f"子进程导入失败：{completed.stderr[-2000:]}"

    best = min(samples)
    print(f"[perf] research_server 冷导入 3 次 = {[round(item, 2) for item in samples]} s，最小 {best:.2f} s")
    assert best < 5.0, f"冷导入 {best:.2f}s，超出 5s 上限；检查是否又有重依赖被放回模块顶层"
