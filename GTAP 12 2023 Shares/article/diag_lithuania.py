"""Lithuania (and EE/LV) robustness: how do the RES-E results depend on how the 2030 BAU economy is grown?
 A  current BAU: every sector OUTPUT grown by the Table C1 factor, coefficients re-balanced by RAS (projection.py)
 B  thesis-style BAU (Eq. 68-71): final demand grown by Table C1, coefficients fixed, x = (I-A)^-1 y, thesis Table 4 BAU shares
 C  as B but the electricity final-demand growth is the Penn World Table capital-stock growth factor kappa
    (capital grown at the PIM-projected rate instead of at the Table C1 demand-based electricity factor)
 D  as B but electricity final-demand growth = 1 (no growth in electricity demand)"""
import os as _os
W = _os.path.dirname(_os.path.abspath(__file__)).replace("\\", "/")
MODEL = _os.path.normpath(_os.path.join(W, "..")).replace("\\", "/")

import sys, types, glob, json
for m in ["gams", "gams.transfer"]: sys.modules[m] = types.ModuleType(m)
REPO = MODEL; sys.path.insert(0, REPO)
import pandas as pd, numpy as np
import scenarios as S, run_scenarios as RS
from thesis_bau import thesis_style_bau
from projection import growth_vectors
RES = (__import__("os").environ.get("BALTIC_RESULTS") or W + "/res/scenario_results_gtap_full_balanced").replace("\\", "/")
KEYG = __import__("os").environ.get("BALTIC_KEY") or "*"   # table key of the results (run.bat sets BALTIC_KEY); "*" = any
cap = json.load(open(f"{RES}/capital_projection.json", encoding="utf8"))
rd = lambda p: pd.read_csv(p, index_col=0)
rows = []
def evaluate(tag, c, s0, bau, e0, e1, emp):
    m1 = S.IOModel(bau, e1, emp)
    out = {}
    for sc in ("S1", "S2", "S3"):
        t = bau if sc == "S1" else S.scenario_table(bau, c, sc)
        out[sc] = S.scenario_model(m1, t).indicators(S.scenario_model(m1, t).final_demand(t), table=t)
    r = dict(variant=tag, country=c, elec_growth_output=float(bau.loc["OUTPUT", m1.elec].sum() / s0.loc["OUTPUT", m1.elec].sum()))
    for k in ("output", "GDP", "employment", "emissions_total", "import_dependence"):
        r[f"S1_{k}"] = out["S1"][k]; r[f"d{k}_S2_%"] = 100 * (out["S2"][k] / out["S1"][k] - 1); r[f"d{k}_S3_%"] = 100 * (out["S3"][k] / out["S1"][k] - 1)
    rows.append(r)
for c in ["EST", "LVA", "LTU"]:
    td = f"{RES}/tables"
    s0 = rd(glob.glob(f"{td}/{c}2022_{KEYG}_baseline_disaggregated.csv")[0])
    bauA = rd(glob.glob(f"{td}/{c}2022_{KEYG}_baseline_disaggregated_2030BAU.csv")[0])
    e0 = RS._emission_intensity(glob.glob(f"{td}/{c}2022_{KEYG}_baseline_emissions_2022.csv")[0], s0, "GHG") * 1e-6
    e1 = RS._emission_intensity(glob.glob(f"{td}/{c}2022_{KEYG}_baseline_emissions_2030BAU.csv")[0], bauA, "GHG") * 1e-6
    emp = rd(f"{RES}/{c}_employment_coefficients.csv")["coef"]
    evaluate("A current (RAS, output growth)", c, s0, bauA, e0, e1, emp)
    kappa = cap[c]["kappa"] if "kappa" in cap[c] else cap[c]["k_ratio"]
    m0 = S.IOModel(s0)
    for tag, f in (("B thesis-style, Table C1", None), ("C thesis-style, electricity at capital growth kappa", kappa), ("D thesis-style, no electricity growth", 1.0)):
        _, g_row, _ = growth_vectors(s0, c)
        g = g_row.copy()
        if f is not None:
            for t in m0.elec:
                for pre in ('DOM_', 'IMP_'): g[pre + t] = f
        bau = thesis_style_bau(s0, c, "thesis", g_row=g)
        evaluate(tag, c, s0, bau, e0, e0, emp)
df = pd.DataFrame(rows)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
df.to_csv(W + "/diag_lithuania.csv", index=False)
print(df[["variant", "country", "elec_growth_output", "S1_import_dependence", "dimport_dependence_S2_%", "doutput_S2_%", "dGDP_S2_%", "demissions_total_S2_%", "dimport_dependence_S3_%"]].round(3).to_string())
