"""
Final-demand-driven BAU growth (alternative to the Table C1 'GVA' factors).

Table C1 of the thesis mixes sources: MarketLine / IMF real GVA or GDP growth for every sector, but projected national
electricity CONSUMPTION for the electricity rows.  Applying a GVA factor to final demand of a good is a proxy; this
module instead grows every final-demand cell by the growth of the DEMAND AGGREGATE it belongs to:

    HFCE, NPISH, DPABR            -> private consumption
    GGFC                          -> public (government) consumption
    GFCF                          -> gross fixed capital formation
    INVNT                         -> held constant (inventory changes have no trend)
    EXPO, CONS_NONRES             -> exports of goods and services (non-resident consumption = tourism exports)
    generating technologies       -> D_ELEC (projected electricity consumption, Table C1), except exports -> exports
and every good gets its own growth through the composition of its own final demand (a good sold mostly to
households grows with consumption, a capital good with investment, a traded good with exports).

No public source projects demand good by good for the Baltic states, so the component rates are the European
Commission forecast (Autumn 2025, annual % change, 2023-2027).  2028-2030 are beyond every forecast horizon: the
assumption is that every component grows at the 2027 real-GDP rate (EST 2.0, LVA 1.9, LTU 2.2 %).
Both are replaceable: COMPONENT_PCT / EXTENSION_PCT below, or `overrides` (good -> factor) from a CSV.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import scenarios as S
from projection import ACCOUNT_ROWS, table_layout

YEARS = (2023, 2024, 2025, 2026, 2027)
# European Commission, European Economic Forecast, Autumn 2025 - real annual % change (2023..2027)
COMPONENT_PCT = {
    "EST": {"gdp": (-2.7, -0.1, 0.6, 2.1, 2.0), "private": (-1.3, 0.1, 0.5, 2.6, 2.7), "public": (0.6, 1.8, 1.7, 3.3, 0.3),
            "investment": (2.3, -6.5, 4.3, 7.9, 2.6), "exports": (-9.1, -1.5, 2.1, 2.0, 2.4)},
    "LVA": {"gdp": (-0.9, 0.0, 1.0, 1.7, 1.9), "private": (-0.9, 0.1, 0.3, 1.8, 2.6), "public": (2.5, -0.4, 1.4, 0.2, 0.4),
            "investment": (5.0, -7.0, 10.5, 3.8, 3.7), "exports": (-7.0, 0.1, 0.5, 2.3, 2.4)},
    "LTU": {"gdp": (0.7, 3.0, 2.4, 3.0, 2.2), "private": (-0.1, 3.1, 2.6, 5.6, 2.1), "public": (0.0, 1.6, 0.6, 0.1, 0.1),
            "investment": (11.3, -1.7, 5.1, 4.0, 4.0), "exports": (-3.3, 2.6, 3.2, 2.6, 2.8)},
}
EXTENSION_YEARS = (2028, 2029, 2030)
FD_COMPONENT = {"HFCE": "private", "NPISH": "private", "DPABR": "private", "GGFC": "public", "GFCF": "investment",
                "INVNT": None, "EXPO": "exports", "CONS_NONRES": "exports"}


def component_factors(country: str, extension_pct: float | None = None) -> pd.Series:
    """Cumulative 2022->2030 factor per demand component."""
    comp = COMPONENT_PCT[country]
    ext = comp["gdp"][-1] if extension_pct is None else extension_pct
    out = {}
    for k, v in comp.items():
        f = float(np.prod([1 + p / 100 for p in v])) * (1 + ext / 100) ** len(EXTENSION_YEARS)
        out[k] = f
    return pd.Series(out)


def load_overrides(path: str | None, country: str) -> dict:
    """CSV with columns country,good,factor (good = sector label such as C10T12 or EXTRACTION); factor multiplies all
    non-inventory final demand of that good (DOM_ and IMP_ rows) instead of the component logic."""
    if not path:
        return {}
    d = pd.read_csv(path)
    d = d[d["country"].str.upper() == country]
    return {str(r.good): float(r.factor) for r in d.itertuples()}


def fd_growth_matrix(s0: pd.DataFrame, country: str, overrides: dict | None = None,
                     extension_pct: float | None = None) -> pd.DataFrame:
    """Growth factor per (body row, FD column); rows without own factor use the |value|-weighted column mean."""
    from growth import growth_factor
    _, _, fd_cols = table_layout(s0)
    body = [r for r in s0.index if r not in ACCOUNT_ROWS]
    cf = component_factors(country, extension_pct)
    techs = set(S.generation_techs(s0))
    g_el = growth_factor("D_ELEC", country)
    G = pd.DataFrame(np.nan, index=body, columns=fd_cols)
    for f in fd_cols:
        comp = FD_COMPONENT.get(f, "private")
        base = 1.0 if comp is None else float(cf[comp])
        G[f] = base
        for t in techs:
            r = f"DOM_{t}"
            if r in G.index:
                G.loc[r, f] = g_el if f not in ("EXPO", "INVNT") else base
    for good, fac in (overrides or {}).items():
        for r in (f"DOM_{good}", f"IMP_{good}"):
            if r in G.index:
                for f in fd_cols:
                    if f != "INVNT":
                        G.loc[r, f] = fac
    # free rows (IMP_OTHER, taxes ...): |value|-weighted mean of the good rows in the same column
    sector_rows = [r for r in body if r.startswith(("DOM_", "IMP_")) and r != "IMP_OTHER"]
    free = [r for r in body if r not in sector_rows]
    for f in fd_cols:
        w = np.abs(s0.loc[sector_rows, f].to_numpy(float))
        g = G.loc[sector_rows, f].to_numpy(float)
        G.loc[free, f] = (w * g).sum() / w.sum() if w.sum() > 0 else 1.0
    return G


def summary(s0: pd.DataFrame, G: pd.DataFrame) -> pd.DataFrame:
    """Aggregate FD growth per good (DOM_ rows) implied by the matrix."""
    _, _, fd_cols = table_layout(s0)
    rows = [r for r in G.index if r.startswith("DOM_")]
    v0 = s0.loc[rows, fd_cols].astype(float)
    v1 = v0 * G.loc[rows, fd_cols]
    return pd.DataFrame({"fd_2022": v0.sum(axis=1), "factor": v1.sum(axis=1) / v0.sum(axis=1).where(v0.sum(axis=1).abs() > 0)})


def mixed_growth_matrix(s0: pd.DataFrame, country: str, calibrate: bool = True, verbose: bool = True,
                        overrides: dict | None = None, fd_elec: dict | None = None) -> pd.DataFrame:
    """
    Mixed closure (GVA for the economy, demand for electricity and heat):
      * every sector outside the electricity block (generating technologies, HEAT, TnD) has its OUTPUT grown by the
        Table C1 factor (MarketLine GVA / IMF GDP) - the data used as intended;
      * the electricity block is demand driven: final demand of the technologies grows by k_e, of HEAT by k_h, and the
        block output follows from  (I - A_BB) x_B = A_BX x_X + y_B ;
          calibrate=True : k_e, k_h solved so that total generation grows by the projected consumption factor
                           (Table C1 D_ELEC, intermediate + final use) and HEAT by its Table C1 factor ("all demand");
          calibrate=False: k_e = D_ELEC, k_h = HEAT factor applied to final demand only (thesis Eq. 68); the factors can be
                           replaced by `overrides` {"ELEC": k_e, "HEAT": k_h} (e.g. a final-consumption growth rate of electricity
                           instead of the aggregate demand growth; --fd_growth_csv with good = ELEC or HEAT).  With calibrate=True,
                           ELEC replaces D_ELEC as the target for the growth of total electricity use (intermediate + final);
      * final demand of every other good is the residual y_X = x_X - A_XX x_X - A_XB x_B, spread over its FD columns
        in proportion to 2022 (same for its IMP_ row).
    fd_elec {FD column: factor} (calibrate=False only): the electricity final demand of each FD column grows by its own factor
    (households, public, other) instead of k_e - used by elec_sector_growth (sector-level electricity projections).
    Returns the per-cell growth matrix for thesis_style_bau(g_fd=...) (use impose_shares=False so x_X stays exact).
    """
    from growth import growth_factor
    from projection import growth_vectors
    m0 = S.IOModel(s0)
    g_col = growth_vectors(s0, country)[0]
    _, _, fd_cols = table_layout(s0)
    sec = list(m0.sectors)
    core = [s for s in sec if s in S.generation_techs(s0) or s in ("HEAT", "TnD")]
    A = m0.A
    x0 = m0.x0
    y0 = m0.final_demand()
    g_el = float((overrides or {}).get("ELEC", growth_factor("D_ELEC", country)))       # CSV good ELEC replaces Table C1 D_ELEC
    g_h = growth_factor("HEAT", country) if "HEAT" in sec else 1.0
    techs = [t for t in S.generation_techs(s0)]
    gc = g_col.reindex(sec).fillna(1.0)
    moved = []                                   # goods whose residual final demand collapses join the demand-driven block
    for _ in range(6):
        block = core + moved
        X = [s for s in sec if s not in block]
        xX = x0[X] * gc[X]
        Abb = A.loc[block, block].to_numpy(); Abx = A.loc[block, X].to_numpy()
        base = Abx @ xX.to_numpy()
        Linv = np.linalg.inv(np.eye(len(block)) - Abb)

        def kfac(b_, ke, kh):
            if b_ == "HEAT":
                return kh
            if b_ in core:
                if fd_elec:                      # effective factor of the technology's final demand over its FD columns
                    row = s0.loc[f"DOM_{b_}", fd_cols].astype(float)
                    return float((row * pd.Series({c: fd_elec.get(c, 1.0) for c in fd_cols})).sum() / row.sum()) if abs(row.sum()) > 0 else ke
                return ke
            return gc[b_]

        def solve(ke, kh):
            yb = pd.Series({b_: y0[b_] * kfac(b_, ke, kh) for b_ in block})
            return pd.Series(Linv @ (base + yb.to_numpy()), index=block)

        if fd_elec and calibrate:
            raise ValueError("fd_elec needs calibrate=False")
        if calibrate:
            tgt = np.array([g_el * x0[techs].sum(), g_h * x0["HEAT"] if "HEAT" in block else 0.0])
            f = lambda ke, kh: np.array([solve(ke, kh)[techs].sum(), solve(ke, kh)["HEAT"] if "HEAT" in block else 0.0])
            f11, f21, f12 = f(1, 1), f(2, 1), f(1, 2)
            M = np.column_stack([f21 - f11, f12 - f11])
            if "HEAT" not in block or abs(np.linalg.det(M)) < 1e-12:
                ke = (tgt[0] - f11[0]) / (f21[0] - f11[0]) + 1.0; kh = 1.0
            else:
                ke, kh = np.linalg.solve(M, tgt - f11) + 1.0
        else:
            ke, kh = g_el, float((overrides or {}).get("HEAT", g_h))
        xB = solve(ke, kh)
        yX = xX - A.loc[X, X].to_numpy() @ xX.to_numpy() - A.loc[X, block].to_numpy() @ xB.to_numpy()
        r = pd.Series(1.0, index=X)
        for s_ in X:
            r[s_] = yX[s_] / y0[s_] if abs(y0[s_]) > 1e-6 * max(x0[s_], 1e-9) else gc[s_]
        bad = [s_ for s_ in X if r[s_] < 0.25 and x0[s_] > 0]
        if not bad:
            break
        moved += bad
    if verbose:
        print(f"  {country}: electricity FD scale k_e = {ke:.3f} (D_ELEC {g_el:.3f}), HEAT k_h = {kh:.3f} (target {g_h:.3f}); "
              f"generation x{xB[techs].sum() / x0[techs].sum():.3f}; residual-FD ratio of other goods: min {r.min():.2f}, "
              f"median {r.median():.2f}, max {r.max():.2f}; goods made demand driven because their residual FD collapsed: {moved or 'none'}")
    body = [i for i in s0.index if i not in ACCOUNT_ROWS]
    G = pd.DataFrame(1.0, index=body, columns=fd_cols)
    for s in X:
        for pre in ("DOM_", "IMP_"):
            if f"{pre}{s}" in G.index:
                G.loc[f"{pre}{s}", :] = r[s]
    for b in block:
        for pre in ("DOM_", "IMP_"):
            if f"{pre}{b}" in G.index and (pre == "DOM_" or b in moved):
                G.loc[f"{pre}{b}", :] = kh if b == "HEAT" else ke if b in core else gc[b]
                if fd_elec and b in core and pre == "DOM_":
                    for c_ in fd_cols:
                        G.loc[f"{pre}{b}", c_] = fd_elec.get(c_, ke)
    sector_rows = [i for i in body if i.startswith(("DOM_", "IMP_")) and i != "IMP_OTHER"]
    free = [i for i in body if i not in sector_rows]
    for f in fd_cols:
        w = np.abs(s0.loc[sector_rows, f].to_numpy(float)); g = G.loc[sector_rows, f].to_numpy(float)
        G.loc[free, f] = (w * g).sum() / w.sum() if w.sum() > 0 else 1.0
    G.attrs.update(k_e=float(ke), k_h=float(kh), moved=list(moved))
    return G
