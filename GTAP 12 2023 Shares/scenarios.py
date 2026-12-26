"""
Scenario definitions and runner for the Baltic renewable-electricity IO model.

Every scenario that appears in
  * Mytnik, D., Mukhopadhyay, K. & Swanson, C. (2026) "Renewable energy expansion in the
    Baltic States ..." (Table 3, Appendix C) and
  * Mytnik, D. (2026) McGill MSc thesis, Agricultural Economics (Sections 3.4.1-3.4.3,
    Appendices 8-12, 17)
is defined here, plus the extension scenarios requested for the ISIE 2027 paper
(electricity-price SD bands, capital-constrained growth, planning-reserve-margin and LOLE
adequacy scenarios).  Parameters transcribed from the papers are kept in the *_PARAMS tables
with the table they come from, so that a reviewer can diff them against the PDFs.

Quantity scenarios (indicators: output, GDP, employment, emissions, embodied import dependence)
    S0  2022 baseline                      observed table
    S1  2030 BAU                           projected table (projection.py)
    S2  2030 RES-E                         conventional electricity demand reallocated (Table 4)
    S3  2030 RES-E+                        RES-E plus gas/steam demand moved to wind & solar (Table C3)
    S4  RES-E, adjusted import coefficients  electricity-sector import coefficients cut (Table C4),
                                           'all' electricity sectors or 'renewable' only (thesis Table 13)

Price scenarios (indicator: household price index, thesis Eq. 50-64)
    P0 baseline, P1 conventional tariff pressure (BAU weights), P2 renewable integration cost,
    P3 combined, P4 policy support (RES-E weights)       -> price_model.TARIFF_SHOCKS_PCT (Table C5)

Extension scenarios (this repository)
    PX  SD-band electricity price (electricity_price_model.py + run_extensions.py)
    K   capital-constrained growth (capital_stock.py)
    A   PRM / LOLE adequacy (adequacy.py)
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import equipment_imports as EQ

from price_model import PriceModel, TARIFF_SHOCKS_PCT, TECH_GROUP, tariff_shocks
from projection import table_layout

COUNTRIES = ("EST", "LVA", "LTU")

# How the NECP targets of Table 4 are applied in RES-E / RES-E+:
#   "generation" is the default (the NECP shares are generation mixes); "demand" reproduces the thesis.
#   "demand"      thesis: the shares are final-demand shares; only final demand is reallocated (intermediate sales of the
#                 generating technologies stay as in BAU, so the output mix moves much less than the targets).
#   "generation"  the NECPs state generation (GWh) mixes: every buyer of electricity (industries, T&D, households,
#                 exports) keeps its electricity quantity but buys it at the target generation mix, so the generation
#                 (output) shares of the technologies equal the targets.  Read from BALTIC_NECP_BASIS so that every
#                 script that imports this module (diagnostics, validation, article builders) uses the same basis.
NECP_BASIS = os.environ.get("BALTIC_NECP_BASIS", "generation").strip().lower() or "generation"


def set_necp_basis(basis: str) -> None:
    global NECP_BASIS
    if basis not in ("demand", "generation"):
        raise ValueError("necp basis must be 'demand' or 'generation'")
    NECP_BASIS = basis
    os.environ["BALTIC_NECP_BASIS"] = basis

# ----------------------------------------------------------------------------------------------
# Parameters transcribed from the papers
# ----------------------------------------------------------------------------------------------
# Article Table 4 / thesis Table 6: domestic electricity demand shares (%), wind/solar/hydro/other.
SHARES_PCT = {
    "EST": {"BAU": (8.9, 7.9, 0.3, 82.9), "RES-E": (73.2, 14.1, 0.3, 12.5), "RES-E+": (73.7, 14.2, 0.3, 11.8)},
    "LVA": {"BAU": (3.8, 1.5, 54.7, 40.1), "RES-E": (18.2, 7.2, 54.7, 20.0), "RES-E+": (24.4, 9.6, 48.3, 17.7)},
    "LTU": {"BAU": (38.4, 8.7, 11.8, 41.2), "RES-E": (75.0, 19.0, 2.0, 4.0), "RES-E+": (75.5, 19.1, 2.0, 3.3)},
}
GROUPS = ("wind", "solar", "hydro", "other")
# Article Table 4 totals (million USD) - used only as a validation target.
TABLE4_TOTALS = {"EST": (700.3, 700.3, 738.8), "LVA": (823.5, 823.5, 931.9), "LTU": (851.3, 851.3, 1023.6)}
# Article Table C3: share of gas/steam/air-conditioning final demand moved to renewables (RES-E+).
GAS_REDUCTION = {"EST": 0.10, "LVA": 0.15, "LTU": 0.20}
# Groups receiving the transferred gas demand, pro rata to their RES-E shares.  Reverse-engineered from the
# article's Table 4 (RES-E+ columns): Latvia's hydro share falls 54.7 -> 48.3 (existing hydro is only maintained,
# so it gets no share of the transfer), whereas Lithuania's hydro stays at 2.0 % (it takes part).
TRANSFER_GROUPS = {"EST": ("wind", "solar", "hydro"), "LVA": ("wind", "solar"), "LTU": ("wind", "solar", "hydro")}
# Article Table C4 / thesis Appendix 11.2: electricity-sector import-coefficient reduction (S4).
# NOTE the sources disagree for Estonia: article text and thesis say 40 %, article Table C4 prints 20 %.
IMPORT_COEF_REDUCTION = {"EST": 0.40, "LVA": 0.27, "LTU": 0.50}
IMPORT_COEF_REDUCTION_TABLE_C4 = {"EST": 0.20, "LVA": 0.27, "LTU": 0.50}
# Article Table C6 / thesis Appendix 17 (validation targets and inputs of the monetary block).
TABLE_C6 = {
    "T_BAU": {"EST": 0.2746, "LVA": 0.2733, "LTU": 0.2544},                # EUR/kWh
    "kWh_hh": {"EST": 3617.4, "LVA": 2061.9, "LTU": 3147.3},
    "dT_pct": {"EST": {"P1": 12.43, "P2": 8.02, "P3": 9.93, "P4": -6.11},
               "LVA": {"P1": 4.01, "P2": 1.81, "P3": 3.81, "P4": 0.19},
               "LTU": {"P1": 6.18, "P2": 8.83, "P3": 11.83, "P4": -5.83}},
    "T_scn": {"EST": {"P1": 0.3088, "P2": 0.2967, "P3": 0.3019, "P4": 0.2579},
              "LVA": {"P1": 0.2843, "P2": 0.2783, "P3": 0.2837, "P4": 0.2738},
              "LTU": {"P1": 0.2701, "P2": 0.2769, "P3": 0.2845, "P4": 0.2396}},
}
# Article Table B5 / thesis Appendix 13.
POVERTY = {
    "EST": dict(pop=1_360_745, hh_size=2.35, rate=20.2), "LVA": dict(pop=1_823_500, hh_size=2.23, rate=21.6),
    "LTU": dict(pop=2_884_324, hh_size=2.18, rate=21.5),
}
# Thesis Table 14 (EUR/household; subsidy EUR m) - validation targets.
THESIS_TABLE14 = {
    "EST": {"P1": (123.53, None), "P2": (79.67, 9.32), "P3": (98.68, 11.54), "P4": (-60.67, 0.0)},
    "LVA": {"P1": (22.58, None), "P2": (10.21, 1.80), "P3": (21.48, 3.79), "P4": (1.06, 0.19)},
    "LTU": {"P1": (49.45, None), "P2": (70.71, 20.11), "P3": (94.73, 26.95), "P4": (-46.69, 0.0)},
}
# Discrepancy found while validating: Table C6's weighted shocks for Lithuania P3/P4 (11.83 / -5.83) imply a
# conventional ('other') share of 20 % (3.00 / 15), whereas Table 4 gives 4.0 % under RES-E (-> 9.43 / -8.23).
# Estonia is consistent within 0.04 pt, Latvia exactly.  Reported, not corrected: see Methodology appendix.
KNOWN_TABLE_C6_DISCREPANCY = {("LTU", "P3"): 9.43, ("LTU", "P4"): -8.23}
# Thesis Fig. 12 / article abstract: dHPI (%) under P3, and P-scenario headline values.
THESIS_HPI_P3 = {"EST": 1.32, "LVA": 0.78, "LTU": 1.44}
# Thesis Table 12 / Appendix 15: embodied import-dependence ratios.
THESIS_IMPORT_DEP = {
    "EST": {"2022": 0.448, "BAU": 0.504, "RES-E": 0.427, "RES-E+": 0.426},
    "LVA": {"2022": 0.749, "BAU": 0.749, "RES-E": 0.727, "RES-E+": 0.722},
    "LTU": {"2022": 0.785, "BAU": 0.785, "RES-E": 0.414, "RES-E+": 0.408},
}
# Thesis Table 13 (S4).
THESIS_S4 = {"EST": (0.427, 0.424, 0.426), "LVA": (0.727, 0.596, 0.614), "LTU": (0.414, 0.349, 0.378)}

SCENARIO_CATALOGUE = {
    "S0": "2022 baseline (observed table)",
    "S1": "2030 BAU (Table C1 growth, 2022 generation structure)",
    "S2": "2030 RES-E (conventional demand reallocated to renewables, total constant)",
    "S3": "2030 RES-E+ (RES-E plus gas/steam demand shifted to wind and solar)",
    "S4": "RES-E with reduced electricity-sector import coefficients (all / renewable only)",
    "P0": "No price shock", "P1": "Conventional tariff pressure (BAU shares)",
    "P2": "Renewable integration cost (RES-E shares)", "P3": "Combined P1+P2",
    "P4": "Policy support: renewables down, conventional up",
    "PX": "Electricity-price SD bands around the projected 2030 mean (1, 2, 3 SD)",
    "K": "Capital-constrained growth (capital grows separately from output)",
    "A": "Resource adequacy: planning reserve margin and LOLE-driven unserved energy",
}


# ----------------------------------------------------------------------------------------------
# Table-level helpers
# ----------------------------------------------------------------------------------------------
def group_of(tech: str) -> str | None:
    """wind / solar / hydro / other for generating activities; None for GDT and TnD."""
    g = TECH_GROUP.get(tech)
    if tech == "TnD" or g is None:
        return None
    return {"wind": "wind", "solar": "solar", "hydro": "hydro", "other": "other"}[g]


def fd_domestic_columns(table: pd.DataFrame, exclude=("EXPO",)):
    _, _, fd_cols = table_layout(table)
    return [c for c in fd_cols if c not in exclude]


def generation_techs(table: pd.DataFrame):
    techs, _, _ = table_layout(table)
    return [t for t in techs if group_of(t) is not None]


def electricity_demand(table: pd.DataFrame, exclude=("EXPO",)) -> pd.Series:
    """Domestic final demand (all FD columns but exports) by generating technology."""
    cols = fd_domestic_columns(table, exclude)
    return pd.Series({t: float(table.loc[f"DOM_{t}", cols].sum()) for t in generation_techs(table)})


def group_shares(table: pd.DataFrame, exclude=("EXPO",)) -> pd.Series:
    d = electricity_demand(table, exclude)
    by = d.groupby([group_of(t) for t in d.index]).sum().reindex(GROUPS).fillna(0.0)
    return by / by.sum()


def _split_within_group(table: pd.DataFrame, techs, demand: pd.Series):
    """Weights of each technology inside its group (current demand; output if demand is 0)."""
    w = {}
    for g in GROUPS:
        members = [t for t in techs if group_of(t) == g]
        if not members:
            continue
        base = demand[members].to_numpy(float)
        if base.sum() <= 0:
            base = table.loc["OUTPUT", members].to_numpy(float)
        if base.sum() <= 0:
            base = np.ones(len(members))
        for t, v in zip(members, base / base.sum()):
            w[t] = v
    return pd.Series(w)


def reallocate_electricity(table: pd.DataFrame, target_group_values: dict, exclude=("EXPO",)) -> pd.DataFrame:
    """
    Return a copy of `table` whose generating-technology final demand has the requested
    group totals.  Each FD column of a technology is scaled by the same ratio, so every
    consumer (households, government, investment, ...) is affected proportionally.  A group with
    no current demand receives its target spread over the technologies' FD columns in
    proportion to the total electricity demand by column.
    """
    out = table.copy()
    cols = fd_domestic_columns(table, exclude)
    techs = generation_techs(table)
    demand = electricity_demand(table, exclude)
    within = _split_within_group(table, techs, demand)
    col_mix = table.loc[[f"DOM_{t}" for t in techs], cols].sum(axis=0)
    col_mix = col_mix / col_mix.sum() if col_mix.sum() > 0 else pd.Series(1 / len(cols), index=cols)
    for t in techs:
        tgt = target_group_values[group_of(t)] * within[t]
        row = f"DOM_{t}"
        if demand[t] > 0:
            out.loc[row, cols] = table.loc[row, cols].to_numpy(float) * tgt / demand[t]
        else:
            out.loc[row, cols] = tgt * col_mix.to_numpy(float)
    return out


def generation_group_targets(table: pd.DataFrame, country: str) -> dict:
    """
    Target generation (output) shares by group for the generation basis.  Wind and solar take the NECP shares of
    Table 4 (RES-E column); hydro never grows - it takes min(its BAU generation share, its NECP share), which keeps
    Latvian and Estonian hydro at the model's BAU share and lets Lithuanian hydro fall to 2 %; 'other' is the residual.
    """
    techs = generation_techs(table)
    out = table.loc["OUTPUT", techs].astype(float).clip(lower=0)
    by = out.groupby([group_of(t) for t in techs]).sum().reindex(GROUPS).fillna(0.0)
    cur = by / by.sum()
    nec = np.array(SHARES_PCT[country]["RES-E"], float)
    nec = nec / nec.sum()
    w = {"wind": float(nec[0]), "solar": float(nec[1])}
    w["hydro"] = float(min(cur["hydro"], nec[2]))
    w["other"] = float(1.0 - w["wind"] - w["solar"] - w["hydro"])
    return w


def reallocate_generation(table: pd.DataFrame, target: dict) -> pd.DataFrame:
    """
    Generation-basis reallocation.  For every column (industry, final demand incl. exports) the total electricity
    bought from the generating technologies is kept, but it is bought at the target generation mix (technologies
    inside a group in proportion to their BAU output).  Row sums, hence generation shares, then equal the target.
    """
    out = table.copy().astype(float)
    techs = generation_techs(table)
    rows = [f"DOM_{t}" for t in techs]
    _, ind_cols, fd_cols = table_layout(table)
    cols = [c for c in list(ind_cols) + list(fd_cols) if c in table.columns]
    outp = table.loc["OUTPUT", techs].astype(float).clip(lower=0)
    within = pd.Series(0.0, index=techs)
    for g in GROUPS:
        m = [t for t in techs if group_of(t) == g]
        if m and outp[m].sum() > 0:
            within[m] = outp[m] / outp[m].sum()
    mix = pd.Series({t: target[group_of(t)] * within[t] for t in techs})
    mix = mix / mix.sum()
    col_tot = table.loc[rows, cols].to_numpy(float).sum(axis=0)
    out.loc[rows, cols] = np.outer(mix.to_numpy(), col_tot)
    if "TOTAL" in out.columns:
        out.loc[rows, "TOTAL"] = out.loc[rows, cols].sum(axis=1)
    return out


def _scenario_table_generation(bau: pd.DataFrame, country: str, scenario: str, exclude=("EXPO",),
                               transfer_base: float | None = None) -> pd.DataFrame:
    out = reallocate_generation(bau, generation_group_targets(bau, country))
    if scenario == "S2":
        return out
    # S3: part of the gas, steam and A/C final demand moves to the receiving renewable groups as extra final demand
    sh = np.array(SHARES_PCT[country]["RES-E"], float); sh = sh / sh.sum()
    cols = fd_domestic_columns(bau, exclude)
    gas_rows = [r for r in ("DOM_GDT", "DOM_HEAT") if r in bau.index]
    gas_fd = float(bau.loc[gas_rows, cols].to_numpy(float).sum())
    # transfer_base: gas, steam and A/C final demand (million USD) that the transfer is sized on; default = the table's own
    transfer = GAS_REDUCTION[country] * (gas_fd if transfer_base is None else float(transfer_base))
    techs = generation_techs(bau)
    within = _split_within_group(bau, techs, bau.loc["OUTPUT", techs].astype(float))
    rec = TRANSFER_GROUPS[country]
    ws = sum(sh[GROUPS.index(g)] for g in rec)
    col_mix = out.loc[[f"DOM_{t}" for t in techs], cols].sum(axis=0)
    col_mix = col_mix / col_mix.sum() if col_mix.sum() > 0 else pd.Series(1 / len(cols), index=cols)
    for t in techs:
        g = group_of(t)
        if g in rec:
            out.loc[f"DOM_{t}", cols] = out.loc[f"DOM_{t}", cols].to_numpy(float) + \
                transfer * sh[GROUPS.index(g)] / ws * within[t] * col_mix.to_numpy(float)
    out.loc[gas_rows, cols] = bau.loc[gas_rows, cols].to_numpy(float) * (1 - GAS_REDUCTION[country])
    return out


def scenario_table(bau: pd.DataFrame, country: str, scenario: str, exclude=("EXPO",),
                   paper_shares: bool = False) -> pd.DataFrame:
    """
    Final-demand-modified copy of the BAU table for S2 (RES-E) or S3 (RES-E+).

    paper_shares=True imposes the printed Table 4 shares; False (default) uses the same
    shares but is kept as a switch for validation against shares recomputed elsewhere.
    """
    if scenario == "S1":
        return bau.copy()
    if NECP_BASIS == "generation" and scenario in ("S2", "S3"):
        return _scenario_table_generation(bau, country, scenario, exclude)
    total = float(electricity_demand(bau, exclude).sum())
    sh = np.array(SHARES_PCT[country]["RES-E"], float)
    sh = sh / sh.sum()
    if scenario == "S2":
        return reallocate_electricity(bau, dict(zip(GROUPS, sh * total)), exclude)
    if scenario == "S3":
        gas_rows = [r for r in ("DOM_GDT", "DOM_HEAT") if r in bau.index]      # gas, steam and A/C incl. district heat
        gas_fd = float(bau.loc[gas_rows, fd_domestic_columns(bau, exclude)].to_numpy(float).sum())
        transfer = GAS_REDUCTION[country] * gas_fd
        values = dict(zip(GROUPS, sh * total))
        rec = TRANSFER_GROUPS[country]
        ws = sum(sh[GROUPS.index(g)] for g in rec)
        for g in rec:                                  # transfer follows the RES-E mix of the receiving groups
            values[g] += transfer * sh[GROUPS.index(g)] / ws
        out = reallocate_electricity(bau, values, exclude)
        cols = fd_domestic_columns(bau, exclude)
        out.loc[gas_rows, cols] = bau.loc[gas_rows, cols].to_numpy(float) * (1 - GAS_REDUCTION[country])
        return out
    raise KeyError(f"Unknown quantity scenario {scenario!r}")


def equalize_tech_cost_shares(table: pd.DataFrame) -> pd.DataFrame:
    """
    Thesis Section 3.2.2 (Eq. 17-18): every generating technology has the intermediate-input share of the aggregated
    electricity sector, alpha_k = alpha_elec; only the *composition* of the inputs differs by technology.
    GTAP-Power gives each technology its own cost structure (wind/solar are factor-intensive, thermal plants fuel-
    intensive).  This returns a copy of `table` in which the intermediate purchases (DOM_*, IMP_*, taxes) of each
    generating technology are rescaled so that its intermediate share equals the output-weighted average and value
    added absorbs the difference (OUTPUT is unchanged).  Use it to reproduce the thesis; the default model keeps the
    GTAP technology-specific structures.
    """
    t = table.copy()
    techs = generation_techs(t)
    rows = [r for r in t.index if r not in ("TTL_INT_FNL", "OUTPUT", "VALU")]
    out = t.loc["OUTPUT", techs].astype(float)
    inter = t.loc[rows, techs].astype(float).sum(axis=0)
    alpha_bar = float(inter.sum() / out.sum())
    f = (alpha_bar * out / inter.where(inter > 0)).fillna(1.0)
    t.loc[rows, techs] = t.loc[rows, techs].astype(float).mul(f, axis=1)
    t.loc["TTL_INT_FNL", techs] = t.loc[rows, techs].sum(axis=0)
    t.loc["VALU", techs] = out - t.loc["TTL_INT_FNL", techs]
    return t


# ----------------------------------------------------------------------------------------------
# Leontief quantity model with the paper's indicators
# ----------------------------------------------------------------------------------------------
@dataclass
class IOModel:
    """Domestic Leontief system of one balanced table (coefficients from its OUTPUT row)."""
    table: pd.DataFrame
    emission_intensity: pd.Series | None = None     # tonnes (CO2e) per unit output, by sector
    employment_coef: pd.Series | None = None        # jobs per unit output, by sector
    sectors: list = field(init=False)

    def __post_init__(self):
        t = self.table
        self.techs, ind, self.fd_cols = table_layout(t)
        self.sectors = [c for c in ind if f"DOM_{c}" in t.index]
        x = t.loc["OUTPUT", self.sectors].to_numpy(float)
        safe = np.where(x > 0, x, 1.0)
        self.x0 = pd.Series(x, index=self.sectors)
        Z = t.loc[[f"DOM_{s}" for s in self.sectors], self.sectors].to_numpy(float)
        self.A = pd.DataFrame(Z / safe[None, :], index=self.sectors, columns=self.sectors)
        self.A.loc[:, x <= 0] = 0.0
        self.L = pd.DataFrame(np.linalg.inv(np.eye(len(x)) - self.A.to_numpy()),
                              index=self.sectors, columns=self.sectors)
        imp_rows = [r for r in t.index if r.startswith("IMP_") and r != "IMP_OTHER"]
        self.s_hat = pd.Series(t.loc[imp_rows, self.sectors].sum(axis=0).to_numpy(float) / safe, index=self.sectors)
        self.va = pd.Series(t.loc["VALU", self.sectors].to_numpy(float) / safe, index=self.sectors)
        self.elec = [s for s in self.techs if group_of(s) is not None]

    # --- final demand ---------------------------------------------------------------------
    def final_demand(self, table: pd.DataFrame | None = None) -> pd.Series:
        t = self.table if table is None else table
        return pd.Series(t.loc[[f"DOM_{s}" for s in self.sectors], self.fd_cols].sum(axis=1).to_numpy(float),
                         index=self.sectors)

    def output(self, y: pd.Series) -> pd.Series:
        return pd.Series(self.L.to_numpy() @ y.to_numpy(float), index=self.sectors)

    # --- indicators -----------------------------------------------------------------------
    def indicators(self, y: pd.Series, s_hat: pd.Series | None = None, exclude=("EXPO",),
                   table: pd.DataFrame | None = None) -> dict:
        x = self.output(y)
        s = self.s_hat if s_hat is None else s_hat
        tab = self.table if table is None else table
        ye = pd.Series(0.0, index=self.sectors)
        cols = fd_domestic_columns(tab, exclude)
        for t_ in self.elec:
            ye[t_] = tab.loc[f"DOM_{t_}", cols].sum()
        Me = float(s.to_numpy() @ (self.L.to_numpy() @ ye.to_numpy()))
        res = {"output": float(x.sum()), "GDP": float((self.va * x).sum()),
               "elec_demand": float(ye.sum()), "embodied_imports": Me,
               "import_dependence": Me / float(ye.sum()) if ye.sum() > 0 else np.nan}
        if self.employment_coef is not None:
            res["employment"] = float((self.employment_coef.reindex(self.sectors).fillna(0) * x).sum())
        if self.emission_intensity is not None:
            e = self.emission_intensity.reindex(self.sectors).fillna(0)
            total_emissions = float((e * x).sum())
            direct_final = float(((e * x).sum()))           # direct = e'x
            res["emissions_total"] = total_emissions
            res["emissions_by_sector"] = e * x
            # indirect = embodied minus direct own-sector (Miller & Blair 2009, Eq. 4 of the paper)
            res["emissions_direct_final_demand"] = float((e * y).sum())
            res["emissions_indirect"] = total_emissions - res["emissions_direct_final_demand"]
            ex = e * x
            res["emissions_electricity"] = float(ex[[t_ for t_ in self.elec]].sum())
            res["emissions_gdt"] = float(ex.get("GDT", 0.0))                      # gas, steam and A/C
            res["emissions_heat"] = float(ex.get("HEAT", 0.0))                    # district heat (heat_split.py); 0 when heat is inside GDT
        return res


def import_coefficients_s4(model: IOModel, country: str, scope: str = "all",
                           reduction: dict | None = None) -> pd.Series:
    """Eq. 74: s_adj = s (1 - theta) for the electricity sectors ('all') or renewable ones only."""
    theta = (reduction or IMPORT_COEF_REDUCTION)[country]
    s = model.s_hat.copy()
    if scope == "all":
        target = [t for t in model.techs if t not in ("GDT", "HEAT")]
    elif scope == "renewable":
        target = [t for t in model.techs if group_of(t) in ("wind", "solar", "hydro")]
    else:
        raise ValueError("scope must be 'all' or 'renewable'")
    s[target] = s[target] * (1.0 - theta)
    return s


def scenario_model(m: "IOModel", tab: pd.DataFrame) -> "IOModel":
    """
    Model whose coefficients belong to the scenario table `tab`.  With the demand basis only final demand changes, so the
    BAU model is reused.  With the generation basis the supplier mix of every buyer's electricity purchases changes
    (intermediate coefficients too), so the scenario needs the coefficients of its own table.
    """
    if NECP_BASIS == "generation" and tab is not m.table:
        return IOModel(tab, m.emission_intensity, m.employment_coef)
    return m


def run_quantity_scenarios(s0: pd.DataFrame, bau: pd.DataFrame, country: str,
                           emission_intensity_2022: pd.Series | None = None,
                           emission_intensity_2030: pd.Series | None = None,
                           employment_coef: pd.Series | None = None,
                           s4_reduction: dict | None = None):
    """S0-S4 indicators. Returns (summary DataFrame, dict of scenario tables, dict of outputs)."""
    m0 = IOModel(s0, emission_intensity_2022, employment_coef)
    m1 = IOModel(bau, emission_intensity_2030 if emission_intensity_2030 is not None else emission_intensity_2022,
                 employment_coef)
    tables = {"S0": s0, "S1": bau}
    for sc in ("S2", "S3"):
        tables[sc] = scenario_table(bau, country, sc)
    rows, outputs = {}, {}
    equip = {c: EQ.equipment_coefficients(s0, country, m1.sectors, group_of, c) for c in EQ.cases()}
    for sc, tab in tables.items():
        m = m0 if sc == "S0" else scenario_model(m1, tab)
        y = m.final_demand(tab)
        ind = m.indicators(y, table=tab)
        outputs[sc] = m.output(y)
        rows[sc] = {k: v for k, v in ind.items() if not isinstance(v, pd.Series)}
        for c, e in equip.items():     # lifecycle import dependence: annualised imported equipment of wind and solar added
            rows[sc][f"import_dependence_equip_{c}"] = m.indicators(y, s_hat=m.s_hat + e, table=tab)["import_dependence"]
    for scope in ("all", "renewable"):
        m2 = scenario_model(m1, tables["S2"])
        s_adj = import_coefficients_s4(m2, country, scope, s4_reduction)
        y = m2.final_demand(tables["S2"])
        ind = m2.indicators(y, s_hat=s_adj, table=tables["S2"])
        outputs[f"S4_{scope}"] = m2.output(y)
        rows[f"S4_{scope}"] = {k: v for k, v in ind.items() if not isinstance(v, pd.Series)}
        for c, e in equip.items():
            rows[f"S4_{scope}"][f"import_dependence_equip_{c}"] = m2.indicators(
                y, s_hat=s_adj + e, table=tables["S2"])["import_dependence"]
    summary = pd.DataFrame(rows).T
    base = summary.loc["S1"]
    for c in ("output", "GDP", "employment", "emissions_total"):
        if c in summary:
            summary[f"d_{c}_vs_BAU_%"] = (summary[c] / base[c] - 1) * 100
    summary["import_dependence_vs_BAU_%"] = (summary["import_dependence"] / base["import_dependence"] - 1) * 100
    for c in equip:
        k = f"import_dependence_equip_{c}"
        summary[f"{k}_vs_BAU_%"] = (summary[k] / base[k] - 1) * 100
    return summary, tables, outputs


# ----------------------------------------------------------------------------------------------
# Price scenarios and the thesis' monetary block
# ----------------------------------------------------------------------------------------------
def weighted_tariff_shock(country: str, scenario: str, shares_pct: dict | None = None) -> float:
    """
    Thesis Eq. 60: dT_s = sum_k theta_k dp_k.  P1 uses BAU generation shares; P2-P4 the RES-E
    shares (thesis 3.4.3 and Table C6).  Returns a percentage.
    """
    shares_pct = shares_pct or SHARES_PCT
    key = "BAU" if scenario == "P1" else "RES-E"
    theta = np.array(shares_pct[country][key], float)
    theta = theta / theta.sum()
    pct = TARIFF_SHOCKS_PCT[country][scenario]
    d = np.array([pct["wind"], pct["solar"], 0.0, pct["other"]], float)
    return float(theta @ d)


def generation_weighted_tariff_shock(bau: pd.DataFrame, country: str, scenario: str) -> dict:
    """
    Average electricity price deviation weighted by generation, technology by technology:
        dT_s = sum_k w_k dp_k,   w_k = x_k / sum_j x_j   over generating activities k (GDT and T&D excluded)
    with dp_k the Table C5 deviation of technology k (hydro 0) and x_k its gross output under the scenario's
    final demand (P1: BAU table; P2-P4: RES-E table, output from the Leontief inverse).  Unlike
    `weighted_tariff_shock` (four group shares of Table 4), this uses every GTAP-Power technology separately.
    Returns {"dT_pct", "weights" (Series), "shocks" (Series, %)}.
    """
    tab = bau if scenario == "P1" else scenario_table(bau, country, "S2")
    m = IOModel(tab)
    x = m.output(m.final_demand(tab))
    techs = [t for t in generation_techs(tab) if t != "TnD"]
    w = x[techs] / x[techs].sum()
    dp = pd.Series(tariff_shocks(country, scenario, techs)).reindex(techs).fillna(0.0) * 100
    return {"dT_pct": float((w * dp).sum()), "weights": w, "shocks": dp}


def monetary_block(country: str, T_bau: float | None = None, kwh_hh: float | None = None,
                   dT_pct: dict | None = None) -> pd.DataFrame:
    """Thesis Eq. 61-64: scenario tariffs, extra annual household bill, subsidy for at-risk households."""
    T_bau = TABLE_C6["T_BAU"][country] if T_bau is None else T_bau
    kwh = TABLE_C6["kWh_hh"][country] if kwh_hh is None else kwh_hh
    p = POVERTY[country]
    hh_poor = p["pop"] * p["rate"] / 100.0 / p["hh_size"]
    rows = {}
    for sc in ("P1", "P2", "P3", "P4"):
        dT = (dT_pct[sc] if dT_pct else weighted_tariff_shock(country, sc)) / 100.0
        T = T_bau * (1 + dT)
        dE = (T - T_bau) * kwh
        rows[sc] = {"dT_%": dT * 100, "tariff_EUR_kWh": T, "extra_EUR_per_hh": dE,
                    "households_at_risk": hh_poor,
                    "subsidy_EUR_m": max(dE, 0.0) * hh_poor / 1e6}
    return pd.DataFrame(rows).T


def run_price_set(bau: pd.DataFrame, country: str, hh_energy: dict | None = None, tnd_mode: str = "average"):
    """
    P0-P4 household price index.  P1 is evaluated with the BAU household expenditure structure,
    P2-P4 with the RES-E structure (thesis 3.4.3).  Returns (summary, prices).

    Transmission and distribution (TnD) exists in GTAP-Power but not in the thesis, where every technology sells
    directly.  tnd_mode decides what TnD's price does:
      "average"      TnD carries the generation-weighted average tariff deviation of the scenario (the retail price of
                     the mixed generation; P1 BAU weights, P2-P4 RES-E weights) - default, closest to the thesis
      "endogenous"   TnD is not shocked; its price follows from the technologies' prices through its input costs
      "conventional" legacy: TnD is treated as a conventional ('other') technology, +15 % in P1/P3/P4 (distorts P2/P4)
    """
    resE = scenario_table(bau, country, "S2")
    model = PriceModel(bau)
    w_bau = model.household_weights("HFCE", hh_energy)
    w_res = PriceModel(resE).household_weights("HFCE", hh_energy)
    rows, prices = [], {}
    for sc in ("P0", "P1", "P2", "P3", "P4"):
        if sc == "P0":
            shocks = {}
        else:
            shocks = tariff_shocks(country, sc, model.techs)
            if tnd_mode == "conventional":
                pass
            else:
                shocks.pop("TnD", None)
                if tnd_mode == "average" and "TnD" in model.sectors:
                    shocks["TnD"] = generation_weighted_tariff_shock(bau, country, sc)["dT_pct"] / 100.0
                elif tnd_mode not in ("average", "endogenous"):
                    raise ValueError(f"tnd_mode {tnd_mode!r}")
        p = model.solve(shocks=shocks)
        w = w_bau if sc in ("P0", "P1") else w_res
        hpi, d, direct, indirect = model.household_price_index(p, w)
        prices[sc] = p
        rows.append({"scenario": sc, "HPI": hpi, "dHPI_%": d * 100, "direct_%": direct * 100,
                     "indirect_%": indirect * 100})
    return pd.DataFrame(rows).set_index("scenario"), pd.DataFrame(prices)


def uniform_price_shock(model: PriceModel, weights: pd.Series, delta: float, include_hydro: bool = True):
    """
    Price-model response to a proportional change `delta` in the electricity price paid by all
    generating technologies (used for the SD-band scenarios).  Returns dict with dHPI, direct,
    indirect (fractions) and the pass-through multipliers per unit of delta.
    """
    techs = [t for t in model.techs if (group_of(t) is not None and (include_hydro or group_of(t) != "hydro")) or t == "TnD"]
    p = model.solve(shocks={t: delta for t in techs})
    hpi, d, direct, indirect = model.household_price_index(p, weights)
    mult = d / delta if delta != 0 else np.nan
    return {"delta": delta, "dHPI": d, "direct": direct, "indirect": indirect,
            "multiplier": mult, "indirect_multiplier": indirect / delta if delta else np.nan}
