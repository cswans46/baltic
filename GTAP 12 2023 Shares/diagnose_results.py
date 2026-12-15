"""
Diagnose why model results differ from the thesis.  Three sections, one CSV each in --out:

  table8     channel decomposition of the RES-E / RES-E+ change in output and GDP:
               d(output) = sum_k dy_k * m_k,   d(GDP) = sum_k dy_k * g_k
             with dy_k the change in final demand for technology k, m_k the output multiplier (column sum of the Leontief
             inverse) and g_k the GDP multiplier.  Shows which technologies drive the sign, and repeats the calculation
             with the thesis' assumption of an identical intermediate-input share for all technologies (Eq. 17-18).
  prices     household expenditure weights on each electricity activity (incl. T&D), HPI under the three T&D treatments,
             and the implied exposure of the household budget to the shocked prices.
  emissions  2022 emissions by block in Mt (electricity, district heat, other), largest sectors, and the BAU-vs-2022 growth
             split into output growth and intensity / mix change.

    python diagnose_results.py --tables_dir "<IO_ROOT>\\Disaggregated IO" [--key eia] [--out validation_report]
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
import run_scenarios as RS
from price_model import PriceModel


def _pick(tables_dir, pattern, key):
    f = sorted(glob.glob(os.path.join(tables_dir, pattern)))
    if key:
        f = [x for x in f if key.lower() in os.path.basename(x).lower()]
    return f


def multipliers(table):
    m = S.IOModel(table)
    L = m.L
    out = L.sum(axis=0)                                  # output per unit of final demand for column k
    gdp = (m.va.to_numpy()[:, None] * L.to_numpy()).sum(axis=0)
    imp = (m.s_hat.to_numpy()[:, None] * L.to_numpy()).sum(axis=0)
    t = table
    own_va = m.va
    return pd.DataFrame({"own_VA_share": own_va, "own_import_share": m.s_hat, "output_mult": out,
                         "GDP_mult": pd.Series(gdp, index=m.sectors), "import_mult": pd.Series(imp, index=m.sectors)})


def table8(bau, country):
    rows = []
    for label, base in (("GTAP technology cost structures", bau), ("thesis: equal intermediate share", S.equalize_tech_cost_shares(bau))):
        mu = multipliers(base)
        m = S.IOModel(base)
        y1 = m.final_demand(S.scenario_table(base, country, "S1"))
        for sc in ("S2", "S3"):
            y2 = m.final_demand(S.scenario_table(base, country, sc))
            dy = (y2 - y1)
            moved = dy[dy.abs() > 1e-9]
            for k, v in moved.items():
                rows.append(dict(structure=label, scenario=sc, activity=k, group=S.group_of(k), d_final_demand=v,
                                 own_VA_share=mu.loc[k, "own_VA_share"], output_mult=mu.loc[k, "output_mult"],
                                 GDP_mult=mu.loc[k, "GDP_mult"], d_output=v * mu.loc[k, "output_mult"],
                                 d_GDP=v * mu.loc[k, "GDP_mult"]))
    return pd.DataFrame(rows)


def prices(bau, country):
    m = PriceModel(bau); resE = S.scenario_table(bau, country, "S2"); m2 = PriceModel(resE)
    w = pd.DataFrame({"BAU": m.household_weights(), "RES-E": m2.household_weights()}) * 100
    elec = [t for t in m.techs]
    wt = w.loc[elec]
    res = {}
    for mode in ("conventional", "average", "endogenous"):
        ps, _ = S.run_price_set(bau, country, tnd_mode=mode)
        res[mode] = ps[["dHPI_%", "direct_%", "indirect_%"]].drop("P0")
    return wt, res


def emissions(tables_dir, country, key, row="GHG", unit="t"):
    f0 = _pick(tables_dir, f"{country}2022*disaggregated.csv", key); f1 = _pick(tables_dir, f"{country}*disaggregated_2030BAU.csv", key)
    g0 = _pick(tables_dir, f"{country}*emissions_2022.csv", key); g1 = _pick(tables_dir, f"{country}*emissions_2030BAU.csv", key)
    if not (f0 and f1 and g0 and g1):
        return None
    s0, bau = pd.read_csv(f0[0], index_col=0), pd.read_csv(f1[0], index_col=0)
    scale = {"t": 1e-6, "kt": 1e-3, "Mt": 1.0}[unit]
    e_0 = RS._emission_intensity(g0[0], s0, row); e_1 = RS._emission_intensity(g1[0], bau, row)
    m0, m1 = S.IOModel(s0), S.IOModel(bau)
    x0, x1 = m0.x0, m1.x0
    E0, E1 = (e_0 * x0).reindex(m0.sectors).fillna(0) * scale, (e_1 * x1).reindex(m1.sectors).fillna(0) * scale
    cf = (e_0.reindex(m1.sectors).fillna(0) * x1) * scale                 # 2022 intensities on 2030 outputs (thesis BAU logic)
    elec = m0.elec
    blocks = pd.DataFrame({
        "2022_Mt": {"electricity generation": E0[elec].sum(), "GDT (gas, steam, A/C)": E0.get("GDT", 0.0), "HEAT (district heat)": E0.get("HEAT", 0.0), "GDT + HEAT (thesis basis)": E0.reindex(["GDT", "HEAT"]).fillna(0).sum(), "all other sectors": E0.drop(elec + ["GDT", "HEAT"], errors="ignore").sum(), "TOTAL": E0.sum()},
        "2030BAU_Mt": {"electricity generation": E1[elec].sum(), "GDT (gas, steam, A/C)": E1.get("GDT", 0.0), "HEAT (district heat)": E1.get("HEAT", 0.0), "GDT + HEAT (thesis basis)": E1.reindex(["GDT", "HEAT"]).fillna(0).sum(), "all other sectors": E1.drop(elec + ["GDT", "HEAT"], errors="ignore").sum(), "TOTAL": E1.sum()},
        "2030_with_2022_intensities_Mt": {"electricity generation": cf[elec].sum(), "GDT (gas, steam, A/C)": cf.get("GDT", 0.0), "HEAT (district heat)": cf.get("HEAT", 0.0), "GDT + HEAT (thesis basis)": cf.reindex(["GDT", "HEAT"]).fillna(0).sum(), "all other sectors": cf.drop(elec + ["GDT", "HEAT"], errors="ignore").sum(), "TOTAL": cf.sum()}})
    top = pd.DataFrame({"2022_Mt": E0, "2030BAU_Mt": E1, "output_growth_%": (x1 / x0 - 1) * 100,
                        "intensity_change_%": ((e_1 / e_0.replace(0, np.nan) - 1) * 100).reindex(m0.sectors)}).sort_values("2022_Mt", ascending=False).head(12)
    # balance check: the scenario model computes x = L y; emissions in the validator use that x, this block uses the table OUTPUT.
    # They coincide only if the table is balanced (OUTPUT = Z.1 + final demand incl. exports).
    for lab, mm, ee in (("2022", m0, e_0), ("2030BAU", m1, e_1)):
        xl = mm.output(mm.final_demand())
        ratio = (xl / mm.x0.replace(0, np.nan)).reindex(mm.elec + ["GDT", "HEAT"]).round(3)
        print(f"   balance check {lab}: x=L*y / table OUTPUT on D35 activities -> {ratio.to_dict()}")
        print(f"   {lab}: emissions with x=L*y = {(ee.reindex(mm.sectors).fillna(0) * xl).sum() * scale:.3f} Mt "
              f"vs table OUTPUT {(ee.reindex(mm.sectors).fillna(0) * mm.x0).sum() * scale:.3f} Mt")
    return blocks, top, (E1.sum() / E0.sum() - 1) * 100, (cf.sum() / E0.sum() - 1) * 100, (x1.sum() / x0.sum() - 1) * 100


def emission_channels(tables_dir, country, key, row="GHG", unit="t"):
    """Where the RES-E emission cut comes from: the NECP generation mix is imposed on one group of buyers at a time
    (households/government/investment, exports, intermediate purchases of sectors) and on all of them (the generation basis)."""
    f1 = _pick(tables_dir, f"{country}*disaggregated_2030BAU.csv", key); g1 = _pick(tables_dir, f"{country}*emissions_2030BAU.csv", key)
    if not (f1 and g1):
        return None
    bau = pd.read_csv(f1[0], index_col=0)
    scale = {"t": 1e-6, "kt": 1e-3, "Mt": 1.0}[unit]
    e = RS._emission_intensity(g1[0], bau, row)
    techs = S.generation_techs(bau); rows = [f"DOM_{t}" for t in techs]
    _, ind, fd = S.table_layout(bau)
    target = S.generation_group_targets(bau, country)
    full = S.reallocate_generation(bau, target)
    groups = {"domestic final demand (HH, government, investment)": [c for c in fd if c != "EXPO"],
              "exports": [c for c in fd if c == "EXPO"],
              "intermediate purchases of sectors": [c for c in ind]}
    other = [q for q in techs if S.group_of(q) == "other"]

    def total(tab):
        m = S.IOModel(tab, e, None)
        x = m.output(m.final_demand())
        ex = (e.reindex(m.sectors).fillna(0) * x) * scale
        return float(ex.sum()), float(ex[m.elec].sum()), x
    base, base_el, xb = total(bau)
    out = [("BAU 2030", base, base_el, 0.0, np.nan)]
    for lab, cols in groups.items():
        t = bau.copy(); cols = [c for c in cols if c in bau.columns]
        t.loc[rows, cols] = full.loc[rows, cols]
        tot, el, x = total(t)
        out.append((f"mix imposed on: {lab}", tot, el, (tot / base - 1) * 100, float(x[other].sum() / xb[other].sum() - 1) * 100))
    tot, el, x = total(full)
    out.append(("mix imposed on all buyers (generation basis)", tot, el, (tot / base - 1) * 100, float(x[other].sum() / xb[other].sum() - 1) * 100))
    df = pd.DataFrame(out, columns=["case", "total_Mt", "generation_Mt", "total_vs_BAU_%", "thermal_output_vs_BAU_%"])
    share = {lab: float(bau.loc[rows, [c for c in cols if c in bau.columns]].to_numpy(float).sum()) for lab, cols in groups.items()}
    tot_g = sum(share.values())
    return df, {k: 100 * v / tot_g for k, v in share.items()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tables_dir", required=True)
    ap.add_argument("--key", default="")
    ap.add_argument("--emission_unit", default="t", choices=["t", "kt", "Mt"])
    ap.add_argument("--out", default="validation_report")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    pd.set_option("display.width", 200, "display.max_columns", 30)
    for c in S.COUNTRIES:
        f1 = _pick(a.tables_dir, f"{c}*disaggregated_2030BAU.csv", a.key)
        if not f1:
            print(f"{c}: no 2030 BAU table"); continue
        bau = pd.read_csv(f1[0], index_col=0)
        print(f"\n================ {c}  ({os.path.basename(f1[0])})")
        t8 = table8(bau, c); t8.to_csv(os.path.join(a.out, f"{c}_diag_table8_channels.csv"), index=False)
        print("\n-- Table 8 channels (USD m): change in output and GDP from moving final demand between technologies")
        if S.NECP_BASIS == "generation":
            print("   (generation basis: the intermediate supplier mix also changes; the channels below show the final-demand part only)")
        print(t8.groupby(["structure", "scenario"])[["d_final_demand", "d_output", "d_GDP"]].sum().round(2).to_string())
        print(t8[t8.scenario == "S2"][["structure", "activity", "d_final_demand", "own_VA_share", "output_mult", "GDP_mult", "d_output", "d_GDP"]].round(3).to_string(index=False))
        wt, res = prices(bau, c)
        wt.to_csv(os.path.join(a.out, f"{c}_diag_household_weights.csv"))
        print("\n-- household expenditure weights on electricity activities (% of HFCE)"); print(wt.round(3).to_string())
        print(f"   total electricity exposure BAU {wt['BAU'].sum():.2f} %  RES-E {wt['RES-E'].sum():.2f} %  (thesis implies about 3.5 %)")
        for mode, r in res.items():
            print(f"\n-- dHPI with tnd_mode={mode}"); print(r.round(3).to_string())
            r.to_csv(os.path.join(a.out, f"{c}_diag_hpi_{mode}.csv"))
        em = emissions(a.tables_dir, c, a.key, unit=a.emission_unit)
        if em:
            blocks, top, g_model, g_cf, g_out = em
            blocks.to_csv(os.path.join(a.out, f"{c}_diag_emissions_blocks.csv")); top.to_csv(os.path.join(a.out, f"{c}_diag_emissions_top.csv"))
            print("\n-- emissions by block (Mt CO2e)"); print(blocks.round(3).to_string())
            print(f"   BAU vs 2022: model {g_model:+.1f} %; with 2022 intensities {g_cf:+.1f} %; total output growth {g_out:+.1f} %")
            print("   largest emitters:"); print(top.round(2).to_string())
        ch = emission_channels(a.tables_dir, c, a.key, unit=a.emission_unit)
        if ch:
            df, sh = ch
            df.to_csv(os.path.join(a.out, f"{c}_diag_emission_channels.csv"), index=False)
            print("\n-- RES-E emissions: NECP generation mix imposed on one group of electricity buyers at a time (2030 BAU intensities)")
            print(df.round(2).to_string(index=False))
            print("   share of BAU electricity purchases by buyer group (%): " + ", ".join(f"{k} {v:.1f}" for k, v in sh.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
