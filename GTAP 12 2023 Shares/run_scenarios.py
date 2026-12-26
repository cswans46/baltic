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
import equipment_imports as EQ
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


def price_pct_scenarios(bau: pd.DataFrame, country: str, mean_price: float, pcts: dict,
                        kwh_hh: float | None = None, hh_energy=None) -> pd.DataFrame:
    """Bootstrap-percentile bands of the 2030 price (same mechanics as price_sd_scenarios, levels instead of k*sd):
    delta = p_q / mean - 1 is imposed on every generating technology; dHPI = multiplier * delta."""
    m = PriceModel(bau)
    w = m.household_weights("HFCE", hh_energy)
    rows = []
    for q, p in pcts.items():
        delta = float(p) / mean_price - 1.0
        rr = S.uniform_price_shock(m, w, delta) if abs(delta) > 1e-12 else {"dHPI": 0.0, "direct": 0.0, "indirect": 0.0, "multiplier": np.nan}
        rows.append({"percentile": q, "price_EUR_kWh": float(p), "delta_%": delta * 100, "dHPI_%": rr["dHPI"] * 100,
                     "direct_%": rr["direct"] * 100, "indirect_%": rr["indirect"] * 100, "multiplier": rr["multiplier"],
                     "extra_EUR_per_hh": None if kwh_hh is None else mean_price * delta * kwh_hh})
    return pd.DataFrame(rows).set_index("percentile")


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
    ap.add_argument("--emission_unit", default="t", choices=["t", "kt", "Mt"],
                    help="unit of the emissions files (application.py writes tonnes CO2e); results are reported in Mt")
    ap.add_argument("--key", default="", help="substring selecting one table variant when several exist, e.g. 'eia' or 'gtap_full'")
    ap.add_argument("--thesis_cost_structure", action="store_true",
                    help="give every generating technology the sector-average intermediate share (thesis Eq. 17-18)")
    ap.add_argument("--tnd_mode", default="average", choices=["average", "endogenous", "conventional"],
                    help="how the T&D price reacts in the price scenarios (see scenarios.run_price_set)")
    ap.add_argument("--price_json"); ap.add_argument("--capital_json"); ap.add_argument("--adequacy_json")
    ap.add_argument("--thesis_bau", choices=["off", "thesis", "output", "keep"], default="off",
                    help="rebuild the 2030 BAU as in the thesis (Eq. 68-71): y grows by Table C1, fixed coefficients, x = L y; electricity "
                         "final demand split by Table 4 BAU shares ('thesis'), by 2022 output shares ('output') or left as grown ('keep'); 2022 emission intensities")
    ap.add_argument("--fd_growth", choices=["sector", "demand", "mixed"], default="sector",
                    help="'sector': final demand of each good grows by its Table C1 factor (GVA; electricity = consumption). 'demand': every final-demand "
                         "cell grows by its own demand aggregate (private/public consumption, investment, exports; EC forecast, see demand_growth.py) "
                         "and electricity by the projected consumption factor. 'mixed': Table C1 GVA grows the OUTPUT of every sector outside the electricity "
                         "block; electricity and heat are demand driven (see --elec_calibrate). Needs --thesis_bau")
    ap.add_argument("--elec_sector_csv", help="with --fd_growth mixed (no --elec_calibrate): CSV country,group,growth_2022_2030 with the projected growth of final energy by "
                    "group (EII, OTHER_IND, SERVICES, TRANSPORT, HOUSEHOLDS) and of total final electricity (TOTAL); electricity use of every buyer group then follows "
                    "its own rate (elec_sector_growth.py, SOURCES_electricity_demand.md)")
    ap.add_argument("--export_case", default="csv",
                    help="with --elec_sector_csv: growth of electricity exports: csv/est (forecast median), est_lo/est_hi (10th/90th percentile of the forecast), "
                         "ec (EC exports of goods and services), natfd (national final electricity consumption), flat (2022 level)")
    ap.add_argument("--fd_growth_csv", help="optional CSV country,good,factor overriding the demand growth of single goods (--fd_growth demand); with --fd_growth mixed and no --elec_calibrate, good ELEC / HEAT replaces the electricity / heat final-demand growth")
    ap.add_argument("--elec_calibrate", action="store_true",
                    help="with --fd_growth demand: scale electricity final demand so that total electricity output (intermediate + final) grows by "
                         "the projected consumption factor (thesis Eq. 68 applies the factor to final demand only)")
    ap.add_argument("--fd_extension_pct", type=float, default=None,
                    help="annual real growth of every demand component in 2028-2030 (default: 2027 GDP growth of the country)")
    ap.add_argument("--necp_basis", choices=["demand", "generation"], default=None,
                    help="apply the NECP shares of Table 4 to final demand (thesis) or to generation: every buyer keeps its electricity "
                         "quantity but buys it at the target generation mix (default: BALTIC_NECP_BASIS, else generation)")
    ap.add_argument("--balance_techs", action="store_true",
                    help="rescale the sales row of each generating technology (and GDT/TnD) to equal its OUTPUT so that x = (I-A)^-1 y "
                         "reproduces the table (the disaggregated tables are not row-balanced at technology level)")
    ap.add_argument("--price_imports", choices=["pooled", "fixed"], default="pooled",
                    help="price model: imports priced like the domestic product (pooled, thesis TTL_ rows; default) or at 1 (fixed, legacy)")
    ap.add_argument("--common_column", action="store_true",
                    help="all generating technologies get the output-weighted average input column (tests the Table 8 sign)")
    ap.add_argument("--emp_coef_dir", help="directory with <C>_employment_coefficients.csv from an earlier --tim run; used when the OECD TiM download is not available "
                                           "(valid when sector outputs outside D35 are unchanged, e.g. after gdt_resize.py: D35 jobs per unit of block output are unchanged)")
    ap.add_argument("--tim", help="OECD Trade in Employment (TiM 2025) download: employment coefficients as in the thesis (Eq. 66)")
    ap.add_argument("--pwt", help="Penn World Table xlsx: capital stock is projected per country with g_Y taken from the BAU table")
    a = ap.parse_args()
    import price_model as _PM
    _PM.DEFAULT_IMPORTS = a.price_imports
    if a.necp_basis:
        S.set_necp_basis(a.necp_basis)
    os.makedirs(a.out, exist_ok=True)
    price = json.load(open(a.price_json)) if a.price_json else {}
    cap = json.load(open(a.capital_json)) if a.capital_json else {}
    ade = json.load(open(a.adequacy_json)) if a.adequacy_json else {}
    manifest = {}
    for c in S.COUNTRIES:
        f0 = sorted(glob.glob(os.path.join(a.tables_dir, a.s0_glob.format(code=c))))
        f1 = sorted(glob.glob(os.path.join(a.tables_dir, a.bau_glob.format(code=c))))
        if a.key:
            f0 = [f for f in f0 if a.key.lower() in os.path.basename(f).lower()]
            f1 = [f for f in f1 if a.key.lower() in os.path.basename(f).lower()]
        if not f0 or not f1:
            print(f"{c}: tables not found ({a.s0_glob} / {a.bau_glob}, key '{a.key}') - skipped"); continue
        if len(f0) > 1 or len(f1) > 1:
            print(f"{c}: WARNING several table variants match - using the first; choose with --key.\n  2022: {[os.path.basename(f) for f in f0]}\n  2030: {[os.path.basename(f) for f in f1]}")
        s0, bau = _read(f0[0]), _read(f1[0])
        if a.common_column:
            from thesis_bau import common_column_table
            s0, bau = common_column_table(s0), common_column_table(bau)
        if a.balance_techs:
            from thesis_bau import balance_generation_rows
            s0, _ = balance_generation_rows(s0)
            if a.thesis_bau == "off":
                bau, _ = balance_generation_rows(bau)
        if a.thesis_bau != "off":
            from thesis_bau import thesis_style_bau
            if a.fd_growth == "mixed":
                import demand_growth as DG
                if a.elec_sector_csv:
                    import elec_sector_growth as ESG
                    if a.elec_calibrate:
                        raise SystemExit("--elec_sector_csv replaces --elec_calibrate (the national total is built into the group rates)")
                    s_bau, fdf, grp = ESG.sector_electricity_table(s0, c, a.elec_sector_csv, export_case=a.export_case)
                    grp.to_csv(os.path.join(a.out, f"{c}_elec_sector_growth.csv"))
                    G = DG.mixed_growth_matrix(s_bau, c, calibrate=False, overrides=DG.load_overrides(a.fd_growth_csv, c), fd_elec=fdf)
                    bau = thesis_style_bau(s_bau, c, "keep", impose_shares=False, g_fd=G)
                else:
                    G = DG.mixed_growth_matrix(s0, c, calibrate=a.elec_calibrate, overrides=DG.load_overrides(a.fd_growth_csv, c))
                    bau = thesis_style_bau(s0, c, "keep", impose_shares=False, g_fd=G)
            elif a.fd_growth == "demand":
                import demand_growth as DG
                from growth import growth_factor
                G = DG.fd_growth_matrix(s0, c, DG.load_overrides(a.fd_growth_csv, c), a.fd_extension_pct)
                cal = growth_factor("D_ELEC", c) if a.elec_calibrate else None
                bau = thesis_style_bau(s0, c, a.thesis_bau, impose_shares=a.thesis_bau != "keep", g_fd=G, calibrate_elec=cal)
                DG.summary(s0, G).to_csv(os.path.join(a.out, f"{c}_fd_growth_by_good.csv"))
            else:
                bau = thesis_style_bau(s0, c, a.thesis_bau, impose_shares=a.thesis_bau != "keep")
        if a.thesis_cost_structure:
            s0, bau = S.equalize_tech_cost_shares(s0), S.equalize_tech_cost_shares(bau)
        em_scale = {"t": 1e-6, "kt": 1e-3, "Mt": 1.0}[a.emission_unit]
        ef0 = next(iter(sorted(glob.glob(os.path.join(a.tables_dir, f"{c}*emissions_2022.csv"))
                              if not a.key else [f for f in glob.glob(os.path.join(a.tables_dir, f"{c}*emissions_2022.csv")) if a.key.lower() in os.path.basename(f).lower()])), None)
        ef1 = next(iter(sorted(glob.glob(os.path.join(a.tables_dir, f"{c}*emissions_2030BAU.csv"))
                              if not a.key else [f for f in glob.glob(os.path.join(a.tables_dir, f"{c}*emissions_2030BAU.csv")) if a.key.lower() in os.path.basename(f).lower()])), None)
        e0 = _emission_intensity(ef0, s0, a.emission_row)
        if a.common_column or a.balance_techs or a.thesis_bau != "off":
            # downstream checks (validator, diagnoses, output shares) read these instead of the original tables
            td = os.path.join(a.out, "tables"); os.makedirs(td, exist_ok=True)
            s0.to_csv(os.path.join(td, os.path.basename(f0[0]))); bau.to_csv(os.path.join(td, os.path.basename(f1[0])))
            if ef0:
                E0 = _read(ef0); E0.to_csv(os.path.join(td, os.path.basename(ef0)))
                if ef1:
                    x0_, x1_ = S.IOModel(s0).x0, S.IOModel(bau).x0
                    r_ = (x1_ / x0_.where(x0_ > 0)).fillna(1.0).reindex(E0.columns).fillna(1.0)
                    (E0 * r_ if a.thesis_bau != "off" else _read(ef1)).to_csv(os.path.join(td, os.path.basename(ef1)))
        e1 = e0 if a.thesis_bau != "off" else _emission_intensity(ef1, bau, a.emission_row)   # thesis: constant intensities
        if e0 is not None: e0 = e0 * em_scale          # tonnes (or kt) per USD m  ->  Mt per USD m
        if e1 is not None: e1 = e1 * em_scale
        manifest[c] = {"table_2022": os.path.basename(f0[0]), "table_2030BAU": os.path.basename(f1[0]),
                       "emissions_2022": os.path.basename(ef0) if ef0 else None,
                       "emissions_2030BAU": os.path.basename(ef1) if ef1 else None,
                       "emission_unit_in": a.emission_unit, "emission_unit_out": "Mt",
                       "thesis_cost_structure": a.thesis_cost_structure, "thesis_bau": a.thesis_bau,
                       "common_column": a.common_column, "balance_techs": a.balance_techs, "tnd_mode": a.tnd_mode,
                       "necp_basis": S.NECP_BASIS, "equip_overlay": EQ.overlay_on(), "key": a.key, "fd_growth": a.fd_growth,
                       "elec_calibrate": a.elec_calibrate, "fd_growth_csv": a.fd_growth_csv, "elec_sector_csv": a.elec_sector_csv, "export_case": a.export_case, "price_imports": a.price_imports,
                       "export_factor": (s_bau.attrs.get("export_factor") if a.elec_sector_csv and a.fd_growth == "mixed" else None)}
        emp = None
        if a.tim:
            import employment as EM
            try:
                tim = EM.load_tim(EM.find_tim_file(a.tim))
                secs = S.IOModel(s0).sectors
                emp, cov = EM.employment_coefficients(tim, c, s0.loc["OUTPUT", secs].astype(float))
                cov.to_csv(f"{a.out}/{c}_employment_coefficients.csv")
                print(f"{c}: employment 2022 = {cov.jobs_thousand.sum():.1f} thousand jobs (thesis App. 14.3: "
                      f"{ {'EST': 665.6, 'LVA': 906.1, 'LTU': 1451.4}[c] }); unmatched sectors: "
                      f"{[k for k, v in cov.tim_codes.items() if not v] or 'none'}")
            except (FileNotFoundError, ValueError) as err:
                print(f"{c}: employment skipped - {err}")
        if emp is None and a.emp_coef_dir:
            _f = os.path.join(a.emp_coef_dir, f"{c}_employment_coefficients.csv")
            if os.path.exists(_f):
                emp = pd.read_csv(_f, index_col=0)["coef"]
        summ, tabs, outs = S.run_quantity_scenarios(s0, bau, c, e0, e1, emp)
        summ.to_csv(f"{a.out}/{c}_quantity_scenarios.csv")
        ps, pr = S.run_price_set(bau, c, tnd_mode=a.tnd_mode)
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
            if p.get("pct"):
                price_pct_scenarios(bau, c, p["mean"], p["pct"], S.TABLE_C6["kWh_hh"][c]).to_csv(f"{a.out}/{c}_price_pct_bands.csv")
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
        json.dump(manifest, open(f"{a.out}/run_manifest.json", "w"), indent=1)
        print(c, "done")


if __name__ == "__main__":
    main()
