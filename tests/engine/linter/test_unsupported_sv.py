"""超出本包范围的 SystemVerilog 构造：点名诊断（code unsupported-sv-construct）。

判据（改前红）：`logic q;` / `always_ff ...` 今天落成泛化 phase-unrecognized，
换成点名码 + 提示后转绿；对照组（拼错关键字、未知标识符语句）必须仍是 phase-unrecognized，
证明换码只命中声明面列出的构造（`[diagnostics.unsupported_sv]`，语言数据在 grammar）。

Doc: docs/gaps/gap-language-pack-scope.md（2005 范围）/ TODO.md §3.1
"""

import pytest
from core.define import DEFAULT_RULES_DIR, DEFAULT_EXT_DIRS


@pytest.fixture(scope="module")
def scanner(config_loaded):
    del config_loaded
    from linter.scanner import LinterScanner

    return LinterScanner(DEFAULT_RULES_DIR, ext_dirs=DEFAULT_EXT_DIRS)


def _codes(src, scanner):
    return [d.code for d in scanner.scan(src)]


def test_logic_gets_dedicated_code(scanner):
    src = "module m;\n    logic [7:0] q;\nendmodule\n"
    codes = _codes(src, scanner)
    assert "unsupported-sv-construct" in codes, codes


def test_always_ff_gets_dedicated_code(scanner):
    src = (
        "module m;\n"
        "    always_ff @(posedge clk_i) q <= d;\n"
        "endmodule\n"
    )
    codes = _codes(src, scanner)
    assert "unsupported-sv-construct" in codes, codes


def test_message_names_the_construct_and_scope(scanner):
    src = "module m;\n    logic q;\nendmodule\n"
    diags = [d for d in scanner.scan(src) if d.code == "unsupported-sv-construct"]
    assert diags
    assert "logic" in diags[0].message
    assert "1364-2005" in diags[0].message


def test_typo_keyword_stays_phase_unrecognized(scanner):
    src = "module m;\n    alwayss @(*) begin\n    end\nendmodule\n"
    codes = _codes(src, scanner)
    assert "phase-unrecognized" in codes
    assert "unsupported-sv-construct" not in codes


def test_unknown_identifier_statement_stays_phase_unrecognized(scanner):
    src = "module m;\n    foo bar;\nendmodule\n"
    codes = _codes(src, scanner)
    assert "phase-unrecognized" in codes
    assert "unsupported-sv-construct" not in codes
