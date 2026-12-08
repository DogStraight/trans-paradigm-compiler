"""格式器 Cell/Table 语义（TODO §3.2）——四例对拍（走生产管线）。

单元格边界的四条判据（改前红，astli v0.8.0 输出为对照）：
  1. 模块头：名字与端口括号之间保留空格（`module m (`）；
  2. 参数列表关闭 `)` 与端口开 `(` 不粘连（不出现 `)(`）；
  3. 命名连接：只对齐名字列（`(` 同列），表达式列不填充——`)` 前不留 pad；
  4. `assign` 连续行：`=` 同列（不是只把关键字列 pad 齐）。
"""

import pytest

from tests.e2e.run_pipeline import run_pipeline_on_source

pytestmark = pytest.mark.usefixtures("config_loaded")


def _fmt(src: str) -> str:
    res = run_pipeline_on_source(source=src, quiet=True, no_lint=True)
    assert res["success"], res.get("error")
    return res["output"]


def test_module_header_keeps_space_before_port_paren():
    out = _fmt("module m(input wire clk_i);\nendmodule\n")
    assert "module m (" in out, out


def test_parameter_close_and_port_open_not_glued():
    src = (
        "module m #(parameter W = 8) (\n"
        "    input wire clk_i,\n"
        "    input wire [W-1:0] d_i\n"
        ");\n"
        "endmodule\n"
    )
    out = _fmt(src)
    assert ")(" not in out, out
    assert ") (" in out, out


def test_escaped_identifier_keeps_single_space_before_paren():
    """转义标识符自带终结空格（IEEE A.9.3）；{ space } 不得再加一个。"""
    out = _fmt("module \\my$mod ();\nendmodule\n")
    assert "module \\my$mod (" in out, out
    assert "\\my$mod  (" not in out, out


def test_named_ports_align_name_cell_only():
    src = (
        "module top;\n"
        "    sub u_sub (\n"
        "        .clk_i(clk_i),\n"
        "        .rst_n_i(rst_n_i),\n"
        "        .wdata_i(wdata_w)\n"
        "    );\n"
        "endmodule\n"
    )
    out = _fmt(src)
    assert ".clk_i  (clk_i)," in out, out
    assert "clk_i  )" not in out, out


def test_assign_run_aligns_equals():
    src = (
        "module top;\n"
        "    assign a = 1'b0;\n"
        "    assign long_name = 1'b1;\n"
        "endmodule\n"
    )
    out = _fmt(src)
    cols = {line.index("=") for line in out.splitlines() if line.strip().startswith("assign")}
    assert len(cols) == 1, out
    assert "assign  " not in out, out
