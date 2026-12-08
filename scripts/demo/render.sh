#!/usr/bin/env bash
# 录 README 的演示动图 docs/assets/demo-expand.gif（`tpc expand` 一条命令）。
#
# 两栏：左边操作，右边同一份文件的展开前后 —— 后出现的输出不会盖掉前面的。
# 画面里的文本来自 docs/demo/type_ext.v 与工具真实输出，与 README 的 demo 块同源
# （policy/check_readme_demo.py 校的就是那份文本）。换 fixture 或改输出 → 重录一条即可。
#
# 两段式 ffmpeg 后处理照 astli scripts/demo/render.sh 的做法：vhs 直出的是真彩 gif
# （几 MB），palettegen + diff_mode=rectangle 能压到几十 KB 且字不糊。
#
# 依赖：vhs、tmux、ttyd、ffmpeg、等宽字体。Arch 上
#   sudo pacman -S vhs tmux ttyd ffmpeg
# 用法：bash scripts/demo/render.sh [输出路径]
#
# 以后可加（作者 2026-12-09 提过，先不做）：画面角落显示本次 `tpc expand` 的墙钟耗时——
# 口径按老机器（见 docs/gaps/gap-semantic-performance.md「测量口径」），慢要看得到。
set -euo pipefail

cd "$(dirname "$0")/../.."
root=$PWD
out=${1:-docs/assets/demo-expand.gif}
mkdir -p "$(dirname "$out")"

export DEMO_HOME="$root/scripts/demo"
export DEMO_SESSION="$DEMO_HOME/session.sh"
export DEMO_DIR="$root/docs/demo"
export TPC_ROOT="$root"

# 上一轮残留：同名 tmux 会话会让 new-session 失败；旧 expanded.v 会让右栏直接显示结果。
tmux -L tpc-demo kill-server 2>/dev/null || true
rm -f "$DEMO_DIR/expanded.v"

work=$(mktemp -d)
trap 'tmux -L tpc-demo kill-server 2>/dev/null || true; rm -f "$DEMO_DIR/expanded.v"; rm -rf "$work"' EXIT

vhs scripts/demo/demo.tape --output "$work/raw.gif"
ffmpeg -v error -y -i "$work/raw.gif" -vf \
  "split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle" \
  "$out"
echo "[demo] $out  $(du -h "$out" | cut -f1)"
