"""
Collect the case runs of run_cases.py into tidy tables with ranges.

    python collect_cases.py --cases scenario_results_gtapheat_mixedsecdem_cases

Writes into the cases folder:
  cases_long.csv    case, country, metric, value
  cases_wide.csv    one row per country x metric, one column per case
  ranges.csv        central (case est), export interval (est_lo, est_hi), demand-growth range (est, natfd, ec, flat, thesis), structural range
                    (demandbasis, thesiscost, pricefixed) and the price-percentile range of the household price index
Metrics: BAU emissions vs 2022 (%), RES-E / RES-E+ emissions vs BAU (%), BAU output and GDP growth (%), BAU import dependence,
RES-E import dependence and change vs BAU (%), S4 change vs RES-E (%), dGDP and dOutput of RES-E vs BAU (%), dHPI P1..P4 (%).
"""
import argparse, glob, json, os
import numpy as np, pandas as pd

C3 = ["EST", "LVA", "LTU"]
EXPORT_CI = ("est_lo", "est_hi")
DEMAND = ("est", "natfd", "ec", "flat", "thesis")
STRUCT = ("demandbasis", "thesiscost", "pricefixed")


def metrics(d: str, c: str) -> dict:
    q = pd.read_csv(os.path.join(d, f"{c}_quantity_scenarios.csv"), index_col=0)
    m = {}
    g = lambda sc, col: float(q.loc[sc, col])
    m["BAU emissions vs 2022 (%)"] = 100 * (g("S1", "emissions_total") / g("S0", "emissions_total") - 1)
    m["RES-E emissions vs BAU (%)"] = 100 * (g("S2", "emissions_total") / g("S1", "emissions_total") - 1)
    m["RES-E+ emissions vs BAU (%)"] = 100 * (g("S3", "emissions_total") / g("S1", "emissions_total") - 1)
    m["BAU emissions (Mt)"] = g("S1", "emissions_total")
    m["BAU output growth (%)"] = 100 * (g("S1", "output") / g("S0", "output") - 1)
    m["BAU GDP growth (%)"] = 100 * (g("S1", "GDP") / g("S0", "GDP") - 1)
    m["BAU import dependence"] = g("S1", "import_dependence")
    m["RES-E import dependence"] = g("S2", "import_dependence")
    m["RES-E import dependence vs BAU (%)"] = 100 * (g("S2", "import_dependence") / g("S1", "import_dependence") - 1)
    for k, lab in (("low", "low"), ("central", "central"), ("high", "high"), ("central_cost", "central at cost")):
        col = f"import_dependence_equip_{k}"     # lifecycle: annualised imported equipment of wind and solar added (equipment_imports.py)
        if col in q.columns:
            m[f"RES-E import dependence vs BAU, with equipment, {lab} (%)"] = 100 * (g("S2", col) / g("S1", col) - 1)
    if "S4_all" in q.index:
        m["S4 import dependence vs RES-E (%)"] = 100 * (g("S4_all", "import_dependence") / g("S2", "import_dependence") - 1)
    m["RES-E GDP vs BAU (%)"] = 100 * (g("S2", "GDP") / g("S1", "GDP") - 1)
    m["RES-E output vs BAU (%)"] = 100 * (g("S2", "output") / g("S1", "output") - 1)
    p = pd.read_csv(os.path.join(d, f"{c}_price_scenarios.csv"), index_col=0)
    for sc in ("P1", "P2", "P3", "P4"):
        m[f"dHPI {sc} (%)"] = float(p.loc[sc, "dHPI_%"])
    f = os.path.join(d, "run_manifest.json")
    if os.path.exists(f):
        mf = json.load(open(f)).get(c, {})
        if mf.get("export_factor") is not None:
            m["Electricity export factor 2030/2022"] = float(mf["export_factor"])
    return m


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--cases", required=True)
    a = ap.parse_args()
    rows = []
    cases = [os.path.basename(x) for x in sorted(glob.glob(os.path.join(a.cases, "*"))) if os.path.isdir(x)]
    for n in cases:
        for c in C3:
            try:
                for k, v in metrics(os.path.join(a.cases, n), c).items():
                    rows.append((n, c, k, v))
            except FileNotFoundError:
                pass
    L = pd.DataFrame(rows, columns=["case", "country", "metric", "value"])
    L.to_csv(os.path.join(a.cases, "cases_long.csv"), index=False)
    W = L.pivot_table(index=["country", "metric"], columns="case", values="value", sort=False)
    W.to_csv(os.path.join(a.cases, "cases_wide.csv"))
    R = []
    for (c, k), r in W.iterrows():
        have = lambda names: [r[n] for n in names if n in r.index and pd.notna(r[n])]
        ci, dem, st = have(EXPORT_CI), have(DEMAND), have(STRUCT)
        R.append(dict(country=c, metric=k, central=r.get("est", np.nan),
                      export_lo=min(ci) if ci else np.nan, export_hi=max(ci) if ci else np.nan,
                      demand_min=min(dem) if dem else np.nan, demand_max=max(dem) if dem else np.nan,
                      struct_min=min(st + dem[:1]) if st else np.nan, struct_max=max(st + dem[:1]) if st else np.nan))
    pd.DataFrame(R).to_csv(os.path.join(a.cases, "ranges.csv"), index=False)
    # price percentiles of the central run: household price index response
    pr = []
    for c in C3:
        f = os.path.join(a.cases, "est", f"{c}_price_pct_bands.csv")
        if os.path.exists(f):
            d = pd.read_csv(f); d.insert(0, "country", c); pr.append(d)
    if pr:
        pd.concat(pr).to_csv(os.path.join(a.cases, "price_percentile_ranges.csv"), index=False)
    print(f"{len(cases)} cases: {cases}\nwritten: cases_long.csv, cases_wide.csv, ranges.csv" + (", price_percentile_ranges.csv" if pr else ""))


if __name__ == "__main__":
    main()
