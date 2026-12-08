# 演示前的一次性设置：裸提示符（不露主机名 / 用户名 / 路径）、tpc 包装函数、进 fixture 目录。
# 由 demo.tape 以 Hide 方式 source —— 录进画面的只有它的结果，不是这一行。
# 注意 tpc 这里包的是 python3 main.py：录制机上没装包（pip install -e .）。
# 装过之后这层包装可以删，画面里的命令完全一样。

set -u

cd "${DEMO_DIR:?}" || exit 1
tpc() { python3 "${TPC_ROOT:?}/main.py" "$@"; }
PS1='$ '
export PS1
clear
