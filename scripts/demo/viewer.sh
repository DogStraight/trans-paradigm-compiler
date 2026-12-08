# 演示右栏：只显示文档，不接收命令。
#
# 先显示 fixture 原文；等左栏跑完 `tpc expand type_ext.v > expanded.v` 后，一次性把
# 「展开后」接在下面 —— 两段同时在场，所以后出现的输出不会盖掉前面的。
#
# 同步靠文件大小而不是 `[ -f ]`：shell 是先截断再执行，文件在命令跑完之前就存在了，
# 只看存在性会读到 0 字节。所以等「非空且两次采样不变」。
set -u

cd "${DEMO_DIR:?}" || exit 1

show() {
    printf '\033[2m%s\033[0m\n' "$1"
    sed 's/^/  /' "$2"
    printf '\n'
}

wait_for() {
    last=-1
    while :; do
        size=$(stat -c %s "$1" 2>/dev/null || echo -1)
        if [ "$size" -gt 0 ] && [ "$size" -eq "$last" ]; then return 0; fi
        last=$size
        sleep 0.2
    done
}

show "before   type_ext.v" type_ext.v
wait_for expanded.v
sleep 0.3
show "after    tpc expand type_ext.v" expanded.v
exec sleep infinity
