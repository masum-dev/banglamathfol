import argparse
import json
import sys
from pathlib import Path
from typing import List

from validator import validate_item

BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def to_bn_digits(value) -> str:
    return str(value).translate(BN_DIGITS)


def expand_templates(templates: List[dict], vocab: dict, start_num: int) -> List[dict]:
    generated: List[dict] = []
    counter = start_num

    for tpl in templates:
        tpl_id = tpl["template_id"]
        for slot_values in tpl["instances"]:
            bn_slots = {k: to_bn_digits(v) for k, v in slot_values.items()}
            bn_statement = tpl["bangla_template"].format(**bn_slots)
            fol_formula = tpl["fol_template"].format(**slot_values)

            raw_item = {
                "id": f"BMF-T{counter:04d}",
                "split": tpl.get("split", "test"),
                "bangla_statement": bn_statement,
                "fol_formula": fol_formula,
                "variable_types": tpl["variable_types"],
                "domain": tpl["domain"],
                "difficulty": tpl["difficulty"],
                "source_type": "template_generated",
                "template_id": tpl_id,
                "z3_checkable": tpl.get("z3_checkable", False),
                "author": tpl.get("author", "masum"),
                "reviewer": tpl.get("reviewer", "nazmul"),
                "review_status": tpl.get("review_status", "pending"),
            }
            errors, enriched = validate_item(raw_item, vocab)
            if errors:
                print(f"[FAIL] {raw_item['id']} from {tpl_id}:")
                for err in errors:
                    print(f"       - {err}")
                sys.exit(1)

            generated.append(enriched)
            counter += 1

    return generated


def main() -> None:
    parser = argparse.ArgumentParser(description="Expand BanglaMathFOL templates into validated JSONL")
    parser.add_argument("templates_json", type=Path, help="Path to template definitions JSON")
    parser.add_argument("--vocab", type=Path, default=Path("config/predicates.json"))
    parser.add_argument("--out", type=Path, default=Path("data/processed/templates_expanded.jsonl"))
    parser.add_argument("--start-id", type=int, default=1)
    args = parser.parse_args()

    vocab = json.loads(args.vocab.read_text(encoding="utf-8"))
    templates = json.loads(args.templates_json.read_text(encoding="utf-8"))
    items = expand_templates(templates, vocab, args.start_id)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as out:
        for item in items:
            out.write(json.dumps(item, ensure_ascii=False) + "\n")

    print(f"Generated and validated {len(items)} template items -> {args.out}")


if __name__ == "__main__":
    main()