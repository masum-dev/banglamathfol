# BanglaMathFOL

**BanglaMathFOL: A Bengali Benchmark for Formalizing Mathematical Statements into First-Order Logic**

> **Status:** Active Development (Validation Pipeline Complete — 50-Item Pilot Validated, Cross-Review in Progress)

## Overview

**BanglaMathFOL** is an undergraduate CSE thesis project building a verified, Bangla-only benchmark dataset for **mathematical autoformalization**—translating natural-language mathematical statements written in Bengali (Bangla) into machine-checkable **First-Order Logic (FOL)** formulas.

While mathematical reasoning benchmarks are widely available in English, structured resources for evaluating how well language models formalize Bangla mathematical language into strict logic remain scarce. BanglaMathFOL addresses this gap with a reproducible authoring, syntax-checking, and SMT-verification pipeline.

## Dataset Design & Target Scope

- **Target Size:** $\ge 3,000$ verified Bangla–FOL pairs
    - **Human-verified core statements:** $\approx 600$ core statements (two-reviewer verified)
    - **Template-generated statements:** $\approx 120$ templates $\times$ $\approx 20$ programmatic instances $\approx 2,400$ statements
- **Language:** Bangla-only input statements paired with standardized FOL formulas
- **Mathematical Validity:** All benchmark statements express mathematically true propositions.
- **Copyright-Safe Sourcing:** All statements are newly constructed or programmatically generated from original templates based on standard mathematical concepts—no verbatim text is copied from copyrighted textbooks or third-party sources.
- **Mathematical Domains (5):**
    1. `number_theory` — parity, primality, divisibility, coprimality
    2. `algebra_inequalities` — equations, inequalities, positivity, perfect squares
    3. `set_theory_relations` — subsets, emptiness, finiteness, binary relation properties
    4. `discrete_math_graphs` — graphs, trees, connectivity, vertices, edges, paths, cycles
    5. `basic_geometry` — points, lines, triangles, circles, parallelism, congruence

## Authoring Workflow & Data Schema

Core statements are drafted and cross-reviewed collaboratively in **Google Sheets** (`Core_Statements`, `Templates`, `Predicates`, and `Progress` tabs), exported as CSV into `data/raw/`, and compiled into validated UTF-8 **JSON Lines (`.jsonl`)** files.

During validation, `predicates` and logical `phenomena` tags are automatically extracted from the parsed AST rather than hand-typed.

```json
{
    "id": "BMF-0001",
    "split": "test",
    "bangla_statement": "২ এর চেয়ে বড় প্রতিটি মৌলিক সংখ্যা বিজোড়।",
    "fol_formula": "∀x ((Prime(x) ∧ x > 2) → Odd(x))",
    "variable_types": {
        "x": "Int"
    },
    "domain": "number_theory",
    "difficulty": "easy",
    "phenomena": [
        "comparison",
        "conjunction",
        "implication",
        "universal_quantifier"
    ],
    "predicates": ["Odd", "Prime"],
    "source_type": "author_written",
    "template_id": null,
    "z3_checkable": true,
    "review_meta": {
        "author": "masum",
        "reviewer": "nazmul",
        "status": "approved",
        "notes": null
    }
}
```

### FOL Conventions

- **Quantifiers & Connectives:** `∀`, `∃`, `¬`, `∧`, `∨`, `→`, `↔`
- **Comparisons & Arithmetic:** `=`, `≠`, `<`, `>`, `≤`, `≥`, `+`, `-`, `*`, `%`
- **Predicates:** Controlled vocabulary of 45 English `PascalCase` predicates defined in `config/predicates.json` (strictly enforced for name and arity).
- **Closed Formulas:** Every variable used in a formula must be bound by a quantifier (`∀` or `∃`) and declared in `variable_types`.
- **Digits:** Bengali digits (`০–৯`) are used in `bangla_statement`; ASCII digits (`0–9`) are enforced in `fol_formula`.

## Repository Structure

```text
banglamathfol/
├── config/
│   └── predicates.json            # Controlled vocabulary (45 predicates across 5 domains)
├── data/
│   ├── raw/
│   │   └── core_statements.csv    # Exported Google Sheets core statements
│   ├── templates/                 # Parametric JSON template definitions
│   └── processed/
│       └── core_validated.jsonl   # Validated and enriched JSONL dataset
├── src/
│   ├── fol_parser.py              # Shared tokenizer and recursive-descent FOL AST parser
│   ├── validator.py               # CSV/JSONL schema, syntax, predicate, and duplicate validator
│   ├── z3_checker.py              # Z3 SMT solver verification for supported domains
│   └── template_engine.py         # Programmatic template expander with Bengali digit conversion
├── .gitignore
├── requirements.txt
└── README.md
```

## Quick Start

### 1. Environment Setup

`validator.py` and `template_engine.py` run on standard **Python 3** with no external dependencies. `z3_checker.py` requires `z3-solver`.

```bash
python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows (Git Bash):
source .venv/Scripts/activate

pip install -r requirements.txt
```

### 2. Validate & Enrich Core Statements (CSV or JSONL)

```bash
python src/validator.py data/raw/core_statements.csv --out data/processed/core_validated.jsonl
```

Add `--approved-only` when exporting only reviewer-approved rows for release or evaluation.

**Checks performed by `validator.py`:**

- Schema completeness, enum values, and `variable_types` alignment
- Bengali script presence in `bangla_statement` and ASCII-only digits in `fol_formula`
- Full recursive-descent FOL grammar parsing via `src/fol_parser.py`
- Predicate existence and exact arity against `config/predicates.json`
- Absence of unbound (free) variables
- Duplicate IDs, statements, and normalized formulas
- Automatic extraction of `predicates`, logical `phenomena` tags, and domain/difficulty summaries

### 3. Run Z3 Formal Verification

```bash
python src/z3_checker.py data/processed/core_validated.jsonl
```

For items marked `z3_checkable: true`, `z3_checker.py` compiles the parsed AST into Z3 constraints and tests the negation of each formula (`Not(formula)`):

- `VALID` (`unsat`) — Mathematically proved true with no counterexample
- `COUNTEREXAMPLE` (`sat`) — Potential authoring bug detected; prints the counterexample model
- `UNKNOWN` — Formula exceeds solver timeout or decidability fragment

### 4. Expand Parametric Templates

```bash
python src/template_engine.py data/templates/templates.json --out data/processed/templates_expanded.jsonl
```

Automatically converts numeric slots to Bengali digits (`০–৯`) in statements, keeps ASCII digits (`0–9`) in FOL formulas, and runs every generated item through `validator.py`.

## Roadmap

- [x] Finalize thesis scope, schema, and 5 mathematical domains
- [x] Define controlled predicate vocabulary (`config/predicates.json`)
- [x] Set up Google Sheets collaborative authoring and review workflow
- [x] Build shared FOL AST parser (`src/fol_parser.py`) and CSV/JSONL validator (`src/validator.py`)
- [x] Implement Z3 SMT solver verification (`src/z3_checker.py`)
- [x] Build programmatic template expansion engine (`src/template_engine.py`)
- [x] Draft and validate initial 50-item pilot batch (`BMF-0001`–`BMF-0050`, 16/16 Z3 valid)
- [ ] Complete two-reviewer cross-review of the 50-item pilot batch
- [ ] Scale to $\ge 3,000$ verified items ($\approx 600$ core + $\approx 2,400$ template-generated)
- [ ] Complete two-reviewer verification and compute inter-annotator agreement
- [ ] Run baseline evaluations on open-source LLMs and conduct error analysis

## Authors & Supervision

- **Md. Mahbub Alam Masum** ([@masum-dev](https://github.com/masum-dev)) — Department of CSE, IUBAT
- **Md. Nazmul Islam** ([@nazmul-d3v](https://github.com/nazmul-d3v)) — Department of CSE, IUBAT
- **Supervisor:** Fahim Shakil Tamin, Lecturer, Department of Computer Science & Engineering, International University of Business Agriculture and Technology (IUBAT), Dhaka, Bangladesh