# BanglaMathFOL

**BanglaMathFOL: A Bengali Benchmark for Formalizing Mathematical Statements into First-Order Logic**

> **Status:** Active Development (Dataset Construction & Validation Pipeline)

---

## Overview

**BanglaMathFOL** is an undergraduate CSE thesis project aimed at building a verified, Bangla-only benchmark dataset for **mathematical autoformalization**—the task of translating natural-language mathematical statements written in Bengali (Bangla) into formal **First-Order Logic (FOL)** formulas.

While mathematical reasoning benchmarks are widely available in English, structured resources for evaluating how well language models translate Bangla mathematical statements into machine-checkable logic remain scarce. BanglaMathFOL is designed to fill this gap with a strict, reproducible engineering pipeline.

---

## Dataset Design & Target Scope

- **Target Size:** $\ge 3,000$ verified Bangla–FOL pairs
    - **Author-written core statements:** $\approx 600$ original statements
    - **Template-generated statements:** $\approx 120$ templates $\times$ $\approx 20$ programmatic instances $\approx 2,400$ statements
- **Language:** Bangla-only input statements paired with standardized FOL formulas
- **Copyright-Safe Sourcing:** All statements are newly authored or programmatically generated from original templates based on standard mathematical concepts—no verbatim text is copied from copyrighted textbooks or third-party sources.
- **Mathematical Domains (5):**
    1. `number_theory` — parity, primality, divisibility, coprimality
    2. `algebra_inequalities` — equations, inequalities, positivity, perfect squares
    3. `set_theory_relations` — subsets, emptiness, finiteness, binary relation properties
    4. `discrete_math_graphs` — graphs, trees, connectivity, vertices, edges, paths, cycles
    5. `basic_geometry` — points, lines, triangles, circles, parallelism, congruence

---

## Data Schema (JSONL)

Dataset items are stored in UTF-8 **JSON Lines (`.jsonl`)** format. Core fields are authored manually or via templates, while `predicates` and `phenomena` are automatically extracted by the validator during enrichment.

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
    "math_truth_value": "true",
    "source_type": "author_written",
    "template_id": null,
    "z3_checkable": true,
    "predicates": ["Odd", "Prime"],
    "phenomena": [
        "comparison",
        "conjunction",
        "implication",
        "universal_quantifier"
    ]
}
```

### FOL Conventions

- **Quantifiers & Connectives:** `∀`, `∃`, `¬`, `∧`, `∨`, `→`, `↔`
- **Comparisons & Arithmetic:** `=`, `≠`, `<`, `>`, `≤`, `≥`, `+`, `-`, `*`, `%`
- **Predicates:** Standardized English `PascalCase` defined in `config/predicates.json` (checked for exact name and arity).
- **Closed Formulas:** Every variable used in a formula must be bound by a quantifier and declared in `variable_types`.
- **Digits:** Bengali digits (`০–৯`) are used in `bangla_statement`; ASCII digits (`0–9`) are enforced in `fol_formula`.

---

## Repository Structure

```text
banglamathfol/
├── config/
│   └── predicates.json        # Controlled predicate vocabulary & arity definitions
├── data/
│   ├── pilot_sample.jsonl     # Initial sample items for pipeline verification
│   ├── raw/                   # Author-written core statements
│   ├── templates/             # Parametric templates for programmatic generation
│   └── processed/             # Validated and enriched dataset outputs
├── src/
│   ├── validator.py           # Schema, FOL syntax, predicate, and duplicate validator
│   └── z3_checker.py          # (Planned) Z3 SMT solver verification module
└── README.md
```

---

## Quick Start

The core syntax and schema validator runs on standard **Python 3** with no external dependencies.

### Run the Validator & Enricher

```bash
python3 src/validator.py data/pilot_sample.jsonl --enrich data/processed/pilot_enriched.jsonl
```

**What `validator.py` checks:**

- Required schema fields and allowed enum values
- Bengali script presence in `bangla_statement` and ASCII-only digits in `fol_formula`
- Full recursive-descent FOL grammar parsing (parentheses, quantifiers, operators, arithmetic terms)
- Predicate existence and exact arity against `config/predicates.json`
- Absence of unbound (free) variables and alignment with `variable_types`
- Duplicate IDs, statements, and formulas
- Automatic extraction of `predicates` and logical `phenomena` tags

---

## Validation Plan & Roadmap

- [x] Finalize thesis scope, schema v2, and 5 mathematical domains
- [x] Define controlled predicate vocabulary (`config/predicates.json`)
- [x] Build automated FOL syntax, schema, and duplicate validator (`src/validator.py`)
- [ ] Implement Z3 SMT solver verification for supported domains (`src/z3_checker.py`)
- [ ] Author and validate initial ~50-item pilot batch
- [ ] Build template engine and scale to $\ge 3,000$ items (~600 core + ~2,400 template-generated)
- [ ] Complete two-reviewer verification and compute inter-annotator agreement
- [ ] Run baseline evaluations on open-source LLMs and conduct error analysis

---

## Authors & Supervision

- **Md. Mahbub Alam Masum** ([@masum-dev](https://github.com/masum-dev)) — Department of CSE, IUBAT
- **Md. Nazmul Islam** — ([@nazmul-d3v](https://github.com/nazmul-d3v)) — Department of CSE, IUBAT
- **Supervisor:** Fahim Shakil Tamin, Lecturer, Department of Computer Science & Engineering, International University of Business Agriculture and Technology (IUBAT), Dhaka, Bangladesh
