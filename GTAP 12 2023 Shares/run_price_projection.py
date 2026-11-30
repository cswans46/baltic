"""
Fit the ARIMA + wild-bootstrap model to long monthly series and write the 2030 mean/SD per country.

    python run_price_projection.py --hicp scenario_data/eurostat_prc_hicp_midx.csv \
         --anchor_xlsx "nrg_pc_204defaultview_spreadsheet.xlsx" [--wholesale_csv monthly_day_ahead.csv] [--exog_csv drivers.csv]

Series (primary): Eurostat HICP electricity index (CP0451), monthly from 1996/97: maximises observations and is a
household *retail* price (tax- and regulation-inclusive) - the object the thesis' household tariff refers to.
The index forecast is converted to EUR/kWh by anchoring the 2025 annual index to the Eurostat nrg_pc_204(_h)
band-DC all-taxes price of the same year.  Secondary: day-ahead wholesale prices (ENTSO-E / Nord Pool, 2013-), where
the SD of wholesale prices is reported as a sensitivity.  Optional exogenous drivers (TTF gas, EUA carbon, wind/hydro
share, demand) go into the ARMAX via --exog_csv; their future paths must be supplied in the same file (column 'x_*',
rows beyond the last observation).
"""
import argparse, json
import numpy as np, pandas as pd
import electricity_price_model as E
from eurostat_loader import load_eurostat_xlsx, household_series

GEO = ["EE", "LV", "LT"]; CC = {"EE": "EST", "LV": "LVA", "LT": "LTU"}


def read_hicp(path):
    d = pd.read_csv(path)
    d = d.rename(columns={c: c.lower() for c in d.columns})
    d["time"] = pd.PeriodIndex(d["time_period"], freq="M")
    return {g: d[d.geo == g].set_index("time")["obs_value"].astype(float).sort_index() for g in GEO}


def thesis_trend_projection(annual: pd.Series, exclude=(2022, 2023), target=2030):
    """Replication of the thesis' method: OLS linear trend on annual means 2015-2025 excluding crisis years."""
    a = annual[(annual.index >= 2015) & (annual.index <= 2025) & (~annual.index.isin(exclude))]
    b = np.polyfit(a.index.to_numpy(float), a.to_numpy(float), 1)
    return float(np.polyval(b, target))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--hicp"); ap.add_argument("--anchor_xlsx", nargs="*", default=[])
    ap.add_argument("--B", type=int, default=999); ap.add_argument("--kind", default="rademacher")
    ap.add_argument("--out", default="price_projection_2030.json"); ap.add_argument("--year", type=int, default=2030)
    a = ap.parse_args()
    hh = household_series([load_eurostat_xlsx(p) for p in a.anchor_xlsx]) if a.anchor_xlsx else None
    hicp = read_hicp(a.hicp)
    out = {}
    for g in GEO:
        r = E.project_to_year(hicp[g], a.year, B=a.B, kind=a.kind, seed=11)
        rel_mean, rel_sd = r["annual_point"], r["annual_boot_sd"]
        last_year_idx = hicp[g][hicp[g].index.year == 2025].mean()
        scale = 1.0
        if hh is not None:
            p25 = hh[(hh.geo == g) & (hh.year == 2025)].value.mean()
            scale = p25 / last_year_idx                    # EUR/kWh per index point
        out[CC[g]] = {"mean": rel_mean * scale, "sd": rel_sd * scale, "sd_analytic_log": r["annual_analytic_se_log"],
                      "order": [r["fit"].p, r["fit"].d, r["fit"].q], "bootstrap": a.kind, "B": a.B,
                      "bootstrap_mean": r["annual_boot_mean"] * scale}
        print(g, out[CC[g]])
        r["order_table"].to_csv(a.out.replace(".json", f"_{g}_order_selection.csv"), index=False)
    json.dump(out, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
