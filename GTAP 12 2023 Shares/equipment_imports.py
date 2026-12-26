"""Imported equipment of new wind and solar capacity: an annualised (lifecycle) addition to the import coefficients.

The static model only counts imports bought as intermediate inputs.  Turbines and PV modules are capital goods: they sit in
investment demand, outside the table, and almost all of them are imported (Comtrade 2022-23: PV modules about 330-375 USD per kW
of capacity added in EST, LVA and LTU, 78-97 % from China; wind turbines come from EU manufacturers outside the Baltics).  An
operating-only indicator therefore treats wind and solar as nearly import free and understates their import content.

Here the equipment is annualised like capital: per kW and year the imported equipment is  capex * import_share * CRF  (USD),
and per unit of model output it is that divided by the output value of one kW and year (CF * 8760 kWh * unit value, the unit
value being the group's 2022 table output divided by its 2022 JRC-IDEES generation, as in Table 8).  Adding it to the import
coefficient of the wind and solar activities gives a lifecycle import dependence  ID_eq = (s + e)' L y^e / sum(y^e).

Parameters are cases (low / central / high).  Sources: IRENA (2025) Renewable power generation costs in 2024 (global weighted-average
total installed cost: 691 USD/kW solar PV, 1,041 USD/kW onshore wind; European costs are higher), JRC CETO wind report 2025
(POLES-JRC 962 EUR/kW global), WindEurope 2024 (EUR 33bn financed 19.9 GW, blended with offshore), UN Comtrade (HS 854142/854143 PV
cells and modules, 850440 converters, 850231 wind generating sets).  The wind import share of capex (turbine and components, all
made outside the Baltics) is an assumption: the JRC report does not give it.  All inputs can be overridden with the environment
variable BALTIC_EQUIP_JSON, a JSON object {case: {key: value}}.
"""
import json
import os

import numpy as np
import pandas as pd

DISCOUNT = 0.06
LIFE_YEARS = 25
CRF = DISCOUNT / (1.0 - (1.0 + DISCOUNT) ** (-LIFE_YEARS))      # capital recovery factor, 0.0782

CASES = {
    "low":     {"capex_wind": 1050.0, "imp_wind": 0.45, "capex_solar": 800.0,  "imp_solar": 0.45},
    "central": {"capex_wind": 1300.0, "imp_wind": 0.60, "capex_solar": 900.0,  "imp_solar": 0.55},
    "high":    {"capex_wind": 1700.0, "imp_wind": 0.70, "capex_solar": 1000.0, "imp_solar": 0.65},
    # Upper bound: the central parameters, but the output of wind and solar is valued at its own annual cost of supply
    # (capex * CRF + O&M, per kWh) instead of at the 2022 table price, which in the energy crisis was 3-4 times higher.
    "central_cost": {"capex_wind": 1300.0, "imp_wind": 0.60, "capex_solar": 900.0, "imp_solar": 0.55, "basis": "cost",
                     "om_wind": 40.0, "om_solar": 15.0},
}
CF = {"wind": 0.28, "solar": 0.11}                              # Baltic capacity factors (JRC-IDEES 2021-23: wind 23-27 %, PV 12-13 %)
# JRC-IDEES 2022 generation (GWh) of wind and solar, thesis App. 2 (same constants as article/analyze.py JRC_GWH)
JRC_GWH_2022 = {"EST": {"wind": 668.0, "solar": 596.0}, "LVA": {"wind": 190.0, "solar": 75.0}, "LTU": {"wind": 1512.0, "solar": 342.0}}


def overlay_on() -> bool:
    """The scenario-stage overlay (an indicator-only sensitivity) is switched off when the equipment is already in the tables
    (heat_split.py --equip_case ...), so that it is not counted twice.  run.bat sets BALTIC_EQUIP_OVERLAY=off then."""
    return os.environ.get("BALTIC_EQUIP_OVERLAY", "on").lower() != "off"


def cases():
    if not overlay_on():
        return {}
    out = {k: dict(v) for k, v in CASES.items()}
    raw = os.environ.get("BALTIC_EQUIP_JSON")
    if raw:
        for k, v in json.loads(raw).items():
            out.setdefault(k, dict(CASES["central"])).update(v)
    return out


def equipment_coefficients(s0: pd.DataFrame, country: str, sectors, group_of, case: str = "central") -> pd.Series:
    """Annualised equipment imports per unit of output of each wind / solar activity (zero elsewhere), from the 2022 table s0."""
    p = cases()[case]
    e = pd.Series(0.0, index=list(sectors))
    for grp in ("wind", "solar"):
        techs = [t for t in sectors if group_of(t) == grp]
        if not techs:
            continue
        out22 = float(s0.loc["OUTPUT", techs].sum())                              # million USD
        gwh22 = JRC_GWH_2022[country][grp]
        if out22 <= 0 or gwh22 <= 0:
            continue
        kwh_per_kw = CF[grp] * 8760.0
        imported_usd_per_kw_yr = p[f"capex_{grp}"] * p[f"imp_{grp}"] * CRF
        if p.get("basis", "table") == "cost":
            unit_value = (p[f"capex_{grp}"] * CRF + p[f"om_{grp}"]) / kwh_per_kw          # USD per kWh at cost of supply
        else:
            unit_value = out22 / gwh22                                                # million USD per GWh = USD per kWh
        e[techs] = imported_usd_per_kw_yr / (kwh_per_kw * unit_value)
    return e


# ---------------------------------------------------------------------------------------------------------------------
# Structural treatment: the imported equipment is put into the 2022 table (before the 2030 projection and its RAS)
# ---------------------------------------------------------------------------------------------------------------------
STRUCT_GROUP = {"WindBL": "wind", "SolarP": "solar"}
FUEL_IMPORT_ROWS = ("IMP_B05", "IMP_B06", "IMP_C19")      # imported fuels stay where they are
NOT_SHIFTED = ("IMP_OTHER", "IMP_D")                       # other imports and imported electricity are not touched
GEN_TECHS = ("NuclearBL", "CoalBL", "GasBL", "HydroBL", "OilBL", "OtherBL", "GasP", "HydroP", "OilP")


def equipment_import_flow(country: str, group: str, case: str = "central") -> float:
    """Annualised imported equipment of the 2022 stock-flow of a group, million USD per year:
    capex x import share x CRF / (capacity factor x 8760 h) x 2022 JRC generation.  It does not depend on the table price of electricity."""
    p = cases_all()[case]
    usd_per_kwh = p[f"capex_{group}"] * p[f"imp_{group}"] * CRF / (CF[group] * 8760.0)
    return usd_per_kwh * JRC_GWH_2022[country][group]          # USD/kWh x GWh = million USD


def cases_all():
    out = {k: dict(v) for k, v in CASES.items()}
    raw = os.environ.get("BALTIC_EQUIP_JSON")
    if raw:
        for k, v in json.loads(raw).items():
            out.setdefault(k, dict(CASES["central"])).update(v)
    return out


def apply_structural_equipment(tab: pd.DataFrame, country: str, case: str = "central", verbose: bool = True):
    """Return the table with the annualised imported equipment of wind and solar inside their columns.

    The technology split of the aggregate electricity column's imports is not observed.  Here the non-fuel imports of the wind and solar
    columns are raised by the annualised imported equipment and the non-fuel imports of the other technologies are lowered by the same
    amount, so that every import row total and the aggregate of the electricity activities are unchanged.  The amount is spread over the
    non-fuel import rows (machinery, electrical equipment, services; not the rows of imported electricity) in the profile of what the other
    technologies hold, which also makes the shift feasible row by row: every row of the donors is scaled by the same factor.  The donors are the
    other generating technologies; if they do not hold enough, T&D, GDT and HEAT are added.  In each column the change in imports is matched
    by an opposite change in value added (capital income), so column OUTPUT, the domestic rows and all other sectors are unchanged and no
    rebalancing is needed; the 2030 projection and its RAS then grow the new shares like all other coefficients.
    """
    t = tab.copy().astype(float)
    elec_rows = {f"IMP_{c}" for c in (*GEN_TECHS, *STRUCT_GROUP, "TnD", "GDT", "HEAT", "D")}
    nf = [r for r in t.index if str(r).startswith("IMP_") and r not in FUEL_IMPORT_ROWS and r not in NOT_SHIFTED and r not in elec_rows]
    recv = [c for c in STRUCT_GROUP if c in t.columns]
    imp_all = [r for r in t.index if str(r).startswith("IMP_") and r != "IMP_OTHER"]
    adds = {}
    for col in recv:
        grp = STRUCT_GROUP[col]
        if case == "exiobase":      # target total import coefficient (fuel and non-fuel rows, as s_hat) = EXIOBASE direct coefficient
            adds[col] = max(0.0, exiobase_direct(country, grp) * float(t.loc["OUTPUT", col]) - float(t.loc[imp_all, col].sum()))
        else:
            adds[col] = equipment_import_flow(country, grp, case)
        if float(t.loc["VALU", col]) < adds[col]:
            raise ValueError(f"{country} {col}: value added {t.loc['VALU', col]:.1f} smaller than the imported equipment {adds[col]:.1f}")
    need = sum(adds.values())
    gen = [c for c in GEN_TECHS if c in t.columns and c not in recv]
    donors, pool = gen, t.loc[nf, gen]
    if pool.sum().sum() < need:
        donors = gen + [c for c in ("TnD", "GDT", "HEAT") if c in t.columns]
        pool = t.loc[nf, donors]
    tot_pool = float(pool.sum().sum())
    if tot_pool < need:
        raise ValueError(f"{country}: the other technologies hold {tot_pool:.1f} of non-fuel imports, less than the {need:.1f} to be shifted to wind and solar "
                         f"({ {k: round(v, 1) for k, v in adds.items()} }); use a lower case")
    prof = pool.sum(axis=1) / tot_pool                         # row profile of the donors' non-fuel imports
    for col in recv:
        t.loc[nf, col] += adds[col] * prof
        t.loc["VALU", col] -= adds[col]
    factor = 1.0 - need / tot_pool
    t.loc[nf, donors] = pool * factor
    cut = (pool - t.loc[nf, donors]).sum(axis=0)
    t.loc["VALU", donors] += cut
    if verbose:
        for col in recv:
            o = float(t.loc["OUTPUT", col])
            print(f"{country} {col}: equipment {adds[col]:.1f} added to non-fuel imports; total import coefficient "
                  f"{float(tab.loc[imp_all, col].astype(float).sum()) / o:.3f} -> {float(t.loc[imp_all, col].sum()) / o:.3f}; case {case}")
        print(f"{country}: taken from {donors}: {need:.1f} of {tot_pool:.1f} (donors scaled by {factor:.3f})")
    cols = [c for c in tab.columns if c in t.columns and c != "TOTAL"]
    assert np.allclose(t.loc["OUTPUT", cols], tab.loc["OUTPUT", cols].astype(float))
    assert np.allclose(t.loc[imp_all, cols].sum(axis=1), tab.loc[imp_all, cols].astype(float).sum(axis=1))
    assert abs(float(t.loc["VALU", cols].sum() - tab.loc["VALU", cols].astype(float).sum())) < 1e-6
    for c_ in cols:
        d_ = (t.loc[imp_all, c_].sum() + t.loc["VALU", c_]) - (tab.loc[imp_all, c_].astype(float).sum() + tab.loc["VALU", c_])
        assert abs(float(d_)) < 1e-6, (c_, d_)
    return t


# ---- EXIOBASE case: wind and solar total import coefficients taken from EXIOBASE 3 (2024) instead of capex x import share
def exiobase_direct(country: str, group: str) -> float:
    """Direct import coefficient (imports / output) of the wind or solar electricity activity in EXIOBASE 3, 2024
    (equipment_data/exiobase_baltic_electricity_imports_2024.csv).  Latvia has no solar activity there: the mean of EE and LT is used."""
    f = os.path.join(os.path.dirname(os.path.abspath(__file__)), "equipment_data", "exiobase_baltic_electricity_imports_2024.csv")
    d = pd.read_csv(f)
    reg = {"EST": "EE", "LVA": "LV", "LTU": "LT"}
    tech = {"wind": "wind", "solar": "solar photovoltaic"}[group]
    def get(c):
        r = d[(d.region == reg[c]) & (d.tech == tech)]
        return float(r.direct_import_coef.iloc[0]) if len(r) else None
    v = get(country)
    if v is None:
        vs = [x for x in (get(c) for c in reg) if x is not None]
        v = float(np.mean(vs))
    return v
