# tests/test_security.py
"""SDD-2027-004：.github/scripts/pip_audit_gate.py 的离线用例（不联网）。

变更 20270101-test-pyramid：本文件成为 L5 安全层的落位文件，
pip-audit 门禁用例（S-01）为迁移内容，断言逐字未改。
"""

import asyncio
import importlib.util
import json
import logging
import os
import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.security

REPO_ROOT = Path(__file__).resolve().parents[1]
GATE_PATH = REPO_ROOT / ".github" / "scripts" / "pip_audit_gate.py"

_spec = importlib.util.spec_from_file_location("pip_audit_gate", GATE_PATH)
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)


def _payload(*vulns):
    """构造 pip-audit JSON 结构；vulns 为 (name, version, id, fix_versions) 元组。"""
    dependencies = {}
    for name, version, vuln_id, fix_versions in vulns:
        dependencies.setdefault(name, {
            "name": name,
            "version": version,
            "vulns": [],
        })["vulns"].append({"id": vuln_id, "fix_versions": fix_versions})
    return {"dependencies": list(dependencies.values()), "fixes": []}


def test_no_vulnerabilities_passes():
    """无漏洞时 allowed 与 blocked 都为空，门禁放行。"""
    payload = _payload()
    allowed, blocked = gate.evaluate(payload, gate.load_allowlist())
    assert allowed == []
    assert blocked == []


def test_allowlisted_vulnerability_passes():
    # 真实 allowlist 中已登记的基线漏洞
    """已登记理由的漏洞放行，但仍保留在 allowed 里供审计追溯。"""
    payload = _payload(("pillow", "13.0.0", "CVE-2026-137940", []))
    allowed, blocked = gate.evaluate(payload, gate.load_allowlist())
    assert [v["id"] for v in allowed] == ["CVE-2026-137940"]
    assert blocked == []


def test_unknown_vulnerability_is_blocked():
    """未登记的漏洞必须阻断，防止 allowlist 退化成万能放行。"""
    payload = _payload(("requests", "2.0.0", "CVE-0000-00000", ["2.31.0"]))
    allowed, blocked = gate.evaluate(payload, gate.load_allowlist())
    assert allowed == []
    assert [v["id"] for v in blocked] == ["CVE-0000-00000"]
    assert blocked[0]["fix_versions"] == ["2.31.0"]


def test_allowlist_line_without_reason_is_not_honoured(tmp_path):
    """allowlist 行必须写理由：只有 CVE 号的行视为无效登记，不允许无理由豁免。"""
    allowlist = tmp_path / "allowlist.txt"
    allowlist.write_text("CVE-0000-00001\n# 仅有注释\nCVE-0000-00002  # 有理由\n", encoding="utf-8")
    loaded = gate.load_allowlist(allowlist)
    assert "CVE-0000-00001" not in loaded  # 无理由不放行
    assert "CVE-0000-00002" in loaded


def test_missing_allowlist_blocks_everything(tmp_path):
    """allowlist 文件缺失时按空表处理，所有漏洞一律阻断——缺失不等于全放行。"""
    loaded = gate.load_allowlist(tmp_path / "not-exists.txt")
    assert loaded == {}
    payload = _payload(("pillow", "13.0.0", "CVE-2026-137940", []))
    _, blocked = gate.evaluate(payload, loaded)
    assert [v["id"] for v in blocked] == ["CVE-2026-137940"]


def test_main_exit_codes(tmp_path, capsys):
    """命令行入口退出码契约：通过 0、阻断 1，供 CI 直接判读。"""
    allowlist = tmp_path / "allowlist.txt"
    allowlist.write_text("CVE-2026-137940  # 已登记\n", encoding="utf-8")

    ok_file = tmp_path / "ok.json"
    ok_file.write_text(json.dumps(_payload(("pillow", "13.0.0", "CVE-2026-137940", []))), encoding="utf-8")
    assert gate.main(["gate", str(ok_file), str(allowlist)]) == 0
    assert "[ALLOW]" in capsys.readouterr().out

    bad_file = tmp_path / "bad.json"
    bad_file.write_text(json.dumps(_payload(("requests", "2.0.0", "CVE-0000-00000", []))), encoding="utf-8")
    assert gate.main(["gate", str(bad_file), str(allowlist)]) == 1
    assert "[BLOCK]" in capsys.readouterr().out

    invalid = tmp_path / "invalid.json"
    invalid.write_text("not-json", encoding="utf-8")
    assert gate.main(["gate", str(invalid), str(allowlist)]) == 2


# ============================================================================
# S-02 ~ S-07：密钥与攻击面（只读静态检查 + 行为锁定）
# ============================================================================


def test_dockerignore_should_exclude_env_files(repo_root) -> None:
    """S-02：构建上下文必须排除 .env（否则密钥会随 COPY . 进入镜像层）。"""
    lines = {
        line.strip()
        for line in (repo_root / ".dockerignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }

    assert ".env" in lines
    assert ".env.*" in lines
    # .env.example 是模板，必须保留，否则新人无法知道要配哪些变量
    assert "!.env.example" in lines


def test_dockerfiles_should_not_copy_dotenv(repo_root) -> None:
    """S-03：三个 Dockerfile 都不得出现 `COPY .env` 指令（注释里提到不算）。"""
    for name in ("Dockerfile.client", "Dockerfile.research", "Dockerfile.streamlit"):
        content = (repo_root / "docker" / name).read_text(encoding="utf-8")
        instructions = [
            line.strip()
            for line in content.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        assert not any(line.upper().startswith("COPY .ENV") for line in instructions), (
            f"{name} 仍会把 .env 复制进镜像层"
        )


def test_source_should_not_contain_hardcoded_secrets(repo_root) -> None:
    """S-04：源码里不得出现真实形态的密钥（OpenAI / Tavily）。"""
    patterns = (re.compile(r"sk-[A-Za-z0-9]{20,}"), re.compile(r"tvly-[A-Za-z0-9]{20,}"))

    for path in sorted((repo_root / "src").glob("*.py")):
        content = path.read_text(encoding="utf-8")
        for pattern in patterns:
            assert not pattern.search(content), f"{path.name} 疑似硬编码密钥：{pattern.pattern}"


def test_source_should_not_print_env_values(repo_root) -> None:
    """S-06：不得把环境变量（可能含密钥）直接打印到日志。"""
    offenders = []
    for path in sorted((repo_root / "src").glob("*.py")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "print(" in line and "os.environ" in line:
                offenders.append(f"{path.name}:{lineno}: {line.strip()}")

    assert not offenders, "发现打印环境变量的语句:\n" + "\n".join(offenders)


def test_error_branch_forwards_upstream_message_verbatim(monkeypatch) -> None:
    """S-05（现状锁定 + 风险登记）：异常文本会被**原样**放进 `error` 字段返回给客户端。

    现状：`client_server.py` 的异常分支 `yield json.dumps({"error": str(e)})`，没有脱敏层。
    因此只要上游异常信息里带敏感内容（Key 片段、内网地址、提示词片段），就会透到 UI。

    本用例锁定「当前是原样透传」这一事实，防止将来无意改变；若将来加入脱敏，
    本断言应改为「不得包含密钥」。缺陷已登记在 test-plan.md §8，不在本次变更内修改业务代码。
    """
    from _fakes import _Agent, _split_meta, _post

    secret = os.environ["OPENAI_API_KEY"]  # conftest 注入的假值，用它判断是否被透出
    raw = _post(monkeypatch, _Agent(exc=RuntimeError(f"upstream 401 for key {secret}")))

    _body, meta = _split_meta(raw)

    assert meta["report_complete"] is False
    assert secret in meta["error"], "现状是原样透传；若此断言失败，说明已加入脱敏，请同步更新本用例与风险登记"


def test_read_link_should_open_file_scheme(tmp_path) -> None:
    """S-07（现状锁定 + 风险登记）：`read_link` 没有协议白名单，file:// 会被直接读取。

    这是真实的攻击面（工具入参由 LLM 生成，模型可被诱导传入 file:// 或内网地址）。
    本变更不修业务代码（用户选择"不重构"），只把现状钉住并登记风险；
    修复方案见 20270101-test-pyramid/test-plan.md §8（独立立项）。
    """
    import read_link

    secret_file = tmp_path / "secret.txt"
    secret_file.write_text("本地文件内容", encoding="utf-8")

    text = read_link.read_link(f"file://{secret_file}")

    assert "本地文件内容" in text


# ============================================================================
# S-08：覆盖率门禁脚本自身的用例（门禁脚本没有测试 = 门禁本身没人守）
# ============================================================================

COVERAGE_GATE_PATH = REPO_ROOT / ".github" / "scripts" / "coverage_gate.py"

_cov_spec = importlib.util.spec_from_file_location("coverage_gate", COVERAGE_GATE_PATH)
cov_gate = importlib.util.module_from_spec(_cov_spec)
_cov_spec.loader.exec_module(cov_gate)


def _coverage_report(
    client_line: float = 100.0,
    client_branch: float = 100.0,
    research_line: float = 100.0,
    research_branch: float = 100.0,
) -> dict:
    """构造 coverage json 的最小结构（只含门禁关心的两个模块）。"""
    return {
        "files": {
            "src/client_server.py": {
                "summary": {
                    "percent_statements_covered": client_line,
                    "percent_branches_covered": client_branch,
                }
            },
            "src/research_server.py": {
                "summary": {
                    "percent_statements_covered": research_line,
                    "percent_branches_covered": research_branch,
                }
            },
        }
    }


def test_coverage_gate_passes_when_all_modules_reach_threshold():
    """核心模块行/分支均达标时不产生任何失败项。"""
    assert cov_gate.evaluate(_coverage_report(), cov_gate.THRESHOLDS) == []


def test_coverage_gate_blocks_when_core_line_below_threshold():
    """行覆盖低于阈值必须阻断，且失败信息要指名模块与指标，便于定位。"""
    failures = cov_gate.evaluate(_coverage_report(client_line=94.9), cov_gate.THRESHOLDS)
    assert any("src/client_server.py" in item and "行覆盖" in item for item in failures)


def test_coverage_gate_blocks_when_branch_below_threshold():
    """分支覆盖低于阈值同样阻断：只看行覆盖会漏掉未走过的分支。"""
    failures = cov_gate.evaluate(_coverage_report(research_branch=84.9), cov_gate.THRESHOLDS)
    assert any("src/research_server.py" in item and "分支覆盖" in item for item in failures)


def test_coverage_gate_blocks_when_module_missing_from_report():
    """模块被 omit 掉时必须拦下，否则"豁免式通过"会悄悄绕过门禁。"""
    report = _coverage_report()
    del report["files"]["src/research_server.py"]

    failures = cov_gate.evaluate(report, cov_gate.THRESHOLDS)

    assert any("src/research_server.py" in item and "omit" in item for item in failures)


def test_coverage_gate_main_exit_codes(tmp_path, capsys):
    """覆盖率门禁入口退出码契约：达标返回 0 并打印 [OK]，供 CI 判读。"""
    ok_file = tmp_path / "ok.json"
    ok_file.write_text(json.dumps(_coverage_report()), encoding="utf-8")
    assert cov_gate.main(["gate", str(ok_file)]) == 0
    assert "[OK]" in capsys.readouterr().out

    bad_file = tmp_path / "bad.json"
    bad_file.write_text(json.dumps(_coverage_report(client_line=10.0)), encoding="utf-8")
    assert cov_gate.main(["gate", str(bad_file)]) == 1
    assert "[BLOCK]" in capsys.readouterr().out

    invalid = tmp_path / "invalid.json"
    invalid.write_text("not-json", encoding="utf-8")
    assert cov_gate.main(["gate", str(invalid)]) == 2

    assert cov_gate.main(["gate", str(tmp_path / "missing.json")]) == 2


# ============================================================================
# S-08 日志泄露面（变更 20270101-logging）
#
# 缺陷：各服务用 print 把完整提示词、完整工具输出、Tavily 原始响应打到 stdout。
#       这些内容会经容器日志/日志采集长期落盘，等于把"用户研究主题 + 全部检索原文"
#       持久化；同时每次请求都要做一次全量字符串拼接与 IO。
#
# 判据分三层，缺一不可：
#   ① 默认级别下，完整正文不得出现在 stdout/stderr
#   ② DEBUG 级别下仍能看到这些内容 —— 证明是"降级"而非"删掉可观测性"
#   ③ 异常信息不得整段落日志（上游报错可能含密钥片段，见 S-05 风险登记）
# ============================================================================

# 用一个不可能自然出现的标记串判断"正文是否被输出"
CONTENT_MARKER = "机密正文标记-7f3a9c"


def _agent_returning(text: str):
    """最小替身 browser_use.Agent：run() 返回带 final_result() 的历史对象。"""

    class _History:
        def final_result(self) -> str:
            return text

    class _FakeAgent:
        def __init__(self, **_kwargs) -> None:
            pass

        async def run(self, max_steps: int = 0):
            return _History()

    return _FakeAgent


def test_web_search_should_not_write_payload_to_stdout(monkeypatch, capsys) -> None:
    """S-08a：`web_search` 的检索正文必须只回给 MCP 调用方，不得写 stdout/stderr。"""
    import research_server

    payload = f'[{{"title": "T", "url": "https://example.com/a", "content": "{CONTENT_MARKER}"}}]'
    monkeypatch.setattr(research_server, "Agent", _agent_returning(payload), raising=False)

    out = asyncio.run(research_server.web_search("MCP"))
    captured = capsys.readouterr()

    assert CONTENT_MARKER in out, "检索正文仍必须返回给调用方"
    assert CONTENT_MARKER not in captured.out, "检索正文被 print 到了 stdout"
    assert CONTENT_MARKER not in captured.err, "检索正文被写到了 stderr"


def test_research_endpoint_should_not_print_prompts(monkeypatch, capsys) -> None:
    """S-08b：`/research` 不得把研究提示词与抓取正文打到 stdout/stderr。"""
    from _fakes import _Agent, _Msg, _post

    _post(
        monkeypatch,
        _Agent([_Msg(f"https://example.com/a {CONTENT_MARKER}", "tool")]),
        payload={"topic": CONTENT_MARKER, "depth": "shallow", "format": "markdown"},
    )
    captured = capsys.readouterr()

    assert CONTENT_MARKER not in captured.out, "提示词/抓取正文被 print 到了 stdout"
    assert CONTENT_MARKER not in captured.err, "提示词/抓取正文被写到了 stderr"


def test_tavily_should_not_print_raw_response(monkeypatch, capsys) -> None:
    """S-08c：Tavily 原始响应（含全部检索正文）不得打到 stdout。"""
    import search_api

    class _Resp:
        text = f'{{"results": ["{CONTENT_MARKER}"]}}'

    monkeypatch.setattr("requests.request", lambda *_a, **_k: _Resp())

    out = search_api.search_by_tavily("MCP")
    captured = capsys.readouterr()

    assert CONTENT_MARKER in out, "响应正文仍必须返回给调用方"
    assert CONTENT_MARKER not in captured.out, "Tavily 原始响应被 print 到了 stdout"


def test_debug_level_should_still_expose_payload(monkeypatch, caplog) -> None:
    """S-08d：降到 DEBUG 后必须仍能看到正文——否则等于把排查能力删掉了。"""
    import research_server

    payload = f'[{{"title": "T", "url": "https://example.com/a", "content": "{CONTENT_MARKER}"}}]'
    monkeypatch.setattr(research_server, "Agent", _agent_returning(payload), raising=False)

    with caplog.at_level(logging.DEBUG, logger="research_server"):
        asyncio.run(research_server.web_search("MCP"))

    assert any(CONTENT_MARKER in record.getMessage() for record in caplog.records), (
        "DEBUG 级别下也拿不到检索正文，可观测性被删掉了"
    )


def test_info_level_should_log_progress_without_payload(monkeypatch, caplog, capsys) -> None:
    """S-08e：默认 INFO 级别应保留"调用了哪个工具"这类进度信息，但不含正文。"""
    import research_server

    payload = f'[{{"title": "T", "url": "https://example.com/a", "content": "{CONTENT_MARKER}"}}]'
    monkeypatch.setattr(research_server, "Agent", _agent_returning(payload), raising=False)

    with caplog.at_level(logging.INFO, logger="research_server"):
        asyncio.run(research_server.web_search("MCP"))

    messages = [record.getMessage() for record in caplog.records]
    assert any("web_search" in message for message in messages), "INFO 级别丢失了工具调用进度"
    assert not any(CONTENT_MARKER in message for message in messages), "INFO 级别泄露了检索正文"
    capsys.readouterr()


# 变更 20270101-logging 范围内统一改造的 6 个生产模块
LOGGED_MODULES = (
    "research_server.py",
    "client_server.py",
    "read_link.py",
    "search_api.py",
    "translate_api.py",
    "streamlit_app.py",
)


def test_production_modules_should_not_use_print(repo_root) -> None:
    """S-08f：生产链路 5 个模块不得再出现 print/pprint —— 只有走 logging 才能按级别控制。

    范围说明：`graph.py` 是未被 `/research` 调用的死代码（本变更明确列为范围外），
    其 print 不在运行链路上，故不纳入本断言；该文件如需治理应独立立项。
    """
    offenders = []
    for name in LOGGED_MODULES:
        content = (repo_root / "src" / name).read_text(encoding="utf-8")
        for lineno, line in enumerate(content.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if "print(" in stripped or "pprint(" in stripped:
                offenders.append(f"{name}:{lineno}: {stripped}")

    assert not offenders, "生产模块仍在使用 print/pprint:\n" + "\n".join(offenders)
