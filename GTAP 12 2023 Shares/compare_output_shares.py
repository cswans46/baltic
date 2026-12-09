"""
Output-share analysis: model vs thesis, by generating technology group.

Groups follow the thesis: wind, solar PV, hydro, and "other" = every other disaggregated generating activity
(nuclear, coal, gas/oil base and peak, other thermal).  T&D and gas, steam, A/C (GDT) are not generating activities and
are left out of the shares (reported separately in the activity file).

Two bases are compared, both in % of the four generating groups:
  OUTPUT         gross output by technology (supply side).  Thesis: Appendix 2 weights (JRC-IDEES 2022 physical generation).
                 Model: 2022 table (S0), 2030 BAU table (S1), RES-E (S2) and RES-E+ (S3) from x = (I-A)^-1 y.
  FINAL DEMAND   domestic final demand by technology.  Thesis: Table 6 (BAU, RES-E, RES-E+).  Model: same scenarios.
Differences are model minus thesis in percentage points.

Writes, in --out:
  output_share_comparison.csv      long table, all countries (value, thesis, model, difference in pp)
  {C}_output_shares.csv            one country, groups x (thesis, model, difference) columns
  {C}_output_shares_by_activity.csv  every activity incl. T&D and GDT (model only)
  output_share_heatmap.xlsx        the same with a colour scale (difference sheet = heat map)
  output_share_heatmap.png         heat maps of the differences (and of the levels)

    python compare_output_shares.py --tables_dir "<IO_ROOT>\\Disaggregated IO" [--key eia] --out validation_report
"""
from __future__ import annotations

import argparse
import glob
import os
import sys
import types

import numpy as np
import pandas as pd

try:
    import gams.transfer  # noqa: F401
except ImportError:
    _gt = types.ModuleType("gams.transfer"); _g = types.ModuleType("gams"); _g.transfer = _gt
    sys.modules["gams"], sys.modules["gams.transfer"] = _g, _gt

import scenarios as S
from diagnose_electricity_shares import THESIS_GWH

G = list(S.GROUPS)
LABEL = {"wind": "Wind", "solar": "Solar PV", "hydro": "Hydro", "other": "Other (all other generating)"}


def _pick(tables_dir, pattern, key):
    f = sorted(glob.glob(os.path.join(tables_dir, pattern)))
    return [x for x in f if key.lower() in os.path.basename(x).lower()] if key else f


def by_group(series: pd.Series) -> pd.Series:
    gen = [t for t in series.index if S.group_of(t) is not None]
    g = series[gen].groupby([S.group_of(t) for t in gen]).sum().reindex(G).fillna(0.0)
    return g / g.sum() * 100


def country_tables(s0, bau, country):
    m0, m1 = S.IOModel(s0), S.IOModel(bau)
    tabs = {"S0": s0, "S1": bau, "S2": S.scenario_table(bau, country, "S2"), "S3": S.scenario_table(bau, country, "S3")}
    out, fd = {}, {}
    for sc, t in tabs.items():
        m = m0 if sc == "S0" else S.scenario_model(m1, t)
        x = pd.Series(t.loc["OUTPUT", m.sectors].to_numpy(float), index=m.sectors) if sc in ("S0", "S1") else m.output(m.final_demand(t))
        out[sc] = x
        fd[sc] = pd.Series(S.group_shares(t).to_numpy() * 100, index=G)
    return out, fd


def build(country, s0, bau):
    out, fd = country_tables(s0, bau, country)
    app2 = pd.Series(THESIS_GWH[country], index=G, dtype=float); app2 = app2 / app2.sum() * 100
    t6 = {k: pd.Series(S.SHARES_PCT[country][k], index=G, dtype=float) for k in ("BAU", "RES-E", "RES-E+")}
    t6 = {k: v / v.sum() * 100 for k, v in t6.items()}
    cols = {}
    # output basis
    cols["OUTPUT | thesis App.2 (2022 JRC)"] = app2
    for sc, lab in (("S0", "2022 table"), ("S1", "2030 BAU"), ("S2", "RES-E"), ("S3", "RES-E+")):
        cols[f"OUTPUT | model {lab}"] = by_group(out[sc])
    for sc, lab in (("S0", "2022 table"), ("S1", "2030 BAU")):
        cols[f"OUTPUT diff pp | {lab} - thesis App.2"] = cols[f"OUTPUT | model {lab}"] - app2
    # final-demand basis
    for k, lab in (("BAU", "BAU"), ("RES-E", "RES-E"), ("RES-E+", "RES-E+")):
        cols[f"DEMAND | thesis Table 6 {lab}"] = t6[k]
    for sc, lab in (("S1", "BAU"), ("S2", "RES-E"), ("S3", "RES-E+")):
        cols[f"DEMAND | model {lab}"] = fd[sc]
    for sc, k, lab in (("S1", "BAU", "BAU"), ("S2", "RES-E", "RES-E"), ("S3", "RES-E+", "RES-E+")):
        cols[f"DEMAND diff pp | {lab} model - Table 6"] = fd[sc] - t6[k]
    # model-internal: how far the demand mix sits from the output mix
    cols["MODEL BAU: demand share - output share (pp)"] = fd["S1"] - by_group(out["S1"])
    df = pd.DataFrame(cols); df.index = [LABEL[g] for g in df.index]
    keep = lambda idx: [t for t in idx if S.group_of(t) or t in ("TnD", "GDT", "HEAT")]
    act = pd.DataFrame({f"output share % {sc}": out[sc] / out[sc][keep(out[sc].index)].sum() * 100
                        for sc in out}).loc[keep(out["S1"].index)]
    act.insert(0, "group", [S.group_of(t) or {"TnD": "T&D", "HEAT": "district heat"}.get(t, "gas, steam, A/C") for t in act.index])
    return df, act


def heatmap_png(frames, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    diffcols = [c for c in next(iter(frames.values())).columns if "diff pp" in c or c.startswith("MODEL")]
    fig, axes = plt.subplots(1, len(frames), figsize=(5.2 * len(frames), 3.6), sharey=True)
    axes = np.atleast_1d(axes)
    vmax = max(1.0, max(np.nanmax(np.abs(f[diffcols].to_numpy(float))) for f in frames.values()))
    for ax, (c, f) in zip(axes, frames.items()):
        d = f[diffcols].to_numpy(float)
        im = ax.imshow(d, cmap="RdBu_r", vmin=-vmax, vmax=vmax, aspect="auto")
        ax.set_xticks(range(len(diffcols))); ax.set_xticklabels([x.replace(" | ", "\n").replace(" diff pp", "") for x in diffcols], rotation=60, ha="right", fontsize=7)
        ax.set_yticks(range(len(f))); ax.set_yticklabels(f.index, fontsize=8); ax.set_title(c)
        for i in range(d.shape[0]):
            for j in range(d.shape[1]):
                if np.isfinite(d[i, j]):
                    ax.text(j, i, f"{d[i, j]:+.1f}", ha="center", va="center", fontsize=7, color="white" if abs(d[i, j]) > 0.6 * vmax else "black")
    fig.colorbar(im, ax=axes, shrink=0.8, label="model - thesis (pp)")
    fig.suptitle("Generating-technology shares: model minus thesis, percentage points", fontsize=10, y=1.04)
    fig.savefig(path, dpi=160, bbox_inches="tight"); plt.close(fig)


def heatmap_xlsx(frames, path):
    from openpyxl.formatting.rule import ColorScaleRule
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for c, f in frames.items():
            f.round(3).to_excel(xw, sheet_name=c)
            ws = xw.sheets[c]
            for j, col in enumerate(f.columns, start=2):
                rng = f"{ws.cell(2, j).coordinate}:{ws.cell(1 + len(f), j).coordinate}"
                if "diff pp" in col or col.startswith("MODEL"):
                    ws.conditional_formatting.add(rng, ColorScaleRule(start_type="num", start_value=-10, start_color="2166AC",
                                                  mid_type="num", mid_value=0, mid_color="FFFFFF", end_type="num", end_value=10, end_color="B2182B"))
                else:
                    ws.conditional_formatting.add(rng, ColorScaleRule(start_type="num", start_value=0, start_color="FFFFFF",
                                                  end_type="num", end_value=100, end_color="1B7837"))
            ws.column_dimensions["A"].width = 30
            for j in range(2, len(f.columns) + 2):
                ws.column_dimensions[ws.cell(1, j).column_letter].width = 22


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tables_dir", required=True)
    ap.add_argument("--results", default="", help="unused here; accepted so run.bat can pass the same options")
    ap.add_argument("--key", default="")
    ap.add_argument("--out", default="validation_report")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    frames, long = {}, []
    for c in S.COUNTRIES:
        f0, f1 = _pick(a.tables_dir, f"{c}2022*disaggregated.csv", a.key), _pick(a.tables_dir, f"{c}*disaggregated_2030BAU.csv", a.key)
        if not f0 or not f1:
            print(f"{c}: tables not found"); continue
        s0, bau = pd.read_csv(f0[0], index_col=0), pd.read_csv(f1[0], index_col=0)
        df, act = build(c, s0, bau)
        df.round(4).to_csv(os.path.join(a.out, f"{c}_output_shares.csv"))
        act.round(4).to_csv(os.path.join(a.out, f"{c}_output_shares_by_activity.csv"))
        frames[c] = df
        l = df.reset_index(names="group").melt(id_vars="group", var_name="measure", value_name="value"); l.insert(0, "country", c); long.append(l)
        print(f"\n== {c}  ({os.path.basename(f1[0])})"); print(df.round(2).T.to_string())
    if frames:
        pd.concat(long).to_csv(os.path.join(a.out, "output_share_comparison.csv"), index=False)
        heatmap_png(frames, os.path.join(a.out, "output_share_heatmap.png"))
        heatmap_xlsx(frames, os.path.join(a.out, "output_share_heatmap.xlsx"))
        print(f"\nwritten to {a.out}: output_share_comparison.csv, output_share_heatmap.png / .xlsx, <C>_output_shares*.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
