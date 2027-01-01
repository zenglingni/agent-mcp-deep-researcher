#!/usr/bin/env python3
"""分模块覆盖率门禁（变更 20270101-test-pyramid）。

为什么需要这个脚本：
    `pytest-cov` 的 `--cov-fail-under` 只能是**全局单值**，而质量门禁要求
    "整体不低于基线 + 核心模块单独达标"。只靠全局 80% 会出现
    "核心模块掉到 40%，靠别的模块把总分拉上来"的漏网情况。

口径来源：
    阈值与 AGENTS.md §4「覆盖率门禁」表一致；调整阈值必须同时改该文档与
    `docs/maintenance/changes/<id>/test-plan.md`，不允许在脚本里偷偷放宽。

用法：
    python -m coverage json -o artifacts/coverage.json
    python .github/scripts/coverage_gate.py artifacts/coverage.json

退出码（与 pip_audit_gate 保持一致，便于流水线区分"不达标"与"执行失败"）：
    0 = 全部达标
    1 = 有模块未达标
    2 = 执行失败（文件缺失 / JSON 非法 / 结构不符）
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

# 模块路径 -> (行覆盖下限, 分支覆盖下限)
# 只列"核心链路"模块：它们的回归代价是 P0/P1，必须有单独守门。
THRESHOLDS: Dict[str, Tuple[float, float]] = {
    "src/client_server.py": (95.0, 90.0),
    "src/research_server.py": (90.0, 85.0),
}


def evaluate(report: dict, thresholds: Dict[str, Tuple[float, float]]) -> List[str]:
    """返回未达标说明列表；空列表表示全部达标。

    `report` 为 `coverage json` 的解析结果，结构：
        {"files": {"<path>": {"summary": {"percent_statements_covered": ..,
                                          "percent_branches_covered": ..}}}}
    """
    files = report.get("files")
    if not isinstance(files, dict):
        raise ValueError("覆盖率 JSON 缺少 files 字段，可能不是 coverage json 的输出")

    failures: List[str] = []
    for module, (min_line, min_branch) in thresholds.items():
        summary = files.get(module, {}).get("summary")
        if summary is None:
            # 模块从报告里消失通常意味着被误加入 .coveragerc 的 omit，
            # 这类"豁免式通过"必须拦下来，不能当成达标。
            failures.append(f"{module}: 未出现在覆盖率报告中（疑似被 omit 掉，属豁免式通过）")
            continue

        line = float(summary["percent_statements_covered"])
        branch = float(summary["percent_branches_covered"])
        if line < min_line:
            failures.append(f"{module}: 行覆盖 {line:.1f}% < {min_line:.0f}%")
        if branch < min_branch:
            failures.append(f"{module}: 分支覆盖 {branch:.1f}% < {min_branch:.0f}%")

    return failures


def main(argv: List[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else Path("coverage.json")
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"[ERROR] 覆盖率报告不存在: {path}")
        return 2
    except json.JSONDecodeError as exc:
        print(f"[ERROR] 覆盖率报告不是合法 JSON: {exc}")
        return 2

    try:
        failures = evaluate(report, THRESHOLDS)
    except (ValueError, KeyError) as exc:
        print(f"[ERROR] 覆盖率报告结构不符: {exc}")
        return 2

    if failures:
        for item in failures:
            print(f"[BLOCK] {item}")
        return 1

    for module, (min_line, min_branch) in THRESHOLDS.items():
        summary = report["files"][module]["summary"]
        print(
            f"[OK] {module}: 行 {summary['percent_statements_covered']:.1f}% "
            f"(≥{min_line:.0f}%)，分支 {summary['percent_branches_covered']:.1f}% (≥{min_branch:.0f}%)"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
