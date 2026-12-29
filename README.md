# Architecting Cloud-Native Agentic AI — Companion Code

Companion code for *Architecting Cloud-Native Agentic AI* by Rahul Ratra.

Sentinel, the fictional operations agent used as the running example in the book, investigates production incidents, proposes guarded actions, waits for approval where required, verifies outcomes, and escalates when evidence is inconclusive. This repository contains the reproducible examples, experiments, tests, figures, and results behind that discussion. The complete manuscript is not included.

## Setup

Requirements: Python 3.11 or newer. Experiments use only the Python standard library. Java examples target Java 21 and are illustrative listings from the book.

## Run the experiments

```bash
python3 experiments/run_experiments.py
```

This writes `experiments/results.json`. All five experiments are synthetic and labeled as such in the book. No production data and no live language model were used. Experiment A latency varies by machine; deterministic quality and cost figures should reproduce.

- A: lexical vs TF-IDF vector vs hybrid retrieval
- B: naive retry vs claim-first reconciliation under lost confirmations
- C: model-routing policy simulation
- D: Sentinel versus deterministic workflow on synthetic incidents
- E: hybrid routing with an imperfect triage classifier

## Run the tests

```bash
python3 -m pytest tests/ -q
```

If pytest is unavailable, run individual test files with `python3 tests/<file>.py` where supported.

## Layout

- `chapters/` — chapter-wise Java, Python, Cypher, and other listings extracted from the book
- `experiments/` — five reproducible synthetic experiments
- `tests/` — automated tests for claim-store, aggregation, operation-ID, and experiment checks
- `figures/` — all 25 diagrams
- `results/` — published experimental results

## License

Code is licensed under the MIT License. Book text and figures remain copyright Rahul Ratra unless otherwise stated.
