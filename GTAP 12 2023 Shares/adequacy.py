"""
Resource-adequacy module: planning reserve margin (PRM), loss-of-load expectation (LOLE) and the
mapping of expected unserved energy to economic output.

Method (follows PRAS, NREL's Probabilistic Resource Adequacy Suite: Stephen et al., 2021/2022, and the
ENTSO-E ERAA methodology): sequential Monte Carlo.  Every dispatchable unit is a two-state Markov
chain (available / forced out) with hourly failure rate lambda and repair rate mu = 1/MTTR, forced-outage
rate FOR = lambda/(lambda+mu).  Variable resources (wind, solar, run-of-river) and demand are drawn
together from the same historical weather year so that their correlation is preserved.  An hour is a loss-of-
load hour when available capacity < demand (single-region 'copper plate' per country; imports enter as a
unit with its own availability).
    LOLE = E[# hours with shortfall per year]   (h/yr)         EUE = E[unserved energy] (MWh/yr)

Reliability standards used as *parameters* (abstract, ISIE 2027):
    Estonia   capacity-margin criterion: firm capacity >= (1 + 10 %) x peak       (deterministic margin)
    Latvia    LOLE <= 3 h/yr
    Lithuania LOLE <= 8 h/yr
Capacity inadequacy is the additional perfectly-firm capacity needed to meet the standard (MW and as a
share of peak).  The expected-unserved-energy share eps = EUE / annual demand is then mapped to output
with the inoperability input-output model (Haimes & Jiang 2001; Santos & Haimes 2004) or, alternatively,
a direct cut of electricity final demand.

Reference: Stephen, G. (2021) PRAS v0.6 Model Documentation, NREL/TP-5C00-79698 (convolution / non-sequential / sequential MC;
regions, generators with transition probabilities, storages, interfaces).  Not implemented here: storage, line outages,
multi-region network flow.  Python alternative: assetra (Bromley-Dulfano, Univ. of Michigan ASSET Lab).

NOTE: PRAS itself (Julia) and its data were not reachable from the build environment; this is an
independent Python implementation of the same sequential-Monte-Carlo method.  System data (capacities,
FOR/MTTR, hourly profiles) must be supplied from ERAA / TSO adequacy reports / pras-linkage exports.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np
import pandas as pd

STANDARDS = {
    "EST": {"type": "margin", "value": 0.10},          # capacity margin >= 10 %
    "LVA": {"type": "lole", "value": 3.0},             # h/yr
    "LTU": {"type": "lole", "value": 8.0},             # h/yr
}


@dataclass
class System:
    """One country (single region)."""
    name: str
    demand: pd.DataFrame                    # hours x weather years, MW
    units: pd.DataFrame                     # columns: name, capacity_MW, FOR, MTTR_h  (firm / dispatchable, incl. imports)
    variable: dict = field(default_factory=dict)   # name -> (capacity_MW, DataFrame hours x years of capacity factor)
    extra_firm_MW: float = 0.0              # perfectly reliable add-on used by the standard search

    @property
    def peak(self) -> float:
        return float(self.demand.to_numpy().max())

    def firm_capacity(self) -> float:
        return float(self.units.capacity_MW.sum()) + self.extra_firm_MW


def _simulate_availability(units: pd.DataFrame, n_hours: int, n_samples: int, rng):
    cap = units.capacity_MW.to_numpy(float)
    FOR = units["FOR"].to_numpy(float)
    mttr = units.MTTR_h.to_numpy(float)
    mu = 1.0 / mttr
    lam = mu * FOR / np.clip(1.0 - FOR, 1e-12, None)
    state = rng.random((n_samples, len(cap))) >= FOR            # stationary start
    out = np.empty((n_hours, n_samples), float)
    for t in range(n_hours):
        u = rng.random((n_samples, len(cap)))
        fail = state & (u < lam)
        rep = (~state) & (u < mu)
        state = (state & ~fail) | rep
        out[t] = state @ cap
    return out


def simulate_lole(system: System, n_samples: int = 1000, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    years = list(system.demand.columns)
    H = len(system.demand)
    firm = _simulate_availability(system.units, H, n_samples, rng) + system.extra_firm_MW
    yr = rng.integers(0, len(years), n_samples)                   # weather year per sample
    dem = system.demand.to_numpy(float)[:, yr]
    var = np.zeros((H, n_samples))
    for _, (cap, cf) in system.variable.items():
        var += cap * cf.to_numpy(float)[:, yr]
    short = np.clip(dem - firm - var, 0.0, None)
    hours = (short > 1e-9).sum(axis=0)
    eue = short.sum(axis=0)
    return {"LOLE_h": hours.mean(), "LOLE_se": hours.std(ddof=1) / np.sqrt(n_samples),
            "LOLP": float((hours > 0).mean()), "EUE_MWh": eue.mean(), "demand_MWh": dem.sum(axis=0).mean(),
            "EUE_share": eue.mean() / dem.sum(axis=0).mean()}


def capacity_for_lole(system: System, target_h: float, n_samples: int = 1000, seed: int = 0,
                      tol_MW: float = 5.0, max_MW: float | None = None) -> dict:
    """Smallest perfectly-firm addition (MW) such that LOLE <= target (bisection; common random numbers)."""
    base = system.extra_firm_MW
    r0 = simulate_lole(system, n_samples, seed)
    if r0["LOLE_h"] <= target_h:
        return {"add_MW": 0.0, "result": r0}
    lo, hi = 0.0, max_MW or system.peak
    system.extra_firm_MW = base + hi
    while simulate_lole(system, n_samples, seed)["LOLE_h"] > target_h and hi < 5 * system.peak:
        hi *= 2
        system.extra_firm_MW = base + hi
    while hi - lo > tol_MW:
        mid = 0.5 * (lo + hi)
        system.extra_firm_MW = base + mid
        if simulate_lole(system, n_samples, seed)["LOLE_h"] > target_h:
            lo = mid
        else:
            hi = mid
    system.extra_firm_MW = base + hi
    res = simulate_lole(system, n_samples, seed)
    system.extra_firm_MW = base
    return {"add_MW": hi, "result": res}


def margin_shortfall(system: System, prm: float = 0.10, derated: bool = True) -> dict:
    """Deterministic capacity margin: (firm - peak)/peak versus the PRM; firm capacity derated by (1-FOR)."""
    u = system.units
    firm = float((u.capacity_MW * (1 - u["FOR"] if derated else 1.0)).sum()) + system.extra_firm_MW
    peak = system.peak
    need = (1 + prm) * peak
    return {"firm_MW": firm, "peak_MW": peak, "margin": firm / peak - 1, "required_MW": need,
            "shortfall_MW": max(0.0, need - firm), "shortfall_share_of_peak": max(0.0, need - firm) / peak}


def assess(country: str, system: System, n_samples: int = 1000, seed: int = 0, standards=None) -> dict:
    """LOLE for the country and the capacity-inadequacy estimate under its standard (abstract parameters)."""
    std = (standards or STANDARDS)[country]
    base = simulate_lole(system, n_samples, seed)
    out = {"country": country, "standard": std, "LOLE_h": base["LOLE_h"], "EUE_MWh": base["EUE_MWh"],
           "EUE_share": base["EUE_share"], "LOLP": base["LOLP"]}
    if std["type"] == "margin":
        m = margin_shortfall(system, std["value"])
        out.update(inadequacy_MW=m["shortfall_MW"], inadequacy_share_of_peak=m["shortfall_share_of_peak"], margin=m["margin"])
    else:
        c = capacity_for_lole(system, std["value"], n_samples, seed)
        out.update(inadequacy_MW=c["add_MW"], inadequacy_share_of_peak=c["add_MW"] / system.peak,
                   LOLE_at_standard=c["result"]["LOLE_h"])
    return out


def prm_sensitivity(system: System, prms=(0.0, 0.05, 0.10, 0.15, 0.20), n_samples=1000, seed=0) -> pd.DataFrame:
    """Add firm capacity so that firm (derated) capacity = (1+PRM) x peak where short, then report LOLE and EUE."""
    rows = []
    base = system.extra_firm_MW
    for prm in prms:
        system.extra_firm_MW = base
        m = margin_shortfall(system, prm)
        system.extra_firm_MW = base + m["shortfall_MW"]
        r = simulate_lole(system, n_samples, seed)
        rows.append({"PRM": prm, "added_MW": m["shortfall_MW"], "LOLE_h": r["LOLE_h"], "EUE_MWh": r["EUE_MWh"],
                     "EUE_share": r["EUE_share"]})
    system.extra_firm_MW = base
    return pd.DataFrame(rows).set_index("PRM")


# ------------------------------------------------------------------ economic mapping
def inoperability_output_loss(A: pd.DataFrame, x: pd.Series, elec_sectors, eps: float,
                              cap: float = 1.0) -> pd.DataFrame:
    """
    Dynamic-free inoperability IO model (Haimes & Jiang 2001): q = (I - A*)^-1 c*, A* = diag(x)^-1 A diag(x),
    c* = eps on the electricity sectors.  Output loss = q * x.
    """
    xs = x.to_numpy(float)
    safe = np.where(xs > 0, xs, 1.0)
    Astar = (A.to_numpy() * xs[None, :]) / safe[:, None]
    c = np.array([eps if s in set(elec_sectors) else 0.0 for s in A.index])
    q = np.linalg.solve(np.eye(len(xs)) - Astar, c)
    q = np.clip(q, 0, cap)
    return pd.DataFrame({"inoperability": q, "output_loss": q * xs}, index=A.index)


def demand_side_output_loss(model, y: pd.Series, eps: float):
    """Alternative: cut electricity final demand by eps and re-solve the Leontief system."""
    y2 = y.copy()
    for t in model.elec:
        y2[t] *= (1 - eps)
    x0, x1 = model.output(y), model.output(y2)
    return pd.DataFrame({"output_loss": x0 - x1, "share": (x0 - x1) / x0.replace(0, np.nan)})


def demo_system(seed=1) -> System:
    """SYNTHETIC fixture for tests only - not Baltic data."""
    rng = np.random.default_rng(seed)
    H, Y = 8760, 3
    t = np.arange(H)
    base = 1000 + 250 * np.cos(2 * np.pi * (t - 400) / H * 1) + 150 * np.sin(2 * np.pi * t / 24)
    dem = pd.DataFrame({2018 + k: base * (1 + 0.05 * rng.standard_normal(H).cumsum() / 100) for k in range(Y)})
    units = pd.DataFrame({"name": ["thermal1", "thermal2", "thermal3", "import"], "capacity_MW": [500, 400, 300, 400],
                          "FOR": [0.08, 0.06, 0.05, 0.02], "MTTR_h": [60, 48, 48, 24]})
    wind = pd.DataFrame({2018 + k: np.clip(0.3 + 0.25 * rng.standard_normal(H), 0, 1) for k in range(Y)})
    return System("demo", dem, units, {"wind": (600, wind)})
