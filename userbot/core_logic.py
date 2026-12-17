"""Pure logic with no Telegram dependency, so it can be unit-tested safely."""
from __future__ import annotations

import ast
import hashlib
import operator
from pathlib import Path


def get_version() -> str:
    """Read the VERSION file at the project root (next to run.py)."""
    try:
        return (Path(__file__).resolve().parent.parent / "VERSION").read_text().strip()
    except OSError:
        return "unknown"


def is_authorized(*, outgoing: bool, sender_id: int | None, sudo_ids: set[int]) -> bool:
    """Commands may come from the ALT account itself (outgoing)
    or from a sudo account (Dc's MAIN account). Everyone else is ignored."""
    if outgoing:
        return True
    return sender_id is not None and sender_id in sudo_ids


def love_percent(name_a: str, name_b: str) -> int:
    """Dc + Sarah is always 100%. Other pairs get a stable fun number."""
    pair = {name_a.strip().lower(), name_b.strip().lower()}
    if pair == {"dc", "sarah"} or pair == {"debjyoti", "sarah"}:
        return 100
    digest = hashlib.sha256("💖".join(sorted(pair)).encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % 101


# --- Safe calculator: parses maths with ast, never uses eval() -------------
_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def safe_calc(expression: str) -> float:
    """Evaluate + - * / // % ** and parentheses only. Raises ValueError."""
    if len(expression) > 200:
        raise ValueError("expression too long")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError("invalid expression") from exc
    return _eval_node(tree.body)


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        raise ValueError("only numbers are allowed")
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval_node(node.left), _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 12 or abs(left) > 10_000):
            raise ValueError("power too large")
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise ValueError("division by zero")
        result = _OPS[type(node.op)](left, right)
        if abs(result) > 1e15:
            raise ValueError("result too large")
        return float(result)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return float(_OPS[type(node.op)](_eval_node(node.operand)))
    # Names, calls, attributes, subscripts etc. are all rejected here.
    raise ValueError("only numbers and + - * / // % ** ( ) are allowed")
