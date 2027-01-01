#!/bin/bash
# 源码已迁入 src/（变更 20270101-src-layout）。streamlit 会把脚本所在目录加入 sys.path，
# streamlit_app.py 无本地模块依赖，直接以 src/ 下的路径启动即可。
cd "$(dirname "$0")" || exit 1
exec streamlit run src/streamlit_app.py
