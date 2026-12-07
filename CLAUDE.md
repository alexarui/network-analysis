# Arms trade network: consulting project (LMU)

## What this project is
MSc consulting project (9 ECTS), LMU Munich. Project partner: Prof. Paul W. Thurner (political science); statistical supervisor: Prof. Göran Kauermann. Goal: find **homogeneous supplier–recipient groups** in the international arms trade (SIPRI, 1950–2024) and how they change over time; describe and justify the algorithms, implement them, report results. The report must document each design decision with options, evidence and reasoning.

Agreed decisions are in `DECISIONS.md` (D1–D9). Read it before changing any data or modelling choice. Do not silently change a decision: propose the change, with evidence, and update `DECISIONS.md` in the same PR.

## Repository layout
- `trade-register.csv`: SIPRI trade register (one row per deal; generated 18 May 2026, covers 1950–2025). Used by the original notebooks; keep it in the root.
- `data/raw/`: raw inputs, never edited by hand.
  - `sipri_tiv_tables_1950-2025.csv`: SIPRI import/export TIV tables, all 131 state suppliers (downloaded 27 Nov 2026 from armstransfers.sipri.org, "Import/Export values").
  - `cowstates.csv`: Correlates of War state list (from the R package `states`, andybega/states).
- `src/build_networks.py`: shared pipeline (D4, D5, D6, D8). Run with `python src/build_networks.py` from the repo root.
- `data/processed/`: pipeline outputs (regenerate rather than edit).
  - `tiv_dyad_year.csv`: supplier–recipient–year TIV, states only, with COW codes.
  - `edges_<scheme>.csv`, `nodes_<scheme>.csv`: window networks; schemes `w5` (main), `w3`, `w10`, `w5_shift2`.
  - `window_summary.csv`: nodes, edges, density, TIV per window.
  - `excluded_tiv_share.csv`, `successor_links.csv`.
- Notebooks from the earlier phase: `Arms_trade_(community_detection).ipynb`, `lago.ipynb` (order-year baseline, to be rerun on delivery year), `supplier_structure.ipynb`.

## Work split (D3)
- Person 1: static nested SBM per window, plain vs degree-corrected, weight model, model selection.
- Person 2: over-time analysis (layered SBM, matching groups across windows, `dynsbm`), core–periphery check (D2b).
- Shared output format: country × window × block, with posterior membership probabilities.

## Conventions
- Work on a branch and open a pull request; do not commit directly to `main`.
- Network node id = SIPRI country name (so USSR and Russia stay separate nodes within a window); COW codes are attributes.
- Edge weight for the weighted SBM: `log_tiv` in `edges_*.csv` (D8). Pairs with no deliveries are non-edges.
- Report uncertainty (posterior modes, membership probabilities), not a single partition.
- Write numbers in the report from code output, never by hand.
