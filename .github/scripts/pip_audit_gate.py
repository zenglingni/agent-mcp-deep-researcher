#!/usr/bin/env python3
"""SDD-2027-004：pip-audit 结果的阻断判定。

为什么要这层封装：pip-audit 2.10.1 **没有**严重级阈值参数
（`-s/--vulnerability-service` 是漏洞数据源 osv/pypi，不是 severity），
"仅高危阻断"无法靠原生参数表达。因此本脚本把"哪些漏洞可放行"显式化为
`.github/scripts/pip-audit-allowlist.txt`，让判定结果可 diff、可评审。

用法：
    pip-audit -r requirements.txt -f json | python .github/scripts/pip_audit_gate.py
    python .github/scripts/pip_audit_gate.py audit.json

退出码：0 = 无阻断项；1 = 存在 allowlist 外的漏洞；2 = 输入不是合法 JSON。
"""

from __future__ import annotations

import json
import pathlib
import sys

ALLOWLIST_PATH = pathlib.Path(__file__).with_name("pip-audit-allowlist.txt")


def load_allowlist(path: pathlib.Path = ALLOWLIST_PATH) -> dict[str, str]:
    """解析 `漏洞ID  # 理由` 格式；文件缺失或理由为空都不允许静默放行。"""
    if not path.exists():
        return {}

    allow: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        vuln_id, _, reason = line.partition("#")
        vuln_id = vuln_id.strip()
        if not vuln_id:
            continue
        # 没有理由的放行等同于静默掩盖，直接忽略该行（更严格）
        if not reason.strip():
            continue
        allow[vuln_id] = reason.strip()
    return allow


def collect_vulns(payload: dict) -> list[dict]:
    """从 pip-audit JSON 中拍平出漏洞条目。"""
    vulns: list[dict] = []
    for dep in payload.get("dependencies") or []:
        for vuln in dep.get("vulns") or []:
            vulns.append(
                {
                    "name": dep.get("name", "?"),
                    "version": dep.get("version", "?"),
                    "id": vuln.get("id", "?"),
                    "fix_versions": vuln.get("fix_versions") or [],
                }
            )
    return vulns


def evaluate(payload: dict, allowlist: dict[str, str]) -> tuple[list[dict], list[dict]]:
    """返回 (已放行, 被阻断) 两组漏洞。"""
    vulns = collect_vulns(payload)
    allowed = [v for v in vulns if v["id"] in allowlist]
    blocked = [v for v in vulns if v["id"] not in allowlist]
    return allowed, blocked


def main(argv: list[str]) -> int:
    source = pathlib.Path(argv[1]).read_text(encoding="utf-8") if len(argv) > 1 else sys.stdin.read()
    try:
        payload = json.loads(source) if source.strip() else {"dependencies": []}
    except json.JSONDecodeError as exc:
        print(f"[ERROR] 输入不是合法 JSON：{exc}", file=sys.stderr)
        return 2

    allowlist_path = pathlib.Path(argv[2]) if len(argv) > 2 else ALLOWLIST_PATH
    allowlist = load_allowlist(allowlist_path)
    allowed, blocked = evaluate(payload, allowlist)

    for vuln in allowed:
        print(f"[ALLOW] {vuln['name']} {vuln['version']} {vuln['id']} 理由={allowlist[vuln['id']]}")
    for vuln in blocked:
        fix_versions = ",".join(vuln["fix_versions"]) or "无"
        print(f"[BLOCK] {vuln['name']} {vuln['version']} {vuln['id']} fix_versions={fix_versions}")

    print(f"漏洞合计 {len(allowed) + len(blocked)} 条：放行 {len(allowed)}，阻断 {len(blocked)}")
    return 1 if blocked else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
