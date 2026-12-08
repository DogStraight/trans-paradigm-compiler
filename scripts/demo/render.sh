#!/usr/bin/env bash
# 录 README 的演示动图 docs/assets/demo-expand.gif（`tpc expand` 一条命令）。
#
# 画面里的文本来自 docs/demo/type_ext.v 与工具真实输出，与 README 的 demo 块同源
# （policy/check_readme_demo.py 校的就是那份文本）。换 fixture 或改输出 → 重录一条即可。
#
# 两段式 ffmpeg 后处理照 astli scripts/demo/render.sh 的做法：vhs 直出的是真彩 gif
# （几 MB），palettegen + diff_mode=rectangle 能压到 ~0.5MB 且字不糊。
#
# 依赖：vhs、ttyd、ffmpeg、等宽字体。Arch 上 `sudo pacman -S vhs ttyd ffmpeg`。
# 用法：bash scripts/demo/render.sh [输出路径]
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
out=${1:-docs/assets/demo-expand.gif}
mkdir -p "$(dirname "$out")"
export DEMO_SETUP="$root/scripts/demo/setup.sh"
export TPC_ROOT="$root"
export DEMO_DIR="$root/docs/demo"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
vhs scripts/demo/demo.tape --output "$work/raw.gif"
ffmpeg -v error -y -i "$work/raw.gif" -vf \
  "split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle" \
  "$out"
echo "[demo] $out  $(du -h "$out" | cut -f1)"
