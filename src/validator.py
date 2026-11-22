import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple

ALLOWED_DOMAINS = {
    "number_theory",
    "algebra_inequalities",
    "set_theory_relations",
    "discrete_math_graphs",
    "basic_geometry",
}
ALLOWED_DIFFICULTIES = {"easy", "medium", "hard"}
ALLOWED_SOURCE_TYPES = {"author_written", "template_generated"}
ALLOWED_TRUTH_VALUES = {"true", "false", "undetermined"}
ALLOWED_SPLITS = {"dev", "test"}
ALLOWED_VAR_TYPES = {"Int", "Real", "Set", "Graph", "Vertex", "Point", "Line", "Shape", "Entity"}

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
    ("ARITH", r"[+\-*%]" ),
    ("LPAREN", r"\("),
    ("RPAREN", r"\)"),
    ("COMMA", r","),
    ("NUMBER", r"\d+(?:\.\d+)?"),
    ("IDENT", r"[A-Za-z][A-Za-z0-9_]*"),
    ("WS", r"\s+"),
]
TOKEN_REGEX = re.compile("|".join(f"(?P<{name}>{pattern})" for name, pattern in TOKEN_SPEC))
BANGLA_CHAR_RE = re.compile(r"[\u0980-\u09FF]")
BANGLA_DIGIT_RE = re.compile(r"[\u09E6-\u09EF]")


class ParseError(Exception):
    pass


def tokenize(formula: str) -> List[Tuple[str, str]]:
    if BANGLA_DIGIT_RE.search(formula):
        raise ParseError("FOL formula contains Bengali digits (০-৯); use ASCII digits (0-9).")

    tokens: List[Tuple[str, str]] = []
    pos = 0
    while pos < len(formula):
        match = TOKEN_REGEX.match(formula, pos)
        if not match:
            bad_char = formula[pos]
            raise ParseError(f"Illegal character '{bad_char}' at position {pos} in formula.")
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
        if idx < len(self.tokens):
            return self.tokens[idx]
        return ("EOF", "")

    def consume(self, expected_kind: str = None) -> Tuple[str, str]:
        tok = self.peek()
        if expected_kind and tok[0] != expected_kind:
            raise ParseError(f"Expected {expected_kind}, got {tok[0]} ('{tok[1]}').")
        self.pos += 1
        return tok

    def parse(self) -> None:
        if not self.tokens:
            raise ParseError("Formula is empty.")
        self.parse_bicond(set(), 0)
        if self.peek()[0] != "EOF":
            tok = self.peek()
            raise ParseError(f"Unexpected trailing token '{tok[1]}'.")

    def parse_bicond(self, bound_vars: Set[str], q_depth: int) -> None:
        self.parse_impl(bound_vars, q_depth)
        while self.peek()[0] == "IFF":
            self.consume("IFF")
            self.phenomena.add("biconditional")
            self.parse_impl(bound_vars, q_depth)

    def parse_impl(self, bound_vars: Set[str], q_depth: int) -> None:
        self.parse_disj(bound_vars, q_depth)
        if self.peek()[0] == "IMP":
            self.consume("IMP")
            self.phenomena.add("implication")
            self.parse_impl(bound_vars, q_depth)

    def parse_disj(self, bound_vars: Set[str], q_depth: int) -> None:
        self.parse_conj(bound_vars, q_depth)
        while self.peek()[0] == "OR":
            self.consume("OR")
            self.phenomena.add("disjunction")
            self.parse_conj(bound_vars, q_depth)

    def parse_conj(self, bound_vars: Set[str], q_depth: int) -> None:
        self.parse_unary(bound_vars, q_depth)
        while self.peek()[0] == "AND":
            self.consume("AND")
            self.phenomena.add("conjunction")
            self.parse_unary(bound_vars, q_depth)

    def parse_unary(self, bound_vars: Set[str], q_depth: int) -> None:
        kind, val = self.peek()
        if kind == "NOT":
            self.consume("NOT")
            self.phenomena.add("negation")
            self.parse_unary(bound_vars, q_depth)
        elif kind == "QUANT":
            self.consume("QUANT")
            self.phenomena.add("universal_quantifier" if val == "∀" else "existential_quantifier")
            if q_depth >= 1:
                self.phenomena.add("nested_quantifier")
            _, var_name = self.consume("IDENT")
            self.declared_vars.add(var_name)
            self.parse_unary(bound_vars | {var_name}, q_depth + 1)
        else:
            self.parse_primary(bound_vars, q_depth)

    def parse_primary(self, bound_vars: Set[str], q_depth: int) -> None:
        if self.peek()[0] == "LPAREN":
            # Backtrack if '(' starts an arithmetic term like '(x + 1) > 2'
            saved = (
                self.pos,
                self.phenomena.copy(),
                self.used_predicates.copy(),
                self.declared_vars.copy(),
                self.free_vars.copy(),
            )
            try:
                self.consume("LPAREN")
                self.parse_bicond(bound_vars, q_depth)
                self.consume("RPAREN")
                if self.peek()[1] not in (COMP_OPS | ARITH_OPS):
                    return
            except ParseError:
                pass
            (
                self.pos,
                self.phenomena,
                self.used_predicates,
                self.declared_vars,
                self.free_vars,
            ) = saved

        self.parse_atom(bound_vars)

    def parse_atom(self, bound_vars: Set[str]) -> None:
        if self.peek()[0] == "IDENT" and self.peek(1)[0] == "LPAREN":
            _, pred_name = self.consume("IDENT")
            if pred_name not in self.vocab:
                raise ParseError(f"Unknown predicate '{pred_name}' (add it to config/predicates.json first).")
            self.consume("LPAREN")
            arg_count = 0
            if self.peek()[0] != "RPAREN":
                self.parse_term(bound_vars)
                arg_count = 1
                while self.peek()[0] == "COMMA":
                    self.consume("COMMA")
                    self.parse_term(bound_vars)
                    arg_count += 1
            self.consume("RPAREN")
            expected_arity = self.vocab[pred_name]["arity"]
            if arg_count != expected_arity:
                raise ParseError(
                    f"Predicate '{pred_name}' expects {expected_arity} argument(s), got {arg_count}."
                )
            self.used_predicates.add(pred_name)
        else:
            self.parse_term(bound_vars)
            self.consume("COMP")
            self.phenomena.add("comparison")
            self.parse_term(bound_vars)

    def parse_term(self, bound_vars: Set[str]) -> None:
        self.parse_term_mul(bound_vars)
        while self.peek()[1] in {"+", "-"}:
            self.consume("ARITH")
            self.phenomena.add("arithmetic")
            self.parse_term_mul(bound_vars)

    def parse_term_mul(self, bound_vars: Set[str]) -> None:
        self.parse_term_unary(bound_vars)
        while self.peek()[1] in {"*", "%"}:
            self.consume("ARITH")
            self.phenomena.add("arithmetic")
            self.parse_term_unary(bound_vars)

    def parse_term_unary(self, bound_vars: Set[str]) -> None:
        if self.peek()[1] == "-":
            self.consume("ARITH")
            self.phenomena.add("arithmetic")
        self.parse_term_primary(bound_vars)

    def parse_term_primary(self, bound_vars: Set[str]) -> None:
        kind, val = self.peek()
        if kind == "LPAREN":
            self.consume("LPAREN")
            self.parse_term(bound_vars)
            self.consume("RPAREN")
        elif kind == "NUMBER":
            self.consume("NUMBER")
        elif kind == "IDENT":
            self.consume("IDENT")
            if val not in bound_vars:
                self.free_vars.add(val)
        else:
            raise ParseError(f"Expected term, got {kind} ('{val}').")


def validate_item(item: dict, vocab: Dict[str, dict]) -> Tuple[List[str], dict]:
    errors: List[str] = []
    required_fields = [
        "id",
        "split",
        "bangla_statement",
        "fol_formula",
        "variable_types",
        "domain",
        "difficulty",
        "math_truth_value",
        "source_type",
        "template_id",
        "z3_checkable",
    ]

    for field in required_fields:
        if field not in item:
            errors.append(f"Missing required field '{field}'.")

    if errors:
        return errors, item

    if item["split"] not in ALLOWED_SPLITS:
        errors.append(f"Invalid split '{item['split']}'.")
    if item["domain"] not in ALLOWED_DOMAINS:
        errors.append(f"Invalid domain '{item['domain']}'.")
    if item["difficulty"] not in ALLOWED_DIFFICULTIES:
        errors.append(f"Invalid difficulty '{item['difficulty']}'.")
    if item["math_truth_value"] not in ALLOWED_TRUTH_VALUES:
        errors.append(f"Invalid math_truth_value '{item['math_truth_value']}'.")
    if item["source_type"] not in ALLOWED_SOURCE_TYPES:
        errors.append(f"Invalid source_type '{item['source_type']}'.")
    if item["source_type"] == "template_generated" and not item["template_id"]:
        errors.append("template_generated item must have a non-null 'template_id'.")
    if not isinstance(item["z3_checkable"], bool):
        errors.append("'z3_checkable' must be true or false.")

    bn_text = str(item["bangla_statement"]).strip()
    if not bn_text or not BANGLA_CHAR_RE.search(bn_text):
        errors.append("'bangla_statement' must be non-empty and contain Bengali script.")

    var_types = item["variable_types"]
    if not isinstance(var_types, dict):
        errors.append("'variable_types' must be a JSON object.")
        return errors, item

    for var, vtype in var_types.items():
        if vtype not in ALLOWED_VAR_TYPES:
            errors.append(f"Invalid type '{vtype}' for variable '{var}'.")

    # Parse FOL formula
    enriched = dict(item)
    try:
        tokens = tokenize(item["fol_formula"])
        parser = FOLParser(tokens, vocab)
        parser.parse()

        if parser.free_vars:
            errors.append(f"Unbound (free) variable(s) found: {sorted(parser.free_vars)}.")

        missing_types = parser.declared_vars - set(var_types.keys())
        extra_types = set(var_types.keys()) - parser.declared_vars
        if missing_types:
            errors.append(f"Variables missing from 'variable_types': {sorted(missing_types)}.")
        if extra_types:
            errors.append(f"Unused variables listed in 'variable_types': {sorted(extra_types)}.")

        enriched["predicates"] = sorted(parser.used_predicates)
        enriched["phenomena"] = sorted(parser.phenomena)
    except ParseError as exc:
        errors.append(f"FOL syntax error: {exc}")

    return errors, enriched


def main() -> None:
    arg_parser = argparse.ArgumentParser(description="BanglaMathFOL dataset validator & enricher")
    arg_parser.add_argument("input_file", type=Path, help="Path to JSONL dataset file")
    arg_parser.add_argument(
        "--vocab",
        type=Path,
        default=Path("config/predicates.json"),
        help="Path to predicates.json",
    )
    arg_parser.add_argument(
        "--enrich",
        type=Path,
        default=None,
        help="Optional output JSONL path with auto-populated predicates & phenomena",
    )
    args = arg_parser.parse_args()

    vocab = json.loads(args.vocab.read_text(encoding="utf-8"))

    seen_ids: Set[str] = set()
    seen_statements: Set[str] = set()
    seen_formulas: Set[str] = set()

    total = 0
    failed = 0
    enriched_rows: List[dict] = []

    with args.input_file.open("r", encoding="utf-8") as f:
        for line_num, raw_line in enumerate(f, start=1):
            line = raw_line.strip()
            if not line:
                continue
            total += 1
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                print(f"[Line {line_num}] JSON parse error: {exc}")
                failed += 1
                continue

            errors, enriched = validate_item(item, vocab)

            item_id = item.get("id", f"line-{line_num}")
            norm_bn = re.sub(r"\s+", " ", str(item.get("bangla_statement", "")).strip())
            norm_fol = re.sub(r"\s+", "", str(item.get("fol_formula", "")))

            if item_id in seen_ids:
                errors.append(f"Duplicate id '{item_id}'.")
            if norm_bn in seen_statements:
                errors.append("Duplicate bangla_statement detected.")
            if norm_fol in seen_formulas:
                errors.append("Duplicate fol_formula detected.")

            seen_ids.add(item_id)
            seen_statements.add(norm_bn)
            seen_formulas.add(norm_fol)

            if errors:
                failed += 1
                print(f"[FAIL] {item_id} (Line {line_num}):")
                for err in errors:
                    print(f"       - {err}")
            else:
                enriched_rows.append(enriched)

    print(f"\nValidation summary: {total - failed}/{total} passed, {failed} failed.")

    if args.enrich and failed == 0:
        args.enrich.parent.mkdir(parents=True, exist_ok=True)
        with args.enrich.open("w", encoding="utf-8") as out:
            for row in enriched_rows:
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"Enriched dataset written to: {args.enrich}")
    elif args.enrich and failed > 0:
        print("Fix validation errors before writing enriched output.")

    sys.exit(1 if failed > 0 else 0)


if __name__ == "__main__":
    main()