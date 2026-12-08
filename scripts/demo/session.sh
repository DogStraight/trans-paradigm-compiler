#!/usr/bin/env bash
# 演示的画面：左栏放操作，右栏放同一份文件的展开前后。
#
# render.sh 导出 DEMO_DIR / DEMO_HOME；-u 让 tmux 按 UTF-8 画框线（否则注释里的中文/框线
# 在它认不出编码的终端里会画成下划线）。
set -euo pipefail

cd "${DEMO_DIR:?}"
exec tmux -u -L tpc-demo -f "$DEMO_HOME/tmux.conf" new-session -s demo \
    "bash --noprofile --rcfile '$DEMO_HOME/shell.sh'" \
    \; split-window -h -l 68% \
    "bash --noprofile --rcfile '$DEMO_HOME/viewer.sh'" \
    \; select-pane -L
