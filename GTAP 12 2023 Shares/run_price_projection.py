"""
Fit the ARIMA + wild-bootstrap model to the Eurostat price series and write the 2030 mean/SD per country.

    python run_price_projection.py --hicp <prc_hicp_midx xlsx> --nrg <nrg_pc_204 xlsx> [--B 999] [--vintage 2023]

Series
  semi : Eurostat nrg_pc_204 band DC, all taxes and levies, EUR/kWh, semiannual 2007-S2 .. 2026-S1 (38 obs) - the same
         source and band as the thesis; this is the level that enters the monetary block.
  hicp : Eurostat HICP electricity index CP0451 (2015=100), monthly (108 obs in the supplied extract, 2017-01 .. 2025-12);
         converted to EUR/kWh by anchoring the 2025 annual mean index to the 2025 annual mean band-DC price.
Outputs (JSON): per country, per series: 2030 point, bootstrap mean/SD, order, plus the thesis-replication trend and the
vintage-V projection (data truncated at the end of year V; default 2023) used for the 'projections made in 2023' scenarios.
"""
import argparse, json
import numpy as np, pandas as pd
import electricity_price_model as E
from eurostat_loader import load_eurostat_xlsx, household_series, load_hicp_xlsx, find_file, find_files

PCTS = (5, 10, 25, 50, 75, 90, 95)             # bootstrap percentiles of the 2030 price carried to the scenario runner
GEO = ["EE", "LV", "LT"]; CC = {"EE": "EST", "LV": "LVA", "LT": "LTU"}
THESIS_T2030 = {"EE": 0.2746, "LV": 0.2733, "LT": 0.2544}


def thesis_trend_projection(annual: pd.Series, exclude=(2022, 2023), target=2030, first=2015, last=2025):
    """Thesis method: OLS linear trend on annual means 2015-2025 excluding the crisis years."""
    a = annual[(annual.index >= first) & (annual.index <= last) & (~annual.index.isin(exclude))]
    b = np.polyfit(a.index.to_numpy(float), a.to_numpy(float), 1)
    return float(np.polyval(b, target))


def semi_series(hh, g, upto_year=None):
    d = hh[hh.geo == g].sort_values(["year", "semester"])
    if upto_year:
        d = d[d.year <= upto_year]
    return pd.Series(d.value.to_numpy(float), index=(d.year + (d.semester - 1) / 2.0).to_numpy())


def crisis_dummy(index):
    """1 during the 2022-23 energy-price crisis (the years the thesis also excludes), 0 otherwise; future values are 0."""
    if isinstance(index, pd.PeriodIndex):
        yr = np.array([p.year for p in index])
    else:
        yr = np.floor(np.asarray(index, float) + 1e-9)
    return np.isin(yr, (2022, 2023)).astype(float)[:, None]


def _h_semi(index, target):
    last_year, last_sem = int(np.floor(index[-1] + 1e-9)), int(round((index[-1] % 1) * 2)) + 1
    return (target - last_year) * 2 + (2 - last_sem)


def run(args):
    args.hicp = find_file(args.hicp, "prc_hicp")
    # every nrg_pc_204 download in the folder is read (e.g. a long custom extract and the 2021+ default view); duplicates are dropped
    hh = household_series([load_eurostat_xlsx(f) for f in find_files(args.nrg, "nrg_pc_204")])
    hicp = load_hicp_xlsx(args.hicp)
    out = {"meta": {"B": args.B, "bootstrap": args.kind, "vintage": args.vintage, "target": args.year}}
    for g in GEO:
        ann = hh[hh.geo == g].groupby("year").value.mean()
        res = {"thesis_trend_2030": thesis_trend_projection(ann, target=args.year),
               "thesis_published": THESIS_T2030[g],
               "vintage_trend_2030": thesis_trend_projection(ann, exclude=(2022, 2023), last=args.vintage)}
        for tag, upto in (("current", None), ("vintage", args.vintage)):
            s = semi_series(hh, g, upto)
            Xs = crisis_dummy(s.index)
            r = E.project_to_year(s, args.year, B=args.B, kind=args.kind, seed=11, max_p=2, max_q=2, X=Xs,
                                  Xf=np.zeros((_h_semi(s.index, args.year), 1)))
            res[f"semi_{tag}"] = {"mean": r["annual_point"], "boot_mean": r["annual_boot_mean"], "sd": r["annual_boot_sd"],
                                  "sd_pct": r["annual_boot_sd"] / r["annual_point"] * 100, "order": [r["fit"].p, r["fit"].d, r["fit"].q],
                                  "nobs": len(s), "sd_analytic_log_innovation_only": r["annual_analytic_se_log"],
                                  "pctl_5_95": [float(np.percentile(r["ann_paths"], 5)), float(np.percentile(r["ann_paths"], 95))],
                                  "pct": {f"p{q:02d}": float(np.percentile(r["ann_paths"], q)) for q in PCTS}}
            hs = hicp[g] if upto is None else hicp[g][hicp[g].index.year <= upto]
            rh = E.project_to_year(hs, args.year, B=args.B, kind=args.kind, seed=12, max_p=2, max_q=2,
                                   X=crisis_dummy(hs.index), Xf=np.zeros(((args.year - hs.index[-1].year) * 12 + 12 - hs.index[-1].month, 1)))
            base = hs[hs.index.year == hs.index[-1].year].mean()
            p_last = ann[hs.index[-1].year]
            sc = p_last / base                      # EUR/kWh per index point, anchored on the last observed full year
            res[f"hicp_{tag}"] = {"mean": rh["annual_point"] * sc, "boot_mean": rh["annual_boot_mean"] * sc,
                                  "sd": rh["annual_boot_sd"] * sc, "sd_pct": rh["annual_boot_sd"] / rh["annual_point"] * 100,
                                  "order": [rh["fit"].p, rh["fit"].d, rh["fit"].q], "nobs": len(hs),
                                  "pctl_5_95": [float(np.percentile(rh["ann_paths"], 5) * sc), float(np.percentile(rh["ann_paths"], 95) * sc)],
                                  "pct": {f"p{q:02d}": float(np.percentile(rh["ann_paths"], q) * sc) for q in PCTS}}
            rh["order_table"].to_csv(args.out.replace(".json", f"_{g}_hicp_{tag}_orders.csv"), index=False)
        # series used downstream
        res["selected"] = res["semi_current"] if args.primary == "semi" else res["hicp_current"]
        out[CC[g]] = res
        print(g, json.dumps({k: (v if not isinstance(v, dict) else {kk: (round(vv, 4) if isinstance(vv, float) else vv) for kk, vv in v.items()}) for k, v in res.items()}, default=float)[:900])
    json.dump(out, open(args.out, "w"), indent=1, default=float)
    # the scenario runner reads {EST: {mean, sd}}
    json.dump({c: {"mean": out[c]["selected"]["mean"], "sd": out[c]["selected"]["sd"], "pct": out[c]["selected"].get("pct")} for c in CC.values()},
              open(args.out.replace(".json", "_for_scenarios.json"), "w"), indent=1)
    json.dump({c: {"mean": out[c]["semi_vintage"]["mean"], "sd": out[c]["semi_vintage"]["sd"]} for c in CC.values()},
              open(args.out.replace(".json", "_vintage_for_scenarios.json"), "w"), indent=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--hicp", required=True); ap.add_argument("--nrg", required=True)
    ap.add_argument("--B", type=int, default=999); ap.add_argument("--kind", default="rademacher")
    ap.add_argument("--out", default="price_projection_2030.json"); ap.add_argument("--year", type=int, default=2030)
    ap.add_argument("--vintage", type=int, default=2023); ap.add_argument("--primary", default="semi", choices=["semi", "hicp"])
    run(ap.parse_args())
