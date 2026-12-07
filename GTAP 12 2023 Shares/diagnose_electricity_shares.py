"""
Why are the model's wind / solar / hydro shares different from the thesis' (Table 6, Appendix 2)?

For each country the script lines up, in percentage points of domestic electricity demand/generation:
  thesis            Appendix 2 / Table 6 BAU shares (JRC-IDEES physical generation, **2022**)
  JRC 2022, 2023    the same grouping rebuilt from the JRC-IDEES PowerGen workbook for both years
                    (application.py currently hard-codes **2023** for the output allocation)
  S0 final demand   shares of domestic final demand by technology in the 2022 disaggregated table (what Table 6 uses)
  S0 output         shares of gross output by technology in the same table (supply side)
  S1 final demand   same for the 2030 BAU table (after RAS / projection)
and prints the gap to the thesis plus a verdict: calendar-year effect (JRC2023 vs JRC2022), build effect
(S0 vs JRC of the year used), projection effect (S1 vs S0).

    python diagnose_electricity_shares.py --io_root "<IO_ROOT>" [--tables_dir "<IO_ROOT>\\Disaggregated IO"]
"""
from __future__ import annotations

import argparse
import glob
import os
import sys
import types

import pandas as pd

try:
    import gams.transfer  # noqa: F401
except ImportError:
    _gt = types.ModuleType("gams.transfer"); _g = types.ModuleType("gams"); _g.transfer = _gt
    sys.modules["gams"], sys.modules["gams.transfer"] = _g, _gt

import scenarios as S

NAMES = {"EST": "Estonia", "LVA": "Latvia", "LTU": "Lithuania"}
# Thesis Appendix 2 (JRC-IDEES, 2022): GWh wind, solar, hydro, other
THESIS_GWH = {"EST": (668, 596, 23, 6237), "LVA": (190, 75, 2750, 2016), "LTU": (1512, 342, 464, 1622)}


def jrc_group_shares(workbook, year, code):
    from jrc_allocation import load_jrc_generation_groups
    g = load_jrc_generation_groups(workbook, year, code)
    v = [float(g["wind"]), float(g["solar"]), float(g["hydro"]), float(g.drop(["wind", "solar", "hydro"]).sum())]
    return pd.Series(v, index=S.GROUPS) / sum(v) * 100, pd.Series(v, index=S.GROUPS)


def table_shares(table):
    fd = S.group_shares(table) * 100
    d = S.electricity_demand(table).index
    out = pd.Series({t: float(table.loc[f"OUTPUT", t]) for t in d})
    by = out.groupby([S.group_of(t) for t in d]).sum().reindex(S.GROUPS).fillna(0)
    return fd, by / by.sum() * 100


def diagnose(code, tables_dir=None, io_root=None, pattern="JRC-IDEES-2023_PowerGen_*.xlsx", tables=None, jrc=None):
    th = pd.Series(THESIS_GWH[code], index=S.GROUPS, dtype=float); thp = th / th.sum() * 100
    cols = {"thesis_2022_%": thp}
    if jrc is None and io_root:
        from jrc_allocation import find_country_workbook
        wb = find_country_workbook(io_root, NAMES[code], pattern)
        jrc = {y: jrc_group_shares(wb, y, code) for y in (2022, 2023)}
    if jrc:
        for y, (sh, gwh) in jrc.items():
            cols[f"JRC_{y}_%"] = sh
        cols["JRC_2022_GWh"] = jrc[2022][1]
    tabs = tables or {}
    if not tabs and tables_dir:
        for lab, g in (("S0", f"{code}2022*disaggregated.csv"), ("S1", f"{code}*disaggregated_2030BAU.csv")):
            f = sorted(glob.glob(os.path.join(tables_dir, g)))
            if f:
                tabs[lab] = pd.read_csv(f[0], index_col=0)
    for lab, t in tabs.items():
        fd, out = table_shares(t)
        cols[f"{lab}_final_demand_%"] = fd
        if lab == "S0":
            cols["S0_output_%"] = out
    df = pd.DataFrame(cols)
    gap = pd.DataFrame({c: df[c] - df["thesis_2022_%"] for c in df.columns if c.endswith("%") and c != "thesis_2022_%"})
    return df, gap


def verdict(df, gap, tol=0.5):
    msgs = []
    if "JRC_2022_%" in df and "JRC_2023_%" in df:
        d = (df["JRC_2023_%"] - df["JRC_2022_%"]).abs().max()
        e = (df["JRC_2022_%"] - df["thesis_2022_%"]).abs().max()
        msgs.append(f"calendar-year effect (JRC 2023 vs 2022): up to {d:.1f} pp; JRC 2022 vs thesis: up to {e:.1f} pp"
                    + (" -> the data year, not the method, explains most of it" if d > tol and e < tol else ""))
        if "S0_final_demand_%" in df:
            used = (df["S0_final_demand_%"] - df["JRC_2023_%"]).abs().max()
            msgs.append(f"table build (S0 final demand vs JRC 2023): up to {used:.1f} pp")
    if "S0_final_demand_%" in df and "S1_final_demand_%" in df:
        msgs.append(f"projection/RAS (S1 vs S0 final demand): up to {(df['S1_final_demand_%'] - df['S0_final_demand_%']).abs().max():.1f} pp")
    return msgs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--io_root", help="folder with the country folders holding the JRC-IDEES PowerGen workbooks")
    ap.add_argument("--tables_dir")
    ap.add_argument("--pattern", default="JRC-IDEES-2023_PowerGen_*.xlsx")
    ap.add_argument("--out", default="validation_report")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    allv = []
    for c in S.COUNTRIES:
        try:
            df, gap = diagnose(c, a.tables_dir, a.io_root, a.pattern)
        except FileNotFoundError as e:
            print(f"{c}: {e}"); continue
        print(f"\n== {c} (shares in %, columns *_% ; gap = model - thesis, pp)"); print(df.round(2).to_string())
        print(gap.round(2).to_string())
        for m in verdict(df, gap):
            print("  *", m)
        df.assign(country=c).to_csv(os.path.join(a.out, f"{c}_electricity_share_diagnosis.csv"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
