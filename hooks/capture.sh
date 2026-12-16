#!/bin/sh
# 从脚本位置定位插件，保留宿主传入的工作目录和标准输入。
set -eu
script="$(dirname "$0")/../scripts/capture_questions.py"
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) exec python -I -X utf8 "$script" ;;
  *) exec python3 -I -X utf8 "$script" ;;
esac
