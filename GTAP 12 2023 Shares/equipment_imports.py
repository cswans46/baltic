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


def cases():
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
