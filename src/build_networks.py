"""Build the shared arms-trade networks from SIPRI's TIV tables.

Implements the agreed data decisions (see DECISIONS.md):
  D5  delivery year as time axis; SIPRI import/export TIV tables as the source
  D6  non-state actors, international organisations, "unknown" and
      non-sovereign entities excluded; COW codes; successor-state links
  D8  edge weight = window sum of TIV (sub-0.5 entries coded 0.25),
      log-TIV for the weighted SBM
  D4  5-year windows (main) plus 3-year, 10-year and shifted 5-year schemes

Run from the repository root:
    python src/build_networks.py

Outputs go to data/processed/ (see README section "Shared pipeline").
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"

TIV_TABLES = RAW / "sipri_tiv_tables_1950-2025.csv"
REGISTER = ROOT / "trade-register.csv"
COW_STATES = RAW / "cowstates.csv"

START_YEAR = 1950
END_YEAR = 2024          # main analysis ends 2024 (15 x 5-year windows); 2025 kept in the yearly file
SUB_HALF_VALUE = 0.25    # SIPRI "0" = positive volume below 0.5m TIV; coded as the midpoint (D5)

# Window schemes (D4): name -> (first window start, window length)
SCHEMES = {
    "w5": (1950, 5),          # main design: 1950-54, ..., 2020-24
    "w3": (1950, 3),          # robustness
    "w10": (1950, 10),        # robustness
    "w5_shift2": (1952, 5),   # robustness: 1952-56, ..., 2017-21 (+ partial edges dropped)
}

# SIPRI name -> COW country_name where the spelling differs (D6)
SIPRI_TO_COW_NAME = {
    "Antigua and Barbuda": "Antigua & Barbuda",
    "Bosnia-Herzegovina": "Bosnia and Herzegovina",
    "Cabo Verde": "Cape Verde",
    "Cote d'Ivoire": "Ivory Coast",
    "Czechia": "Czech Republic",
    "DR Congo": "Democratic Republic of the Congo",
    "East Germany (GDR)": "German Democratic Republic",
    "North Macedonia": "Macedonia",
    "North Yemen": "Yemen Arab Republic",
    "South Yemen": "Yemen People's Republic",
    "Saint Kitts and Nevis": "St. Kitts and Nevis",
    "Saint Vincent": "St. Vincent and the Grenadines",
    "Serbia": "Yugoslavia",            # COW continues 345 after 2006
    "South Vietnam": "Republic of Vietnam",
    "Soviet Union": "Russia",          # COW 365 covers USSR and Russia
    "Timor-Leste": "East Timor",
    "Turkiye": "Turkey",
    "United States": "United States of America",
    "Viet Nam": "Vietnam",
    "eSwatini": "Swaziland",
}

# SIPRI names merged into another SIPRI node (D6)
NODE_MERGES = {"Yemen Arab Republic (North Yemen)": "North Yemen"}

# Not sovereign states in the COW system: excluded like non-state actors (D6)
NON_SOVEREIGN = {"Aruba", "Biafra", "Katanga", "Northern Cyprus", "Palestine", "Western Sahara"}

# Successor links for tracking groups across windows (D6.3)
SUCCESSOR_LINKS = [
    ("Soviet Union", "Russia", "continuation", 1992),
    ("Czechoslovakia", "Czechia", "split", 1993),
    ("Czechoslovakia", "Slovakia", "split", 1993),
    ("Yugoslavia", "Serbia", "continuation", 2006),
    ("East Germany (GDR)", "Germany", "absorbed", 1990),
    ("North Yemen", "Yemen", "merger", 1990),
    ("South Yemen", "Yemen", "merger", 1990),
]


def entity_type(name: str) -> str:
    """Classify a SIPRI supplier/recipient name."""
    if "unknown" in name.lower():
        return "unknown"
    if name.endswith("**"):
        return "international_organisation"
    if name.endswith("*"):
        return "non_state_armed_group"
    if name in NON_SOVEREIGN:
        return "non_sovereign"
    return "state"


def read_tiv_tables(path: Path) -> pd.DataFrame:
    """Parse SIPRI's multi-table 'Import/Export values' CSV into long format."""
    rows = list(csv.reader(path.open(encoding="utf-8-sig", errors="replace")))
    records, header, block = [], None, []
    for row in rows:
        if not row:
            continue
        if row[0] == "Recipient":
            header, block = row, []
            continue
        if header is None:
            continue
        total = re.match(r"Total imports from (.+)", row[0])
        if total:
            supplier = total.group(1).strip()
            year_cols = [i for i, h in enumerate(header) if re.fullmatch(r"\d{4}", h)]
            for rec in block:
                for i in year_cols:
                    value = rec[i].strip() if i < len(rec) else ""
                    if value:
                        records.append((supplier, rec[0].strip(), int(header[i]), float(value)))
            header = None
            continue
        block.append(row)
    df = pd.DataFrame(records, columns=["supplier", "recipient", "year", "tiv_reported"])
    df["source"] = "tiv_tables"
    return df


def register_gaps(tables: pd.DataFrame) -> pd.DataFrame:
    """Deliveries by suppliers that are missing from the table export (Fiji), from the register."""
    reg = pd.read_csv(REGISTER, skiprows=11, encoding="latin-1", low_memory=False)
    reg.columns = reg.columns.str.strip()
    for col in ("Supplier", "Recipient"):
        reg[col] = reg[col].str.strip()
    reg["tiv"] = pd.to_numeric(reg["SIPRI TIV of delivered weapons"], errors="coerce")
    missing = sorted(set(reg["Supplier"]) - set(tables["supplier"]))
    missing = [s for s in missing if entity_type(s) == "state"]
    rows = []
    for _, r in reg[reg["Supplier"].isin(missing)].iterrows():
        years = sorted({int(y) for y in re.findall(r"\b(?:19|20)\d{2}\b", str(r["Year(s) of delivery"]))})
        if not years or pd.isna(r["tiv"]):
            continue
        for y in years:
            rows.append((r["Supplier"], r["Recipient"], y, r["tiv"] / len(years)))
    out = pd.DataFrame(rows, columns=["supplier", "recipient", "year", "tiv_reported"])
    out["source"] = "trade_register"
    return out, missing


def cow_lookup() -> dict[str, int]:
    cow = pd.read_csv(COW_STATES)
    return cow.drop_duplicates("country_name").set_index("country_name")["cowcode"].astype(int).to_dict()


def cow_code(name: str, year: int, lookup: dict[str, int]) -> float:
    if name == "Germany":                       # SIPRI 'Germany' = West Germany before unification (D6)
        return 260 if year < 1991 else 255      # unification 3 Oct 1990; yearly data -> 1990 kept as 260
    cow_name = SIPRI_TO_COW_NAME.get(name, name)
    return lookup.get(cow_name, np.nan)


def window_label(year: int, start: int, length: int) -> str | None:
    if year < start:
        return None
    w0 = start + ((year - start) // length) * length
    w1 = w0 + length - 1
    if w1 > END_YEAR:                           # drop incomplete final windows
        return None
    return f"{w0}-{w1}"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    tables = read_tiv_tables(TIV_TABLES)
    gaps, gap_suppliers = register_gaps(tables)
    dy = pd.concat([tables, gaps], ignore_index=True)
    dy["supplier"] = dy["supplier"].replace(NODE_MERGES)
    dy["recipient"] = dy["recipient"].replace(NODE_MERGES)
    dy = dy.groupby(["supplier", "recipient", "year", "source"], as_index=False)["tiv_reported"].sum()

    dy["below_half"] = dy["tiv_reported"] == 0
    dy["tiv"] = np.where(dy["below_half"], SUB_HALF_VALUE, dy["tiv_reported"])
    dy["supplier_type"] = dy["supplier"].map(entity_type)
    dy["recipient_type"] = dy["recipient"].map(entity_type)

    # Exclusions report (D6.4): share of TIV removed, by category
    dy["excluded_as"] = np.where(dy["supplier_type"] != "state", "supplier:" + dy["supplier_type"],
                        np.where(dy["recipient_type"] != "state", "recipient:" + dy["recipient_type"], "kept"))
    in_range = dy[(dy["year"] >= START_YEAR) & (dy["year"] <= END_YEAR)]
    excl = (in_range.groupby("excluded_as")["tiv"].agg(["sum", "size"])
            .rename(columns={"sum": "tiv", "size": "dyad_years"}))
    excl["tiv_share"] = excl["tiv"] / excl["tiv"].sum()
    excl.sort_values("tiv", ascending=False).to_csv(OUT / "excluded_tiv_share.csv")

    states = dy[dy["excluded_as"] == "kept"].copy()
    lookup = cow_lookup()
    states["supplier_cow"] = [cow_code(n, y, lookup) for n, y in zip(states["supplier"], states["year"])]
    states["recipient_cow"] = [cow_code(n, y, lookup) for n, y in zip(states["recipient"], states["year"])]
    unmatched = sorted(set(states.loc[states["supplier_cow"].isna(), "supplier"]) |
                       set(states.loc[states["recipient_cow"].isna(), "recipient"]))
    if unmatched:
        raise ValueError(f"No COW code for: {unmatched}")
    states[["supplier_cow", "recipient_cow"]] = states[["supplier_cow", "recipient_cow"]].astype(int)
    states = states[states["supplier"] != states["recipient"]]

    cols = ["supplier", "recipient", "year", "tiv_reported", "below_half", "tiv",
            "supplier_cow", "recipient_cow", "source"]
    states[cols].sort_values(["year", "supplier", "recipient"]).to_csv(OUT / "tiv_dyad_year.csv", index=False)

    pd.DataFrame(SUCCESSOR_LINKS, columns=["predecessor", "successor", "type", "year"]).to_csv(
        OUT / "successor_links.csv", index=False)

    # Window networks (D4, D8)
    summaries = []
    for scheme, (start, length) in SCHEMES.items():
        d = states[(states["year"] >= start) & (states["year"] <= END_YEAR)].copy()
        d["window"] = [window_label(y, start, length) for y in d["year"]]
        d = d.dropna(subset=["window"])
        edges = (d.groupby(["window", "supplier", "recipient"])
                 .agg(tiv=("tiv", "sum"), years_active=("year", "nunique"),
                      only_sub_half=("below_half", "all"))
                 .reset_index())
        edges["log_tiv"] = np.log(edges["tiv"])
        edges.to_csv(OUT / f"edges_{scheme}.csv", index=False)

        out_deg = edges.groupby(["window", "supplier"]).size().rename("out_degree")
        in_deg = edges.groupby(["window", "recipient"]).size().rename("in_degree")
        out_deg.index.names = in_deg.index.names = ["window", "country"]
        nodes = pd.concat([out_deg, in_deg], axis=1).fillna(0).astype(int).reset_index()
        cow_first = pd.concat([
            d.rename(columns={"supplier": "country", "supplier_cow": "cow"})[["window", "country", "cow"]],
            d.rename(columns={"recipient": "country", "recipient_cow": "cow"})[["window", "country", "cow"]],
        ]).groupby(["window", "country"])["cow"].agg(lambda s: ";".join(map(str, sorted(set(s)))))
        nodes = nodes.merge(cow_first.reset_index(), on=["window", "country"], how="left")
        nodes["role"] = np.select(
            [(nodes["out_degree"] > 0) & (nodes["in_degree"] > 0), nodes["out_degree"] > 0],
            ["both", "supplier_only"], default="recipient_only")
        nodes.to_csv(OUT / f"nodes_{scheme}.csv", index=False)

        for window, e in edges.groupby("window"):
            n = nodes[nodes["window"] == window]
            summaries.append({
                "scheme": scheme, "window": window, "nodes": len(n),
                "suppliers": int((n["out_degree"] > 0).sum()),
                "recipients": int((n["in_degree"] > 0).sum()),
                "both_roles": int((n["role"] == "both").sum()),
                "edges": len(e), "density": len(e) / (len(n) * (len(n) - 1)),
                "total_tiv": round(e["tiv"].sum(), 1),
                "median_edge_tiv": e["tiv"].median(),
                "top5pct_edge_tiv_share": round(e["tiv"].nlargest(max(1, int(len(e) * 0.05))).sum() / e["tiv"].sum(), 3),
                "edges_only_sub_half": int(e["only_sub_half"].sum()),
            })
    pd.DataFrame(summaries).to_csv(OUT / "window_summary.csv", index=False)

    # Console report
    main_sum = pd.DataFrame([s for s in summaries if s["scheme"] == "w5"])
    print(f"TIV tables: {tables['supplier'].nunique()} suppliers; added from register: {gap_suppliers}")
    print(f"State dyad-years kept ({START_YEAR}-2025): {len(states):,}; sub-0.5 entries coded {SUB_HALF_VALUE}: "
          f"{int(states['below_half'].sum()):,}")
    print("TIV share excluded (1950-2024):")
    print(excl.loc[excl.index != "kept", ["tiv", "tiv_share"]].round(4).to_string())
    print("\nMain windows (w5):")
    print(main_sum[["window", "nodes", "suppliers", "recipients", "both_roles", "edges", "density",
                    "total_tiv"]].to_string(index=False))


if __name__ == "__main__":
    main()
