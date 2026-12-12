<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/wordmark-dark.svg">
    <img alt="TransParadigm (tpc)" src="docs/assets/wordmark-light.svg" width="372">
  </picture>
</p>

<!--
Keywords: TOML grammar; configuration-driven pipeline; recursive descent + Pratt;
Wadler-Lindig; Doc IR; Verilog; pretty printer; linter; preprocessor; Python;
compiler frontend; context-sensitive grammar; language workbench; DSL extension;
model-friendly configuration; forkable pipeline
-->

<p align="center">
  <img alt="license: MIT" src="https://img.shields.io/badge/license-MIT-green">
  <img alt="python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-orange">
  <img alt="status: experimental" src="https://img.shields.io/badge/status-experimental-yellow">
</p>

**A config-driven language pipeline: formatter, linter, checker, macro
expander, and language extensions — all described in TOML files, none
hardcoded in the engine.** Language knowledge is *declared in full* where the
problem is closed, and *attached as language-pack plugins* where it is open.

![tpc expand on a typed-port group](docs/assets/demo-expand.gif)

`tpc expand` on a typed-port group: the declaration is consumed and plain Verilog
comes out — input and result side by side. The
[demo block](#the-core-idea-three-zones) below is that expansion, verbatim.

## Table of contents

- [The core idea: three zones](#the-core-idea-three-zones)
- [Why / when not to use](#why--when-not-to-use)
- [Quick start](#quick-start)
- [Example: a Verilog type extension](#example-a-verilog-type-extension)
- [C language pack](#c-language-pack)
- [Second language: c4](#second-language-c4)
- [Language rules in TOML](#language-rules-in-toml)
- [Documentation](#documentation)
- [Project structure](#project-structure)
- [Verification](#verification)
- [Contributing](#contributing)
- [Status](#status)
- [Known limitations](#known-limitations)
- [License](#license)
- [Attribution](#attribution)
- [README provenance](#readme-provenance)

## The core idea: three zones

The pipeline is cut by one question — **how stable is the object being described?**

| Zone | Nature of the object | How it is expressed |
|------|----------------------|---------------------|
| **Before the AST**<br>(lexing, parsing) | a **closed** system — grammar and parsing are stable, well-specified structure | **fully declarative**: tokens, number shapes, productions, operator tables — `grammar/` TOML |
| **After the AST**<br>(analysis, transformation) | an **open** system — how a language is analysed and rewritten differs everywhere; beyond the shared core it is all special cases | **shared operations become engine primitives; language-specific ones become language-pack plugins**, wired into the pipeline at declared **time points** (pipeline slots) |
| **Rendering** | **closed** again — text layout rarely needs language-specific logic | **declarative again**: layout TOML (`[Rule.renderer.layout/head/body/tail]`) over the engine's Doc IR primitives |

So the closed zones are formalised end-to-end as configuration, the open zone is
organised as plugins on a declared schedule, and the pipeline itself is the single
seam where they meet. **The engine holds no language knowledge at all**; adding or
reshaping a language never means forking it.

Where does a new capability belong? Ask which zone it is in:

- **lexer / grammar** → the language pack's TOML (touch the engine schema only when TOML
  cannot express it, e.g. `[[number.based]] suffix`);
- **shared analysis / transformation** → an engine primitive; **language-specific** → a
  plugin plus a `[pipeline]` slot;
- **output layout** → layout configuration (an engine primitive only when data cannot
  express it, e.g. the `when` attribute-dispatch primitive).

Read [docs/engine_overview.md](./docs/engine_overview.md) for the same split walked
through the full pipeline.

For a Verilog user that means: format messy code, lint files that do not even
parse (the linter runs before the parser), and cross-check module ports across
files. Because the rules are data, the same engine serves other languages —
`grammar/c/` is a C99-baseline pack whose C11/C17/C23 increments are loadable
plugins, and `grammar/c4/` turns a C subset into VM assembly — all with zero
engine changes. And a language can be extended without a second parser: the
example below adds a `type` system to Verilog.

```verilog
type spi {
    master : input sclk, input miso, output mosi, output cs;
    slave  : invert master;
}

module top(
    input clk,
    spi.master spi_io
);
    // bind a driver to this type.role; its ports wire up automatically
    impl spi.master => spi_io;
endmodule
// ---- tpc expand type_ext.v ----
module top (
    input  clk,
    input  spi_io_sclk,
    input  spi_io_miso,
    output spi_io_mosi,
    output spi_io_cs
);

    // bind a driver to this type.role; its ports wire up automatically
    spi_master u_spi_master_acb99d (
        .sclk(spi_io_sclk),
        .miso(spi_io_miso),
        .mosi(spi_io_mosi),
        .cs  (spi_io_cs)
    );

endmodule
```

`type` is data, not engine knowledge: it expands to plain Verilog before anything
reaches the renderer. The input file is
[docs/demo/type_ext.v](./docs/demo/type_ext.v), and this block is regenerated from
it by `policy/check_readme_demo.py` — so the two halves cannot drift apart. The
recording at the top of this page is the same run.

| Input construct | Output construct | Why |
| :-- | :-- | :-- |
| `type spi { master : …; slave : invert master; }` | — | consumed at expansion time; the renderer never sees a `type` |
| `spi.master spi_io` (module port) | `spi_io_sclk` / `_miso` / `_mosi` / `_cs` | each role port becomes an interface wire, prefixed by the port name |
| `impl spi.master => spi_io` | `spi_master u_spi_master_acb99d (…)` | binds a driver as an instance; the role's ports wire to those wires by name |

`slave : invert master` needs no output line either — it is resolved during the same
expansion (`invert` = same ports, directions reversed), so it leaves no trace.

## Why / when not to use

TransParadigm is for building **forkable, model-friendly language toolchains**
where the language itself stays as data:

- **Rules are data, not code.** All language specifics live in TOML config
  files — and where a language needs behaviour rather than data, that behaviour
  ships as a plugin of that language pack, never as a branch in the engine.
- **Forkable, not rewrite.** Each stage can be replaced or reconfigured. Fork
  the repo to make private, incremental changes to *your* language pipeline —
  no engine rewrite required.
- **Domain-DSL evolution.** Add abstractions on top of an existing language
  (e.g. a custom type system on Verilog) — no second compiler, just extend the
  pipeline you already have.
- **Model-friendly.** Onboarding is optimized for model-assisted contributors:
  entry-point index, verification protocol, known landmines. The c4 language
  pack was written as TOML grammar + plugin scripts (by a model) and compiles
  to c4 VM assembly.
- **Pre-parse token linter.** The linter runs *before* the parser on the raw
  token stream — not an AST. It reuses the same TOML grammar and part of the
  parser machinery, so syntax knowledge never drifts between lint and parse,
  and it can check broken code that would fail AST construction.
- **Sliceable — take only what you need.** The pipeline is stage-separated:
  `format`, `lint`, `expand`, and the full pipeline are independently usable.
  Grab one capability without learning the rest — no need to understand the
  whole pipeline to use a slice. Slicing is self-service: the pipeline is
  maintained whole, and how you use your slice is up to you.

**When not to use:** TransParadigm is one way to build a language toolchain,
not a replacement for general-purpose parser generators. If you just need a
parser for a one-off grammar, [ANTLR](https://www.antlr.org/) or Yacc are
excellent tools — use them. This project targets a different niche: a
forkable, model-friendly pipeline for DSLs, subsets, and custom extensions.
It is also **not a behavioral verifier** — it checks well-formedness against
your rules, but does not simulate, synthesize, or prove hardware correctness.

## Quick start

Requirements: Python 3.11+ (zero runtime dependencies).

> **Not yet on PyPI** — install from source. See [Status](#status).

```bash
git clone https://github.com/DogStraight/trans-paradigm-compiler && cd trans-paradigm-compiler
pip install -e ".[test]"     # editable install + test deps

tpc --version                # version (single source: pyproject.toml + core/__init__.py)
tpc format input.v           # format a file (stdout)
tpc lint input.v             # pre-parse token lint (exit 1 on diagnostics)
tpc check input.v            # syntax stage, then semantic analysis
tpc expand input.v           # macro expansion + transform
tpc config dump              # where each config key comes from (file + section)
```

The command surface is owned by [`skills/tpc/SKILL.md`](./skills/tpc/SKILL.md) — every
subcommand, flag and caveat, kept in lock-step with `--help` by a gate. Language
packs are chosen by file extension, so the same commands work on `main.c`. Read on
for the flags that change semantics: batch mode (`src/`), `--json`, `--tree`,
`--html`, `--include`, and `--fidelity keep_blank`.

`tpc check` runs the syntax stage first, then semantic analysis (scopes,
symbols, cross-file module checks); diagnostics carry stable codes, indexed
per check plugin in `grammar/verilog/plugins/checks/README.md`. Source-level
suppressions keep
generated code honest: `/* tpc-check off <code> */` … `/* tpc-check on */`
(region) and `// tpc-check: disable-line <code>` (single line) filter
diagnostics by code without touching the checkers.

`tpc check` also returns a **dependency/unit graph** (`report["graph"]`: roots /
nodes / edges / unit definitions) — multi-entry checks produce a multi-root
forest, and `--tree` prints the same graph as text. Edge kinds are **declared by
the language pack** as `[[unit_graph.edges]] kind + from`; the engine keeps only a
closed **edge-channel registry**. Declared surface, capability version and
consumers: [ADR-0027](./docs/decisions/0027-unit-graph-multi-root.md) /
[ADR-0028](./docs/decisions/0028-elaboration-consumes-unit-graph.md) and
`core/engine_capabilities.py`.

`tpc config dump` is the debugging entry point for "where does this config
value come from" — it resolves the language pack and prints each key's source
file and section (also available as `--json`).

Style entry points:

- **Project defaults** — `config/tpc_config.json` (pipeline stage toggles,
  `format_output`, macro `define`/`undefine`, include dirs).
- **Language pack style** — `[renderer].style` in
  `grammar/<lang>/base/_style.toml` (`indent`, `line_width`, `max_inline`; also
  read by the formatter and linter ST003).
- **Where does this config value come from?** — `tpc config dump`.

Python API: usage lives in each module's docstring (`main.py`, `pipeline/`, the
per-subsystem READMEs). In-file **incremental re-parse** is a library API
(`parser/incremental.py::incremental_reparse`, reusing `Parser.parse_fragment`) —
parse layer only (single file, fragment-level, falls back to a full parse when it
cannot be sure); cross-file semantic invalidation is still v0.2. Boundaries:
[gap-incremental-parse.md](./docs/gaps/gap-incremental-parse.md).

## Example: a Verilog type extension

The pipeline takes `type` / `type.role` / `impl` (enhanced syntax) and expands
it to plain Verilog — a domain-DSL evolution without a second compiler.

> The pre-parse linter shares the same rule table as the parser — including
> plugin grammar — so enhanced syntax (`type` / `impl`) is linted like plain
> Verilog and the example above passes the lint gate as-is. `no_lint=True`
> exists only as an escape hatch to skip the gate; it is not required for
> enhanced syntax.

```python
from pipeline import run_pipeline_on_source

with open("top.v") as f:
    src = f.read()

result = run_pipeline_on_source(source=src)  # lint gate on — enhanced syntax passes it
print(result["output"])                        # expanded standard Verilog
```

`expand_enhanced=False` keeps the enhanced syntax instead — the two paths share
the same formatter; `expand_enhanced` only controls whether the enhanced AST
nodes are expanded (analyze + transform) or preserved (rendered directly by
their `[Rule.renderer.layout]`).

## C language pack

`grammar/c/` is the C pack: a core baseline (≈ C99 syntax surface) plus
**standard increment plugins** — `plugins/c11/`, `plugins/c17/`, `plugins/c23/`
— whose `requires` chain (`c23` ⊇ `c17` ⊇ `c11` ⊇ core) makes "enable this
combination = that standard's syntax surface" a **loadable configuration**
rather than a source fork. The C99 acceptance surface is measured by
`python tools/c_acceptance.py`; current numbers and the per-item list live in
[`grammar/c/README.md`](./grammar/c/README.md). Preprocessing directives such as
`#include`/`#define` are tracked as their own stage, not as syntax gaps.

Source-to-source printing is round-trip verified on real samples against seven
criteria, including line coverage, idempotence, a full comment inventory and an
exact significant-token-sequence check (whitespace may move; token order may
not).

Structure, known boundaries and the "writing a pack" lessons are in
[`grammar/c/README.md`](./grammar/c/README.md).

## Second language: c4

The same engine, a different language pack. `grammar/c4/` defines a tiny C
subset (types, expressions, statements, functions) in TOML plus one plugin
script that lowers the AST to c4 VM assembly — **no engine changes**:

```c
int main() { int x; x = 1; return x; }
```

compiles to c4 VM assembly (LEA/IMM/JMP/ADD/... opcodes):

```asm
ENT  0
LEA  0
PSH
IMM  1
SI
LEA  0
LI
LEV
LEV
```

The c4 pack is TOML + one plugin script; the engine code is shared with the
Verilog pack (no c4-specific branches in `core/`/`lexer/`/`parser/`).

## Language rules in TOML

**How to read this example:** language knowledge lives entirely in TOML —
`[id.keyword]` defines lexer keywords, `[Rule.parser]` defines syntax
(`@X` references another rule, `$N` captures the N-th production slot),
`[Rule.parser.node]` shapes the AST, `[Rule.renderer.layout]` controls
output. The engine is generic; nothing here is hardcoded in Python.

```toml
# token.toml — keywords (lexer turns them into keyword.* tokens)
[id.keyword]
if = "if"
else = "else"
while = "while"
int = "int"
return = "return"

# 01_statement.toml — a statement rule: production + AST shape
[IfStmt]
is_statement = true

[IfStmt.parser]
production = [
    "keyword.if",
    "bracket.l_parentheses",
    "@Expression",
    "bracket.r_parentheses",
    "@Stmt",
    "(keyword.else,@Stmt)?",
]

[IfStmt.parser.node]
cond = "$3"
then_body = "$5"
else_body = "$6"

# 00_expression.toml — an atom + how it renders
[Number.parser]
is_atom = true
production = ["literal.number"]

[Number.parser.node]
value = "$1"

[Number.renderer.layout]
ref = "value"
```

Rules reference tokens (`keyword.if`, `literal.number`), other rules
(`@Expression`, `@Stmt`), and positional captures (`$3`) — the same notation
drives lexer, parser, formatter, linter, and renderer. Full walkthrough (from
zero to a working language): [docs/language_walkthrough.md](./docs/language_walkthrough.md).

## Documentation

Start at the hub, then follow pointers — this README deliberately does **not**
restate facts the docs own (see the single-source map in
[docs/README.md](./docs/README.md)):

- [docs/README.md](./docs/README.md) — doc navigation, placement rules, single-source map
- [docs/engine_overview.md](./docs/engine_overview.md) — one-line walk of the pipeline; read before any subsystem change
- [docs/MODEL_INDEX.md](./docs/MODEL_INDEX.md) — knowledge unit → doc → impl → test jump table
- [docs/pipeline_stages.md](./docs/pipeline_stages.md) — stage contracts (data shapes, blocking semantics, channels)
- [docs/gaps/README.md](./docs/gaps/README.md) — known limitations / capability boundaries (per-component gap files)
- [docs/language_walkthrough.md](./docs/language_walkthrough.md) — build a language from zero (c4 worked example)
- [policy/release-checklist.md](./policy/release-checklist.md) — release SOP

## Project structure

| Directory | Role |
|-----------|------|
| `grammar/` | Language rules as data — `verilog/`, `c/`, `c4/`, `yaml/` TOML packs |
| `preprocessor/` | Macro expansion / reverse mapping |
| `lexer/` | Lexing: token-definition-driven scanning |
| `linter/` | Pre-parse, token-level lint (reverse parser, reuses the same TOML grammar) |
| `parser/` | Syntax: recursive descent + Pratt + rule selection + fragment-level incremental re-parse |
| `analyzer/` | Semantic analysis: scopes, symbols, types + dependency/unit graph |
| `transform/` | Semantic mapping + config-driven transformations |
| `renderer/` | Doc IR → formatted output (Wadler-Lindig) |
| `pipeline/` | Orchestration: stage sequencing (`run_pipeline_on_source`) + pass scheduling |
| `core/` | Engine skeleton: config registry, errors, plugin loading |

A language pack is a set of TOML files under `grammar/<lang>/` plus optional
plugin scripts — no engine code required to add or modify a language (see
[Language rules in TOML](#language-rules-in-toml) above).

## Verification

```bash
python -m pytest -m smoke                # fast regression layer (per-domain reps; selection/timing in tests/README.md)
python -m pytest tests/ -q                # unit tests (see tests/ for count)
python -m pytest tests/ -q -n auto        # concurrent full regression (pytest-xdist, ~3×)
python tests/e2e/run_all_tests.py           # pipeline E2E + fidelity (FAIL 0)
python tests/e2e/eval_lint_accuracy.py      # linter accuracy gate (recall 100%)
python tests/e2e/eval_check_accuracy.py     # analyzer rule accuracy gate (recall 100% / FP 0)
```

Tests are order-independent — each test restores global state via
`core/global_state` (see `tests/conftest.py`), so pytest-xdist workers behave
identically to a serial run.

Every CI step can also be rehearsed locally in one command —
`python tools/ci_rehearsal.py` (main regression + coverage, shuffled-order
smoke, every policy gate, pyright strict, edge corpus, fuzz smoke, CLI, and the
wheel-install smoke). It reports **PASS / FAIL / INCOMPLETE** and deliberately
refuses to call a gate green when it could not run it: a skipped gate is not a
passing gate.

CI ([.github/workflows/ci.yml](./.github/workflows/ci.yml)) runs the full suite
with a coverage gate, a wheel-install smoke test, pyright strict (no
unused/dead-code diagnostics), an edge-corpus gate, a fuzz-smoke job, and every
policy gate — the gate table, with what each one protects, is owned by
[policy/README.md](./policy/README.md). Matrix: Python 3.11/3.12/3.13 ×
Windows/Ubuntu. A docs-only change skips that matrix and runs the policy suite
alone ([.github/workflows/docs.yml](./.github/workflows/docs.yml)).

## Contributing

- Read [AGENTS.md](./AGENTS.md) first — project conventions and the hard
  constraints (language knowledge stays in `grammar/` data; config loading is
  fail-fast).
- Before touching a subsystem, check [docs/MODEL_INDEX.md](./docs/MODEL_INDEX.md)
  for the knowledge unit → doc → impl → test jump.
- Run the [verification gates](#verification) before submitting.
- Model-assisted contributions are welcome by design — the repo is set up so a
  contributor with a model can understand, modify, and verify the pipeline
  cheaply.

## Status

**Experimental — Alpha, not yet published to PyPI.** Facts are owned by single
sources and only linked here: version = `pyproject.toml` +
`core/__init__.py` (locked by `tests/engine/core/test_version.py`); progress,
scale and release state = [PROGRESS.md](./PROGRESS.md); change history and per-round
evidence = [CHANGELOG.md](./CHANGELOG.md); release steps = [policy/release-checklist.md](./policy/release-checklist.md).

Verilog support targets IEEE 1364-2005 (Verilog-2005), with the
synthesizable core in the main pack and simulation/library syntax in plugins
(gates, UDP, `specify`, `config`/`defparam`, nettypes). The pipeline is
validated against real open-source cores (PicoRV32, darkriscv, SERV, TV80,
UART, ice40/simcells cell libraries) plus differential checks against
sv-parser and Verible — real-core samples live in
[`tests/e2e/samples/real/`](./tests/e2e/samples/real/).

Built with Python 3.11+, zero runtime dependencies.

## Known limitations

Honest boundaries — these are structural or deliberate, not hidden bugs.
Summary:

- **Small-to-medium languages only.** The wall for C++-scale grammars is rule
  scale and semantic depth, not context-sensitivity; TOML config cannot shrink
  engineering volume. Implementing a well-chosen subset is the recommended
  path for large languages.
- **Not a behavioral verifier.** Checks well-formedness against your rules —
  no simulation, synthesis, or full-design elaboration; not a correctness
  prover. (Cross-module check infrastructure — module registry, connection
  expansion, signal graph, instance-tree driver penetration — exists in
  analyzer/checker.py::ProjectChecker.)
- **No SystemVerilog** (`interface`, `class`, `always_ff`, assertions,
  `package`, UVM are out of scope; core + plugin increments is a roadmap item).
  The boundary is explained rather than silent where the pack declares one: a
  SystemVerilog construct maps to a named diagnostic that says which standard it
  comes from and what the 2005 equivalent looks like (`unsupported-sv-construct`,
  declared per pack in `token.toml` — `logic` / `always_ff` / `always_comb` /
  `always_latch` today).
- **Elaboration is per-project, not full-design** — no elaboration-time
  generate semantics beyond the built-in branch evaluator, no numerical width
  propagation, no CDC.
- **No IDE / LSP wiring, interpreter-bound throughput.** Incremental
  **re-parsing** exists as a library API (single file, fragment-level, parse
  layer only; cross-file semantic invalidation is v0.2), not as a watcher/LSP.
  Measured numbers (per-file timings, fuzz throughput, benchmark consensus) are
  owned by [CHANGELOG.md](./CHANGELOG.md) round entries and the baseline files
  under `tools/baselines/`; reproduction commands are in `tests/README.md`.
- **Deep semantics live in plugin code, not TOML** — config drives syntax,
  rendering, and shallow semantics; genuinely new semantic capabilities are
  engine primitives / plugin scripts.

Full list (correctness boundaries, architecture boundaries, engineering
frictions, split by component into gap files): [docs/gaps/README.md](./docs/gaps/README.md).

## License

MIT — see [LICENSE](./LICENSE). Fork and adapt freely; private modifications allowed.

## Attribution

Maintainer: **biominescence** — project direction, architecture decisions,
release and maintenance.

Core implementation (grammar packages, engine modules, verification suites)
was carried out in collaboration with **deepseek-v4-flash** as an AI
co-author. See `tpc --credits` for the single-source attribution.

## README provenance

This README was written with model assistance. The descriptions of the
pipeline, its stages, and their extensibility are accurate as of the latest
revision, but if you find any statement that does not match the actual code,
please open an issue with a correction — precise documentation is preferred
over polished claims.

> Freshness is not tracked by a hand-maintained date: version is owned by
> `pyproject.toml`, current progress by [PROGRESS.md](./PROGRESS.md), and every
> behavioural change with its evidence by [CHANGELOG.md](./CHANGELOG.md).

[Design docs](./docs/) · [Known limitations](./docs/gaps/README.md)
