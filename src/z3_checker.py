import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict

import z3

from fol_parser import (
    BinaryOpNode,
    ComparisonNode,
    NumberNode,
    PredicateNode,
    QuantifierNode,
    UnaryOpNode,
    VarNode,
    parse_fol,
)


class UnsupportedZ3Error(Exception):
    pass


def make_z3_var(name: str, vtype: str):
    if vtype == "Int":
        return z3.Int(name)
    if vtype == "Real":
        return z3.Real(name)
    raise UnsupportedZ3Error(f"Variable type '{vtype}' is not supported by arithmetic Z3 axioms.")


def compile_predicate(name: str, args: list) -> Any:
    if name == "Integer":
        return z3.BoolVal(True)
    if name == "Natural":
        # NCTB convention: Natural numbers start at 1 (1, 2, 3, ...)
        return args[0] >= 1
    if name == "Even":
        return (args[0] % 2) == 0
    if name == "Odd":
        return (args[0] % 2) != 0
    if name == "Divides":
        return z3.And(args[0] != 0, (args[1] % args[0]) == 0)
    if name == "Prime":
        x = args[0]
        d = z3.FreshInt("d")
        return z3.And(x > 1, z3.ForAll([d], z3.Implies(z3.And(d > 1, d < x), (x % d) != 0)))
    if name == "Composite":
        x = args[0]
        d = z3.FreshInt("d")
        return z3.And(x > 1, z3.Exists([d], z3.And(d > 1, d < x, (x % d) == 0)))
    if name == "Coprime":
        a, b = args
        d = z3.FreshInt("d")
        return z3.ForAll([d], z3.Implies(z3.And(d > 1, (a % d) == 0, (b % d) == 0), z3.BoolVal(False)))
    if name == "Real":
        return z3.BoolVal(True)
    if name == "Positive":
        return args[0] > 0
    if name == "Negative":
        return args[0] < 0
    if name == "NonNegative":
        return args[0] >= 0
    if name == "PerfectSquare":
        x = args[0]
        k = z3.FreshInt("k") if z3.is_int(x) else z3.FreshReal("k")
        return z3.Exists([k], k * k == x)

    raise UnsupportedZ3Error(f"Predicate '{name}' has no Z3 axiom definition.")


def ast_to_z3(node: Any, env: Dict[str, Any], var_types: Dict[str, str]) -> Any:
    if isinstance(node, QuantifierNode):
        z3_var = make_z3_var(node.var, var_types[node.var])
        new_env = dict(env)
        new_env[node.var] = z3_var
        body = ast_to_z3(node.body, new_env, var_types)
        return z3.ForAll([z3_var], body) if node.quantifier == "∀" else z3.Exists([z3_var], body)

    if isinstance(node, UnaryOpNode):
        val = ast_to_z3(node.operand, env, var_types)
        if node.op == "¬":
            return z3.Not(val)
        if node.op == "-":
            return -val

    if isinstance(node, BinaryOpNode):
        left = ast_to_z3(node.left, env, var_types)
        right = ast_to_z3(node.right, env, var_types)
        if node.op == "∧":
            return z3.And(left, right)
        if node.op == "∨":
            return z3.Or(left, right)
        if node.op == "→":
            return z3.Implies(left, right)
        if node.op == "↔":
            return left == right
        if node.op == "+":
            return left + right
        if node.op == "-":
            return left - right
        if node.op == "*":
            return left * right
        if node.op == "%":
            return left % right

    if isinstance(node, ComparisonNode):
        left = ast_to_z3(node.left, env, var_types)
        right = ast_to_z3(node.right, env, var_types)
        ops = {
            "=": left == right,
            "≠": left != right,
            "<": left < right,
            ">": left > right,
            "≤": left <= right,
            "≥": left >= right,
        }
        res = ops[node.op]
        return z3.BoolVal(res) if isinstance(res, bool) else res

    if isinstance(node, PredicateNode):
        compiled_args = [ast_to_z3(arg, env, var_types) for arg in node.args]
        return compile_predicate(node.name, compiled_args)

    if isinstance(node, NumberNode):
        return node.value

    if isinstance(node, VarNode):
        return env[node.name]

    raise UnsupportedZ3Error(f"Unsupported AST node: {type(node).__name__}")


def check_item(item: dict, vocab: Dict[str, dict], timeout_ms: int) -> tuple:
    if not item.get("z3_checkable"):
        return "SKIPPED", "z3_checkable is false"

    parsed = parse_fol(item["fol_formula"], vocab)
    try:
        z3_formula = ast_to_z3(parsed.ast, {}, item["variable_types"])
    except UnsupportedZ3Error as exc:
        return "UNSUPPORTED", str(exc)

    solver = z3.Solver()
    solver.set("timeout", timeout_ms)
    solver.add(z3.Not(z3_formula))
    status = solver.check()

    if status == z3.unsat:
        return "VALID", "Proved true (no counterexample)"
    if status == z3.sat:
        return "COUNTEREXAMPLE", f"Counterexample found: {solver.model()}"
    return "UNKNOWN", f"Solver returned unknown (timeout={timeout_ms}ms)"


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify BanglaMathFOL formulas with Z3")
    parser.add_argument("input_jsonl", type=Path, help="Validated JSONL dataset file")
    parser.add_argument("--vocab", type=Path, default=Path("config/predicates.json"))
    parser.add_argument("--timeout", type=int, default=5000, help="Z3 timeout per item in ms")
    args = parser.parse_args()

    vocab = json.loads(args.vocab.read_text(encoding="utf-8"))
    counts = Counter()
    counterexamples = 0

    with args.input_jsonl.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            status, detail = check_item(item, vocab, args.timeout)
            counts[status] += 1
            if status == "COUNTEREXAMPLE":
                counterexamples += 1
                print(f"[BUG]  {item['id']}: {detail}")
                print(f"       FOL: {item['fol_formula']}")
            elif status != "SKIPPED":
                print(f"[{status:<11}] {item['id']}: {detail}")

    print("\nZ3 Summary:", dict(counts))
    sys.exit(1 if counterexamples > 0 else 0)


if __name__ == "__main__":
    main()