"""Import guard: strategy modules must stay pure.

A strategy that can reach the network or the executor is not a strategy, it is
a bot. This test fails if any module under `bybit_ai_exec.strategy` imports a
transport, a client, or a socket library.

Ported in spirit from aungmyat1/simple-smc-ag-trading-bot tests/test_ast_guard.py.
"""
import ast
from pathlib import Path

STRATEGY_DIR = Path(__file__).resolve().parents[1] / "src" / "bybit_ai_exec" / "strategy"

FORBIDDEN_MODULES = {
    "socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx",
    "aiohttp", "websockets", "websocket", "asyncio",
}
FORBIDDEN_LOCAL = {"transport", "workflow", "cli", "journal"}


def _strategy_files():
    return sorted(STRATEGY_DIR.glob("*.py"))


def test_strategy_package_has_modules():
    assert _strategy_files(), "no strategy modules found"


def test_strategy_modules_import_no_network_or_executor():
    offenders = []
    for path in _strategy_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for name in names:
                root = name.split(".")[0]
                if root in FORBIDDEN_MODULES:
                    offenders.append(f"{path.name}: imports {name}")
                if root in FORBIDDEN_LOCAL:
                    offenders.append(f"{path.name}: imports {name}")
    assert not offenders, "strategy modules must stay pure:\n" + "\n".join(offenders)


def test_strategy_modules_do_not_read_the_clock():
    """A strategy takes time as an argument; it never asks for it."""
    offenders = []
    for path in _strategy_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in ("now", "utcnow", "today", "time"):
                    offenders.append(f"{path.name}: calls .{node.func.attr}()")
    assert not offenders, "strategy modules must not read the clock:\n" + "\n".join(offenders)
