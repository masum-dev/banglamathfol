import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set, Tuple

COMP_OPS = {"=", "≠", "<", ">", "≤", "≥"}
ARITH_OPS = {"+", "-", "*", "%"}

TOKEN_SPEC = [
    ("QUANT", r"[∀∃]"),
    ("NOT", r"¬"),
    ("AND", r"∧"),
    ("OR", r"∨"),
    ("IMP", r"→"),
    ("IFF", r"↔"),
    ("COMP", r"[=≠<>≤≥]"),
    ("ARITH", r"[+\-*%]"),
    ("LPAREN", r"\("),
    ("RPAREN", r"\)"),
    ("COMMA", r","),
    ("NUMBER", r"\d+(?:\.\d+)?"),
    ("IDENT", r"[A-Za-z][A-Za-z0-9_]*"),
    ("WS", r"\s+"),
]
TOKEN_REGEX = re.compile("|".join(f"(?P<{name}>{pattern})" for name, pattern in TOKEN_SPEC))
BANGLA_DIGIT_RE = re.compile(r"[\u09E6-\u09EF]")


class ParseError(Exception):
    pass


@dataclass
class QuantifierNode:
    quantifier: str
    var: str
    body: Any


@dataclass
class UnaryOpNode:
    op: str
    operand: Any


@dataclass
class BinaryOpNode:
    op: str
    left: Any
    right: Any


@dataclass
class ComparisonNode:
    op: str
    left: Any
    right: Any


@dataclass
class PredicateNode:
    name: str
    args: List[Any]


@dataclass
class NumberNode:
    raw: str
    value: Any


@dataclass
class VarNode:
    name: str


@dataclass
class ParseResult:
    ast: Any
    used_predicates: Set[str]
    phenomena: Set[str]
    declared_vars: Set[str]
    free_vars: Set[str]


def tokenize(formula: str) -> List[Tuple[str, str]]:
    if BANGLA_DIGIT_RE.search(formula):
        raise ParseError("FOL formula contains Bengali digits (০-৯); use ASCII digits (0-9).")

    tokens: List[Tuple[str, str]] = []
    pos = 0
    while pos < len(formula):
        match = TOKEN_REGEX.match(formula, pos)
        if not match:
            raise ParseError(f"Illegal character '{formula[pos]}' at position {pos}.")
        kind = match.lastgroup
        value = match.group()
        if kind != "WS":
            tokens.append((kind, value))
        pos = match.end()
    return tokens


class FOLParser:
    def __init__(self, tokens: List[Tuple[str, str]], vocab: Dict[str, dict]):
        self.tokens = tokens
        self.vocab = vocab
        self.pos = 0
        self.phenomena: Set[str] = set()
        self.used_predicates: Set[str] = set()
        self.declared_vars: Set[str] = set()
        self.free_vars: Set[str] = set()

    def peek(self, offset: int = 0) -> Tuple[str, str]:
        idx = self.pos + offset
        return self.tokens[idx] if idx < len(self.tokens) else ("EOF", "")

    def consume(self, expected_kind: Optional[str] = None) -> Tuple[str, str]:
        tok = self.peek()
        if expected_kind and tok[0] != expected_kind:
            raise ParseError(f"Expected {expected_kind}, got {tok[0]} ('{tok[1]}').")
        self.pos += 1
        return tok

    def parse(self) -> ParseResult:
        if not self.tokens:
            raise ParseError("Formula is empty.")
        ast = self.parse_bicond(set(), 0)
        if self.peek()[0] != "EOF":
            raise ParseError(f"Unexpected trailing token '{self.peek()[1]}'.")
        return ParseResult(
            ast=ast,
            used_predicates=self.used_predicates,
            phenomena=self.phenomena,
            declared_vars=self.declared_vars,
            free_vars=self.free_vars,
        )

    def parse_bicond(self, bound_vars: Set[str], q_depth: int) -> Any:
        node = self.parse_impl(bound_vars, q_depth)
        while self.peek()[0] == "IFF":
            self.consume("IFF")
            self.phenomena.add("biconditional")
            right = self.parse_impl(bound_vars, q_depth)
            node = BinaryOpNode("↔", node, right)
        return node

    def parse_impl(self, bound_vars: Set[str], q_depth: int) -> Any:
        node = self.parse_disj(bound_vars, q_depth)
        if self.peek()[0] == "IMP":
            self.consume("IMP")
            self.phenomena.add("implication")
            right = self.parse_impl(bound_vars, q_depth)
            node = BinaryOpNode("→", node, right)
        return node

    def parse_disj(self, bound_vars: Set[str], q_depth: int) -> Any:
        node = self.parse_conj(bound_vars, q_depth)
        while self.peek()[0] == "OR":
            self.consume("OR")
            self.phenomena.add("disjunction")
            right = self.parse_conj(bound_vars, q_depth)
            node = BinaryOpNode("∨", node, right)
        return node

    def parse_conj(self, bound_vars: Set[str], q_depth: int) -> Any:
        node = self.parse_unary(bound_vars, q_depth)
        while self.peek()[0] == "AND":
            self.consume("AND")
            self.phenomena.add("conjunction")
            right = self.parse_unary(bound_vars, q_depth)
            node = BinaryOpNode("∧", node, right)
        return node

    def parse_unary(self, bound_vars: Set[str], q_depth: int) -> Any:
        kind, val = self.peek()
        if kind == "NOT":
            self.consume("NOT")
            self.phenomena.add("negation")
            return UnaryOpNode("¬", self.parse_unary(bound_vars, q_depth))
        if kind == "QUANT":
            self.consume("QUANT")
            self.phenomena.add("universal_quantifier" if val == "∀" else "existential_quantifier")
            if q_depth >= 1:
                self.phenomena.add("nested_quantifier")
            _, var_name = self.consume("IDENT")
            self.declared_vars.add(var_name)
            body = self.parse_unary(bound_vars | {var_name}, q_depth + 1)
            return QuantifierNode(val, var_name, body)
        return self.parse_primary(bound_vars, q_depth)

    def parse_primary(self, bound_vars: Set[str], q_depth: int) -> Any:
        if self.peek()[0] == "LPAREN":
            saved = (
                self.pos,
                self.phenomena.copy(),
                self.used_predicates.copy(),
                self.declared_vars.copy(),
                self.free_vars.copy(),
            )
            try:
                self.consume("LPAREN")
                node = self.parse_bicond(bound_vars, q_depth)
                self.consume("RPAREN")
                if self.peek()[1] not in (COMP_OPS | ARITH_OPS):
                    return node
            except ParseError:
                pass
            (
                self.pos,
                self.phenomena,
                self.used_predicates,
                self.declared_vars,
                self.free_vars,
            ) = saved
        return self.parse_atom(bound_vars)

    def parse_atom(self, bound_vars: Set[str]) -> Any:
        if self.peek()[0] == "IDENT" and self.peek(1)[0] == "LPAREN":
            _, pred_name = self.consume("IDENT")
            if pred_name not in self.vocab:
                raise ParseError(f"Unknown predicate '{pred_name}' (add to config/predicates.json first).")
            self.consume("LPAREN")
            args: List[Any] = []
            if self.peek()[0] != "RPAREN":
                args.append(self.parse_term(bound_vars))
                while self.peek()[0] == "COMMA":
                    self.consume("COMMA")
                    args.append(self.parse_term(bound_vars))
            self.consume("RPAREN")
            expected_arity = self.vocab[pred_name]["arity"]
            if len(args) != expected_arity:
                raise ParseError(f"Predicate '{pred_name}' expects {expected_arity} arg(s), got {len(args)}.")
            self.used_predicates.add(pred_name)
            return PredicateNode(pred_name, args)

        left = self.parse_term(bound_vars)
        _, comp_op = self.consume("COMP")
        self.phenomena.add("comparison")
        right = self.parse_term(bound_vars)
        return ComparisonNode(comp_op, left, right)

    def parse_term(self, bound_vars: Set[str]) -> Any:
        node = self.parse_term_mul(bound_vars)
        while self.peek()[1] in {"+", "-"}:
            _, op = self.consume("ARITH")
            self.phenomena.add("arithmetic")
            node = BinaryOpNode(op, node, self.parse_term_mul(bound_vars))
        return node

    def parse_term_mul(self, bound_vars: Set[str]) -> Any:
        node = self.parse_term_unary(bound_vars)
        while self.peek()[1] in {"*", "%"}:
            _, op = self.consume("ARITH")
            self.phenomena.add("arithmetic")
            node = BinaryOpNode(op, node, self.parse_term_unary(bound_vars))
        return node

    def parse_term_unary(self, bound_vars: Set[str]) -> Any:
        if self.peek()[1] == "-":
            self.consume("ARITH")
            self.phenomena.add("arithmetic")
            return UnaryOpNode("-", self.parse_term_primary(bound_vars))
        return self.parse_term_primary(bound_vars)

    def parse_term_primary(self, bound_vars: Set[str]) -> Any:
        kind, val = self.peek()
        if kind == "LPAREN":
            self.consume("LPAREN")
            node = self.parse_term(bound_vars)
            self.consume("RPAREN")
            return node
        if kind == "NUMBER":
            self.consume("NUMBER")
            num_val = float(val) if "." in val else int(val)
            return NumberNode(val, num_val)
        if kind == "IDENT":
            self.consume("IDENT")
            if val not in bound_vars:
                self.free_vars.add(val)
            return VarNode(val)
        raise ParseError(f"Expected term, got {kind} ('{val}').")


def parse_fol(formula: str, vocab: Dict[str, dict]) -> ParseResult:
    return FOLParser(tokenize(formula), vocab).parse()