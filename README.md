# Network Analysis: Arms Trade (Community Detection)

This project applies network analysis methods to global arms trade data to identify communities of countries using graph-based community detection algorithms.

**Authors:** Polina Mishulina, Alexa Rui

**Affiliation:** LMU Munich

## Methods
- Network construction from SIPRI Arms Transfer Database
- Community detection (Louvain / Walktrap / Multilayer Leiden analysis)
- Visualisation of trade network structure

## Stack
Python · NetworkX · pandas · matplotlib

## Shared pipeline (SBM phase)
The current phase uses stochastic block models on delivery-year networks built from SIPRI's TIV tables. Agreed design decisions are in [`DECISIONS.md`](DECISIONS.md).

```bash
pip install -r requirements.txt
python src/build_networks.py
```

This reads `data/raw/` and writes to `data/processed/`:

| File | Contents |
|---|---|
| `tiv_dyad_year.csv` | TIV per supplier, recipient and delivery year (states only, COW codes; SIPRI's "0" = <0.5 coded 0.25) |
| `edges_w5.csv` / `nodes_w5.csv` | Main networks: 15 five-year windows, 1950–2024; edge weight `tiv` and `log_tiv` |
| `edges_w3`, `edges_w10`, `edges_w5_shift2` (+ nodes) | Robustness window schemes (incomplete final windows are dropped, so `w10` ends 2019 and `w5_shift2` ends 2021) |
| `window_summary.csv` | Nodes, suppliers, recipients, edges, density, total TIV per window |
| `excluded_tiv_share.csv` | Share of TIV removed by excluding non-state actors, organisations, "unknown" and non-sovereign entities |
| `successor_links.csv` | Predecessor–successor states for tracking groups across windows |
