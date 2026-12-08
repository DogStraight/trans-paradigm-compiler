---
name: tpc
description: 用 tpc（配置驱动语言流水线）的 CLI 干活：格式化 / lint / 跨文件 check / 片段模式 / 配置自省。适用：改 tpc 语言包或引擎、给真实 Verilog/C 源跑格式或检查、判断"这条命令为什么拒绝"。
user-invocable: true
---

# tpc CLI 用法（作业流）

> 单一来源：本文件随仓库分发（`skills/tpc/SKILL.md`）；`.agents/skills/tpc/SKILL.md`
> 只是本机加载器的指针。命令与开关变动时同步本文件——门禁
> `tools/check_skill_help.py`（`tests/policy/test_skill_help.py`）比对 `--help`。

## 先判断：要结果，还是要改工具

- 只想要"这份源文件格式化/检查后长什么样" → `format`/`lint`/`check`，全都**不写盘**。
- 要改 tpc 本身（语法/规则/渲染） → 先读 `AGENTS.md` 与对应 `<pkg>/README.md`；
  本技能只管"怎么用"，不管"怎么改"。

## 常用命令（都是 `python main.py <子命令>`）

| 命令 | 作用 | 关键开关 |
|------|------|----------|
| `tpc format FILE` | 渲染+格式化到 stdout | `--fidelity {full,keep_blank}` |
| `tpc lint [FILE]` | 单文件 lint（缺省读 stdin） | `--json`、`--pretty` |
| `tpc check FILE [FILE…]` | 跨文件语义 check（多入口一次传齐） | `--include DIR`、`--json`、`--tree`、`--html FILE` |
| `tpc fragment FILE` | 片段模式：岛过真实管线、water 原样 | `--rules-dir DIR`、`--write` |
| `tpc expand FILE` | 宏展开 + transform 后的文本 | — |
| `tpc pipeline CASE` | 跑一个测试用例（开发用） | — |
| `tpc config dump` | 当前语言包的配置键/值快照 | — |
| `tpc trace FILE` | 管线单元轨迹（文本/HTML） | — |

## 口径（踩过的坑，按影响排序）

1. **`format` 是 fail-closed**：lint 有错时它整体拒绝并打印
   `[error] lint failed: N error(s)`，不输出半成品。先 `lint` 修语法，别当成
   formatter 的 bug。
2. **只有 `fragment --write` 落盘**；其余命令写 stdout。要改文件请自己重定向。
3. **`check` 的入口要一次给齐**：跨目录的工程分开 check 时各自的 module_index
   互不可见，对方的单元会被报成未知单元（多入口共享索引）。
4. **`--json` 是 LSP 形状**（`code`/`range`/`severity`/`message`），可直接喂编辑器或 CI；
   `--pretty` 只影响缩进。
5. **`fragment` 默认 dry-run**：先看 diff，确认岛边界落在语法单元边界后再 `--write`。
6. **门禁不是 CLI**：验证用 `pytest -m smoke`（~12s），不要拿 `tpc format` 当测试。

## 找不到命令时

`python main.py --help` 与 `python main.py <子命令> --help` 是权威；本文件滞后时以
`--help` 为准，并顺手把本文件改对（门禁会比对）。
