"""
Capital stock to 2030 from Penn World Table 11.0 (Feenstra, Inklaar & Timmer 2015), per country.

    python run_capital_projection.py --pwt pwt110.xlsx [--gY_json growth.json] --out scenario_data/capital_2030.json

PWT variables: rnna capital stock and rgdpna real GDP (constant 2021 national prices), delta average depreciation rate,
labsh labour share (capital share alpha = 1 - mean labsh over the last 10 years).
Investment is the PIM-implied I_t = K_{t+1} - (1 - delta_t) K_t (PWT builds rnna with a PIM, so a PIM model is favoured by
construction in-sample; the backtest therefore compares models out-of-sample, but this circularity is stated in the appendix).
GDP growth to 2030: --gY_json {"EST": annual rate, ...} (e.g. the aggregate Table C1 growth from the BAU table); the default is
the 2013-2023 mean PWT real-GDP growth.
Output kappa = K_2030 / K_2022 feeds run_scenarios.py --capital_json.
"""
from __future__ import annotations
import argparse, json
import numpy as np, pandas as pd
import capital_stock as C
from eurostat_loader import load_pwt, find_file


def project_country(d: pd.DataFrame, g: float | None = None, target: int = 2030) -> dict:
    """d: one country's PWT frame indexed by year. g: annual GDP growth to the target (default 10-year PWT mean)."""
    K, Y = d.rnna, d.rgdpna
    I = (K.shift(-1) - (1 - d.delta) * K).dropna()
    if g is None:
        g = (Y.iloc[-1] / Y.loc[Y.index[-11]]) ** (1 / 10) - 1
    proj = C.project_capital(K, Y, I.reindex(d.index), g, target)
    kappa = float(proj["path"].loc[target] / K.loc[2022])
    return {"kappa": kappa, "alpha": float(1 - d.labsh.tail(10).mean()), "model": proj["model"],
            "annual_capital_growth": float(proj["annual_rate"]), "gY_annual": float(g),
            "backtest_mape": proj["backtest_mape"].to_dict(), "path": proj["path"]}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--pwt", required=True); ap.add_argument("--gY_json")
    ap.add_argument("--out", default="scenario_data/capital_2030.json"); ap.add_argument("--target", type=int, default=2030)
    a = ap.parse_args()
    pw = load_pwt(find_file(a.pwt, "pwt11"))
    gY = json.load(open(a.gY_json)) if a.gY_json else {}
    out, rows = {}, []
    for c, d in pw.groupby("countrycode"):
        r = project_country(d.set_index("year").sort_index(), gY.get(c), a.target)
        path = r.pop("path")
        out[c] = r
        rows.append({"country": c, **r["backtest_mape"], "chosen": r["model"], "K2030/K2022": r["kappa"],
                     "capital_growth_%/yr": r["annual_capital_growth"] * 100, "alpha": r["alpha"], "gY_%/yr": r["gY_annual"] * 100})
        path.to_csv(a.out.replace(".json", f"_{c}_path.csv"))
    json.dump(out, open(a.out, "w"), indent=1)
    print(pd.DataFrame(rows).round(4).to_string())


if __name__ == "__main__":
    main()
