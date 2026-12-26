"""Ranges of the case runs for use in the abstract, conclusion and tables: min and max over every case (exports p10/p90, demand and export
growth, structural alternatives) and, for import dependence, over the imported-equipment sensitivities.  Reads <cases>/cases_wide.csv and
price_percentile_ranges.csv; when they are missing OK is False and the text falls back to the central values."""
import os
import pandas as pd

W = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
RES = (os.environ.get("BALTIC_RESULTS") or W + "/res/scenario_results_gtap_full_balanced").replace("\\", "/")
CASES = (os.environ.get("BALTIC_CASES") or (RES + "_cases")).replace("\\", "/")
OK = os.path.exists(CASES + "/cases_wide.csv")
cw = pd.read_csv(CASES + "/cases_wide.csv").set_index(["country", "metric"]) if OK else None
pp = pd.read_csv(CASES + "/price_percentile_ranges.csv") if os.path.exists(CASES + "/price_percentile_ranges.csv") else None

EB = pd.read_csv(W + "/paper/equip_builds.csv") if os.path.exists(W + "/paper/equip_builds.csv") else None   # compare_equip_builds.py

M_EMI = "RES-E emissions vs BAU (%)"
M_GDP = "RES-E GDP vs BAU (%)"
M_IMP = "RES-E import dependence vs BAU (%)"
M_IMP_EQ = {"Low": "RES-E import dependence vs BAU, with equipment, low (%)",
            "Central": "RES-E import dependence vs BAU, with equipment, central (%)",
            "High": "RES-E import dependence vs BAU, with equipment, high (%)",
            "Central, at cost": "RES-E import dependence vs BAU, with equipment, central at cost (%)"}
M_HPI = "dHPI P3 (%)"


def vals(c, metrics):
    out = []
    if not OK: return out
    for m in ([metrics] if isinstance(metrics, str) else metrics):
        if (c, m) in cw.index:
            out += [float(x) for x in cw.loc[(c, m)].dropna().values]
    if EB is not None and ([metrics] if isinstance(metrics, str) else list(metrics)).count(M_IMP):
        out += [float(x) for x in EB[EB.country == c]["RES-E import dependence vs BAU (%)"].dropna().values]
    return out


def lohi(c, metrics):
    v = vals(c, metrics)
    return (min(v), max(v)) if v else None


def tx(x, d=1, sign=True):
    s = f"{x:+.{d}f}" if sign else f"{x:.{d}f}"
    return s.replace("-", "$-$").replace("+", "$+$")


def rtxt(c, metrics, d=1, sign=True, neg=False):
    """'lo to hi' as LaTeX text (neg=True shows magnitudes of reductions)."""
    r = lohi(c, metrics)
    if r is None: return ""
    lo, hi = (-r[1], -r[0]) if neg else r
    return f"{tx(lo, d, sign)} to {tx(hi, d, sign)}"


def price_range(c, d=2):
    """Household price index (P3): over the cases and over the 5th to 95th percentile of the 2030 price."""
    r = lohi(c, M_HPI)
    lo, hi = (r if r else (None, None))
    if pp is not None:
        q = pp[pp.country == c].set_index("percentile")["dHPI_%"]
        lo = min(q.min(), lo) if lo is not None else q.min(); hi = max(q.max(), hi) if hi is not None else q.max()
    return None if lo is None else (lo, hi)


HAVE_IMP = OK and all((c, m) in cw.index for c in ("EST", "LVA", "LTU") for m in [M_IMP] + list(M_IMP_EQ.values()))
