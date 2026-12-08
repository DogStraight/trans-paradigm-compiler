"""生成条件未决时降级（TODO §3.3，astli Generated::Maybe 的同构保守版）。

判据（改前红）：条件 generate 分支里的 error 级发现（W202 位选越界）应降为
warning——分支可能不被 build；同一发现在无条件处仍是 error。
"""

from __future__ import annotations

from analyzer.checker import ProjectChecker

pytest_mark = None


def _semantic(tmp_path, src: str):
    p = tmp_path / "t.sv"
    p.write_text(src, encoding="utf-8")
    res = ProjectChecker(rules_dir="grammar/verilog").check(str(p))
    return res["files"][0]["semantic"]


def _w202(diags):
    return [d for d in diags if d.get("code") == "W202"]


def test_error_inside_conditional_generate_downgrades(tmp_path):
    src = (
        "module m #(parameter P = 1) (input wire [3:0] a, output wire y);\n"
        "    generate if (P) begin : g\n"
        "        assign y = a[7];\n"
        "    end endgenerate\n"
        "endmodule\n"
    )
    found = _w202(_semantic(tmp_path, src))
    assert found, "W202 未触发（样本或宽度检查失效）"
    assert found[0]["level"] == "warning", found[0]


def test_error_outside_generate_stays_error(tmp_path):
    src = (
        "module m (input wire [3:0] a, output wire y);\n"
        "    assign y = a[7];\n"
        "endmodule\n"
    )
    found = _w202(_semantic(tmp_path, src))
    assert found, "W202 未触发（样本或宽度检查失效）"
    assert found[0]["level"] == "error", found[0]
