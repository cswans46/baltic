"""Gas, steam and air-conditioning (GDT) sized as in the thesis (Wolsky weights of Appendix 1) versus sized by GTAP.
Runs model/gdt_resize.py and model/run_scenarios.py on the resized tables (results in res_gdt/) and writes diag_gdt.csv."""
import os as _os
W = _os.path.dirname(_os.path.abspath(__file__)).replace("\\", "/")
MODEL = _os.path.normpath(_os.path.join(W, "..")).replace("\\", "/")

import sys, types, os, runpy, glob
for m in ["gams", "gams.transfer"]: sys.modules[m] = types.ModuleType(m)
sys.path.insert(0, MODEL)
import pandas as pd
import scenarios as S
import gdt_resize as G
RES = (__import__("os").environ.get("BALTIC_RESULTS") or W + "/res/scenario_results_gtap_full_balanced").replace("\\", "/"); KEY = __import__("os").environ.get("BALTIC_KEY") or "gtap_full"; OUT = W + "/res_gdt"
os.makedirs(OUT + "/tables", exist_ok=True)
sys.argv = ["gdt_resize.py", "--tables_dir", RES + "/tables", "--src_key", KEY, "--key", "gtapgdt", "--out", OUT + "/tables"]
G.main()
os.chdir(MODEL)
sys.argv = ["run_scenarios.py", "--tables_dir", OUT + "/tables", "--out", OUT, "--key", "gtapgdt", "--balance_techs", "--emission_unit", "t",
            "--price_json", MODEL + "/scenario_data/price_projection_2030_for_scenarios.json", "--adequacy_json", MODEL + "/scenario_data/adequacy_eps.json",
            "--capital_json", RES + "/capital_projection.json", "--emp_coef_dir", RES]
runpy.run_path(MODEL + "/run_scenarios.py", run_name="__main__")
rows = []
for c in ("EST", "LVA", "LTU"):
    for tag, d, key in (("GTAP (headline)", RES, KEY), ("GDT thesis-sized", OUT, "gtapgdt")):
        q = pd.read_csv(f"{d}/{c}_quantity_scenarios.csv", index_col=0)
        s0 = pd.read_csv(f"{d}/tables/{c}2022_{key}_baseline_disaggregated.csv", index_col=0)
        bau = pd.read_csv(f"{d}/tables/{c}2022_{key}_baseline_disaggregated_2030BAU.csv", index_col=0)
        blk = [b for b in G.BLOCK if b in s0.columns]
        fd = S.fd_domestic_columns(bau)
        rows.append(dict(country=c, variant=tag,
                         gdt_share_D35_pct=100 * s0.loc["OUTPUT", "GDT"] / s0.loc["OUTPUT", blk].sum(),
                         gdt_fd_2030=float(bau.loc["DOM_GDT", fd].sum()), elec_demand_BAU=q.loc["S1", "elec_demand"],
                         uplift_S3_pct=100 * (q.loc["S3", "elec_demand"] / q.loc["S2", "elec_demand"] - 1),
                         dEmis_S2=100 * (q.loc["S2", "emissions_total"] / q.loc["S1", "emissions_total"] - 1),
                         dEmis_S3=100 * (q.loc["S3", "emissions_total"] / q.loc["S1", "emissions_total"] - 1),
                         dImp_S2=100 * (q.loc["S2", "import_dependence"] / q.loc["S1", "import_dependence"] - 1),
                         dImp_S3=100 * (q.loc["S3", "import_dependence"] / q.loc["S1", "import_dependence"] - 1),
                         dOut_S2=100 * (q.loc["S2", "output"] / q.loc["S1", "output"] - 1)))
pd.DataFrame(rows).to_csv(W + "/diag_gdt.csv", index=False)
print(pd.DataFrame(rows).round(2).to_string())
