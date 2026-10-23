#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ -x "upgrade/.venv/bin/python" ]; then
    PYTHON="upgrade/.venv/bin/python"
else
    PYTHON="python3"
fi
"$PYTHON" start_background.py --open "$@"
status=$?
if [ "$status" -ne 0 ]; then
    printf '\n启动失败，请查看上方错误；安装步骤见 SETUP_HOMEBOY.md。按回车关闭。\n'
    read -r reply
fi
exit "$status"
