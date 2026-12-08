# docs/assets/demo-expand.gif 的录制脚本 —— 用 scripts/demo/render.sh 跑，不要直接 vhs 这个文件。
#
# 画面只有两件事：fixture 原文（docs/demo/type_ext.v）和 `tpc expand` 的结果。
# 两者都是 README demo 块里的同一份文本，所以图里的输出就是
# policy/check_readme_demo.py 逐字校验过的那一份 —— 图会过期，文本不会。

Set Shell "bash"
Set FontFamily "JetBrains Mono"
Set FontSize 15
Set Width 880
Set Height 700
Set Padding 14
Set Theme "Catppuccin Mocha"
Set TypingSpeed 28ms
Set Framerate 20
Set CursorBlink false

# setup.sh 的输出不录，只录它留下的干净屏（裸提示符、tpc 包装、已进 fixture 目录）。
Hide
Type 'source "$DEMO_SETUP"'
Enter
Sleep 1200ms
Show

Type "cat type_ext.v"
Sleep 300ms
Enter
Sleep 2s

Type "tpc expand type_ext.v"
Sleep 300ms
Enter
Sleep 3s

Sleep 1500ms
