#!/bin/bash
# 源码已迁入 src/（变更 20270101-src-layout）。
# client_server.py 只 import 同目录的 graph.py，以 src/ 为脚本目录启动即可，无需额外 PYTHONPATH。
# cd 到仓库根后再启动，使启动命令与 cwd 无关（pip / streamlit 的相对路径行为保持一致）。
cd "$(dirname "$0")" || exit 1
exec python src/client_server.py
