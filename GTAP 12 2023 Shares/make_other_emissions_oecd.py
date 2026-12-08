"""
Build the non-electricity emissions extension from the OECD Air Emissions Accounts workbooks - the source the
thesis used for every sector (thesis Table 4 and Sect. 4.3; JRC-IDEES only splits D35).

Reads the sheet "Emissions Intensities by Sector" of `OECD <Country> 2022 emissions.xlsx`: one row per OECD IO sector
("TTL_49: Land transport ..."), column E = emissions in tonnes CO2e (grouped satellite sectors already split by the
author). The D35 rows (TTL_35) are skipped: they come from the AEA/JRC allocation file as before.

Writes <stem>_<EST|LVA|LTU>.csv with rows CO2 / nonCO2 / GHG (tonnes) and the table's industry columns, i.e. the
format `application.py --emissions_file <stem>.csv` expects. The workbook only reports total GHG, so GHG = the
workbook value, CO2 = GHG and nonCO2 = 0 (labels only; the model uses GHG).

  python make_other_emissions_oecd.py --tables_dir "..\\Disaggregated IO" --aea_dir "<folder with the OECD workbooks>" \
         --key gtap_full_baseline --out other_emissions.csv
"""
from __future__ import annotations

import argparse
import glob
import os
import re

import pandas as pd

NAMES = {"EST": "Estonia", "LVA": "Latvia", "LTU": "Lithuania"}
SHEET = "Emissions Intensities by Sector"


def ttl_to_column(code: str) -> str:
    """'49' -> 'H49', '17T18' -> 'C17_18', '24A' -> 'C24A', '301' -> 'C301', '45T47' -> 'G'."""
    n = int(re.match(r"\d+", code).group())
    if code in ("301", "302T309"):
        return "C" + code
    if n in (1, 2, 3):
        return f"A{code}"
    if 5 <= n <= 9:
        return f"B{code}"
    if 10 <= n <= 33:
        return "C17_18" if code == "17T18" else "C" + code
    if n == 35:
        return "D35"
    if 36 <= n <= 39:
        return "E"
    if 41 <= n <= 43:
        return "F"
    if 45 <= n <= 47:
        return "G"
    if 49 <= n <= 53:
        return f"H{code}"
    if 55 <= n <= 56:
        return "I"
    if code == "58T60":
        return "J58T60"
    if code == "61":
        return "J61"
    if code == "62T63":
        return "J62_63"
    if 64 <= n <= 66:
        return "K"
    if n == 68:
        return "L"
    if 69 <= n <= 75:
        return "M"
    if 77 <= n <= 82:
        return "N"
    if n == 84:
        return "O"
    if n == 85:
        return "P"
    if 86 <= n <= 88:
        return "Q"
    if 90 <= n <= 93:
        return "R"
    if 94 <= n <= 96:
        return "S"
    if 97 <= n <= 98:
        return "T"
    raise KeyError(code)


def read_sector_emissions(workbook):
    """(emissions by IO column in tonnes CO2e, set of columns the workbook actually reports)."""
    t = pd.read_excel(workbook, sheet_name=SHEET, header=None)
    out: dict[str, float] = {}
    reported: set[str] = set()
    for _, r in t.iterrows():
        m = re.match(r"\s*TTL_(\w+?):", str(r.iloc[1]))
        if not m or m.group(1) == "35":
            continue
        v = pd.to_numeric(r.iloc[4], errors="coerce")
        col = ttl_to_column(m.group(1))
        out[col] = out.get(col, 0.0) + (0.0 if pd.isna(v) else float(v))
        if not pd.isna(v):
            reported.add(col)
    return pd.Series(out, dtype=float), reported


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tables_dir", required=True)
    ap.add_argument("--aea_dir", default=None, help="folder searched recursively for 'OECD <Country> 2022 emissions.xlsx' "
                    "(default: the project root, i.e. the parent of --tables_dir, where the <Country> folders live)")
    ap.add_argument("--pattern", default="OECD {country} 2022 emissions.xlsx")
    ap.add_argument("--out", default="other_emissions.csv", help="stem; writes <stem>_<code>.csv")
    ap.add_argument("--key", default="gtap_full_baseline")
    ap.add_argument("--countries", default="EST,LVA,LTU")
    ap.add_argument("--gtap_stem", default=None,
                    help="GTAP-based file written by make_other_emissions.py (stem, e.g. other_emissions_gtap.csv -> "
                         "other_emissions_gtap_EST.csv). Columns the OECD workbook does not report are infilled "
                         "from it, and its CO2 share is used to split the OECD GHG into CO2/nonCO2.")
    a = ap.parse_args(argv)
    stem, ext = os.path.splitext(a.out)
    for c in a.countries.split(","):
        tf = sorted(glob.glob(os.path.join(a.tables_dir, f"{c}2022_{a.key}_disaggregated.csv")))
        root = a.aea_dir or os.path.dirname(os.path.abspath(a.tables_dir))
        fname = a.pattern.format(country=NAMES[c])
        hits = (glob.glob(os.path.join(root, NAMES[c], "**", fname), recursive=True)
                or glob.glob(os.path.join(root, "**", fname), recursive=True))
        wb = hits[0] if hits else os.path.join(root, fname)
        if not tf or not os.path.exists(wb):
            print(f"{c}: skipped (table found: {bool(tf)}, workbook found: {os.path.exists(wb)} {wb})")
            continue
        table = pd.read_csv(tf[0], index_col=0)
        ser, reported = read_sector_emissions(wb)
        cols = list(table.columns)
        missing = [k for k, v in ser.items() if v > 0 and k not in cols]
        gt = None
        if a.gtap_stem:
            gs, ge = os.path.splitext(a.gtap_stem)
            gp = f"{gs}_{c}{ge or '.csv'}"
            if os.path.exists(gp):
                gt = pd.read_csv(gp, index_col=0).reindex(columns=cols).fillna(0.0)
            else:
                print(f"{c}: WARNING gtap infill file {gp} not found; no infill")
        aea_cols = [k for k in cols if k in reported]
        e = pd.DataFrame(0.0, index=["CO2", "nonCO2", "GHG"], columns=cols)
        if gt is not None:
            for k in cols:
                if k not in reported:
                    e[k] = gt[k]
        for k in aea_cols:
            ghg = float(ser.get(k, 0.0))
            share = 1.0
            if gt is not None and gt.loc["GHG", k] > 0:
                share = float(gt.loc["CO2", k] / gt.loc["GHG", k])
            e.loc["CO2", k], e.loc["nonCO2", k], e.loc["GHG", k] = ghg * share, ghg * (1 - share), ghg
        infilled = [k for k in cols if k not in reported and e.loc["GHG", k] > 0]
        res = e.loc["GHG"]
        path = f"{stem}_{c}{ext or '.csv'}"
        e.to_csv(path)
        print(f"{c}: wrote {path}; other-sector GHG {res.sum() / 1e6:.2f} Mt "
              f"(OECD {e.loc['GHG', aea_cols].sum() / 1e6:.2f}, GTAP infill {e.loc['GHG', infilled].sum() / 1e6:.2f} Mt "
              f"for {infilled})"
              + (f"; WARNING no table column for {missing}" if missing else ""))


if __name__ == "__main__":
    main()
