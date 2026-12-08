# docs/assets/demo-expand.gif 的录制脚本 —— 用 scripts/demo/render.sh 跑，不要直接 vhs 这个文件。
#
# 左栏只放操作，右栏放同一份文件的展开前后：两段同屏，后出现的输出盖不掉前面的。
# 两栏里的文本与 README demo 块同源（docs/demo/type_ext.v + tpc expand 的实际输出）。

Set Shell "bash"
Set FontFamily "JetBrains Mono"
Set FontSize 13
Set Width 1040
Set Height 660
Set Padding 12
Set Theme "Catppuccin Mocha"
Set TypingSpeed 22ms
Set Framerate 20
Set CursorBlink false

# 起 tmux 会话（左栏 shell / 右栏文档视图）的过程不录，只录它留下的画面。
Hide
Type '"$DEMO_SESSION"'
Enter
Sleep 1500ms
Show

Sleep 600ms
Type "tpc expand type_ext.v > expanded.v"
Sleep 300ms
Enter
Sleep 9500ms
