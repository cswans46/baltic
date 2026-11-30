"""
Runs every scenario of scenarios.py for the three Baltic countries and writes tables to an output folder.

    python run_scenarios.py --tables_dir "<Disaggregated IO>" --out scenario_results \
        [--price_json price_projection_2030.json] [--capital_json capital_2030.json] [--adequacy_json adequacy.json]

Inputs (CSV, produced by application.py / run_projection.py):
    <tables_dir>/<CODE>2022*_disaggregated.csv        2022 table (S0)       (pattern: --s0_glob)
    <tables_dir>/<CODE>*_disaggregated_2030BAU.csv    2030 BAU table (S1)   (pattern: --bau_glob)
    emissions: <CODE>_*_emissions_2022.csv / _2030BAU.csv   (row --emission_row, default 'GHG' else column sums)
Optional JSON files hold the outputs of the price / capital / adequacy routines (see run_extensions below).
"""
from __future__ import annotations
import argparse, glob, json, os
import numpy as np
import pandas as pd

import scenarios as S
from price_model import PriceModel
from projection import growth_vectors

CODES = {"EST": "Estonia", "LVA": "Latvia", "LTU": "Lithuania"}


def _read(path):
    return pd.read_csv(path, index_col=0)


def _emission_intensity(path, table, row="GHG"):
    if not path:
        return None
    e = _read(path)
    v = e.loc[row] if row in e.index else e.sum(axis=0)
    out = table.loc["OUTPUT"].reindex(v.index)
    return (v / out.replace(0, np.nan)).fillna(0.0)


def price_sd_scenarios(bau: pd.DataFrame, country: str, mean_price: float, sd_price: float,
                       kwh_hh: float | None = None, ks=(1, 2, 3), hh_energy=None) -> pd.DataFrame:
    """
    SD-band scenarios: impose delta_k = +/- k*sd/mean on the electricity price of every generating technology in the
    price model (Eq. 50-59), read off the household price-index multipliers (dHPI per unit delta, direct and indirect)
    and apply them to the projected 2030 price: p_k = mean (1+delta_k); household bill change = mean*delta_k*kWh.
    """
    m = PriceModel(bau)
    w = m.household_weights("HFCE", hh_energy)
    rows = []
    for k in [-k for k in ks[::-1]] + [0] + list(ks):
        delta = k * sd_price / mean_price
        if k == 0:
            r = {"delta": 0.0, "dHPI": 0.0, "direct": 0.0, "indirect": 0.0, "multiplier": np.nan, "indirect_multiplier": np.nan}
        else:
            r = S.uniform_price_shock(m, w, delta)
        rows.append({"k_SD": k, "price_EUR_kWh": mean_price * (1 + delta), "delta_%": delta * 100,
                     "dHPI_%": r["dHPI"] * 100, "direct_%": r["direct"] * 100, "indirect_%": r["indirect"] * 100,
                     "multiplier": r["multiplier"], "extra_EUR_per_hh": None if kwh_hh is None else mean_price * delta * kwh_hh})
    return pd.DataFrame(rows).set_index("k_SD")


def capital_sensitivity(s0: pd.DataFrame, country: str, kappa: float, alpha: float = 0.35,
                        two_sided: bool = False) -> pd.DataFrame:
    """Final demand grown with capital-constrained factors instead of Table C1 (see capital_stock.py)."""
    g_col, g_row, _ = growth_vectors(s0, country)
    m = S.IOModel(s0)
    y0 = m.final_demand(s0)
    g = pd.Series({s: g_row.get(f"DOM_{s}", np.nan) for s in m.sectors}).fillna(1.0)
    x_bau = m.output(y0 * g)
    g_Y = float((x_bau.sum()) / m.x0.sum())
    from capital_stock import capital_constrained_factors
    gc = capital_constrained_factors(g, g_Y, kappa, alpha, two_sided)
    x_cap = m.output(y0 * gc)
    return pd.DataFrame({"x_2022": m.x0, "x_BAU": x_bau, "x_capital": x_cap, "d_%": (x_cap / x_bau - 1) * 100})


def adequacy_scenarios(bau: pd.DataFrame, country: str, eps: float, y: pd.Series | None = None) -> dict:
    """Map an expected-unserved-energy share eps to output with the inoperability IO model and the demand-side cut."""
    import adequacy as AD
    m = S.IOModel(bau)
    x = bau.loc["OUTPUT", m.sectors]
    y = m.final_demand(bau) if y is None else y
    inop = AD.inoperability_output_loss(m.A, x, m.elec + [t for t in m.techs if t == "TnD"], eps)
    dem = AD.demand_side_output_loss(m, y, eps)
    return {"inoperability": inop, "demand_side": dem, "total_loss_inoperability": float(inop.output_loss.sum()),
            "total_loss_demand_side": float(dem.output_loss.sum())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tables_dir", required=True)
    ap.add_argument("--out", default="scenario_results")
    ap.add_argument("--s0_glob", default="{code}2022*disaggregated.csv")
    ap.add_argument("--bau_glob", default="{code}*disaggregated_2030BAU.csv")
    ap.add_argument("--emission_row", default="GHG")
    ap.add_argument("--price_json"); ap.add_argument("--capital_json"); ap.add_argument("--adequacy_json")
    ap.add_argument("--pwt", help="Penn World Table xlsx: capital stock is projected per country with g_Y taken from the BAU table")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    price = json.load(open(a.price_json)) if a.price_json else {}
    cap = json.load(open(a.capital_json)) if a.capital_json else {}
    ade = json.load(open(a.adequacy_json)) if a.adequacy_json else {}
    for c in S.COUNTRIES:
        f0 = sorted(glob.glob(os.path.join(a.tables_dir, a.s0_glob.format(code=c))))
        f1 = sorted(glob.glob(os.path.join(a.tables_dir, a.bau_glob.format(code=c))))
        if not f0 or not f1:
            print(f"{c}: tables not found ({a.s0_glob} / {a.bau_glob}) - skipped"); continue
        s0, bau = _read(f0[0]), _read(f1[0])
        e0 = _emission_intensity(next(iter(glob.glob(os.path.join(a.tables_dir, f"{c}*emissions_2022.csv"))), None), s0, a.emission_row)
        e1 = _emission_intensity(next(iter(glob.glob(os.path.join(a.tables_dir, f"{c}*emissions_2030BAU.csv"))), None), bau, a.emission_row)
        summ, tabs, outs = S.run_quantity_scenarios(s0, bau, c, e0, e1)
        summ.to_csv(f"{a.out}/{c}_quantity_scenarios.csv")
        ps, pr = S.run_price_set(bau, c)
        ps.to_csv(f"{a.out}/{c}_price_scenarios.csv"); pr.to_csv(f"{a.out}/{c}_price_by_sector.csv")
        S.monetary_block(c).to_csv(f"{a.out}/{c}_monetary_block_paper_inputs.csv")
        gw = {sc: S.generation_weighted_tariff_shock(bau, c, sc) for sc in ("P1", "P2", "P3", "P4")}
        pd.DataFrame({sc: g["weights"] for sc, g in gw.items()}).to_csv(f"{a.out}/{c}_generation_weights.csv")
        dT_gen = {sc: g["dT_pct"] for sc, g in gw.items()}
        S.monetary_block(c, dT_pct=dT_gen).to_csv(f"{a.out}/{c}_monetary_block_generation_weighted.csv")
        if c in price:
            p = price[c]
            sd = price_sd_scenarios(bau, c, p["mean"], p["sd"], S.TABLE_C6["kWh_hh"][c])
            sd.to_csv(f"{a.out}/{c}_price_sd_bands.csv")
            S.monetary_block(c, T_bau=p["mean"], dT_pct=dT_gen).to_csv(f"{a.out}/{c}_monetary_block_own_projection.csv")
        if a.pwt:
            from eurostat_loader import load_pwt, find_file
            from run_capital_projection import project_country
            pw = load_pwt(find_file(a.pwt, "pwt11")); d = pw[pw.countrycode == c].set_index("year").sort_index()
            gYa = (bau.loc["OUTPUT", S.IOModel(bau).sectors].sum() / s0.loc["OUTPUT", S.IOModel(s0).sectors].sum()) ** (1 / 8) - 1
            kp = project_country(d, float(gYa)); kp.pop("path"); cap[c] = kp
            json.dump(cap, open(f"{a.out}/capital_projection.json", "w"), indent=1)
        if c in cap:
            capital_sensitivity(s0, c, cap[c]["kappa"], cap[c].get("alpha", 0.35)).to_csv(f"{a.out}/{c}_capital_sensitivity.csv")
        if c in ade:
            r = adequacy_scenarios(bau, c, ade[c]["eps"])
            r["inoperability"].to_csv(f"{a.out}/{c}_adequacy_output_loss.csv")
        print(c, "done")


if __name__ == "__main__":
    main()
