# 演示右栏：只显示文档，不接收命令。
#
# 先显示 fixture 原文；等左栏跑完 `tpc expand type_ext.v > expanded.v` 后，把「展开后」
# 接在下面 —— 两段同时在场，所以后出现的输出不会盖掉前面的。
#
# 同步靠文件**大小**而不是 `[ -f ]`：shell 是先截断再执行，文件在命令跑完之前就存在了，
# 只看存在性会读到 0 字节。所以先等文件出现（= 命令启动，立刻），在标题上标 running；
# 再等「非空且两次采样不变」（= 命令跑完），原地把那行标题改写掉，不闪屏。
#
# 高亮用 bat（Verilog 语法 + 与 vhs 同一主题）：--style=plain 关掉行号/网格/文件头。
# bat 不在时退回 cat，画面照旧能看。
set -u

cd "${DEMO_DIR:?}" || exit 1

hl() {
    if command -v bat >/dev/null 2>&1; then
        bat --style=plain --color=always --paging=never --theme='Catppuccin Mocha' --language=Verilog "$1"
    else
        cat "$1"
    fi
}

show() {
    printf '\033[2m%s\033[0m\n' "$1"
    hl "$2" | sed 's/^/  /'
    printf '\n'
}

wait_exists() { while [ ! -e "$1" ]; do sleep 0.1; done; }

wait_settled() {
    last=-1
    while :; do
        size=$(stat -c %s "$1" 2>/dev/null || echo -1)
        if [ "$size" -gt 0 ] && [ "$size" -eq "$last" ]; then return 0; fi
        last=$size
        sleep 0.1
    done
}

show "before   type_ext.v" type_ext.v
wait_exists expanded.v
printf '\033[2mafter    tpc expand type_ext.v  (running...)\033[0m\n'
wait_settled expanded.v
printf '\033[1A\033[2K'
show "after    tpc expand type_ext.v" expanded.v
exec sleep infinity
