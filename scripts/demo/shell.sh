# 演示左栏的 shell：一个裸提示符，别的都不要 —— 画面里看不到主机名 / 用户名 / 路径。
# 由 session.sh 通过 --rcfile 传入。
PS1='$ '
export PS1

# 录制机上没装包（pip install -e .），所以 tpc 包一层 python3 main.py；
# 装过之后这层可以删，画面里的命令完全一样。
tpc() { python3 "${TPC_ROOT:?}/main.py" "$@"; }
