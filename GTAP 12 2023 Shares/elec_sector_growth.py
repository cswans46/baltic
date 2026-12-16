"""
Electricity use by buyer group in the 2030 BAU (mixed closure): growth rates below the national total.

Why: the BAU keeps the 2022 technical coefficients, so every sector's electricity use grows with its own output.  National
projections say something else: households' electricity use falls with renovation, industry electrifies.  This module lets the
electricity use of each buyer group follow a projected rate instead.

Groups (REF2020 / PRIMES final-energy sectors, mapped to the model's sectors):
    EII          energy-intensive industry:   C17_18 C20 C23 C24A C24B   (PRIMES: iron & steel, non-ferrous, chemicals,
                                              non-metallic minerals, pulp & paper)
    OTHER_IND    other industry:              B08 B09 C10T12 ... (rest of B and C except fuels/refining) and F (construction)
    SERVICES     tertiary incl. agriculture:  A*, E, G, I, J*, K, L, M, N, O, P, Q, R, S, T   (PRIMES footnote 8: tertiary includes agriculture)
    TRANSPORT    H49 H50 H51 H52 H53
    HOUSEHOLDS   final demand HFCE, NPISH, DPABR
    (public final demand GGFC follows SERVICES; investment, non-residential consumption and exports follow the national total)
    not touched: the electricity block (generating technologies, HEAT, TnD, GDT) and the energy branch (B05 B06 B07 C19);
    they follow from the demand placed on them.

Input CSV (country,group,growth_2022_2030,...): `growth_2022_2030` of the group's final energy consumption (all fuels) and of the
national total final electricity consumption (group TOTAL).  The shipped file is elec_sector_growth_ref2020.csv (PRIMES REF2020).

Method (all steps are assumptions that can be replaced):
  1. w_g  = 2022 electricity bought by the group in the model table (domestic rows of the generating technologies and TnD).
  2. u    = T * sum_g w_g / sum_g (w_g * e_g)   with e_g the group's energy growth and T the national total factor.  The same
            electrification uplift u is applied to every group: sector energy growth gives the SHAPE across groups, the national
            total gives the LEVEL.  (Published projections do not split electricity by sector - see SOURCES_electricity_demand.md.)
  3. G_g  = u * e_g           growth of the group's electricity use 2022 -> 2030.
  4. buyer sector j in group g: electricity coefficient is scaled by kappa_j = G_g / g_j (g_j = output growth of j), so that
            use_j(2030) = use_j(2022) * G_g.  The extra (or lower) electricity cost is absorbed by value added (output unchanged).
  5. exports (case --export_case; default csv): grow like exports of goods and services (demand_growth.component_factors, EC Autumn 2025 forecast: EST 1.013, LVA 1.037, LTU 1.153)
            unless the CSV has a group EXPORTS (gross electricity exports 2030/2022).  Imports are not set: they follow from the fixed import coefficients.
  6. households' and public final demand for electricity grow by G_HOUSEHOLDS and G_SERVICES.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import scenarios as S
from projection import ACCOUNT_ROWS, table_layout, growth_vectors

GROUPS = ("EII", "OTHER_IND", "SERVICES", "TRANSPORT", "HOUSEHOLDS")
EII = {"C17_18", "C20", "C23", "C24A", "C24B"}
ENERGY_BRANCH = {"B05", "B06", "B07", "C19"}
TRANSPORT = {"H49", "H50", "H51", "H52", "H53"}
HOUSEHOLD_FD = ("HFCE", "NPISH", "DPABR")
PUBLIC_FD = ("GGFC",)


def buyer_group(sector: str, block: set) -> str | None:
    """Group of a buyer sector (None = not adjusted)."""
    if sector in block or sector in ENERGY_BRANCH:
        return None
    if sector in EII:
        return "EII"
    if sector in TRANSPORT:
        return "TRANSPORT"
    if sector[0] in "BCF":
        return "OTHER_IND"
    if sector[0] in "AEGIJKLMNOPQRST":
        return "SERVICES"
    return None


def load_inputs(path: str, country: str) -> tuple[dict, float]:
    d = pd.read_csv(path)
    d = d[d["country"].str.upper() == country].set_index("group")["growth_2022_2030"]
    miss = [g for g in list(GROUPS) + ["TOTAL"] if g not in d.index]
    if miss:
        raise ValueError(f"{country}: {path} lacks groups {miss}")
    return {g: float(d[g]) for g in GROUPS}, float(d["TOTAL"])


def load_export_factor(path: str, country: str, col: str = "growth_2022_2030"):
    """Optional row `EXPORTS` (growth_2022_2030 of gross electricity exports, ratio 2030/2022); None if absent.
    col = 'growth_p10' / 'growth_p90' gives the lower / upper end of the forecast interval (written by forecast_electricity_trade.py)."""
    d = pd.read_csv(path)
    d = d[(d["country"].str.upper() == country) & (d["group"] == "EXPORTS")]
    if not len(d) or col not in d.columns or pd.isna(d[col].iloc[0]):
        return None
    return float(d[col].iloc[0])


EXPORT_CASES = {
    "csv": "median of the export forecast (EXPORTS row; EC growth if the row is absent)",
    "est": "median of the export forecast",
    "est_lo": "lower end (10th percentile) of the export forecast",
    "est_hi": "upper end (90th percentile) of the export forecast",
    "ec": "exports grow like exports of goods and services (EC Autumn 2025)",
    "natfd": "exports grow like national final electricity consumption (REF2020 group TOTAL)",
    "flat": "exports kept at their 2022 level",
}


def elec_rows(s0: pd.DataFrame) -> list:
    techs = list(S.generation_techs(s0)) + (["TnD"] if "DOM_TnD" in s0.index else [])
    return [f"DOM_{t}" for t in techs if f"DOM_{t}" in s0.index]


def group_use(s0: pd.DataFrame) -> pd.Series:
    """2022 electricity bought by each group (model units); households from final demand."""
    _, ind, fd = table_layout(s0)
    rows = elec_rows(s0)
    block = set(S.generation_techs(s0)) | {"HEAT", "TnD", "GDT"}
    use = {g: 0.0 for g in GROUPS}
    for j in ind:
        g = buyer_group(j, block)
        if g:
            use[g] += float(s0.loc[rows, j].sum())
    use["HOUSEHOLDS"] += float(s0.loc[rows, [c for c in fd if c in HOUSEHOLD_FD]].to_numpy(float).sum())
    return pd.Series(use)


def sector_electricity_growth(s0: pd.DataFrame, country: str, path: str) -> pd.DataFrame:
    """Group table: weight, energy growth e_g, electricity growth G_g (shared electrification uplift u)."""
    e, T = load_inputs(path, country)
    w = group_use(s0)
    ev = pd.Series(e)[list(GROUPS)]
    u = T * float(w.sum()) / float((w * ev).sum())
    out = pd.DataFrame({"electricity_2022": w, "share_%": 100 * w / w.sum(), "energy_growth": ev, "electricity_growth": u * ev})
    out.attrs.update(u=u, T=T)
    return out


def sector_electricity_table(s0: pd.DataFrame, country: str, path: str, verbose: bool = True, export_case: str = "csv"):
    """2022 table whose electricity coefficients are those of 2030 (kappa_j), plus the FD column factors.
    Returns (table, fd_col_factors, group table)."""
    grp = sector_electricity_growth(s0, country, path)
    G = grp["electricity_growth"]
    T = grp.attrs["T"]
    g_col = growth_vectors(s0, country)[0]
    _, ind, fd = table_layout(s0)
    rows = elec_rows(s0)
    block = set(S.generation_techs(s0)) | {"HEAT", "TnD", "GDT"}
    t = s0.copy().astype(float)
    kappas = {}
    for j in ind:
        g = buyer_group(j, block)
        if not g:
            continue
        gj = float(g_col.get(j, 1.0)) if hasattr(g_col, "get") else 1.0
        if not np.isfinite(gj) or gj <= 0:
            continue
        use = float(s0.loc[rows, j].sum())
        if use <= 0:
            continue
        k = float(G[g]) / gj
        delta = (k - 1.0) * use
        va = float(s0.loc["VALU", j])
        if va - delta < 0.05 * va:                      # value added cannot absorb it: cap and say so
            k_cap = 1.0 + 0.95 * va / use
            if verbose:
                print(f"  {country}: {j}: electricity coefficient factor {k:.2f} would exhaust value added; capped at {k_cap:.2f}")
            k, delta = k_cap, (k_cap - 1.0) * use
        t.loc[rows, j] = s0.loc[rows, j].to_numpy(float) * k
        t.loc["VALU", j] = va - delta
        if "TTL_INT_FNL" in t.index:
            t.loc["TTL_INT_FNL", j] = s0.loc["TTL_INT_FNL", j] + delta
        kappas[j] = k
    fdf = {c: float(G["HOUSEHOLDS"]) for c in fd if c in HOUSEHOLD_FD}
    fdf.update({c: float(G["SERVICES"]) for c in fd if c in PUBLIC_FD})
    if "EXPO" in fd:
        import demand_growth as DG
        if export_case not in EXPORT_CASES:
            raise ValueError(f"export_case must be one of {sorted(EXPORT_CASES)}")
        xf = None
        if export_case in ("csv", "est"):
            xf = load_export_factor(path, country)             # explicit CSV row EXPORTS wins
        elif export_case == "est_lo":
            xf = load_export_factor(path, country, "growth_p10")
        elif export_case == "est_hi":
            xf = load_export_factor(path, country, "growth_p90")
        elif export_case == "natfd":
            xf = float(T)
        elif export_case == "flat":
            xf = 1.0
        if xf is None:
            if export_case in ("est", "est_lo", "est_hi"):
                raise SystemExit(f"export_case {export_case}: no EXPORTS forecast row (with growth_p10/p90) for {country} in {path}; run forecast_electricity_trade.py --update_csv")
            xf = float(DG.component_factors(country)["exports"])   # default: growth of exports of goods and services (EC Autumn 2025, as for all other goods)
        fdf["EXPO"] = xf
        t.attrs["export_case"], t.attrs["export_factor"] = export_case, xf
    for c in fd:
        fdf.setdefault(c, T)
    if verbose:
        ks = pd.Series(kappas)
        print(f"  {country}: electricity use by buyer group (2022 -> 2030)  u = {grp.attrs['u']:.3f}  national total x{T:.3f}")
        print(grp.round(3).to_string())
        print(f"  {country}: coefficient factors kappa: min {ks.min():.2f}, median {ks.median():.2f}, max {ks.max():.2f} ({len(ks)} sectors)")
    t.attrs["kappa"] = kappas
    return t, fdf, grp
