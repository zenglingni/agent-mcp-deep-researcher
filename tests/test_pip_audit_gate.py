# tests/test_pip_audit_gate.py
"""SDD-2027-004：.github/scripts/pip_audit_gate.py 的离线用例（不联网）。"""

import importlib.util
import json
from pathlib import Path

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
    payload = _payload()
    allowed, blocked = gate.evaluate(payload, gate.load_allowlist())
    assert allowed == []
    assert blocked == []


def test_allowlisted_vulnerability_passes():
    # 真实 allowlist 中已登记的基线漏洞
    payload = _payload(("pillow", "13.0.0", "CVE-2026-137940", []))
    allowed, blocked = gate.evaluate(payload, gate.load_allowlist())
    assert [v["id"] for v in allowed] == ["CVE-2026-137940"]
    assert blocked == []


def test_unknown_vulnerability_is_blocked():
    payload = _payload(("requests", "2.0.0", "CVE-0000-00000", ["2.31.0"]))
    allowed, blocked = gate.evaluate(payload, gate.load_allowlist())
    assert allowed == []
    assert [v["id"] for v in blocked] == ["CVE-0000-00000"]
    assert blocked[0]["fix_versions"] == ["2.31.0"]


def test_allowlist_line_without_reason_is_not_honoured(tmp_path):
    allowlist = tmp_path / "allowlist.txt"
    allowlist.write_text("CVE-0000-00001\n# 仅有注释\nCVE-0000-00002  # 有理由\n", encoding="utf-8")
    loaded = gate.load_allowlist(allowlist)
    assert "CVE-0000-00001" not in loaded  # 无理由不放行
    assert "CVE-0000-00002" in loaded


def test_missing_allowlist_blocks_everything(tmp_path):
    loaded = gate.load_allowlist(tmp_path / "not-exists.txt")
    assert loaded == {}
    payload = _payload(("pillow", "13.0.0", "CVE-2026-137940", []))
    _, blocked = gate.evaluate(payload, loaded)
    assert [v["id"] for v in blocked] == ["CVE-2026-137940"]


def test_main_exit_codes(tmp_path, capsys):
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
