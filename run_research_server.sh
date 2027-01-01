#!/bin/bash
# 源码已迁入 src/（变更 20270101-src-layout）。
# research_server.py 除 import 同目录模块（read_link / search_api / translate_api）外，
# 还 import 仓库根的 vendored 包 browser_use。`python src/research_server.py` 时
# sys.path[0] 只是 src/，仓库根不在路径上，会 ModuleNotFoundError: browser_use，
# 故必须显式把仓库根注入 PYTHONPATH。
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT" || exit 1
exec env PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}" python src/research_server.py
