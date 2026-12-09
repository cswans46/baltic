"""
Validate the model results against the numbers printed in the thesis (Mytnik, Baltic electricity transition).

Three layers, each reported as PASS / WARN / FAIL / N/A:

  A. parameter checks     - need nothing but this repository (Table 4/6 shares, Table C6 weighted tariff shocks,
                            Table 14 household cost and subsidy, thesis-internal arithmetic, baseline tariff replication)
  B. results checks       - read `scenario_results/{C}_*.csv` written by run_scenarios.py
                            (Table 7, 8, 12, 13, emissions section, Fig. 12 / 13)
  C. table checks         - read the disaggregated 2030 BAU table (--tables_dir) and rebuild S2/S3 to compare the
                            demand levels and shares of Table 6

Status rules (per check, tolerance `tol` in the unit of the comparison):
  PASS  |model - thesis| <= tol
  WARN  within 3 x tol, or a documented discrepancy of the thesis itself (KNOWN_ISSUES), or the model result
        depends on inputs this repository cannot reproduce (BAU growth path, employment coefficients)
  FAIL  otherwise
  N/A   the model result needed is not available (missing file / column)

Usage
    python validate_against_thesis.py --results scenario_results --tables_dir "<IO_ROOT>\\Disaggregated IO" \
           --out validation_report [--rel_tol 2] [--pp_tol 0.5] [--ratio_tol 0.005] [--strict]
Writes `validation_report.csv` and `validation_report.md` and prints a summary.  With --strict the exit code is 1
if any check FAILs.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import types

import numpy as np
import pandas as pd

try:  # scenarios imports projection -> gams; allow running without GAMS installed
    import gams.transfer  # noqa: F401
except ImportError:
    _gt = types.ModuleType("gams.transfer"); _g = types.ModuleType("gams"); _g.transfer = _gt
    sys.modules["gams"], sys.modules["gams.transfer"] = _g, _gt

import scenarios as S
import price_model as PM

CTRY = ("EST", "LVA", "LTU")
GEO = {"EST": "EE", "LVA": "LV", "LTU": "LT"}

# ----------------------------------------------------------------------------------------------
# Thesis values (page references are to the thesis PDF used for this work)
# ----------------------------------------------------------------------------------------------
# Table 6, million USD: (wind, solar, hydro, other)
T6 = {
    "EST": {"BAU": (62.17, 55.47, 2.14, 580.49), "RES-E": (512.24, 98.72, 2.14, 87.17), "RES-E+": (544.51, 104.94, 2.14, 87.17)},
    "LVA": {"BAU": (31.10, 12.28, 450.15, 330.00), "RES-E": (149.61, 59.06, 450.15, 164.70), "RES-E+": (227.35, 89.74, 450.15, 164.70)},
    "LTU": {"BAU": (326.68, 73.89, 100.25, 350.45), "RES-E": (638.45, 161.74, 17.03, 34.05), "RES-E+": (773.12, 195.86, 20.62, 34.05)},
}
T6_TOTAL = {"EST": (700.27, 700.27, 738.76), "LVA": (823.52, 823.52, 931.94), "LTU": (851.27, 851.27, 1023.64)}
T6_UPLIFT_PCT = {"EST": 5.50, "LVA": 13.17, "LTU": 20.25}            # text: RES-E+ total over BAU
# Table 7 (million USD; employment thousand jobs)
T7 = {"EST": dict(output=83411.31, GDP=35763.26, employment=704.12),
      "LVA": dict(output=88144.69, GDP=40884.28, employment=1024.31),
      "LTU": dict(output=171994.2, GDP=79045.63, employment=1769.74)}
# Table 8: absolute change vs BAU (million USD / thousand jobs) and per cent
T8 = {
    "EST": {"RES-E": dict(output=(24.72, .030), GDP=(1.43, .004), employment=(0.87, .124)),
            "RES-E+": dict(output=(26.12, .031), GDP=(1.51, .004), employment=(0.92, .131))},
    "LVA": {"RES-E": dict(output=(24.24, .028), GDP=(16.82, .041), employment=(0.39, .038)),
            "RES-E+": dict(output=(23.89, .027), GDP=(21.35, .052), employment=(0.43, .042))},
    "LTU": {"RES-E": dict(output=(9.57, .006), GDP=(-0.19, .000), employment=(0.85, .048)),
            "RES-E+": dict(output=(9.85, .006), GDP=(-0.20, .000), employment=(0.87, .049))},
}
# Appendix 14.3 employment (thousand jobs): 2022, BAU, RES-E, RES-E+
APP14_EMP = {"EST": (665.60, 704.12, 704.99, 705.05), "LVA": (906.10, 1024.31, 1024.70, 1024.74),
             "LTU": (1451.40, 1769.74, 1770.59, 1770.61)}
# Appendix 4.1 (Mt CO2e, 2022): electricity (generation) and electricity + gas, steam, A/C (D35 total)
APP4_2022 = {"EST": (5.772, 7.820), "LVA": (0.513, 1.116), "LTU": (0.923, 1.480)}
# Section 5.3 emissions: BAU vs 2022 (%), RES-E and RES-E+ vs BAU (%), direct / indirect (Mt CO2-eq)
EM_BAU_VS_2022 = {"EST": 13.8, "LVA": 11.8, "LTU": 31.5}
EM_VS_BAU = {"EST": {"RES-E": -15.55, "RES-E+": -16.03}, "LVA": {"RES-E": -0.65, "RES-E+": -0.93},
             "LTU": {"RES-E": -0.74, "RES-E+": -0.75}}      # Fig. 7 (text: EST RES-E -15.6 %)
EM_VS_2022_RESE = {"EST": -4.0, "LVA": 11.0, "LTU": 30.0}   # text, "roughly"
EM_MT = {"EST": {"BAU": (5.86, 9.31), "RES-E": (3.47, 9.34)},       # (direct, indirect)
         "LVA": {"BAU": (None, 6.54), "RES-E": (None, 6.47)},
         "LTU": {"BAU": (8.60, None), "RES-E": (8.37, None)}}
# Table 12 / text: import-dependence ratio and change from BAU (%)
T12 = {"EST": {"BAU": 0.504, "RES-E": (0.427, -15.28), "RES-E+": (0.426, -15.48)},
       "LVA": {"BAU": 0.749, "RES-E": (0.727, -2.94), "RES-E+": (0.722, -3.63)},
       "LTU": {"BAU": 0.785, "RES-E": (0.414, -47.2), "RES-E+": (0.408, -48.1)}}
# Table 13: ratio and change from RES-E (%), all electricity sectors / renewable only
T13 = {"EST": dict(all=(0.424, -0.59), ren=(0.426, -0.29)), "LVA": dict(all=(0.596, -17.99), ren=(0.614, -15.52)),
       "LTU": dict(all=(0.349, -15.68), ren=(0.378, -8.86))}
# Section 5.5.1 / Fig. 12: dHPI (%) - only the values printed in the text
HPI = {("EST", "P3"): 1.32, ("LVA", "P3"): 0.78, ("LTU", "P3"): 1.44, ("LVA", "P2"): 0.19,
       ("EST", "P4"): -0.33, ("LTU", "P4"): -0.36, ("LVA", "P4"): 0.40}
HPI_EST_P1_SPLIT = (0.44, 0.43)                                  # direct, indirect
HPI_INDIRECT_SHARE_P3 = {"EST": 73, "LVA": 83, "LTU": 88}        # % of the total
# Section 5.5.2 / Fig. 13: price change (%) of the single most affected sector
SECTOR_TOP = {("EST", "P1"): 1.76, ("EST", "P3"): 4.64, ("LVA", "P1"): 9.35, ("LVA", "P3"): 9.40,
              ("LTU", "P1"): 5.66, ("LTU", "P3"): 6.24}

# Documented issues of the thesis / article that make a mismatch expected rather than a model error
KNOWN_ISSUES = {
    ("TableC6", "LTU", "P3"): "Table C6 implies a 20 % conventional share for Lithuania; Table 4 (RES-E) gives 4 %.",
    ("TableC6", "LTU", "P4"): "same inconsistency as P3 (Table 4 shares give -8.23 %, Table C6 prints -5.83 %).",
    ("Table13", "EST", "all"): "Estonian import-coefficient cut is 40 % in text/thesis but 20 % in article Table C4; "
                              "0.424 / -0.59 % is only reproduced by the smaller cut.",
}


# ----------------------------------------------------------------------------------------------
class Report:
    def __init__(self, rel_tol, pp_tol, ratio_tol):
        self.rows, self.rel_tol, self.pp_tol, self.ratio_tol = [], rel_tol, pp_tol, ratio_tol

    def add(self, layer, ref, ctry, item, thesis, model, kind="rel", tol=None, note="", known=None, soft=False):
        """kind: 'rel' (tol in % of thesis), 'abs' (tol in the unit of the value), 'pp' (percentage points)."""
        if model is None or (isinstance(model, float) and not np.isfinite(model)):
            status, diff, rel = "N/A", np.nan, np.nan
            note = note or "model value not available"
        else:
            diff = float(model) - float(thesis)
            rel = diff / abs(thesis) * 100 if thesis not in (0, 0.0) else np.nan
            tol = tol if tol is not None else {"rel": self.rel_tol, "abs": self.ratio_tol, "pp": self.pp_tol}[kind]
            err = abs(rel) if kind == "rel" else abs(diff)
            if err <= tol:
                status = "PASS"
            elif err <= 3 * tol or known or soft:
                status = "WARN"
            else:
                status = "FAIL"
            if known and status != "PASS":
                note = (note + " " if note else "") + "[known] " + known
        self.rows.append(dict(layer=layer, thesis_ref=ref, country=ctry, item=item, thesis=thesis,
                              model=model, diff=diff, rel_diff_pct=rel, tol=tol, kind=kind, status=status, note=note))

    def frame(self):
        return pd.DataFrame(self.rows)


def _read(path):
    return pd.read_csv(path, index_col=0)


def _csv(results, c, name):
    p = os.path.join(results, f"{c}_{name}.csv")
    return _read(p) if os.path.exists(p) else None


def _row(df, key):
    return df.loc[key] if df is not None and key in df.index else None


def _val(df, key, col):
    r = _row(df, key)
    if r is None or col not in r.index:
        return None
    v = r[col]
    return float(v) if pd.notna(v) else None


# ----------------------------------------------------------------------------------------------
# A. parameter checks
# ----------------------------------------------------------------------------------------------
def layer_a(R: Report, price_json=None):
    for c in CTRY:
        # Table 6 internal consistency: shares printed in Table 4/6 vs demand levels
        for sc in ("BAU", "RES-E", "RES-E+"):
            lv = np.array(T6[c][sc]); sh = lv / lv.sum() * 100
            for g, a, b in zip(S.GROUPS, S.SHARES_PCT[c][sc], sh):
                R.add("A", "Table 4/6", c, f"share {sc} {g} (%) repo parameter vs Table 6 levels", b, a, "pp", 0.06)
        for i, sc in enumerate(("BAU", "RES-E", "RES-E+")):
            R.add("A", "Table 6", c, f"total {sc} = sum of technologies", T6_TOTAL[c][i], sum(T6[c][sc]), "rel", 0.05)
        R.add("A", "Sect. 5.1", c, "RES-E+ total over BAU (%)", T6_UPLIFT_PCT[c],
              (T6_TOTAL[c][2] / T6_TOTAL[c][0] - 1) * 100, "pp", 0.05)
        # Table C6 weighted shocks
        for sc in ("P1", "P2", "P3", "P4"):
            m = S.weighted_tariff_shock(c, sc)
            R.add("A", "Table C6", c, f"weighted tariff shock {sc} (%)", S.TABLE_C6["dT_pct"][c][sc], m, "pp", 0.05,
                  known=KNOWN_ISSUES.get(("TableC6", c, sc)))
        # Table 14 (cost per household, subsidy)
        mb = S.monetary_block(c, dT_pct=S.TABLE_C6["dT_pct"][c])
        for sc, (cost, sub) in S.THESIS_TABLE14[c].items():
            R.add("A", "Table 14", c, f"extra cost {sc} (EUR/hh) from Table C6 shocks", cost, float(mb.loc[sc, "extra_EUR_per_hh"]), "rel", 1.0)
            if sub is not None and sub > 0:
                R.add("A", "Table 14", c, f"subsidy {sc} (EUR m)", sub, float(mb.loc[sc, "subsidy_EUR_m"]), "rel", 1.0)
    # baseline tariff replication
    if price_json and os.path.exists(price_json):
        d = json.load(open(price_json))
        for c in CTRY:
            if c in d:
                R.add("A", "Table C6", c, "BAU tariff 2030, thesis OLS trend replicated (EUR/kWh)",
                      S.TABLE_C6["T_BAU"][c], d[c].get("thesis_trend_2030"), "abs", 0.0005)


# ----------------------------------------------------------------------------------------------
# B. results checks
# ----------------------------------------------------------------------------------------------
def layer_b(R: Report, results):
    for c in CTRY:
        q = _csv(results, c, "quantity_scenarios")
        if q is None:
            R.add("B", "-", c, "quantity_scenarios.csv", 0, None, note="file not found in " + results)
        else:
            # Table 7 - 2030 BAU levels (depend on the user's RAS / growth path -> WARN not FAIL beyond tolerance)
            for k in ("output", "GDP", "employment"):
                R.add("B", "Table 7", c, f"BAU {k}", T7[c][k], _val(q, "S1", k), "rel", R.rel_tol, soft=True,
                      note="depends on the 2030 BAU table" + ("; needs --tim (OECD TiM)" if k == "employment" else ""))
            # Appendix 14.3 - employment levels (validates the OECD TiM coefficients directly for 2022)
            for lab, row, i in (("2022", "S0", 0), ("BAU", "S1", 1), ("RES-E", "S2", 2), ("RES-E+", "S3", 3)):
                R.add("B", "App. 14.3", c, f"employment {lab} (thousand jobs)", APP14_EMP[c][i], _val(q, row, "employment"),
                      "rel", 1.0 if i == 0 else R.rel_tol, soft=i > 0,
                      note="needs --tim (OECD TiM 2025)" if _val(q, row, "employment") is None else "")
            # Table 8 - deltas
            for sc, row in (("RES-E", "S2"), ("RES-E+", "S3")):
                for k in ("output", "GDP", "employment"):
                    a, p = T8[c][sc][k]
                    base, new = _val(q, "S1", k), _val(q, row, k)
                    dv = None if not base or new is None else new - base
                    pv = None if dv is None else dv / base * 100
                    flip = dv is not None and abs(a) > 0.05 and np.sign(dv) != np.sign(a)
                    nt = ("SIGN DIFFERS from the thesis: the effect of moving final demand between technologies is set by their "
                          "cost structures (run diagnose_quantity_channels.py)") if flip else ""
                    R.add("B", "Table 8", c, f"{sc} d{k} vs BAU (abs)", a, dv, "rel", 15, soft=not flip, note=nt)
                    R.add("B", "Table 8", c, f"{sc} d{k} vs BAU (%)", p, pv, "pp", 0.01, soft=not flip, note=nt)
            # emissions
            et = lambda r: _val(q, r, "emissions_total")
            if et("S1") is not None and et("S0") is not None:
                R.add("B", "Sect. 5.3.1", c, "emissions BAU vs 2022 (%)", EM_BAU_VS_2022[c], (et("S1") / et("S0") - 1) * 100, "pp", 1.0)
                for sc, row in (("RES-E", "S2"), ("RES-E+", "S3")):
                    R.add("B", "Fig. 7", c, f"emissions {sc} vs BAU (%)", EM_VS_BAU[c][sc], (et(row) / et("S1") - 1) * 100, "pp", 0.3)
                R.add("B", "Sect. 5.3.1", c, "emissions RES-E vs 2022 (%) (text: 'roughly')", EM_VS_2022_RESE[c],
                      (et("S2") / et("S0") - 1) * 100, "pp", 2.0)
                el, gd = _val(q, "S0", "emissions_electricity"), _val(q, "S0", "emissions_gdt")
                ht = _val(q, "S0", "emissions_heat")
                gd = gd if (gd is None or ht is None) else gd + ht      # thesis basis: gas, steam, A/C and heat are one sector (GDT)
                R.add("B", "App. 4.1", c, "2022 electricity-generation emissions (Mt CO2e)", APP4_2022[c][0], el, "rel", 5, soft=True,
                      note="JRC allocation (CHP assigned to electricity, year per --jrc_year) differs from the thesis' JRC CO2 split")
                R.add("B", "App. 4.1", c, "2022 D35 total emissions incl. gas, steam, A/C (Mt CO2e)", APP4_2022[c][1],
                      None if el is None or gd is None else el + gd, "rel", 3)
                for sc, row in (("BAU", "S1"), ("RES-E", "S2")):
                    dthe, ithe = EM_MT[c][sc]
                    for nm, th, col in (("direct", dthe, "emissions_direct_final_demand"), ("indirect", ithe, "emissions_indirect")):
                        if th is not None:
                            v = _val(q, row, col)
                            R.add("B", "Fig. 8", c, f"{sc} {nm} emissions (Mt)", th,
                                  None if v is None else v, "rel", 5, soft=True,
                                  note="direct = e'y (final-demand weighted, thesis Eq. 36), indirect = total - direct (Eq. 37); Mt")
            else:
                R.add("B", "Sect. 5.3", c, "emissions", 0, None, note="no emissions columns (emissions tables not found)")
            # Table 12
            idp = lambda r: _val(q, r, "import_dependence")
            R.add("B", "Table 12", c, "BAU import dependence", T12[c]["BAU"], idp("S1"), "abs", 0.01, soft=True)
            for sc, row in (("RES-E", "S2"), ("RES-E+", "S3")):
                ratio, chg = T12[c][sc]
                R.add("B", "Table 12", c, f"{sc} import dependence ratio", ratio, idp(row), "abs", 0.005)
                v = idp(row); b = idp("S1")
                R.add("B", "Table 12", c, f"{sc} change vs BAU (%)", chg, None if v is None or b is None else (v / b - 1) * 100, "pp", 1.0)
            # Table 13
            for key, row in (("all", "S4_all"), ("ren", "S4_renewable")):
                ratio, chg = T13[c][key]
                kn = KNOWN_ISSUES.get(("Table13", c, key))
                v, b = idp(row), idp("S2")
                R.add("B", "Table 13", c, f"S4 {key}: ratio", ratio, v, "abs", 0.005, known=kn)
                R.add("B", "Table 13", c, f"S4 {key}: change vs RES-E (%)", chg, None if v is None or b is None else (v / b - 1) * 100,
                      "pp", 1.0, known=kn)
        # price scenarios
        ps = _csv(results, c, "price_scenarios")
        for (cc, sc), th in HPI.items():
            if cc == c:
                R.add("B", "Fig. 12", c, f"dHPI {sc} (%)", th, _val(ps, sc, "dHPI_%"), "pp", 0.1)
        if c == "EST":
            R.add("B", "Fig. 12", c, "dHPI P1 direct (%)", HPI_EST_P1_SPLIT[0], _val(ps, "P1", "direct_%"), "pp", 0.05)
            R.add("B", "Fig. 12", c, "dHPI P1 indirect (%)", HPI_EST_P1_SPLIT[1], _val(ps, "P1", "indirect_%"), "pp", 0.05)
        tot, ind = _val(ps, "P3", "dHPI_%"), _val(ps, "P3", "indirect_%")
        R.add("B", "Sect. 5.5.1", c, "indirect share of dHPI under P3 (%)", HPI_INDIRECT_SHARE_P3[c],
              None if not tot or ind is None else ind / tot * 100, "pp", 2.0)
        # Fig. 13 most affected sector
        pr = _csv(results, c, "price_by_sector")
        for (cc, sc), th in SECTOR_TOP.items():
            if cc != c:
                continue
            if pr is None or sc not in pr.columns or "P0" not in pr.columns:
                R.add("B", "Fig. 13", c, f"top-sector price change {sc} (%)", th, None)
                continue
            ch = (pr[sc] / pr["P0"] - 1) * 100
            # electricity technologies incl. T&D carry the exogenous tariff shock (price fixed at 1+delta = exactly 15 / 10 %),
            # so they are not 'affected sectors' in the thesis' sense (Fig. 13 reports downstream sectors)
            ch = ch[[i for i in ch.index if i not in PM.TECH_GROUP]]
            R.add("B", "Fig. 13", c, f"top-sector price change {sc} (%)", th, float(ch.max()), "pp", 0.15,
                  note=f"model top sector: {ch.idxmax()}")


# ----------------------------------------------------------------------------------------------
# C. rebuild S2/S3 from the BAU table and compare with Table 6
# ----------------------------------------------------------------------------------------------
def layer_c(R: Report, tables_dir, bau_glob="{code}*disaggregated_2030BAU.csv", key=""):
    for c in CTRY:
        f = sorted(glob.glob(os.path.join(tables_dir, bau_glob.format(code=c)))) if tables_dir else []
        if key:
            f = [x for x in f if key.lower() in os.path.basename(x).lower()]
        if not f:
            R.add("C", "Table 6", c, "BAU table", 0, None, note=f"not found ({bau_glob})")
            continue
        bau = _read(f[0])
        tabs = {"BAU": bau, "RES-E": S.scenario_table(bau, c, "S2"), "RES-E+": S.scenario_table(bau, c, "S3")}
        gen_basis = S.NECP_BASIS == "generation"
        if gen_basis:        # generation basis: compare the generation (output) shares with the NECP targets
            for sc, tab in tabs.items():
                m_ = S.IOModel(tab)
                x_ = m_.output(m_.final_demand(tab))
                tc = S.generation_techs(tab)
                gb = x_[tc].groupby([S.group_of(t) for t in tc]).sum().reindex(S.GROUPS).fillna(0.0)
                for g, th, v in zip(S.GROUPS, S.SHARES_PCT[c][sc], (gb / gb.sum() * 100).to_numpy()):
                    R.add("C", "Table 4 (generation)", c, f"{sc} generation share {g} (%)", th, float(v), "pp", 0.5,
                          note="NECP applied to generation shares; hydro = min(BAU share, NECP)" if sc != "BAU" else "BAU generation share")
        for i, (sc, tab) in enumerate(tabs.items()):
            d = S.electricity_demand(tab)
            by = d.groupby([S.group_of(t) for t in d.index]).sum().reindex(S.GROUPS).fillna(0)
            for g, th, v in zip(S.GROUPS, T6[c][sc], by.to_numpy()):
                R.add("C", "Table 6", c, f"{sc} demand {g} (USD m)", th, float(v), "rel", R.rel_tol, soft=(sc == "BAU" or gen_basis),
                      note="BAU level depends on the 2030 BAU table" if sc == "BAU" else ("generation basis: demand not comparable" if gen_basis else ""))
            sh = by / by.sum() * 100
            for g, th, v in zip(S.GROUPS, S.SHARES_PCT[c][sc], sh.to_numpy()):
                R.add("C", "Table 4/6", c, f"{sc} share {g} (%)", th, float(v), "pp", 0.1, soft=(sc != "BAU" and gen_basis),
                      note="BAU shares come from the share files" if sc == "BAU" else ("generation basis: demand shares are not the NECP targets" if gen_basis else ""))
            R.add("C", "Table 6", c, f"{sc} total (USD m)", T6_TOTAL[c][i], float(by.sum()), "rel", R.rel_tol, soft=(sc == "BAU" or gen_basis))


# ----------------------------------------------------------------------------------------------
def to_markdown(df, path, manifest=None):
    cnt = df.status.value_counts().to_dict()
    lines = ["# Validation against the thesis", "",
             "Status counts: " + ", ".join(f"{k} {cnt.get(k, 0)}" for k in ("PASS", "WARN", "FAIL", "N/A")), ""]
    if manifest:
        lines += ["Tables used: " + "; ".join(f"{c}: {m['table_2022']} / {m['table_2030BAU']} (tnd_mode {m['tnd_mode']}, "
                  f"thesis_cost_structure {m['thesis_cost_structure']})" for c, m in manifest.items()), ""]
    for layer, title in (("A", "A. Parameters and thesis-internal arithmetic"), ("B", "B. Model results"), ("C", "C. Table 6 rebuilt from the BAU table")):
        sub = df[df.layer == layer]
        if sub.empty:
            continue
        lines += [f"## {title}", "", "| ref | country | item | thesis | model | diff | status | note |", "|---|---|---|---|---|---|---|---|"]
        for r in sub.itertuples():
            f = lambda x: "" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.4g}"
            lines.append(f"| {r.thesis_ref} | {r.country} | {r.item} | {f(r.thesis)} | {f(r.model)} | {f(r.diff)} | {r.status} | {r.note} |")
        lines.append("")
    open(path, "w", encoding="utf-8").write("\n".join(lines))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default="scenario_results")
    ap.add_argument("--tables_dir", help="folder with the disaggregated tables (enables layer C)")
    ap.add_argument("--price_json", default="scenario_data/price_projection_2030.json")
    ap.add_argument("--key", default="", help="table variant (substring of the file name) used for layer C")
    ap.add_argument("--out", default="validation_report")
    ap.add_argument("--rel_tol", type=float, default=2.0, help="tolerance for level comparisons (%% of thesis value)")
    ap.add_argument("--pp_tol", type=float, default=0.5, help="default tolerance for percentage-point comparisons")
    ap.add_argument("--ratio_tol", type=float, default=0.005, help="default tolerance for ratios")
    ap.add_argument("--strict", action="store_true", help="exit code 1 if any check FAILs")
    a = ap.parse_args(argv)
    R = Report(a.rel_tol, a.pp_tol, a.ratio_tol)
    layer_a(R, a.price_json)
    layer_b(R, a.results)
    layer_c(R, a.tables_dir, key=a.key)
    df = R.frame()
    os.makedirs(a.out, exist_ok=True)
    df.to_csv(os.path.join(a.out, "validation_report.csv"), index=False)
    mf = os.path.join(a.results, "run_manifest.json")
    manifest = json.load(open(mf)) if os.path.exists(mf) else None
    to_markdown(df, os.path.join(a.out, "validation_report.md"), manifest)
    summ = df.groupby(["layer", "status"]).size().unstack(fill_value=0)
    print(summ.to_string())
    bad = df[df.status.isin(["FAIL"])]
    if len(bad):
        print("\nFAIL:"); print(bad[["thesis_ref", "country", "item", "thesis", "model", "diff"]].to_string(index=False))
    warn = df[df.status == "WARN"]
    if len(warn):
        print(f"\n{len(warn)} WARN (see {a.out}/validation_report.md)")
    print(f"\nreport: {a.out}/validation_report.csv, .md")
    return 1 if a.strict and len(bad) else 0


if __name__ == "__main__":
    sys.exit(main())
