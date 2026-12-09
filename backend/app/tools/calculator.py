import ast
import operator
import re


SAFE_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
}


def _evaluate(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in SAFE_OPERATORS:
        left = _evaluate(node.left)
        right = _evaluate(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 10:
            raise ValueError("Exponent is too large")
        return SAFE_OPERATORS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in SAFE_OPERATORS:
        return SAFE_OPERATORS[type(node.op)](_evaluate(node.operand))
    raise ValueError("Unsupported expression")


def calculate_expression(message: str):
    lowered = message.lower()
    if "calculate" in lowered:
        candidate = message.lower().split("calculate", 1)[1]
    elif "what is" in lowered:
        candidate = message.lower().split("what is", 1)[1]
    else:
        candidate = message
    expression = re.search(r"[0-9\s()+\-*/.^]+", candidate)
    if expression is None:
        return "No valid calculation was found."
    raw_expression = expression.group(0).strip().rstrip("?").strip()
    if not raw_expression:
        return "No valid calculation was found."
    try:
        parsed = ast.parse(raw_expression.replace("^", "**"), mode="eval")
        value = _evaluate(parsed.body)
        if not isinstance(value, (int, float)):
            raise ValueError("Invalid result")
        return value
    except (ValueError, SyntaxError, ZeroDivisionError) as exc:
        return f"Calculation could not be completed: {exc}"
