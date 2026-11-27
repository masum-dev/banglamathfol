import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Set, Tuple

from fol_parser import ParseError, parse_fol

ALLOWED_DOMAINS = {
    "number_theory",
    "algebra_inequalities",
    "set_theory_relations",
    "discrete_math_graphs",
    "basic_geometry",
}
ALLOWED_DIFFICULTIES = {"easy", "medium", "hard"}
ALLOWED_SOURCE_TYPES = {"author_written", "template_generated"}
ALLOWED_SPLITS = {"dev", "test"}
ALLOWED_REVIEW_STATUS = {"pending", "approved", "needs_fix"}
ALLOWED_VAR_TYPES = {"Int", "Real", "Set", "Graph", "Vertex", "Point", "Line", "Shape", "Entity"}

BANGLA_CHAR_RE = re.compile(r"[\u0980-\u09FF]")


def parse_var_types(raw) -> Dict[str, str]:
    if isinstance(raw, dict):
        return raw
    raw_str = str(raw or "").strip()
    if not raw_str:
        return {}
    if raw_str.startswith("{"):
        return json.loads(raw_str)
    result: Dict[str, str] = {}
    for pair in raw_str.split(","):
        pair = pair.strip()
        if not pair:
            continue
        if ":" not in pair:
            raise ValueError(f"Invalid variable_types entry '{pair}' (expected 'var:Type').")
        var, vtype = [p.strip() for p in pair.split(":", 1)]
        result[var] = vtype
    return result


def parse_bool(raw) -> bool:
    if isinstance(raw, bool):
        return raw
    val = str(raw or "").strip().lower()
    if val in {"true", "1", "yes"}:
        return True
    if val in {"false", "0", "no"}:
        return False
    raise ValueError(f"Invalid boolean '{raw}' (expected TRUE/FALSE).")


def load_rows(input_path: Path) -> List[Tuple[int, dict]]:
    rows: List[Tuple[int, dict]] = []
    suffix = input_path.suffix.lower()
    if suffix == ".csv":
        with input_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for idx, row in enumerate(reader, start=2):
                if not any(str(v or "").strip() for v in row.values()):
                    continue
                rows.append((idx, row))
    elif suffix == ".jsonl":
        with input_path.open("r", encoding="utf-8") as f:
            for idx, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                rows.append((idx, json.loads(line)))
    else:
        raise ValueError(f"Unsupported input format '{suffix}'. Use .csv or .jsonl.")
    return rows


def validate_item(raw_item: dict, vocab: Dict[str, dict]) -> Tuple[List[str], dict]:
    errors: List[str] = []
    item_id = str(raw_item.get("id", "")).strip()
    bn_text = str(raw_item.get("bangla_statement", "")).strip()
    fol_formula = str(raw_item.get("fol_formula", "")).strip()
    domain = str(raw_item.get("domain", "")).strip()
    difficulty = str(raw_item.get("difficulty", "")).strip()
    source_type = str(raw_item.get("source_type") or "author_written").strip()
    template_id = raw_item.get("template_id") or None
    split = str(raw_item.get("split") or "test").strip()
    review_status = str(raw_item.get("review_status") or "pending").strip()

    if not item_id:
        errors.append("Missing 'id'.")
    if not bn_text or not BANGLA_CHAR_RE.search(bn_text):
        errors.append("'bangla_statement' must be non-empty and contain Bengali script.")
    if not fol_formula:
        errors.append("Missing 'fol_formula'.")
    if domain not in ALLOWED_DOMAINS:
        errors.append(f"Invalid domain '{domain}'.")
    if difficulty not in ALLOWED_DIFFICULTIES:
        errors.append(f"Invalid difficulty '{difficulty}'.")
    if source_type not in ALLOWED_SOURCE_TYPES:
        errors.append(f"Invalid source_type '{source_type}'.")
    if source_type == "template_generated" and not template_id:
        errors.append("template_generated item requires 'template_id'.")
    if split not in ALLOWED_SPLITS:
        errors.append(f"Invalid split '{split}'.")
    if review_status not in ALLOWED_REVIEW_STATUS:
        errors.append(f"Invalid review_status '{review_status}'.")

    try:
        z3_checkable = parse_bool(raw_item.get("z3_checkable", False))
    except ValueError as exc:
        errors.append(str(exc))
        z3_checkable = False

    try:
        var_types = parse_var_types(raw_item.get("variable_types", ""))
    except ValueError as exc:
        errors.append(str(exc))
        var_types = {}

    for var, vtype in var_types.items():
        if vtype not in ALLOWED_VAR_TYPES:
            errors.append(f"Invalid type '{vtype}' for variable '{var}'.")

    predicates: List[str] = []
    phenomena: List[str] = []

    if fol_formula:
        try:
            res = parse_fol(fol_formula, vocab)
            if res.free_vars:
                errors.append(f"Unbound (free) variable(s): {sorted(res.free_vars)}.")
            missing_types = res.declared_vars - set(var_types.keys())
            extra_types = set(var_types.keys()) - res.declared_vars
            if missing_types:
                errors.append(f"Missing in 'variable_types': {sorted(missing_types)}.")
            if extra_types:
                errors.append(f"Unused in 'variable_types': {sorted(extra_types)}.")
            predicates = sorted(res.used_predicates)
            phenomena = sorted(res.phenomena)
        except ParseError as exc:
            errors.append(f"FOL syntax error: {exc}")

    enriched = {
        "id": item_id,
        "split": split,
        "bangla_statement": bn_text,
        "fol_formula": fol_formula,
        "variable_types": var_types,
        "domain": domain,
        "difficulty": difficulty,
        "phenomena": phenomena,
        "predicates": predicates,
        "source_type": source_type,
        "template_id": template_id,
        "z3_checkable": z3_checkable,
        "review_meta": {
            "author": str(raw_item.get("author", "")).strip() or None,
            "reviewer": str(raw_item.get("reviewer", "")).strip() or None,
            "status": review_status,
            "notes": str(raw_item.get("review_notes", "")).strip() or None,
        },
    }
    return errors, enriched


def main() -> None:
    parser = argparse.ArgumentParser(description="BanglaMathFOL validator (CSV & JSONL)")
    parser.add_argument("input_file", type=Path, help="Google Sheet CSV or JSONL file")
    parser.add_argument("--vocab", type=Path, default=Path("config/predicates.json"))
    parser.add_argument("--out", type=Path, default=None, help="Output enriched JSONL path")
    parser.add_argument("--approved-only", action="store_true", help="Export only approved rows")
    args = parser.parse_args()

    vocab = json.loads(args.vocab.read_text(encoding="utf-8"))
    rows = load_rows(args.input_file)

    seen_ids: Set[str] = set()
    seen_bn: Set[str] = set()
    seen_fol: Set[str] = set()

    failed = 0
    valid_rows: List[dict] = []

    for line_num, raw_item in rows:
        errors, enriched = validate_item(raw_item, vocab)
        item_id = enriched["id"] or f"row-{line_num}"
        norm_bn = re.sub(r"\s+", " ", enriched["bangla_statement"])
        norm_fol = re.sub(r"\s+", "", enriched["fol_formula"])

        if item_id in seen_ids:
            errors.append(f"Duplicate id '{item_id}'.")
        if norm_bn and norm_bn in seen_bn:
            errors.append("Duplicate bangla_statement.")
        if norm_fol and norm_fol in seen_fol:
            errors.append("Duplicate fol_formula.")

        seen_ids.add(item_id)
        seen_bn.add(norm_bn)
        seen_fol.add(norm_fol)

        if errors:
            failed += 1
            print(f"[FAIL] {item_id} (Line {line_num}):")
            for err in errors:
                print(f"       - {err}")
        else:
            valid_rows.append(enriched)

    print(f"\nValidation summary: {len(valid_rows)}/{len(rows)} passed, {failed} failed.")
    if valid_rows:
        print("By domain:    ", dict(Counter(r["domain"] for r in valid_rows)))
        print("By difficulty:", dict(Counter(r["difficulty"] for r in valid_rows)))
        print("By status:    ", dict(Counter(r["review_meta"]["status"] for r in valid_rows)))

    if args.out and failed == 0:
        export_rows = (
            [r for r in valid_rows if r["review_meta"]["status"] == "approved"]
            if args.approved_only
            else valid_rows
        )
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", encoding="utf-8") as out:
            for row in export_rows:
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"Exported {len(export_rows)} rows to: {args.out}")
    elif args.out and failed > 0:
        print("Fix validation errors before exporting.")

    sys.exit(1 if failed > 0 else 0)


if __name__ == "__main__":
    main()