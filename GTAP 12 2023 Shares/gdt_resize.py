"""
Re-size gas, steam and air-conditioning supply (GDT) as in the thesis (Section 3.2.1, Eq. 7-13).

The thesis splits the OECD sector D35 into electricity and gas/steam/AC with production-value weights
(Wolsky 1984; Marriott 2007): GDT = w_gh * D35 output, with w_gh = 38.1 % (EST), 45.1 % (LVA), 53.9 % (LTU)
(thesis Appendix 1: value = quantity x price for electricity, natural gas and district heat).
The GTAP-based tables of `application.py` size GDT with GTAP's gas sector only (about 2 %, 0.3 % and 0.3 % of D35),
which leaves the value of district heat inside the generating activities and T&D.

This script keeps every GTAP-Power cost structure and the technology split of the electricity side, but rescales
the D35 block (11 generating activities + T&D + GDT) so that GDT equals w_gh of the block output. The D35 block
output is unchanged; the generating activities and T&D are scaled by one common factor. The table is then
re-balanced with RAS (the same routine as the projection), projected to 2030 and the emission extension is
re-projected.  Output tables are written as <C>2022_<key>_baseline_disaggregated*.csv so that
`run_scenarios.py --key <key>` can use them.

    python gdt_resize.py --tables_dir <results>/tables --src_key gtap_full --key gtapgdt --out <dir>
"""
import argparse, glob, os, sys, types
for m in ["gams", "gams.transfer"]:
    sys.modules.setdefault(m, types.ModuleType(m))
import numpy as np
import pandas as pd
import projection as PJ
from ras_core import _ras_balance

W_GH = {"EST": 0.381, "LVA": 0.451, "LTU": 0.539}      # thesis Appendix 1 (shares of gas + heat in D35 production value)
BLOCK = ["NuclearBL", "CoalBL", "GasBL", "WindBL", "HydroBL", "OilBL", "OtherBL", "GasP", "HydroP", "OilP", "SolarP", "TnD", "GDT", "HEAT"]


def resize_gdt(s0: pd.DataFrame, country: str, w: float):
    out = s0.loc["OUTPUT"]
    blk = [b for b in BLOCK if b in s0.columns]
    T = float(out[blk].sum()); x_g = float(out[[b for b in ("GDT", "HEAT") if b in blk]].sum())   # thesis sector = gas, steam, A/C AND heat
    f_g = w * T / x_g
    f_e = (1 - w) * T / (T - x_g)
    f = {b: (f_g if b in ("GDT", "HEAT") else f_e) for b in blk}

    def fac(label):                       # growth_vectors replacement: label may be DOM_x, IMP_x or x
        return f.get(label, 1.0)
    orig = PJ.growth_vectors

    def gv(matrix, code):
        techs, industry_cols, fd_cols = PJ.table_layout(matrix)
        g_col = pd.Series({c: fac(c) for c in industry_cols})
        g_row = pd.Series(np.nan, index=matrix.index, dtype=float)
        for r in matrix.index:
            if r in PJ.ACCOUNT_ROWS or r in PJ.NON_SECTOR_ROWS:
                continue
            if r.startswith(("DOM_", "IMP_")):
                g_row[r] = fac(r.split("_", 1)[1])
        return g_col, g_row, fd_cols
    PJ.growth_vectors = gv
    try:
        new, info = PJ.project_and_rebalance(s0, f"{country} GDT resize", country, ras_balance=_ras_balance, mode="full")
    finally:
        PJ.growth_vectors = orig
    return new, f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tables_dir", required=True); ap.add_argument("--src_key", default="gtap_full")
    ap.add_argument("--key", default="gtapgdt"); ap.add_argument("--out", required=True)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    for c, w in W_GH.items():
        g = lambda pat: sorted(glob.glob(os.path.join(a.tables_dir, pat.format(c=c, k=a.src_key))))[0]
        s0 = pd.read_csv(g("{c}2022_{k}_baseline_disaggregated.csv"), index_col=0)
        bau_old = pd.read_csv(g("{c}2022_{k}_baseline_disaggregated_2030BAU.csv"), index_col=0)
        e22 = pd.read_csv(g("{c}2022_{k}_baseline_emissions_2022.csv"), index_col=0)
        new0, f = resize_gdt(s0, c, w)
        # 2022 emissions by column are unchanged in level (D35 emissions were allocated before); intensities follow from the new output
        bau, _ = PJ.project_and_rebalance(new0, f"{c} 2030 BAU", c, ras_balance=_ras_balance, mode="full")
        e30, _ = PJ.project_emissions(e22, new0, bau)
        base = f"{c}2022_{a.key}_baseline"
        new0.to_csv(os.path.join(a.out, f"{base}_disaggregated.csv")); bau.to_csv(os.path.join(a.out, f"{base}_disaggregated_2030BAU.csv"))
        e22.to_csv(os.path.join(a.out, f"{base}_emissions_2022.csv")); e30.to_csv(os.path.join(a.out, f"{base}_emissions_2030BAU.csv"))
        print(c, "GDT share of D35 block output: %.3f -> %.3f; scale factors GDT %.1f, electricity side %.3f" % (
            s0.loc["OUTPUT", "GDT"] / s0.loc["OUTPUT", [b for b in BLOCK if b in s0.columns]].sum(), w, f["GDT"], f["CoalBL"]))


if __name__ == "__main__":
    main()
