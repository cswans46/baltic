"""Why is RES-E+ almost identical to RES-E?  Compares the gas/steam/air-conditioning (GDT) final demand of the GTAP tables with the thesis (Table C3)."""
import os as _os
W = _os.path.dirname(_os.path.abspath(__file__)).replace("\\", "/")
MODEL = _os.path.normpath(_os.path.join(W, "..")).replace("\\", "/")

import sys, types, glob
for m in ["gams", "gams.transfer"]: sys.modules[m] = types.ModuleType(m)
REPO = MODEL; sys.path.insert(0, REPO)
import pandas as pd, numpy as np
import scenarios as S
RES = (__import__("os").environ.get("BALTIC_RESULTS") or W + "/res/scenario_results_gtap_full_balanced").replace("\\", "/") + "/tables"
KEYG = __import__("os").environ.get("BALTIC_KEY") or "*"   # table key of the results (run.bat sets BALTIC_KEY); "*" = any
TH = {"EST": 384.86, "LVA": 722.80, "LTU": 861.87}   # thesis / article Table C3 BAU demand (M USD)
for c in ["EST", "LVA", "LTU"]:
    bau = pd.read_csv(glob.glob(f"{RES}/{c}2022_{KEYG}_baseline_disaggregated_2030BAU.csv")[0], index_col=0)
    cols = S.fd_domestic_columns(bau, ("EXPO",))
    GR = [r_ for r_ in ("DOM_GDT", "DOM_HEAT") if r_ in bau.index]      # thesis basis: gas, steam, A/C and heat = one sector
    gdt_fd = float(bau.loc[GR, cols].to_numpy(float).sum()); gdt_x = float(bau.loc["OUTPUT", [g[4:] for g in GR]].sum())
    el = float(S.electricity_demand(bau, ("EXPO",)).sum())
    allfd = bau.loc["DOM_GDT", [x for x in bau.columns if x.startswith("FD") or x in cols]].sum() if False else None
    # GDT final demand incl. exports, and GDT sold to industries
    inter = float(bau.loc[GR, [x for x in bau.columns if x not in cols and x not in ("OUTPUT","TTL_INT_FNL","EXPO")]].to_numpy(float).sum()) if GR else np.nan
    print(c, f"GDT domestic FD {gdt_fd:.1f} | thesis {TH[c]:.1f} | GDT output {gdt_x:.1f} | GDT intermediate sales {inter:.1f} | electricity FD {el:.1f}",
          f"| transfer(10/15/20%) {S.GAS_REDUCTION[c]*gdt_fd:.2f} -> uplift {100*S.GAS_REDUCTION[c]*gdt_fd/el:.3f}% (thesis {100*S.GAS_REDUCTION[c]*TH[c]/el:.2f}% on same base)")
    print("   fd columns:", list(cols))

# ---- RES-E+ calibrated on the thesis' gas/steam/air-conditioning demand (Table C3) -------------------------------------
import json, glob
import run_scenarios as RS
RESD = RES[:-len("/tables")]
rows = []
for c in ["EST", "LVA", "LTU"]:
    td = f"{RESD}/tables"
    s0 = pd.read_csv(glob.glob(f"{td}/{c}2022_{KEYG}_baseline_disaggregated.csv")[0], index_col=0)
    bau = pd.read_csv(glob.glob(f"{td}/{c}2022_{KEYG}_baseline_disaggregated_2030BAU.csv")[0], index_col=0)
    e1 = RS._emission_intensity(glob.glob(f"{td}/{c}2022_{KEYG}_baseline_emissions_2030BAU.csv")[0], bau, "GHG") * 1e-6
    emp = pd.read_csv(f"{RESD}/{c}_employment_coefficients.csv", index_col=0)["coef"]
    m1 = S.IOModel(bau, e1, emp)
    cols = S.fd_domestic_columns(bau, ("EXPO",))
    total = float(S.electricity_demand(bau, ("EXPO",)).sum())
    sh = np.array(S.SHARES_PCT[c]["RES-E"], float); sh /= sh.sum()
    values = dict(zip(S.GROUPS, sh * total))
    rec = S.TRANSFER_GROUPS[c]; ws = sum(sh[S.GROUPS.index(g)] for g in rec)
    transfer = S.GAS_REDUCTION[c] * TH[c]
    for g in rec: values[g] += transfer * sh[S.GROUPS.index(g)] / ws
    if S.NECP_BASIS == "generation":
        # same basis as S2: the NECP mix on generation, with the transfer sized on the thesis' Table C3 demand
        t3 = S._scenario_table_generation(bau, c, "S3", ("EXPO",), transfer_base=TH[c])
    else:
        t3 = S.reallocate_electricity(bau, values, ("EXPO",))
        _gr = [r_ for r_ in ("DOM_GDT", "DOM_HEAT") if r_ in bau.index]
        t3.loc[_gr, cols] = bau.loc[_gr, cols].to_numpy(float) * (1 - S.GAS_REDUCTION[c])
    t2 = S.scenario_table(bau, c, "S2"); t3g = S.scenario_table(bau, c, "S3")
    r = {"country": c, "transfer_M": transfer, "uplift_%": 100 * transfer / total}
    for tag, t in (("S1", bau), ("S2", t2), ("S3_GTAP", t3g), ("S3_thesisC3", t3)):
        _m = S.scenario_model(m1, t)
        ind = _m.indicators(_m.final_demand(t), table=t)
        for k in ("elec_demand", "output", "GDP", "employment", "emissions_total", "import_dependence"):
            r[f"{tag}_{k}"] = ind[k]
    rows.append(r)
df = pd.DataFrame(rows); df.to_csv(W + "/diag_reseplus.csv", index=False)
pd.set_option("display.width", 250)
for c, r in df.set_index("country").iterrows():
    print(c, "uplift %.2f%%" % r["uplift_%"], {k: round(100 * (r[f"S3_thesisC3_{k}"] / r[f"S2_{k}"] - 1), 3) for k in ("elec_demand", "output", "GDP", "employment", "emissions_total", "import_dependence")})
