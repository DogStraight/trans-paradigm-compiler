"""hints.py — 语言包声明的「超出本包范围构造」提示表（token 文本 → 提示）。

语言数据全在 grammar：包清单 `[diagnostics] unsupported_sv = { file, section }` 指到
`token.toml` 的 `[unsupported_sv]` 段。引擎只做「首个显著 token 文本查表」，
不认识任何具体关键字（AGENTS.md 硬约束：语言知识不进代码）。

未声明 ⇒ 空表（该语言包不启用提示，零开销）；段损坏/非字符串 ⇒ fail-fast。
Doc: docs/gaps/gap-language-pack-scope.md（2005 范围）；TODO.md §3.1
"""

import os

from core.config_registry import ConfigRegistry
from core.errors import ConfigError

_HINTS_KEY = "diagnostics.unsupported_sv"


def load_token_hints(rules_dir: str) -> dict[str, str]:
    """读取本包的「超出范围构造」提示表；未声明 → {}。

    fail-fast：段不是表、键/值不是字符串——否则提示会静默消失，
    用户又回到泛化诊断且没人发现。
    """
    resolved = ConfigRegistry.resolve(
        rules_dir, plugins_dir=os.path.join(rules_dir, "plugins")
    )
    raw = resolved.get(_HINTS_KEY, {}) or {}
    if not isinstance(raw, dict):
        raise ConfigError(
            f"[{_HINTS_KEY}] 必须声明为表（token 文本 = 提示），实际是 {type(raw).__name__}"
        )
    hints: dict[str, str] = {}
    for token_text, hint in raw.items():
        if not isinstance(token_text, str) or not isinstance(hint, str):
            raise ConfigError(
                f"[{_HINTS_KEY}] 的键与值都必须是字符串，实际 {token_text!r} = {hint!r}"
            )
        hints[token_text] = hint
    return hints
