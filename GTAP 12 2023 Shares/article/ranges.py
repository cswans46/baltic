"""Ranges and sensitivity cases of the article: figures, tables and text snippets from the case runs (run_cases.py / collect_cases.py).

Reads   <BALTIC_CASES or BALTIC_RESULTS + "_cases">/{ranges.csv, cases_wide.csv, price_percentile_ranges.csv}
Writes  paper/fig/fig_ranges.png, fig_price_pct.png; paper/snip/tab_ranges.tex, tab_cases.tex, tab_pricepct.tex, sec_uncertainty.tex
If the case folder does not exist, placeholder snippets are written so that the article still builds.
"""
import os, sys
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

W = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
RES = (os.environ.get("BALTIC_RESULTS") or "").replace("\\", "/")
CASES = (os.environ.get("BALTIC_CASES") or (RES + "_cases")).replace("\\", "/")
FIG, SN = W + "/paper/fig", W + "/paper/snip"
os.makedirs(FIG, exist_ok=True); os.makedirs(SN, exist_ok=True)
C3 = ["EST", "LVA", "LTU"]; NM = {"EST": "Estonia", "LVA": "Latvia", "LTU": "Lithuania"}
COL = {"EST": "#1f5a8a", "LVA": "#b5483a", "LTU": "#3c8a5a"}
plt.rcParams.update({"font.family": "serif", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.alpha": .25, "grid.linewidth": .5, "axes.axisbelow": True})
KEY = ["BAU emissions vs 2022 (%)", "RES-E emissions vs BAU (%)", "RES-E import dependence vs BAU (%)", "RES-E GDP vs BAU (%)"]
CASEN = {"est": "Estimated exports (central)", "est_lo": "Exports, 10th percentile", "est_hi": "Exports, 90th percentile",
         "natfd": "Exports grow with national final demand", "ec": "Exports grow with EC exports of goods and services",
         "flat": "Exports kept at 2022", "thesis": "Thesis growth rates (demand and exports)",
         "demandbasis": "NECP mix on final demand only (thesis basis)", "thesiscost": "Equal intermediate shares (thesis Eq. 17--18)",
         "pricefixed": "Price model: imports at fixed price"}


def w(name, s): open(f"{SN}/{name}.tex", "w", encoding="utf8").write(s)


def sg(x, d=1): return "--" if pd.isna(x) else f"{x:+.{d}f}"


if not os.path.exists(CASES + "/ranges.csv"):
    msg = ("% case runs not found: run  run.bat scenarios <key> mixedsec  (it runs run_cases.py and collect_cases.py)\n")
    for n in ("tab_ranges", "tab_cases", "tab_pricepct"): w(n, msg)
    w("sec_uncertainty", r"\emph{The case runs were not available when this document was built; rerun the scenarios stage of the pipeline to fill this subsection.}" + "\n")
    print("ranges.py: no case folder", CASES, file=sys.stderr); sys.exit(0)

rg = pd.read_csv(CASES + "/ranges.csv").set_index(["country", "metric"])
cw = pd.read_csv(CASES + "/cases_wide.csv")
pp = pd.read_csv(CASES + "/price_percentile_ranges.csv") if os.path.exists(CASES + "/price_percentile_ranges.csv") else None
LAB = {KEY[0]: "BAU emissions vs 2022 (\\%)", KEY[1]: "RES-E vs BAU, emissions (\\%)",
       KEY[2]: "RES-E vs BAU, import dependence (\\%)", KEY[3]: "RES-E vs BAU, GDP (\\%)"}

# ---------------------------------------------------------------- figure: ranges
fig, ax = plt.subplots(1, 4, figsize=(11, 3.4))
for a, m in zip(ax, KEY):
    for i, c in enumerate(C3):
        r = rg.loc[(c, m)]
        y = i
        a.plot([r.struct_min, r.struct_max], [y + .22, y + .22], color=COL[c], lw=1, ls=":", alpha=.9)
        a.plot([r.demand_min, r.demand_max], [y, y], color=COL[c], lw=3, alpha=.35, solid_capstyle="butt")
        a.plot([r.export_lo, r.export_hi], [y, y], color=COL[c], lw=1.6)
        a.plot(r.central, y, "o", color=COL[c], ms=5)
    a.set_yticks(range(3)); a.set_yticklabels([NM[c] for c in C3] if m == KEY[0] else []); a.invert_yaxis()
    a.set_title(LAB[m].replace("\\%", "%"), fontsize=8.5)
    a.axvline(0, color="k", lw=.6)
from matplotlib.lines import Line2D
ax[0].legend(handles=[Line2D([], [], marker="o", color="k", lw=0, label="central (estimated exports)"),
                      Line2D([], [], color="k", lw=1.6, label="export forecast p10--p90"),
                      Line2D([], [], color="k", lw=3, alpha=.35, label="demand and export growth cases"),
                      Line2D([], [], color="k", lw=1, ls=":", label="structural alternatives")],
             fontsize=6.5, loc="lower left", bbox_to_anchor=(0, -.62), ncol=4, frameon=False)
fig.tight_layout(); fig.savefig(FIG + "/fig_ranges.png", dpi=300, bbox_inches="tight"); plt.close(fig)

# ---------------------------------------------------------------- figure: price percentiles
if pp is not None:
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.3))
    P = ["p05", "p10", "p25", "p50", "p75", "p90", "p95"]
    for i, c in enumerate(C3):
        d = pp[pp.country == c].set_index("percentile").loc[P]
        for a, col, yl in ((ax[0], "dHPI_%", "$\\Delta$HPI (%)"), (ax[1], "extra_EUR_per_hh", "additional bill (EUR per household and year)")):
            x = i
            a.fill_between([x - .3, x + .3], d.loc["p05", col], d.loc["p95", col], color=COL[c], alpha=.18, lw=0)
            a.fill_between([x - .3, x + .3], d.loc["p25", col], d.loc["p75", col], color=COL[c], alpha=.38, lw=0)
            a.plot([x - .3, x + .3], [d.loc["p50", col]] * 2, color=COL[c], lw=2)
            a.set_ylabel(yl); a.set_xticks(range(3)); a.set_xticklabels([NM[k] for k in C3]); a.axhline(0, color="k", lw=.6)
    ax[0].set_title("(a) Household price index", fontsize=9); ax[1].set_title("(b) Household bill", fontsize=9)
    from matplotlib.patches import Patch
    from matplotlib.lines import Line2D
    fig.tight_layout(rect=(0, .08, 1, 1))
    fig.legend(handles=[Patch(fc="#666", alpha=.18, label="5th-95th percentile"), Patch(fc="#666", alpha=.38, label="25th-75th percentile"), Line2D([], [], color="#666", lw=2, label="median")],
               loc="lower center", ncol=3, frameon=False, fontsize=8)
    fig.savefig(FIG + "/fig_price_pct.png", dpi=300, bbox_inches="tight"); plt.close(fig)

# ---------------------------------------------------------------- tables
def tab_ranges():
    s = [r"\begin{table}[!htbp]\centering\small",
         r"\caption{Central values and ranges. Export interval: 10th--90th percentile of the electricity export forecast; demand range: minimum and maximum over the demand and export growth cases (estimated exports, national final demand, EC exports, exports at 2022, thesis growth rates); structural: NECP mix on final demand only (thesis basis) instead of on generation, equal intermediate shares for all generating technologies (thesis Eq.~17--18), and the legacy price model with imported inputs at a fixed price.}\label{tab:ranges}",
         r"\begin{tabular}{@{}llrrrrr@{}}\toprule", r"Indicator & Country & Central & Export interval & Demand range & Structural range\\\midrule"]
    for m in KEY + ["BAU GDP growth (%)", "BAU emissions (Mt)", "RES-E+ emissions vs BAU (%)", "S4 import dependence vs RES-E (%)"]:
        lab = m.replace("%", "\\%") if m not in LAB else LAB[m]
        for j, c in enumerate(C3):
            if (c, m) not in rg.index: continue
            r = rg.loc[(c, m)]; d = 2 if "Mt" in m else 1
            s.append(f"{lab if j == 0 else ''} & {NM[c]} & {r.central:.{d}f} & [{r.export_lo:.{d}f}, {r.export_hi:.{d}f}] & [{r.demand_min:.{d}f}, {r.demand_max:.{d}f}] & [{r.struct_min:.{d}f}, {r.struct_max:.{d}f}]\\\\")
        s.append(r"\addlinespace")
    s += [r"\bottomrule\end{tabular}\end{table}"]
    return "\n".join(s) + "\n"


def tab_cases():
    cols = [c for c in CASEN if c in cw.columns]
    hdr = " & ".join(CASEN[c] for c in cols)
    s = [r"\begin{table}[!htbp]\centering\tiny", r"\caption{All sensitivity cases (formal comparison). Values as in Table~\ref{tab:ranges}; each column is a full re-run of the scenario model.}\label{tab:cases}",
         r"\setlength{\tabcolsep}{2pt}", r"\begin{tabular}{@{}ll" + "r" * len(cols) + r"@{}}\toprule", r"Indicator & Country & " + " & ".join(f"\\parbox[b]{{1.6cm}}{{\\centering {CASEN[c]}}}" for c in cols) + r"\\\midrule"]
    for m in KEY + ["BAU GDP growth (%)", "BAU import dependence", "Electricity export factor 2030/2022"]:
        sub = cw[cw.metric == m].set_index("country")
        if sub.empty: continue
        for j, c in enumerate(C3):
            if c not in sub.index: continue
            d = 3 if "dependence" in m and "vs" not in m or "factor" in m else 1
            s.append(f"{m.replace('%', chr(92) + '%') if j == 0 else ''} & {NM[c]} & " + " & ".join(f"{sub.loc[c, k]:.{d}f}" if pd.notna(sub.loc[c, k]) else "--" for k in cols) + r"\\")
        s.append(r"\addlinespace")
    s += [r"\bottomrule\end{tabular}\end{table}"]
    return "\n".join(s) + "\n"


w("tab_ranges", tab_ranges()); w("tab_cases", tab_cases())
if pp is not None:
    s = [r"\begin{table}[!htbp]\centering\small", r"\caption{Household electricity price in 2030: percentiles of the bootstrap distribution and the implied household price index and annual bill relative to the median-neutral baseline.}\label{tab:pricepct}",
         r"\begin{tabular}{@{}llrrrr@{}}\toprule", r"Country & Percentile & Price (EUR/kWh) & $\Delta$ vs mean (\%) & $\Delta$HPI (\%) & EUR per household\\\midrule"]
    for c in C3:
        for _, r in pp[pp.country == c].iterrows():
            s.append(f"{NM[c] if r.percentile == 'p05' else ''} & {r.percentile} & {r.price_EUR_kWh:.3f} & {sg(r['delta_%'])} & {sg(r['dHPI_%'], 2)} & {sg(r.extra_EUR_per_hh, 0)}\\\\")
        s.append(r"\addlinespace")
    w("tab_pricepct", "\n".join(s + [r"\bottomrule\end{tabular}\end{table}"]) + "\n")
else:
    w("tab_pricepct", "")


# ---------------------------------------------------------------- import-dependence sensitivity (operating vs imported equipment)
sys.path.insert(0, W)
import rangeval as RV
IMPV = [("Operating (table)", RV.M_IMP)] + list(RV.M_IMP_EQ.items())
HAVE_IMP = RV.OK and all((c, m) in RV.cw.index for c in C3 for _, m in IMPV)
if HAVE_IMP:
    fig, ax = plt.subplots(1, 3, figsize=(10.5, 3.0), sharex=True)
    for a, c in zip(ax, C3):
        for i, (lab, m) in enumerate(IMPV):
            v = RV.cw.loc[(c, m)].dropna()
            a.plot([v.min(), v.max()], [i, i], color=COL[c], lw=3, alpha=.35, solid_capstyle="butt")
            a.plot(v.get("est", np.nan), i, "o", color=COL[c], ms=5)
        a.set_yticks(range(len(IMPV))); a.set_yticklabels([l for l, _ in IMPV] if c == "EST" else []); a.invert_yaxis()
        a.axvline(0, color="k", lw=.6); a.set_title(NM[c], fontsize=9); a.set_xlabel("RES-E vs BAU, import dependence (%)")
    fig.tight_layout(); fig.savefig(FIG + "/fig_import_sens.png", dpi=300, bbox_inches="tight"); plt.close(fig)
    s_ = [r"\begin{table}[!htbp]\centering\small",
          r"\caption{Change in embodied import dependence of RES-E relative to BAU (\%): central estimate [minimum, maximum over the export, demand and structural cases]. The operating indicator counts imported inputs bought while the plant operates; the equipment cases add the annualised imported turbines and modules of wind and solar (low, central and high capex and import shares; central at cost values the output at its cost of supply).}\label{tab:importsens}",
          r"\begin{tabular}{@{}lrrrrr@{}}\toprule", r" & Operating & Equipment, low & Central & High & Central, at cost\\\midrule"]
    for c in C3:
        cells = []
        for lab, m in IMPV:
            v = RV.cw.loc[(c, m)].dropna()
            cells.append(f"{v.get('est', np.nan):+.1f} [{v.min():+.1f}, {v.max():+.1f}]")
        s_.append(NM[c] + " & " + " & ".join(x.replace("-", "$-$") for x in cells) + r"\\")
    s_ += [r"\bottomrule\end{tabular}\end{table}"]
    w("tab_importsens", "\n".join(s_) + "\n")
else:
    w("tab_importsens", "% equipment cases not in the case runs: rerun run.bat scenarios\n")

# ---------------------------------------------------------------- text
R = lambda c, m, k: rg.loc[(c, m)][k]
def span(m, lo, hi, d=1): return "; ".join(f"{NM[c]} {R(c,m,lo):.{d}f} to {R(c,m,hi):.{d}f}" for c in C3)
t = r"""\subsection{Uncertainty ranges and sensitivity to demand and export growth}\label{sec:ranges}
The central results rest on projections that are themselves uncertain, and a single scenario value can convey more precision than the data support. This subsection therefore reports ranges for every uncertain input that the study identified, in three groups. \emph{Forecast uncertainty}: the export projection (Appendix~D) is a distribution, and the model is run at its 10th and 90th percentiles; the 2030 electricity price is a bootstrap distribution, and its percentiles are carried through the price scenarios. \emph{Demand and export growth}: the estimated export path is replaced by exports that grow like national final electricity consumption (the sector growth file derived from the NECP projections), by exports that grow like EC exports of goods and services, by exports kept at their 2022 level, and by the thesis assumptions in which final demand and exports are grown at the sector growth factors of thesis Eq.~67--71 (this case keeps the generation basis, so that it isolates the growth assumption). \emph{Structural choices}: the NECP mix imposed on final demand only (the thesis basis) rather than on generation, equal intermediate input shares for all generating technologies as in thesis Eq.~17--18, and the treatment of imported inputs in the price model. Each case is a complete re-run of the scenario model; the formal comparison of all cases is in Appendix~F, and Table~\ref{tab:ranges} and Figure~\ref{fig:ranges} summarise the ranges.
"""
t += "\n" + r"\paragraph{Forecast uncertainty.} " + (
    f"Moving the electricity exports from the 10th to the 90th percentile of the forecast changes the baseline emissions growth to 2030 from {span(KEY[0], 'export_lo', 'export_hi')} percentage points of baseline emissions growth; the interval is widest in " + NM[max(C3, key=lambda c: R(c, KEY[0], 'export_hi') - R(c, KEY[0], 'export_lo'))] + ". "
    f"The RES-E effect relative to the baseline is much less sensitive: {span(KEY[1], 'export_lo', 'export_hi')} per cent, because exports enter the baseline and the scenario in the same way and the reallocation is proportional. "
    "The embodied import dependence of Eqs.~(5)--(6) is defined on domestic final demand, excluding exports, and therefore does not move with the export path at all (Table~\\ref{tab:ranges}). ")
t += (f"The price distribution is wide (Table~\\ref{{tab:pricepct}}, Figure~\\ref{{fig:pricepct}}); a price at the 5th and at the 95th percentile moves the household price index by " +
      "; ".join(f"{NM[c]} {pp[(pp.country==c)&(pp.percentile=='p05')]['dHPI_%'].iloc[0]:+.1f} and {pp[(pp.country==c)&(pp.percentile=='p95')]['dHPI_%'].iloc[0]:+.1f}\\%" for c in C3) +
      ", which is larger than the tariff shocks of scenarios P1--P4. Price uncertainty therefore dominates the equity results, as Section~\\ref{sec:p2} already showed for one standard deviation. " if pp is not None else "")
t += "\n" + r"\paragraph{Demand and export growth.} " + (
    f"Over the five demand and export cases, baseline emissions growth to 2030 ranges over {span(KEY[0], 'demand_min', 'demand_max')} per cent. "
    f"The case with the thesis growth rates does not use the sector electricity growth of the revised analysis; its results are in Appendix~F. "
    + (f"The RES-E effect on emissions varies far less across these cases ({span(KEY[1], 'demand_min', 'demand_max')} per cent), which shows that the sign and rough size of the transition effects do not depend on the demand assumption; the level of the baseline does. "
       if max(R(c, KEY[1], 'demand_max') - R(c, KEY[1], 'demand_min') for c in C3) < 5 else
       f"The RES-E effect on emissions varies by up to {max(R(c, KEY[1], 'demand_max') - R(c, KEY[1], 'demand_min') for c in C3):.1f} percentage points across these cases ({span(KEY[1], 'demand_min', 'demand_max')} per cent); the largest departure is the case with the thesis growth rates, which also restores the thesis baseline shares of Table~4 and so changes what the NECP mix displaces. The sign of the effect does not depend on the demand assumption. "))
t += "\n" + r"\paragraph{Structural choices.} " + (
    f"Imposing the NECP mix on final demand only (the thesis basis) instead of on generation gives a very different RES-E effect on emissions in Estonia ({span(KEY[1], 'struct_min', 'struct_max')} per cent); this choice is the largest single source of uncertainty in the quantity results and is the reason why both bases are reported (Appendix~D). " +
    (f"The equal-share cost structure moves the RES-E import dependence of Lithuania to {R('LTU', KEY[2], 'struct_max'):+.1f}\\% from {R('LTU', KEY[2], 'central'):+.1f}\\%, so the sign of the Lithuanian security result depends on the technology-specific import structure; the other cases are in Appendix~F."
     if R('LTU', KEY[2], 'struct_max') > 0 else "The equal-share cost structure is reported with the other cases in Appendix~F."))
t += "\n" + r"\paragraph{Reading the ranges.} The intervals combine statistical uncertainty (the forecast percentiles) with scenario choices (the growth cases and structural alternatives), which are not probabilistic; they are therefore shown separately and not summed. The thesis case differs from the central case in the growth of electricity (the thesis grows the generating technologies by a plan-based factor) and in the Table~4 baseline shares." + "\n"
t += r"\input{snipplaceholder}"  # replaced below
t = t.replace(r"\input{snipplaceholder}", "")
t += (r"\begin{figure}[!htbp]\centering\includegraphics[width=\textwidth]{fig_ranges}\caption{Central results and ranges: dot, central case; thin line, 10th--90th percentile of the export forecast; thick pale line, demand and export growth cases; dotted line, structural alternatives.}\label{fig:ranges}\end{figure}" "\n")
if pp is not None:
    t += (r"\begin{figure}[!htbp]\centering\includegraphics[width=0.9\textwidth]{fig_price_pct}\caption{Household price index and bill implied by percentiles of the 2030 electricity price distribution.}\label{fig:pricepct}\end{figure}" "\n")
if HAVE_IMP:
    t += (r"\paragraph{Import dependence: operating and lifecycle.} " +
          f"Table~\\ref{{tab:importsens}} and Figure~\\ref{{fig:importsens}} separate two sources of uncertainty in the security result. The operating indicator ranges over the demand, export and structural cases by at most "
          f"{max(np.ptp(RV.cw.loc[(c, RV.M_IMP)].dropna().values) for c in C3):.1f} percentage points, whereas counting the imported equipment of the new wind and solar capacity moves the central estimate by "
          + "; ".join(f"{NM[c]} {RV.cw.loc[(c, RV.M_IMP_EQ['Central'])].get('est', np.nan) - RV.cw.loc[(c, RV.M_IMP)].get('est', np.nan):+.1f}" for c in C3) +
          " percentage points. " + ("The choice of what counts as an import (operation only, or operation plus equipment) therefore matters more than the demand and export assumptions. "
          if max(abs(RV.cw.loc[(c, RV.M_IMP_EQ['Central'])].get('est', np.nan) - RV.cw.loc[(c, RV.M_IMP)].get('est', np.nan)) for c in C3) > max(np.ptp(RV.cw.loc[(c, RV.M_IMP)].dropna().values) for c in C3)
          else "The demand and export assumptions move the operating result by as much as the equipment does. ") +
          
          "The equipment cases rest on assumed import shares of capex (Appendix~E), so the lifecycle range is a sensitivity and not an estimate.\n")
    t += (r"\begin{figure}[!htbp]\centering\includegraphics[width=\textwidth]{fig_import_sens}\caption{Change in import dependence of RES-E relative to BAU: operating indicator and with the annualised imported equipment of new wind and solar capacity. Dot, central case; bar, minimum to maximum over the export, demand and structural cases.}\label{fig:importsens}\end{figure}" "\n")
    t += open(f"{SN}/tab_importsens.tex", encoding="utf8").read()
t += open(f"{SN}/tab_ranges.tex", encoding="utf8").read() + open(f"{SN}/tab_pricepct.tex", encoding="utf8").read()
w("sec_uncertainty", t)
print("ranges.py: wrote", FIG, SN)
