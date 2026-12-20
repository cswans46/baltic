"""Builds all numbers, tables (LaTeX snippets) and figures of the revised article from the scenario results."""
import os as _os
W = _os.path.dirname(_os.path.abspath(__file__)).replace("\\", "/")
MODEL = _os.path.normpath(_os.path.join(W, "..")).replace("\\", "/")

import sys, types, os, json, glob
for m in ["gams", "gams.transfer"]:
    sys.modules[m] = types.ModuleType(m)
REPO = MODEL
sys.path.insert(0, REPO)
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import scenarios as S
import run_scenarios as RS
import validate_against_thesis as V
import adequacy as AD
import adequacy_inputs as AI

RES = (__import__("os").environ.get("BALTIC_RESULTS") or W + "/res/scenario_results_gtap_full_balanced").replace("\\", "/")
KEYG = __import__("os").environ.get("BALTIC_KEY") or "*"   # table key of the results (run.bat sets BALTIC_KEY); "*" = any
OUT = W + "/paper"
FIG = f"{OUT}/fig"; SN = f"{OUT}/snip"
os.makedirs(FIG, exist_ok=True); os.makedirs(SN, exist_ok=True)
C3 = ["EST", "LVA", "LTU"]
NAME = {"EST": "Estonia", "LVA": "Latvia", "LTU": "Lithuania"}
from matplotlib.patches import Patch
COL = {"EST": "#1f5a8a", "LVA": "#b5483a", "LTU": "#3c8a5a"}
plt.rcParams.update({"font.family": "serif", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.dpi": 150, "savefig.dpi": 300, "axes.grid": True, "grid.alpha": .25, "grid.linewidth": .5,
                     "axes.axisbelow": True})

SECT = {
 "A01": "Agriculture and hunting", "A02": "Forestry and logging", "A03": "Fishing and aquaculture",
 "B05": "Mining of coal and lignite", "B06": "Extraction of crude petroleum and natural gas", "B07": "Mining of metal ores",
 "B08": "Other mining and quarrying", "B09": "Mining support services", "C10T12": "Food, beverages and tobacco",
 "C13T15": "Textiles, apparel and leather", "C16": "Wood and wood products", "C17_18": "Paper and printing",
 "C19": "Coke and refined petroleum", "C20": "Chemicals", "C21": "Pharmaceuticals", "C22": "Rubber and plastics",
 "C23": "Other non-metallic minerals", "C24A": "Basic iron and steel", "C24B": "Non-ferrous metals", "C25": "Fabricated metals",
 "C26": "Computer, electronic and optical", "C27": "Electrical equipment", "C28": "Machinery nec", "C29": "Motor vehicles",
 "C301": "Ships and boats", "C302T309": "Other transport equipment", "C31T33": "Manufacturing nec; repair",
 "GDT": "Gas, steam and air conditioning", "HEAT": "District heat", "TnD": "Electricity transmission and distribution",
 "NuclearBL": "Nuclear (base load)", "CoalBL": "Coal (base load)", "GasBL": "Gas (base load)", "WindBL": "Wind (base load)",
 "HydroBL": "Hydro (base load)", "OilBL": "Oil (base load)", "OtherBL": "Other (base load)", "GasP": "Gas (peak)",
 "HydroP": "Hydro (peak)", "OilP": "Oil (peak)", "SolarP": "Solar PV (peak)", "E": "Water, sewerage and waste",
 "F": "Construction", "G": "Wholesale and retail trade", "H49": "Land transport", "H50": "Water transport", "H51": "Air transport",
 "H52": "Warehousing and transport support", "H53": "Postal and courier", "I": "Accommodation and food service",
 "J58T60": "Publishing and broadcasting", "J61": "Telecommunications", "J62_63": "IT and information services",
 "K": "Finance and insurance", "L": "Real estate", "M": "Professional and technical services", "N": "Administrative services",
 "O": "Public administration", "P": "Education", "Q": "Health and social work", "R": "Arts and recreation",
 "S": "Other services", "T": "Household activities"}
SHORT = dict(SECT)
SHORT.update({"B06": "Crude petroleum and gas extraction", "GDT": "Gas, steam and A/C", "HEAT": "District heat", "TnD": "Transmission and distribution",
              "J62_63": "IT services", "H52": "Warehousing and support", "I": "Accommodation and food"})


def nm(k):
    return SECT.get(k, k)


def sn(k):
    return SHORT.get(k, k)


def rd(p):
    return pd.read_csv(p, index_col=0)


def tex_esc(s):
    return str(s).replace("&", r"\&").replace("%", r"\%").replace("_", r"\_").replace("#", r"\#")


def write(name, s):
    open(f"{SN}/{name}.tex", "w", encoding="utf8").write(s)


def f(x, d=2, sign=False):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "--"
    s = f"{x:+.{d}f}" if sign else f"{x:.{d}f}"
    return s.replace("-", "$-$") if s.startswith("-") else s.replace("+", "$+$")


def fi(x):
    return f"{x:,.0f}".replace(",", "\\,").replace("-", "$-$")



TECH11 = ["CoalBL", "GasBL", "OilBL", "OtherBL", "NuclearBL", "HydroBL", "WindBL", "SolarP", "GasP", "HydroP", "OilP"]
TCOL = {"CoalBL": "#3b3b3b", "GasBL": "#8c8c8c", "OilBL": "#a0522d", "OtherBL": "#c9b08a", "NuclearBL": "#8e5ea2",
        "HydroBL": "#5fb3c9", "WindBL": "#2f7fb5", "SolarP": "#e8b02f", "GasP": "#b9b9b9", "HydroP": "#9bd3e0", "OilP": "#d9a37c"}
SPLIT = {}


def panels(name, plot_one, ylabel=None, figsize=(7.2, 2.9), horizontal=False, ratio=3.0):
    """Three country panels. Same units => common axis range; if the ranges differ by more than `ratio` the panels are
    NOT juxtaposed: one figure per country (name_EST.png, ...) with its own scale."""
    fig, axs = plt.subplots(1, 3, figsize=figsize)
    for ax, c in zip(axs, C3):
        plot_one(ax, c, c == "EST")
    get = (lambda a: a.get_xlim()) if horizontal else (lambda a: a.get_ylim())
    lims = [get(a) for a in axs]
    rng = [h - l for l, h in lims]
    if max(rng) / max(min(rng), 1e-12) <= ratio:
        lo = min(l for l, h in lims); hi = max(h for l, h in lims)
        for a in axs:
            (a.set_xlim if horizontal else a.set_ylim)(lo, hi)
        if ylabel:
            axs[0].set_ylabel(ylabel)
        fig.tight_layout(); fig.savefig(f"{FIG}/{name}.png"); plt.close(fig)
        SPLIT[name] = False
    else:
        plt.close(fig)
        for c in C3:
            f2, ax = plt.subplots(figsize=(figsize[0] * 0.6, figsize[1] * 1.05))
            plot_one(ax, c, True)
            if ylabel:
                ax.set_ylabel(ylabel)
            f2.tight_layout(); f2.savefig(f"{FIG}/{name}_{c}.png"); plt.close(f2)
        SPLIT[name] = True
    print("panels", name, "split" if SPLIT[name] else "common scale", [round(r_, 2) for r_ in rng])


# ------------------------------------------------------------------------------------------------ load
D = {}
for c in C3:
    td = f"{RES}/tables"
    s0 = rd(glob.glob(f"{td}/{c}2022_{KEYG}_baseline_disaggregated.csv")[0])
    bau = rd(glob.glob(f"{td}/{c}2022_{KEYG}_baseline_disaggregated_2030BAU.csv")[0])
    e0 = RS._emission_intensity(glob.glob(f"{td}/{c}2022_{KEYG}_baseline_emissions_2022.csv")[0], s0, "GHG") * 1e-6
    e1 = RS._emission_intensity(glob.glob(f"{td}/{c}2022_{KEYG}_baseline_emissions_2030BAU.csv")[0], bau, "GHG") * 1e-6
    emp = rd(f"{RES}/{c}_employment_coefficients.csv")["coef"]
    summ, tabs, outs = S.run_quantity_scenarios(s0, bau, c, e0, e1, emp)
    chk = rd(f"{RES}/{c}_quantity_scenarios.csv")
    assert np.allclose(summ.loc["S2", "emissions_total"], chk.loc["S2", "emissions_total"], rtol=1e-6), c
    assert np.allclose(summ.loc["S2", "import_dependence"], chk.loc["S2", "import_dependence"], rtol=1e-6), c
    m1 = S.IOModel(bau, e1, emp)
    m0 = S.IOModel(s0, e0, emp)
    ind = {}
    for sc, tab in tabs.items():
        m = m0 if sc == "S0" else S.scenario_model(m1, tab)
        ind[sc] = m.indicators(m.final_demand(tab), table=tab)
    D[c] = dict(s0=s0, bau=bau, summ=summ, chk=chk, tabs=tabs, outs=outs, m1=m1, m0=m0, ind=ind,
                price=rd(f"{RES}/{c}_price_scenarios.csv"), psec=rd(f"{RES}/{c}_price_by_sector.csv"),
                sd=rd(f"{RES}/{c}_price_sd_bands.csv"),
                mb={k: rd(f"{RES}/{c}_monetary_block_{k}.csv") for k in ("paper_inputs", "generation_weighted", "own_projection")},
                cap=rd(f"{RES}/{c}_capital_sensitivity.csv"), ad=rd(f"{RES}/{c}_adequacy_output_loss.csv"),
                gw=rd(f"{RES}/{c}_generation_weights.csv"))
capj = json.load(open(f"{RES}/capital_projection.json", encoding="utf8"))
NUM = {}

# ------------------------------------------------------------------------------------------------ Table 4 / 6 (demand by group)
def group_demand(tab, m):
    y = S.electricity_demand(tab)          # domestic final demand (exports excluded), as in the thesis' Table 4 totals
    g = {k: 0.0 for k in S.GROUPS}
    for t in y.index:
        g[S.group_of(t)] += y[t]
    return pd.Series(g)

rows = []
T6 = {}
for c in C3:
    T6[c] = {sc: group_demand(D[c]["tabs"][sc], D[c]["m1"]) for sc in ("S1", "S2", "S3")}
hdr = r"""\begin{table}[!htbp]\centering\scriptsize
\caption{Domestic electricity demand by generating activity and scenario (million USD; share in \%), exports of electricity excluded. Recomputed on the disaggregated GTAP12-Power tables; under the generation basis every buyer keeps its electricity purchases in RES-E and buys them at the generation mix of Table~\ref{tab:generation}, so the demand totals equal BAU and the shares shown are those of the generation mix; RES-E+ adds the transferred gas, steam and air-conditioning demand.}
\label{tab:demand}
\begin{tabular}{@{}l rr rr rr@{}}\toprule
 & \multicolumn{2}{c}{2030 BAU} & \multicolumn{2}{c}{RES-E} & \multicolumn{2}{c}{RES-E+}\\
\cmidrule(lr){2-3}\cmidrule(lr){4-5}\cmidrule(lr){6-7}
Generating activity & USD m & \% & USD m & \% & USD m & \% \\ \midrule
"""
T11 = {c: {sc: S.electricity_demand(D[c]["tabs"][sc]).reindex(TECH11).fillna(0.0) for sc in ("S1", "S2", "S3")} for c in C3}
body = ""
for c in C3:
    body += rf"\multicolumn{{7}}{{@{{}}l}}{{\emph{{{NAME[c]}}}}}\\" + "\n"
    for t in TECH11:
        r = [nm(t)]
        for sc in ("S1", "S2", "S3"):
            v = T11[c][sc]; r += [f(v[t], 1), f(100 * v[t] / v.sum(), 1)]
        body += " & ".join(r) + r" \\" + "\n"
    r = [r"\textbf{Total}"]
    for sc in ("S1", "S2", "S3"):
        v = T11[c][sc]; r += [r"\textbf{" + f(v.sum(), 1) + "}", "100.0"]
    body += " & ".join(r) + r" \\" + "\n" + (r"\addlinespace" + "\n" if c != "LTU" else "")
write("tab_demand", hdr + body + r"\bottomrule\end{tabular}\end{table}")
NUM["T11"] = {c: {sc: T11[c][sc].to_dict() for sc in T11[c]} for c in C3}
NUM["T6"] = {c: {sc: T6[c][sc].to_dict() for sc in T6[c]} for c in C3}
NUM["rese_uplift"] = {c: T6[c]["S3"].sum() / T6[c]["S1"].sum() - 1 for c in C3}

# Generation by activity (gross output of the generating activities, which includes electricity sold to other
# generators, T&D and exports): the quantity the NECP shares refer to under the generation basis.
GEN = S.NECP_BASIS == "generation"
G11 = {c: {sc: D[c]["outs"][sc].reindex(TECH11).fillna(0.0) for sc in ("S1", "S2", "S3")} for c in C3}
NUM["G11"] = {c: {sc: G11[c][sc].to_dict() for sc in G11[c]} for c in C3}
NUM["G"] = {c: {sc: {g: float(100 * sum(G11[c][sc][t] for t in TECH11 if S.group_of(t) == g) / G11[c][sc].sum())
                     for g in S.GROUPS} for sc in G11[c]} for c in C3}
NUM["G_total_change"] = {c: {sc: float(G11[c][sc].sum() / G11[c]["S1"].sum() - 1) for sc in ("S2", "S3")} for c in C3}
NUM["G_basis"] = S.NECP_BASIS
NUM["names"] = {k: nm(k) for k in SECT}
# cost structure of the technology columns in the 2022 table: value-added share and imported-fuel share of output.
# If wind carries imported fuels the imported inputs of the aggregate electricity column were shared by sales (placeholder).
_fuel = ["IMP_B05", "IMP_B06", "IMP_C19"]
NUM["tech_va"] = {c: {t: float(D[c]["s0"].loc["VALU", t] / D[c]["s0"].loc["OUTPUT", t]) for t in TECH11
                      if D[c]["s0"].loc["OUTPUT", t] > 0} for c in C3}
NUM["tech_fuel_imp"] = {c: {t: float(D[c]["s0"].reindex(_fuel).fillna(0.0)[t].sum() / D[c]["s0"].loc["OUTPUT", t])
                            for t in ("WindBL", "SolarP", "HydroBL") if D[c]["s0"].loc["OUTPUT", t] > 0} for c in C3}
hdr_g = r"""\begin{table}[!htbp]\centering\scriptsize
\caption{Electricity generation by activity and scenario (gross output, million USD; share in \%). Recomputed on the disaggregated GTAP12-Power tables; under the generation basis the group shares of RES-E are the NECP generation shares of Table~4 (hydropower: the smaller of its BAU share and its NECP share) and the technologies of a group keep their BAU proportions.}
\label{tab:generation}
\begin{tabular}{@{}l rr rr rr@{}}\toprule
 & \multicolumn{2}{c}{2030 BAU} & \multicolumn{2}{c}{RES-E} & \multicolumn{2}{c}{RES-E+}\\
\cmidrule(lr){2-3}\cmidrule(lr){4-5}\cmidrule(lr){6-7}
Generating activity & USD m & \% & USD m & \% & USD m & \% \\ \midrule
"""
body_g = ""
for c in C3:
    body_g += rf"\multicolumn{{7}}{{@{{}}l}}{{\emph{{{NAME[c]}}}}}\\" + "\n"
    for t in TECH11:
        r = [nm(t)]
        for sc in ("S1", "S2", "S3"):
            v = G11[c][sc]; r += [f(v[t], 1), f(100 * v[t] / v.sum(), 1)]
        body_g += " & ".join(r) + r" \\" + "\n"
    r = [r"\textbf{Total}"]
    for sc in ("S1", "S2", "S3"):
        v = G11[c][sc]; r += [r"\textbf{" + f(v.sum(), 1) + "}", "100.0"]
    body_g += " & ".join(r) + r" \\" + "\n" + (r"\addlinespace" + "\n" if c != "LTU" else "")
write("tab_generation", hdr_g + body_g + r"\bottomrule\end{tabular}\end{table}")

# ------------------------------------------------------------------------------------------------ required generation (GWh) vs NECP
# Output (million USD, constant 2022 prices) of each generating group is converted to energy with the unit value of the base year:
# u_g = 2022 output of group g in the table / 2022 generation of group g (JRC-IDEES, GWh).  The price model gives relative prices only
# (normalised to one), so it cannot be used for levels.  2030 GWh = 2030 output / u_g, i.e. real unit values are held at their 2022 level.
JRC_GWH = {"EST": (668, 596, 23, 6237), "LVA": (190, 75, 2750, 2016), "LTU": (1512, 342, 464, 1622)}   # thesis App. 2 (JRC-IDEES 2022), GWh: wind, solar, hydro, other
JRC_GWH_TOTAL = {c: float(sum(v)) for c, v in JRC_GWH.items()}                  # 7,524 / 5,031 / 3,940 GWh (Table A1)
NECP_GWH = {"EST": {"wind": 8655.0, "solar": 1668.0, "hydro": 22.0}}         # thesis Appendix 9 (Estonia's NECP states volumes); LVA/LTU: shares or MW only
CONS_2030_GWH = {"EST": 10400.0, "LVA": 7600.0, "LTU": 18700.0}              # projected national electricity consumption 2030 (thesis Table C1 sources)
REQ = {}
for c in C3:
    x22 = D[c]["s0"].loc["OUTPUT"].reindex(TECH11).fillna(0.0)
    # 2022 generation by group = JRC-IDEES GWh (thesis App. 2); the unit value of each group is its 2022 table output / that GWh
    REQ[c] = {}
    for g, gwh22 in zip(S.GROUPS, JRC_GWH[c]):
        ts = [t for t in TECH11 if S.group_of(t) == g]
        gwh22 = float(gwh22)
        u = float(x22[ts].sum()) / gwh22 if gwh22 > 0 else float("nan")          # million USD per GWh
        REQ[c][g] = {"u_USD_per_MWh": 1000 * u, "2022": gwh22}
        for sc in ("S1", "S2", "S3"):
            REQ[c][g][sc] = float(G11[c][sc][ts].sum() / u) if u == u and u > 0 else float("nan")
        REQ[c][g]["necp"] = NECP_GWH.get(c, {}).get(g)
    REQ[c]["total"] = {sc: float(sum(REQ[c][g][sc] for g in S.GROUPS)) for sc in ("S1", "S2", "S3")}
    REQ[c]["total"]["2022"] = JRC_GWH_TOTAL[c]
NUM["REQ"] = REQ
NUM["CONS_2030_GWH"] = CONS_2030_GWH
hdr_q = r"""\begin{table}[!htbp]\centering\scriptsize
\caption{Generation required in 2030 by technology group (GWh), compared with the volumes stated in the NECPs. Output of each group in the 2030 tables is converted to energy with its 2022 unit value (2022 output divided by 2022 JRC-IDEES generation; real unit values held constant). Estonia's NECP states volumes; Latvia's and Lithuania's NECPs state shares and capacities, so only the implied volumes are shown. The last rows compare total generation with projected national consumption (which excludes exports and is net of imports).}
\label{tab:required}
\begin{tabular}{@{}l r rrr r r@{}}\toprule
Group & 2022 & 2030 BAU & RES-E & RES-E+ & NECP volume & RES-E / NECP \\ \midrule
"""
body_q = ""
for c in C3:
    body_q += rf"\multicolumn{{7}}{{@{{}}l}}{{\emph{{{NAME[c]}}}}}\\" + "\n"
    for g, lab in zip(S.GROUPS, ("Wind", "Solar PV", "Hydropower", "Other (conventional)")):
        q = REQ[c][g]
        necp = q["necp"]
        body_q += " & ".join([lab, fi(q["2022"]), fi(q["S1"]), fi(q["S2"]), fi(q["S3"]), fi(necp) if necp else "--",
                              f(q["S2"] / necp, 2) if necp else "--"]) + r" \\" + "\n"
    t_ = REQ[c]["total"]
    body_q += " & ".join([r"\textbf{Total generation}", fi(t_["2022"]), fi(t_["S1"]), fi(t_["S2"]), fi(t_["S3"]), "--", "--"]) + r" \\" + "\n"
    body_q += " & ".join(["Projected consumption 2030", "--", fi(CONS_2030_GWH[c]), fi(CONS_2030_GWH[c]), fi(CONS_2030_GWH[c]), "--", "--"]) + r" \\" + "\n"
    body_q += " & ".join(["Generation / consumption", "--"] + [f(t_[sc] / CONS_2030_GWH[c], 2) for sc in ("S1", "S2", "S3")] + ["--", "--"]) + r" \\" + "\n" + (r"\addlinespace" + "\n" if c != "LTU" else "")
write("tab_required", hdr_q + body_q + r"\bottomrule\end{tabular}\end{table}")


def stacked_mix(ax, vals_by_tech, xs, w=.65):
    bot = np.zeros(len(xs))
    for t in TECH11:
        v = np.array(vals_by_tech[t])
        if v.sum() <= 0:
            continue
        ax.bar(xs, v, bottom=bot, color=TCOL[t], label=nm(t), width=w, edgecolor="white", lw=.4)
        bot += v


fig, axs = plt.subplots(1, 3, figsize=(7.4, 3.2), sharey=True)
MIXSRC = G11 if GEN else T11
for ax, c in zip(axs, C3):
    vals = {t: [100 * MIXSRC[c][sc][t] / MIXSRC[c][sc].sum() for sc in ("S1", "S2", "S3")] for t in TECH11}
    stacked_mix(ax, vals, ["BAU", "RES-E", "RES-E+"])
    ax.set_title(NAME[c]); ax.grid(axis="x", visible=False)
axs[0].set_ylabel("Share of electricity generation (%)" if GEN else "Share of domestic electricity demand (%)")
h_, l_ = [], []
for a in axs:
    for hh, ll in zip(*a.get_legend_handles_labels()):
        if ll not in l_: h_.append(hh); l_.append(ll)
axs[-1].legend(h_, l_, frameon=False, fontsize=6.5, loc="center left", bbox_to_anchor=(1.0, .5))
fig.tight_layout(); fig.savefig(f"{FIG}/fig_mix.png"); plt.close(fig)

# 2022 generation by technology (GTAP12-Power output): replaces the JRC-IDEES group figure copied from the thesis
fig, ax = plt.subplots(figsize=(6.0, 2.6))
g22 = {t: [100 * D[c]["s0"].loc["OUTPUT", t] / D[c]["s0"].loc["OUTPUT", TECH11].sum() for c in C3] for t in TECH11}
stacked_mix(ax, g22, [NAME[c] for c in C3], w=.55)
ax.set_ylabel("Share of generation output, 2022 (%)"); ax.grid(axis="x", visible=False)
ax.legend(frameon=False, fontsize=6.5, loc="center left", bbox_to_anchor=(1.0, .5))
fig.tight_layout(); fig.savefig(f"{FIG}/fig_gen2022.png"); plt.close(fig)

# --- appendix tables with ALL generating activities (replace the four-group tables copied from the thesis)
def tabbed(name, cap, label, head, rows_, spec, extra="", fs="\\small"):
    write(name, f"\\begin{{table}}[!htbp]\\centering{fs}\n\\caption*{{{cap}}}\\n" if False else
          f"\\begin{{table}}[!htbp]\\centering{fs}\n\\caption*{{{cap}}}\n\\begin{{tabular}}{{{spec}}}\\toprule\n{head}\\midrule\n{rows_}\\bottomrule\\end{{tabular}}\n{extra}\\end{{table}}\n")

# A2: generation output by technology (GTAP12-Power)
rws = ""
for t in TECH11:
    r = [nm(t)]
    for c in C3:
        o = float(D[c]["s0"].loc["OUTPUT", t]); tot = float(D[c]["s0"].loc["OUTPUT", TECH11].sum())
        r += [f(o, 1), f(100 * o / tot, 1)]
    rws += " & ".join(r) + r" \\" + "\n"
rws += r"\midrule" + "\n" + "Total generation & " + " & ".join(f(float(D[c]["s0"].loc["OUTPUT", TECH11].sum()), 1) + " & 100.0" for c in C3) + r" \\" + "\n"
rws += "Transmission and distribution & " + " & ".join(f(float(D[c]["s0"].loc["OUTPUT", "TnD"]), 1) + " & --" for c in C3) + r" \\" + "\n"
for _t in ("GDT", "HEAT"):      # gas, steam and A/C and district heat are separate activities (aggregated into GDT only when compared with the thesis)
    if all(_t in D[c]["s0"].columns for c in C3):
        rws += nm(_t) + " & " + " & ".join(f(float(D[c]["s0"].loc["OUTPUT", _t]), 1) + " & --" for c in C3) + r" \\" + "\n"
tabbed("tab_A2", "Table A2. Electricity generation by activity, 2022 (GTAP12-Power output, million USD) and the weights used to split the electricity sector. Source: GTAP 12 Power Data Base (Chepeliev, 2023); balanced disaggregated tables of this study.", "tab:a2",
       r"Generating activity & \multicolumn{2}{c}{Estonia} & \multicolumn{2}{c}{Latvia} & \multicolumn{2}{c}{Lithuania}\\ & USD m & \% & USD m & \% & USD m & \%\\",
       rws, "@{}lrrrrrr@{}")

# B1: emissions by generating activity (kt CO2e, 2022)
rws = ""
em22 = {}
for c in C3:
    e = rd(glob.glob(f"{RES}/tables/{c}2022_{KEYG}_baseline_emissions_2022.csv")[0])
    em22[c] = e.loc["GHG"] / 1000.0
HEATL = ["HEAT"] if all("HEAT" in em22[c].index for c in C3) else []
for t in TECH11 + ["GDT"] + HEATL:
    r = [nm(t)]
    for c in C3:
        tot = float(sum(em22[c][x] for x in TECH11 + ["GDT"] + HEATL))
        r += [f(em22[c][t], 1), f(100 * em22[c][t] / tot, 1)]
    rws += " & ".join(r) + r" \\" + "\n"
rws += r"\midrule" + "\n" + "Total, generation, gas, steam and A/C and district heat & " + " & ".join(f(float(sum(em22[c][x] for x in TECH11 + ['GDT'] + HEATL)), 1) + " & 100.0" for c in C3) + r" \\" + "\n"
tabbed("tab_B1", "Table B1. Energy-sector greenhouse-gas emissions by activity, 2022 (kt CO$_2$e). Source: OECD Air Emissions Accounts (energy sector) completed with GTAP infill and split by technology with the JRC-IDEES allocation (see Section~3.7); Authors' calculations.", "tab:b1",
       r"Activity & \multicolumn{2}{c}{Estonia} & \multicolumn{2}{c}{Latvia} & \multicolumn{2}{c}{Lithuania}\\ & kt & \% & kt & \% & kt & \%\\",
       rws, "@{}lrrrrrr@{}")

# B3: imported electricity by technology
rws = ""
for t in TECH11:
    r = [nm(t)]
    for c in C3:
        s0 = D[c]["s0"]; rows_imp = [f"IMP_{x}" for x in TECH11]
        tot = float(s0.loc[rows_imp].drop(columns=[x for x in ("OUTPUT", "TTL_INT_FNL") if x in s0.columns], errors="ignore").sum().sum())
        v = float(s0.loc[f"IMP_{t}"].drop(labels=[x for x in ("OUTPUT", "TTL_INT_FNL") if x in s0.columns], errors="ignore").sum())
        r += [f(v, 1), f(100 * v / tot, 1)]
    rws += " & ".join(r) + r" \\" + "\n"
tabbed("tab_B3", "Table B3. Technology mix of imported electricity in the revised tables, 2022 (imports by generating activity, million USD, from the GTAP12-Power import values). This replaces the partner-country mixes of the thesis (JRC-IDEES, four groups). Source: GTAP 12 Power Data Base (Chepeliev, 2023); Authors' calculations.", "tab:b3",
       r"Generating activity & \multicolumn{2}{c}{Estonia} & \multicolumn{2}{c}{Latvia} & \multicolumn{2}{c}{Lithuania}\\ & USD m & \% & USD m & \% & USD m & \%\\",
       rws, "@{}lrrrrrr@{}")

# C5: tariff shocks by generating activity
from price_model import tariff_shocks
rws = ""
for t in TECH11:
    r = [nm(t)]
    for c in C3:
        for sc in ("P1", "P2", "P3", "P4"):
            v = 100 * tariff_shocks(c, sc, TECH11).get(t, 0.0)
            r.append("--" if abs(v) < 1e-9 else f(v, 0, True))
    rws += " & ".join(r) + r" \\" + "\n"
tabbed("tab_C5", "Table C5. Electricity tariff shocks by generating activity and scenario (\\%). Each activity takes the shock of its technology group (wind, solar PV, other); hydropower tariffs are unchanged in all scenarios. Source: Authors' assumptions (thesis Table C5).", "tab:c5",
       r"Generating activity & \multicolumn{4}{c}{Estonia} & \multicolumn{4}{c}{Latvia} & \multicolumn{4}{c}{Lithuania}\\ \cmidrule(lr){2-5}\cmidrule(lr){6-9}\cmidrule(lr){10-13} & P1 & P2 & P3 & P4 & P1 & P2 & P3 & P4 & P1 & P2 & P3 & P4\\",
       rws, "@{}l" + "r" * 12 + "@{}", fs="\\scriptsize")


# ------------------------------------------------------------------------------------------------ Table 7 (BAU) + Table 8 (macro)
rows = r"""\begin{table}[!htbp]\centering\small
\caption{Macroeconomic indicators of the 2022 baseline and the 2030 BAU scenario.}\label{tab:bau}
\begin{tabular}{@{}l rrr@{}}\toprule & Estonia & Latvia & Lithuania\\\midrule
"""
for lbl, k, d in [("Total output, 2022 (million USD)", "output", 0), ("Total output, 2030 BAU (million USD)", "output", 0),
                  ("GDP, 2022 (million USD)", "GDP", 0), ("GDP, 2030 BAU (million USD)", "GDP", 0),
                  ("Employment, 2022 (thousand jobs)", "employment", 1), ("Employment, 2030 BAU (thousand jobs)", "employment", 1)]:
    sc = "S0" if "2022" in lbl else "S1"
    rows += lbl + " & " + " & ".join(fi(D[c]["summ"].loc[sc, k]) if d == 0 else f(D[c]["summ"].loc[sc, k], 1) for c in C3) + r" \\" + "\n"
rows += r"\midrule" + "\n"
for lbl, k in [("Output growth 2022--2030 (\\%)", "output"), ("GDP growth 2022--2030 (\\%)", "GDP"), ("Employment growth 2022--2030 (\\%)", "employment")]:
    rows += lbl + " & " + " & ".join(f(100 * (D[c]["summ"].loc["S1", k] / D[c]["summ"].loc["S0", k] - 1), 1) for c in C3) + r" \\" + "\n"
write("tab_bau", rows + r"\bottomrule\end{tabular}\end{table}")
NUM["bau"] = {c: D[c]["summ"].loc[["S0", "S1"], ["output", "GDP", "employment"]].to_dict() for c in C3}

rows = r"""\begin{table}[!htbp]\centering\small
\caption{Macroeconomic effects of the renewable electricity scenarios relative to 2030 BAU (million USD; thousand jobs; \% in brackets).}\label{tab:macro}
\begin{tabular}{@{}l l rr rr rr@{}}\toprule
& & \multicolumn{2}{c}{Output} & \multicolumn{2}{c}{GDP} & \multicolumn{2}{c}{Employment}\\
\cmidrule(lr){3-4}\cmidrule(lr){5-6}\cmidrule(lr){7-8}
 & Scenario & abs. & \% & abs. & \% & abs. & \% \\\midrule
"""
for c in C3:
    s = D[c]["summ"]
    for sc, lbl in (("S2", "RES-E"), ("S3", "RES-E+")):
        a = [s.loc[sc, k] - s.loc["S1", k] for k in ("output", "GDP", "employment")]
        p = [s.loc[sc, k] for k in ("d_output_vs_BAU_%", "d_GDP_vs_BAU_%", "d_employment_vs_BAU_%")]
        rows += (NAME[c] if sc == "S2" else "") + f" & {lbl} & " + " & ".join(f"{f(a[i], 2 if i == 2 else 1, True)} & {f(p[i], 3, True)}" for i in range(3)) + r" \\" + "\n"
    rows += r"\addlinespace" + "\n" if c != "LTU" else ""
write("tab_macro", rows + r"\bottomrule\end{tabular}\end{table}")

# ------------------------------------------------------------------------------------------------ Tables 9-11 inter-industry
def top_changes(c, sc, n=5):
    d = (D[c]["outs"][sc] - D[c]["outs"]["S1"])
    base = D[c]["outs"]["S1"]
    pct = 100 * d / base.replace(0, np.nan)
    pos = d[d > 1e-6].sort_values(ascending=False).head(n)
    neg = d[d < -1e-6].sort_values().head(n)
    return pos, neg, pct

for c, tno in zip(C3, (9, 10, 11)):
    rows = rf"""\begin{{table}}[!htbp]\centering\footnotesize
\caption{{{NAME[c]}: largest output gains and losses relative to 2030 BAU (million USD and \%).}}\label{{tab:inter_{c}}}
\begin{{tabular}}{{@{{}}r l rr l rr@{{}}}}\toprule
 & \multicolumn{{3}}{{c}}{{Largest increases}} & \multicolumn{{3}}{{c}}{{Largest decreases}}\\
\cmidrule(lr){{2-4}}\cmidrule(lr){{5-7}}
Rank & Sector & $\Delta$ & \% & Sector & $\Delta$ & \% \\\midrule
"""
    for sc, lbl in (("S2", "RES-E"), ("S3", "RES-E+")):
        pos, neg, pct = top_changes(c, sc)
        rows += rf"\multicolumn{{7}}{{@{{}}l}}{{\emph{{{lbl}}}}}\\" + "\n"
        for i in range(5):
            kp = pos.index[i] if i < len(pos) else None
            kn = neg.index[i] if i < len(neg) else None
            L = f"{tex_esc(sn(kp))} & {f(pos.iloc[i], 1, True)} & {f(pct[kp], 2, True)}" if kp else "-- & -- & --"
            R = f"{tex_esc(sn(kn))} & {f(neg.iloc[i], 1, True)} & {f(pct[kn], 2, True)}" if kn else "-- & -- & --"
            rows += f"{i + 1} & {L} & {R} \\\\\n"
    write(f"tab_inter_{c}", rows + r"\bottomrule\end{tabular}\end{table}")
    _all = {sc: {k: float(v) for k, v in (D[c]["outs"][sc] - D[c]["outs"]["S1"]).items()} for sc in ("S2", "S3")}  # every sector, signed
    NUM[f"inter_{c}"] = _all
    NUM[f"inter_neg_{c}"] = _all

# ------------------------------------------------------------------------------------------------ Fig 7: emissions change vs BAU
fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.8), gridspec_kw={"width_ratios": [1, 1.25]})
ax = axs[0]
w = .36
for j, (sc, lbl, hatch) in enumerate((("S2", "RES-E", None), ("S3", "RES-E+", "//"))):
    vals = [D[c]["summ"].loc[sc, "d_emissions_total_vs_BAU_%"] for c in C3]
    b = ax.bar(np.arange(3) + (j - .5) * w, vals, w, color=[COL[c] for c in C3], alpha=1 if j == 0 else .55, label=lbl, hatch=hatch, edgecolor="white")
    for x, v in zip(np.arange(3) + (j - .5) * w, vals):
        ax.text(x, v - .5, f"{v:.1f}", ha="center", va="top", fontsize=7)
ax.set_xticks(range(3)); ax.set_xticklabels([NAME[c] for c in C3]); ax.set_ylabel("Change in total emissions vs BAU (%)")
ax.set_ylim(-20.5, 1); ax.axhline(0, color="k", lw=.6); ax.grid(axis="x", visible=False)
ax.set_title("(a) Change vs BAU by scenario", fontsize=8)
ax.legend(handles=[Patch(fc="#555", ec="white", label="RES-E"), Patch(fc="#555", alpha=.55, hatch="//", ec="white", label="RES-E+")], frameon=False, fontsize=7, loc="center right")
ax = axs[1]
lbls = ["2022", "2030 BAU", "RES-E", "RES-E+"]
for i, c in enumerate(C3):
    v = [D[c]["summ"].loc[sc, "emissions_total"] for sc in ("S0", "S1", "S2", "S3")]
    ax.plot(lbls, v, marker="o", color=COL[c], label=NAME[c], lw=1.5)
    ax.annotate(f"{v[-1]:.1f}", (3, v[-1]), textcoords="offset points", xytext=(5, -2), fontsize=7)
ax.set_ylabel("Total emissions (Mt CO$_2$e)"); ax.legend(frameon=False, fontsize=7); ax.set_title("(b) Level of economy-wide emissions", fontsize=8)
fig.tight_layout(); fig.savefig(f"{FIG}/fig_emissions.png"); plt.close(fig)

# Fig 8: direct / indirect
def p_di(ax, c, first):
    scs = ("S0", "S1", "S2", "S3")
    dr = np.array([D[c]["summ"].loc[s, "emissions_direct_final_demand"] for s in scs])
    ir = np.array([D[c]["summ"].loc[s, "emissions_indirect"] for s in scs])
    ax.bar(lbls, dr, color="#b5483a", label="Direct", width=.65, edgecolor="white", lw=.5)
    ax.bar(lbls, ir, bottom=dr, color="#e0a090", label="Indirect", width=.65, edgecolor="white", lw=.5)
    for i, (a, b) in enumerate(zip(dr, ir)):
        ax.text(i, a / 2, f"{a:.1f}", ha="center", va="center", fontsize=7, color="white")
        ax.text(i, a + b / 2, f"{b:.1f}", ha="center", va="center", fontsize=7)
    ax.set_title(NAME[c]); ax.tick_params(axis="x", labelsize=7); ax.grid(axis="x", visible=False)
    if first: ax.legend(frameon=False, fontsize=7, loc="upper left")
panels("fig_direct_indirect", p_di, ylabel="Mt CO$_2$e", figsize=(7.2, 3.0))

# Fig 9/10: sectors
def agg_elec(es):
    es = es.copy()
    el = [t for t in D["EST"]["m1"].elec]
    return es

top_sectors = {}
def p_ss(ax, c, first):
    es = D[c]["ind"]["S1"]["emissions_by_sector"].copy()
    el = [t for t in D[c]["m1"].elec]
    es["Electricity generation"] = es[el].sum(); es = es.drop(el)
    sh = (100 * es / es.sum()).sort_values(ascending=False).head(6)[::-1]
    top_sectors[c] = list(sh.index[::-1])
    ax.barh([tex_esc(sn(k)) if k != "Electricity generation" else k for k in sh.index], sh.values, color=COL[c])
    for y_, v in enumerate(sh.values):
        ax.text(v + .3, y_, f"{v:.1f}", va="center", fontsize=7)
    ax.set_title(NAME[c]); ax.tick_params(axis="y", labelsize=6.5); ax.set_xlim(0, sh.max() * 1.18); ax.grid(axis="y", visible=False)
    ax.set_xlabel("% of BAU 2030 emissions", fontsize=7)
panels("fig_sector_share", p_ss, figsize=(7.4, 3.1), horizontal=True)
NUM["top_sectors"] = top_sectors

def p_sc(ax, c, first):
    el = D[c]["m1"].elec
    d = {}
    for sc in ("S1", "S2", "S3"):
        es = D[c]["ind"][sc]["emissions_by_sector"]
        d[sc] = es
    ks = [k for k in top_sectors[c] if k != "Electricity generation"][:5]
    names = ["Electricity generation"] + ks
    xs = np.arange(len(names)); w = .27
    for j, (sc, lab_, al) in enumerate((("S1", "BAU", .4), ("S2", "RES-E", .75), ("S3", "RES-E+", 1))):
        vals = [d[sc][el].sum()] + [d[sc][k] for k in ks]
        ax.bar(xs + (j - 1) * w, vals, w, color=COL[c], alpha=al, label=lab_, edgecolor="white", lw=.4)
    ax.set_xticks(xs); ax.set_xticklabels([n if n == "Electricity generation" else sn(n) for n in names], rotation=60, ha="right", fontsize=6)
    ax.set_title(NAME[c]); ax.grid(axis="x", visible=False)
    if first: ax.legend(frameon=False, fontsize=7)
# Figure 7: Estonia and Lithuania share one vertical axis (same unit, comparable magnitude); Latvia is drawn alone below
fig_, axs_ = plt.subplots(1, 2, figsize=(7.4, 3.2))
for ax_, c_ in zip(axs_, ("EST", "LTU")):
    p_sc(ax_, c_, True)
lo_ = min(a.get_ylim()[0] for a in axs_); hi_ = max(a.get_ylim()[1] for a in axs_)
for a in axs_: a.set_ylim(lo_, hi_)
axs_[0].set_ylabel("Mt CO$_2$e"); fig_.tight_layout(); fig_.savefig(f"{FIG}/fig_sector_scen_ELT.png"); plt.close(fig_)
f2_, ax2_ = plt.subplots(figsize=(4.4, 3.2)); p_sc(ax2_, "LVA", True); ax2_.set_ylabel("Mt CO$_2$e")
f2_.tight_layout(); f2_.savefig(f"{FIG}/fig_sector_scen_LVA.png"); plt.close(f2_)
SPLIT["fig_sector_scen"] = False
NUM["elec_em"] = {c: {sc: float(D[c]["ind"][sc]["emissions_by_sector"][D[c]["m1"].elec].sum()) for sc in ("S1", "S2", "S3")} for c in C3}

# ------------------------------------------------------------------------------------------------ Table 12/13 import dependence, Fig 11
rows = r"""\begin{table}[!htbp]\centering\small
\caption{Embodied import dependence of domestic electricity supply, $ID_e$ (ratio) and change from BAU (\%).}\label{tab:imp}
\begin{tabular}{@{}l rr rr rr@{}}\toprule
 & \multicolumn{2}{c}{Estonia} & \multicolumn{2}{c}{Latvia} & \multicolumn{2}{c}{Lithuania}\\
\cmidrule(lr){2-3}\cmidrule(lr){4-5}\cmidrule(lr){6-7}
Scenario & ratio & change & ratio & change & ratio & change\\\midrule
"""
for sc, lbl in (("S0", "2022 baseline"), ("S1", "2030 BAU"), ("S2", "RES-E"), ("S3", "RES-E+")):
    rows += lbl + " & " + " & ".join(f"{f(D[c]['summ'].loc[sc, 'import_dependence'], 3)} & " + ("--" if sc in ("S0", "S1") else f(D[c]['summ'].loc[sc, 'import_dependence_vs_BAU_%'], 1, True)) for c in C3) + r" \\" + "\n"
write("tab_imp", rows + r"\bottomrule\end{tabular}\end{table}")

rows = r"""\begin{table}[!htbp]\centering\small
\caption{Sensitivity of the RES-E import dependence ratio to lower electricity import coefficients (S4).}\label{tab:s4}
\begin{tabular}{@{}l r rr rr@{}}\toprule
 & RES-E & \multicolumn{2}{c}{S4: all electricity sectors} & \multicolumn{2}{c}{S4: renewable sectors only}\\
\cmidrule(lr){3-4}\cmidrule(lr){5-6}
Country & ratio & ratio & change (\%) & ratio & change (\%)\\\midrule
"""
for c in C3:
    s = D[c]["summ"]; r0 = s.loc["S2", "import_dependence"]
    rows += NAME[c] + f" & {f(r0, 3)} & {f(s.loc['S4_all', 'import_dependence'], 3)} & {f(100 * (s.loc['S4_all', 'import_dependence'] / r0 - 1), 1, True)} & {f(s.loc['S4_renewable', 'import_dependence'], 3)} & {f(100 * (s.loc['S4_renewable', 'import_dependence'] / r0 - 1), 1, True)} \\\\\n"
write("tab_s4", rows + r"\bottomrule\end{tabular}\end{table}")

# embodied imports by supplying sector (RES-E)
def emb_by_sector(c, sc):
    m = D[c]["m1"]; tab = D[c]["tabs"][sc]
    cols = S.fd_domestic_columns(tab, ("EXPO",))
    ye = pd.Series(0.0, index=m.sectors)
    for t in m.elec:
        ye[t] = tab.loc[f"DOM_{t}", cols].sum()
    xe = m.L.to_numpy() @ ye.to_numpy()
    return pd.Series(m.s_hat.to_numpy() * xe, index=m.sectors)

fig, axs = plt.subplots(2, 3, figsize=(7.6, 4.2))
emb_top = {}
for j, c in enumerate(C3):
    for i, (sc, lbl) in enumerate((("S1", "BAU"), ("S2", "RES-E"))):
        e = emb_by_sector(c, sc)
        el = D[c]["m1"].elec
        agg = e.copy(); agg["Electricity generation"] = e[el].sum(); agg = agg.drop(el)
        sh = (100 * agg / e.sum()).sort_values(ascending=False).head(6)[::-1]
        emb_top[(c, sc)] = (list(sh.index[::-1]), list(sh.values[::-1]))
        ax = axs[i, j]
        ax.barh([k if k == "Electricity generation" else sn(k) for k in sh.index], sh.values, color=COL[c], alpha=1 if i else .5)
        for y_, v in enumerate(sh.values):
            ax.text(v + .3, y_, f"{v:.0f}", va="center", fontsize=6.5)
        ax.tick_params(axis="y", labelsize=6); ax.grid(axis="y", visible=False); ax.set_xlim(0, sh.max() * 1.2)
        if i == 0: ax.set_title(NAME[c], fontsize=8)
        if j == 0: ax.set_ylabel(lbl, fontsize=8)
        if i == 1: ax.set_xlabel("% of embodied imports", fontsize=6.5)
_hi = max(a.get_xlim()[1] for a in axs.ravel())
for a in axs.ravel(): a.set_xlim(0, _hi)
fig.tight_layout(w_pad=1.2); fig.savefig(f"{FIG}/fig_embodied.png", bbox_inches="tight", pad_inches=.05); plt.close(fig)
NUM["emb_top"] = {f"{c}_{sc}": v for (c, sc), v in emb_top.items()}
NUM["emb_tot"] = {c: {sc: float(emb_by_sector(c, sc).sum()) for sc in ("S1", "S2")} for c in C3}
# imports of technology groups: share of s_hat on generating technologies
NUM["s_hat_tech"] = {c: {t: float(D[c]["m1"].s_hat[t]) for t in D[c]["m1"].elec} for c in C3}
NUM["s_hat_tech"]["_avg_nonelec"] = {c: float(D[c]["m1"].s_hat.drop(D[c]["m1"].elec).mean()) for c in C3}

# ------------------------------------------------------------------------------------------------ price section
def p_hpi(ax, c, first):
    p = D[c]["price"].loc[["P1", "P2", "P3", "P4"]]
    ax.bar(p.index, p["direct_%"], color="#b5483a", label="Direct", width=.6)
    ax.bar(p.index, p["indirect_%"], bottom=np.where(np.sign(p["direct_%"]) == np.sign(p["indirect_%"]), p["direct_%"], 0), color="#e0a090", label="Indirect", width=.6)
    ax.plot(p.index, p["dHPI_%"], "k_", ms=14, mew=1.5, label="Total")
    for x, v in zip(p.index, p["dHPI_%"]):
        ax.text(x, max(v, 0) + .03, f"{v:.2f}", ha="center", fontsize=7)
    ax.axhline(0, color="k", lw=.6); ax.set_title(NAME[c], pad=8); ax.grid(axis="x", visible=False); ax.margins(y=.14)
    if first: ax.legend(frameon=False, fontsize=7, loc="upper right")
panels("fig_hpi", p_hpi, ylabel="$\\Delta$HPI (%)")

rows = r"""\begin{table}[!htbp]\centering\small
\caption{Change in the household price index under the tariff scenarios (\%), with the direct and indirect components.}\label{tab:hpi}
\begin{tabular}{@{}l l rrr@{}}\toprule
Country & Scenario & $\Delta$HPI & Direct & Indirect\\\midrule
"""
for c in C3:
    for k, sc in enumerate(("P1", "P2", "P3", "P4")):
        r = D[c]["price"].loc[sc]
        rows += (NAME[c] if k == 0 else "") + f" & {sc} & {f(r['dHPI_%'], 2, True)} & {f(r['direct_%'], 2, True)} & {f(r['indirect_%'], 2, True)} \\\\\n"
    rows += r"\addlinespace" + "\n" if c != "LTU" else ""
write("tab_hpi", rows + r"\bottomrule\end{tabular}\end{table}")

# most affected sector
rows_top = {}
def p_top(ax, c, first):
    ps = (D[c]["psec"] - 1) * 100
    ps = ps.drop(index=[i for i in ps.index if i in D[c]["m1"].techs and i not in ("GDT", "HEAT")], errors="ignore")
    labs, vals = [], []
    for sc in ("P1", "P2", "P3", "P4"):
        k = ps[sc].abs().idxmax(); labs.append(sn(k)); vals.append(ps.loc[k, sc]); rows_top[(c, sc)] = (k, ps.loc[k, sc])
    ax.bar(["P1", "P2", "P3", "P4"], vals, color=COL[c])
    for x, (v, l) in enumerate(zip(vals, labs)):
        ax.text(x, v + (.1 if v >= 0 else -.1), l, rotation=90, ha="center", va="bottom" if v >= 0 else "top", fontsize=6)
    ax.axhline(0, color="k", lw=.6); ax.set_title(NAME[c]); ax.grid(axis="x", visible=False)
    ax.set_ylim(min(vals) - 3.4 if min(vals) < 0 else -0.5, max(vals) * 1.9 + 1)
panels("fig_topsector", p_top, ylabel="Price change of the most affected sector (%)")
NUM["topsector"] = {f"{c}_{sc}": (SECT.get(k, k), float(v)) for (c, sc), (k, v) in rows_top.items()}

# monetary block table
rows = r"""\begin{table}[!htbp]\centering\small
\caption{Additional annual household electricity cost (EUR per household) and subsidy needed for households at risk of poverty (EUR million) under three tariff bases: (a) tariff shocks of Table~C6 applied to the thesis baseline tariff; (b) generation-weighted shocks from the recomputed GTAP12-Power output mix applied to the thesis tariff; (c) generation-weighted shocks applied to the own-projected 2030 tariff.}\label{tab:money}
\begin{tabular}{@{}l l rr rr rr@{}}\toprule
 & & \multicolumn{2}{c}{(a) Table C6} & \multicolumn{2}{c}{(b) Gen.-weighted} & \multicolumn{2}{c}{(c) Own projection}\\
\cmidrule(lr){3-4}\cmidrule(lr){5-6}\cmidrule(lr){7-8}
Country & Scenario & EUR/hh & Subsidy & EUR/hh & Subsidy & EUR/hh & Subsidy\\\midrule
"""
# (b) generation weighted dT applied to thesis tariff: recompute
gw_th = {}
for c in C3:
    Tb = S.TABLE_C6["T_BAU"][c]
    gw_th[c] = S.monetary_block(c, T_bau=Tb, dT_pct=D[c]["mb"]["generation_weighted"]["dT_%"].to_dict())
    for k, sc in enumerate(("P1", "P2", "P3", "P4")):
        a = D[c]["mb"]["paper_inputs"].loc[sc]; b = gw_th[c].loc[sc]; d_ = D[c]["mb"]["own_projection"].loc[sc]
        rows += (NAME[c] if k == 0 else "") + f" & {sc} & {f(a['extra_EUR_per_hh'], 1)} & {f(a['subsidy_EUR_m'], 1)} & {f(b['extra_EUR_per_hh'], 1)} & {f(b['subsidy_EUR_m'], 1)} & {f(d_['extra_EUR_per_hh'], 1)} & {f(d_['subsidy_EUR_m'], 1)} \\\\\n"
    rows += r"\addlinespace" + "\n" if c != "LTU" else ""
write("tab_money", rows + r"\bottomrule\end{tabular}\end{table}")
NUM["gw_th"] = {c: gw_th[c][["dT_%", "extra_EUR_per_hh", "subsidy_EUR_m"]].to_dict() for c in C3}
NUM["T_own"] = {c: float(D[c]["sd"].loc[0, "price_EUR_kWh"]) for c in C3}
NUM["T_th"] = {c: S.TABLE_C6["T_BAU"][c] for c in C3}

# Fig: monetary comparison
def p_mon(ax, c, first):
    x = np.arange(4); w = .27
    ax.bar(x - w, D[c]["mb"]["paper_inputs"]["extra_EUR_per_hh"].values, w, label="(a) Table C6", color=COL[c], alpha=.45)
    ax.bar(x, gw_th[c]["extra_EUR_per_hh"].values, w, label="(b) gen.-weighted", color=COL[c], alpha=.75)
    ax.bar(x + w, D[c]["mb"]["own_projection"]["extra_EUR_per_hh"].values, w, label="(c) own projection", color=COL[c])
    ax.set_xticks(x); ax.set_xticklabels(["P1", "P2", "P3", "P4"]); ax.axhline(0, color="k", lw=.6); ax.set_title(NAME[c]); ax.grid(axis="x", visible=False)
    ax.legend(frameon=False, fontsize=6, loc="lower left" if c != "LVA" else "upper right")
panels("fig_money", p_mon, ylabel="Extra cost (EUR / household / year)")

# SD bands
fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.9))
for c in C3:
    sd = D[c]["sd"]
    axs[0].plot(sd.index, sd["dHPI_%"], marker="o", ms=3, color=COL[c], label=NAME[c])
    axs[1].plot(sd.index, sd["extra_EUR_per_hh"], marker="o", ms=3, color=COL[c], label=NAME[c])
axs[0].set_xlabel("Electricity price deviation, $k$ standard deviations"); axs[0].set_ylabel("$\\Delta$HPI (%)")
axs[1].set_xlabel("Electricity price deviation, $k$ standard deviations"); axs[1].set_ylabel("EUR / household / year")
axs[0].legend(frameon=False, fontsize=7); axs[0].axhline(0, color="k", lw=.5); axs[1].axhline(0, color="k", lw=.5)
axs[0].set_title("(a) Household price index", fontsize=8); axs[1].set_title("(b) Annual household electricity bill", fontsize=8)
fig.tight_layout(); fig.savefig(f"{FIG}/fig_sdbands.png"); plt.close(fig)

rows = r"""\begin{table}[!htbp]\centering\small
\caption{Empirical price sensitivity: projected 2030 household electricity price ($\bar p$), its bootstrap standard deviation ($\hat\sigma$), the household-price-index multiplier ($m=\Delta HPI/\delta$) and the implied $\pm1\hat\sigma$ and $\pm2\hat\sigma$ outcomes.}\label{tab:sd}
\begin{tabular}{@{}l rr r rr rr@{}}\toprule
 & $\bar p$ & $\hat\sigma$ & $m$ & \multicolumn{2}{c}{$\pm1\hat\sigma$} & \multicolumn{2}{c}{$\pm2\hat\sigma$}\\
\cmidrule(lr){5-6}\cmidrule(lr){7-8}
Country & EUR/kWh & EUR/kWh & (pp per 100\%) & $\Delta$HPI (\%) & EUR/hh & $\Delta$HPI (\%) & EUR/hh\\\midrule
"""
for c in C3:
    sd = D[c]["sd"]; mean = sd.loc[0, "price_EUR_kWh"]; s1 = sd.loc[1, "delta_%"] / 100 * mean
    rows += NAME[c] + f" & {f(mean, 3)} & {f(s1, 3)} & {f(100 * sd.loc[1, 'multiplier'], 1)} & $\\pm${f(sd.loc[1, 'dHPI_%'], 2)} & $\\pm${f(sd.loc[1, 'extra_EUR_per_hh'], 0)} & $\\pm${f(sd.loc[2, 'dHPI_%'], 2)} & $\\pm${f(sd.loc[2, 'extra_EUR_per_hh'], 0)} \\\\\n"
write("tab_sd", rows + r"\bottomrule\end{tabular}\end{table}")
NUM["sd"] = {c: {"mean": float(D[c]["sd"].loc[0, "price_EUR_kWh"]), "sd": float(D[c]["sd"].loc[1, "delta_%"] / 100 * D[c]["sd"].loc[0, "price_EUR_kWh"]),
                 "cv": float(D[c]["sd"].loc[1, "delta_%"]), "m": float(D[c]["sd"].loc[1, "multiplier"]), "bill1": float(D[c]["sd"].loc[1, "extra_EUR_per_hh"]),
                 "neg_at": float(D[c]["sd"].loc[-3, "price_EUR_kWh"])} for c in C3}
NUM["price"] = {c: D[c]["price"].round(4).to_dict("index") for c in C3}
NUM["gw"] = {c: D[c]["gw"].round(4).to_dict("index") for c in C3}

# ------------------------------------------------------------------------------------------------ reliability
rel = {}
for c in C3:
    m = D[c]["m1"]; bau = D[c]["bau"]; x = bau.loc["OUTPUT", m.sectors]; y = m.final_demand(bau)
    rel[c] = {}
    for case in AI.SHORTFALL_MW:
        e_ = AI.eps(c, case)
        inop = AD.inoperability_output_loss(m.A, x, m.elec + [t for t in m.techs if t == "TnD"], e_)
        dem = AD.demand_side_output_loss(m, y, e_)
        gdp_loss = float((inop["inoperability"] * x * m.va).sum())
        rel[c][case] = dict(eps=e_, shortfall=AI.SHORTFALL_MW[c and case][c], loss_inop=float(inop.output_loss.sum()),
                            loss_dem=float(dem.output_loss.sum()), gdp_loss=gdp_loss, out=float(x.sum()), gdp=float((m.va * x).sum()),
                            top=inop.output_loss.sort_values(ascending=False).head(6).to_dict())
NUM["rel"] = rel
chk_loss = {c: float(D[c]["ad"]["output_loss"].sum()) for c in C3}
for c in C3:
    assert abs(chk_loss[c] - rel[c]["baseline"]["loss_inop"]) < 1e-6 * max(1, chk_loss[c]) + 1e-9, (c, chk_loss[c], rel[c]["baseline"]["loss_inop"])

rows = r"""\begin{table}[!htbp]\centering\small
\caption{Resource-adequacy sensitivity: capacity shortfall, expected unserved energy share ($\epsilon$) and the resulting loss of output (inoperability model) relative to 2030 BAU. Reliability criteria: Estonia 10\% capacity margin (9 h LOLE equivalent), Latvia 3 h/yr, Lithuania 8 h/yr.}\label{tab:rel}
\begin{tabular}{@{}l l r r r r r@{}}\toprule
Country & Case & Shortfall (MW) & $\epsilon$ (\%) & Output loss (USD m) & Share of BAU output (\%) & GDP loss (USD m)\\\midrule
"""
for c in C3:
    for k, case in enumerate(("baseline", "stress", "severe")):
        r = rel[c][case]
        rows += (NAME[c] if k == 0 else "") + f" & {case} & {fi(r['shortfall'])} & {f(100 * r['eps'], 3)} & {f(r['loss_inop'], 2)} & {f(100 * r['loss_inop'] / r['out'], 4)} & {f(r['gdp_loss'], 2)} \\\\\n"
    rows += r"\addlinespace" + "\n" if c != "LTU" else ""
write("tab_rel", rows + r"\bottomrule\end{tabular}\end{table}")

# figure: output loss vs shortfall for LOLE hours
def p_ad(ax, c, first):
    m = D[c]["m1"]; bau = D[c]["bau"]; x = bau.loc["OUTPUT", m.sectors]
    avg = AI.DEMAND_GWH[c] * 1000 / 8760
    sf = np.linspace(0, 2700, 40)
    for h, ls in ((3, ":"), (8, "--"), (9, "-.")):
        loss = [AD.inoperability_output_loss(m.A, x, m.elec + ["TnD"], h * s / (8760 * avg)).output_loss.sum() for s in sf]
        ax.plot(sf, loss, ls, color="k", lw=1, label=f"LOLE {h} h/yr")
    for case, mk in (("baseline", "o"), ("stress", "s"), ("severe", "^")):
        r = rel[c][case]
        ax.scatter([r["shortfall"]], [r["loss_inop"]], marker=mk, s=28, color=COL[c], zorder=3, label=case)
    ax.set_title(NAME[c]); ax.set_xlabel("Capacity shortfall (MW)", fontsize=8)
    if c == "LVA" or SPLIT.get("fig_adequacy"): ax.legend(frameon=False, fontsize=6, loc="upper left")
panels("fig_adequacy", p_ad, ylabel="Output loss (USD m)")

# sectors bearing the adequacy loss (EST baseline / stress; LTU stress)
def p_as(ax, c, first):
    case = "stress"
    t = pd.Series(rel[c][case]["top"]).head(6)[::-1]
    ax.barh([sn(k) for k in t.index], t.values, color=COL[c]); ax.set_title(f"{NAME[c]} (stress)", fontsize=8)
    ax.tick_params(axis="y", labelsize=6.5); ax.grid(axis="y", visible=False); ax.set_xlabel("Output loss (USD m)", fontsize=7)
panels("fig_adequacy_sectors", p_as, figsize=(7.4, 2.8), horizontal=True)

# capital sensitivity grid
fig, axs = plt.subplots(1, 3, figsize=(7.2, 2.9), sharey=True)
rows = r"""\begin{table}[!htbp]\centering\small
\caption{Capital-sufficiency sensitivity: projected capital growth factor $\kappa$, required output growth factor $g_Y$, capital income share $\alpha$ and the resulting change in 2030 output relative to BAU.}\label{tab:cap}
\begin{tabular}{@{}l rrrrr@{}}\toprule
Country & $\kappa$ ($K_{2030}/K_{2022}$) & $g_Y$ & $\alpha$ & Factor $\min\{1,(\kappa/g_Y)^{\alpha}\}$ & Output vs BAU (\%)\\\midrule
"""
for ax, c in zip(axs, C3):
    cs = D[c]["cap"]; gY_ = float(cs["x_BAU"].sum() / cs["x_2022"].sum()); kap = capj[c]["kappa"]; al = capj[c]["alpha"]
    d_tot = 100 * (cs["x_capital"].sum() / cs["x_BAU"].sum() - 1)
    rows += NAME[c] + f" & {f(kap, 3)} & {f(gY_, 3)} & {f(al, 3)} & {f(min(1, (kap / gY_) ** al), 4)} & {f(d_tot, 2, True)} \\\\\n"
    ks = np.linspace(.9 * gY_, 1.15 * gY_, 40)
    for a_, ls in ((.25, ":"), (al, "-"), (.5, "--")):
        ax.plot(ks, [100 * (min(1, (k / gY_) ** a_) - 1) for k in ks], ls, color="k" if ls != "-" else COL[c], lw=1.2, label=f"$\\alpha$={a_:.2f}")
    ax.axvline(kap, color=COL[c], lw=.8, ls=":"); ax.scatter([kap], [d_tot], color=COL[c], zorder=3)
    ax.set_title(NAME[c]); ax.set_xlabel("Capital growth factor $\\kappa$", fontsize=8); ax.legend(frameon=False, fontsize=6, loc="lower right")
    NUM.setdefault("cap", {})[c] = dict(kappa=kap, gY=gY_, alpha=al, d=d_tot, gY_annual=capj[c]["gY_annual"], k_annual=capj[c]["annual_capital_growth"], model=capj[c]["model"], mape=capj[c]["backtest_mape"])
axs[0].set_ylabel("Output vs BAU (%)")
fig.tight_layout(); fig.savefig(f"{FIG}/fig_capital.png"); plt.close(fig)
write("tab_cap", rows + r"\bottomrule\end{tabular}\end{table}")

# ------------------------------------------------------------------------------------------------ thesis comparison (appendix)
th_ = {}
em_bau = {c: 100 * (D[c]["summ"].loc["S1", "emissions_total"] / D[c]["summ"].loc["S0", "emissions_total"] - 1) for c in C3}
fig, axs = plt.subplots(2, 2, figsize=(7.2, 5.4))
x = np.arange(3); w = .36
ax = axs[0, 0]
ax.bar(x - w / 2, [V.EM_BAU_VS_2022[c] for c in C3], w, color="#888", label="Thesis")
ax.bar(x + w / 2, [em_bau[c] for c in C3], w, color=[COL[c] for c in C3], label="This study")
for i, c in enumerate(C3):
    ax.text(i - w / 2, V.EM_BAU_VS_2022[c] + .5, f"{V.EM_BAU_VS_2022[c]:.1f}", ha="center", fontsize=7)
    ax.text(i + w / 2, em_bau[c] + .5, f"{em_bau[c]:.1f}", ha="center", fontsize=7)
ax.set_xticks(x); ax.set_xticklabels([NAME[c] for c in C3]); ax.set_ylabel("%"); ax.set_title("(a) BAU emissions vs 2022", fontsize=7.5); ax.legend(frameon=False, fontsize=7); ax.grid(axis="x", visible=False)
ax = axs[0, 1]
for j, (sc, lbl) in enumerate((("S2", "RES-E"), ("S3", "RES-E+"))):
    th = [V.EM_VS_BAU[c][lbl] for c in C3]; mo = [D[c]["summ"].loc[sc, "d_emissions_total_vs_BAU_%"] for c in C3]
    ax.bar(x + (j * 2 - 1) * .2 - .09, th, .16, color="#888", alpha=1 if j == 0 else .5)
    ax.bar(x + (j * 2 - 1) * .2 + .09, mo, .16, color=[COL[c] for c in C3], alpha=1 if j == 0 else .5)
ax.set_xticks(x); ax.set_xticklabels([NAME[c] for c in C3]); ax.set_title("(b) Emissions vs BAU (%)", fontsize=7.5); ax.grid(axis="x", visible=False); ax.axhline(0, color="k", lw=.5)
ax.legend(handles=[Patch(fc="#888", label="Thesis, RES-E"), Patch(fc="#888", alpha=.5, label="Thesis, RES-E+"), Patch(fc=COL["EST"], label="This study, RES-E (country colour)"), Patch(fc=COL["EST"], alpha=.5, label="This study, RES-E+")], frameon=False, fontsize=6, loc="lower right")
ax = axs[1, 0]
idx = 0
th12 = {c: [V.T12[c]["BAU"], V.T12[c]["RES-E"][0], V.T12[c]["RES-E+"][0]] for c in C3}
for i, c in enumerate(C3):
    mo = [D[c]["summ"].loc[s, "import_dependence"] for s in ("S1", "S2", "S3")]
    ax.plot(np.arange(3) + i * 3.6, th12[c], "o--", color="#888", ms=4)
    ax.plot(np.arange(3) + i * 3.6, mo, "o-", color=COL[c], ms=4)
ax.set_xticks([1, 4.6, 8.2]); ax.set_xticklabels([NAME[c] for c in C3]); ax.set_ylabel("Import dependence ratio")
ax.set_title("(c) Import dependence: BAU, RES-E, RES-E+", fontsize=7.5); ax.plot([], [], "o--", color="#888", label="Thesis"); ax.plot([], [], "o-", color="k", label="This study"); ax.legend(frameon=False, fontsize=7, loc="lower right"); ax.grid(axis="x", visible=False)
ax = axs[1, 1]
for j, sc in enumerate(("P1", "P2", "P3", "P4")):
    mo = [D[c]["price"].loc[sc, "dHPI_%"] for c in C3]
    ax.scatter(np.arange(3) * 5 + j, mo, color=[COL[c] for c in C3], s=18, zorder=3)
th_hpi = {("EST", "P3"): 1.32, ("LVA", "P3"): .78, ("LTU", "P3"): 1.44, ("LVA", "P2"): .19, ("EST", "P4"): -.33, ("LTU", "P4"): -.36, ("LVA", "P4"): .40, ("EST", "P1"): .87}
for (c, sc), v in th_hpi.items():
    ax.scatter(C3.index(c) * 5 + ("P1", "P2", "P3", "P4").index(sc), v, marker="x", color="#444", s=22, zorder=4)
ax.set_xticks([1.5, 6.5, 11.5]); ax.set_xticklabels([NAME[c] for c in C3]); ax.set_ylabel("$\\Delta$HPI (%)")
ax.set_title("(d) Household price index, P1-P4", fontsize=7.5)
for i_ in range(3):
    for j_, sc_ in enumerate(("P1", "P2", "P3", "P4")):
        ax.text(i_ * 5 + j_, -.5, sc_, ha="center", fontsize=6, color="#555")
ax.set_ylim(-.6, 2.0); ax.scatter([], [], marker="x", color="#444", s=22, label="Thesis (values reported)"); ax.scatter([], [], color="k", s=18, label="This study (country colour)"); ax.legend(frameon=False, fontsize=6.5, loc="upper right", ncol=1); ax.grid(axis="x", visible=False); ax.axhline(0, color="k", lw=.5)
fig.tight_layout(); fig.savefig(f"{FIG}/fig_compare.png"); plt.close(fig)

# macro comparison figure
fig, axs = plt.subplots(1, 3, figsize=(7.2, 2.7))
for ax, (k, kk, ttl) in zip(axs, (("output", "d_output_vs_BAU_%", "Output"), ("GDP", "d_GDP_vs_BAU_%", "GDP"), ("employment", "d_employment_vs_BAU_%", "Employment"))):
    for i, c in enumerate(C3):
        th = V.T8[c]["RES-E"][k][1]; mo = D[c]["summ"].loc["S2", kk]
        ax.plot([i, i], [th, mo], color="#bbb", lw=1)
        ax.scatter(i, th, color="#888", s=22, zorder=3, label="Thesis" if i == 0 else None)
        ax.scatter(i, mo, color=COL[c], s=22, zorder=3, label="This study (country colour)" if i == 0 else None)
    ax.set_xticks(range(3)); ax.set_xticklabels(["EST", "LVA", "LTU"]); ax.axhline(0, color="k", lw=.5); ax.set_title(f"{ttl}, RES-E vs BAU (%)", fontsize=8); ax.grid(axis="x", visible=False)
axs[0].legend(frameon=False, fontsize=7)
_lo = min(a.get_ylim()[0] for a in axs); _hi = max(a.get_ylim()[1] for a in axs)
for a in axs: a.set_ylim(_lo, _hi)
fig.tight_layout(); fig.savefig(f"{FIG}/fig_compare_macro.png"); plt.close(fig)

# comparison table
rows = r"""\begin{table}[!htbp]\centering\scriptsize
\caption{Thesis results against the results of this study (same scenario definitions, GTAP12-Power cost structures and OECD air-emission accounts). RES-E and RES-E+ changes are relative to BAU.}\label{tab:compare}
\begin{tabular}{@{}l l rr rr rr@{}}\toprule
 & & \multicolumn{2}{c}{Estonia} & \multicolumn{2}{c}{Latvia} & \multicolumn{2}{c}{Lithuania}\\
\cmidrule(lr){3-4}\cmidrule(lr){5-6}\cmidrule(lr){7-8}
Indicator & & Thesis & Here & Thesis & Here & Thesis & Here\\\midrule
"""
def line(lbl, sub, th, mo, d=2, sign=False):
    return f"{lbl} & {sub} & " + " & ".join(f"{f(th[i], d, sign)} & {f(mo[i], d, sign)}" for i in range(3)) + r" \\" + "\n"
S_ = {c: D[c]["summ"] for c in C3}
rows += line("Emissions BAU vs 2022 (\\%)", "", [V.EM_BAU_VS_2022[c] for c in C3], [em_bau[c] for c in C3], 1, True)
for sc, lbl in (("S2", "RES-E"), ("S3", "RES-E+")):
    rows += line("Emissions vs BAU (\\%)", lbl, [V.EM_VS_BAU[c][lbl] for c in C3], [S_[c].loc[sc, "d_emissions_total_vs_BAU_%"] for c in C3], 1, True)
rows += line("Import dependence ratio", "BAU", [V.T12[c]["BAU"] for c in C3], [S_[c].loc["S1", "import_dependence"] for c in C3], 3)
for sc, lbl in (("S2", "RES-E"), ("S3", "RES-E+")):
    rows += line("Import dependence ratio", lbl, [V.T12[c][lbl][0] for c in C3], [S_[c].loc[sc, "import_dependence"] for c in C3], 3)
    rows += line("Change vs BAU (\\%)", lbl, [V.T12[c][lbl][1] for c in C3], [S_[c].loc[sc, "import_dependence_vs_BAU_%"] for c in C3], 1, True)
rows += line("S4 all, change vs RES-E (\\%)", "", [V.T13[c]["all"][1] for c in C3], [100 * (S_[c].loc["S4_all", "import_dependence"] / S_[c].loc["S2", "import_dependence"] - 1) for c in C3], 1, True)
rows += line("S4 renewable, change vs RES-E (\\%)", "", [V.T13[c]["ren"][1] for c in C3], [100 * (S_[c].loc["S4_renewable", "import_dependence"] / S_[c].loc["S2", "import_dependence"] - 1) for c in C3], 1, True)
for k, lbl in (("output", "Output"), ("GDP", "GDP"), ("employment", "Employment")):
    kk = {"output": "d_output_vs_BAU_%", "GDP": "d_GDP_vs_BAU_%", "employment": "d_employment_vs_BAU_%"}[k]
    rows += line(f"{lbl} vs BAU (\\%)", "RES-E", [V.T8[c]["RES-E"][k][1] for c in C3], [S_[c].loc["S2", kk] for c in C3], 3, True)
for sc in ("P1", "P3", "P4"):
    pass
rows += line("$\\Delta$HPI, P3 (\\%)", "", [V.HPI[(c, "P3")] for c in C3], [D[c]["price"].loc["P3", "dHPI_%"] for c in C3], 2)
rows += line("$\\Delta$HPI, P4 (\\%)", "", [V.HPI[(c, "P4")] for c in C3], [D[c]["price"].loc["P4", "dHPI_%"] for c in C3], 2, True)
rows += line("Indirect share of $\\Delta$HPI, P3 (\\%)", "", [V.HPI_INDIRECT_SHARE_P3[c] for c in C3], [100 * D[c]["price"].loc["P3", "indirect_%"] / D[c]["price"].loc["P3", "dHPI_%"] for c in C3], 0)
rows += line("BAU electricity demand (USD m)", "", [V.T6_TOTAL[c][0] for c in C3], [T6[c]["S1"].sum() for c in C3], 0)
rows += line("RES-E+ uplift over BAU (\\%)", "", [V.T6_UPLIFT_PCT[c] for c in C3], [100 * NUM["rese_uplift"][c] for c in C3], 1)
write("tab_compare", rows + r"\bottomrule\end{tabular}\end{table}")

# summary pairs for the text
NUM["summ"] = {c: D[c]["summ"].round(5).to_dict("index") for c in C3}
NUM["em_bau"] = em_bau
NUM["split"] = SPLIT
json.dump(NUM, open(f"{OUT}/numbers.json", "w", encoding="utf8"), indent=1, default=float)
print("done")
print(json.dumps({k: NUM[k] for k in ("em_bau", "rese_uplift", "topsector")}, indent=1, default=float))
