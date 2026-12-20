import os as _os
W = _os.path.dirname(_os.path.abspath(__file__)).replace("\\", "/")
MODEL = _os.path.normpath(_os.path.join(W, "..")).replace("\\", "/")
import sys, json
sys.path.insert(0, W + "")
import pandas as pd
from build1 import N, snip, fig, OUT

C3 = ["EST", "LVA", "LTU"]
NM = {"EST": "Estonia", "LVA": "Latvia", "LTU": "Lithuania"}
SM = N["summ"]
RES = (__import__("os").environ.get("BALTIC_RESULTS") or W + "/res/scenario_results_gtap_full_balanced").replace("\\", "/")


def v(c, sc, k):
    return SM[c][sc][k]


def p1(x, d=1):
    s = f"{x:.{d}f}"
    return s.replace("-", "$-$")


def sg(x, d=1):
    s = f"{x:+.{d}f}"
    return s.replace("-", "$-$").replace("+", "$+$")


def pc(c, sc, k):
    return sg(v(c, sc, k), 2)


bg = {c: 100 * (v(c, "S1", "emissions_total") / v(c, "S0", "emissions_total") - 1) for c in C3}
eg = {c: 100 * (v(c, "S1", "emissions_electricity") / v(c, "S0", "emissions_electricity") - 1) for c in C3}
EL = {"EST": 46.0, "LVA": 42.7, "LTU": 55.3}
GEN = N["G"]                                   # generation shares (%) by group, scenario S1/S2/S3, country
if N.get("G_basis") != "generation":
    print("WARNING: the results were not produced with --necp_basis generation; the text of Section 6 describes the generation basis")


def gs(c, sc, g):
    return GEN[c][sc][g]


def imp_lab(c):
    x = v(c, "S2", "import_dependence_vs_BAU_%")
    return "falls" if x < -0.5 else ("rises" if x > 0.5 else "is essentially unchanged")


def imp_word(c):
    x = v(c, "S2", "import_dependence_vs_BAU_%")
    return "Improvement" if x < -0.5 else ("Deterioration" if x > 0.5 else "No material change")


_ELEC = {"CoalBL", "GasBL", "OilBL", "OtherBL", "NuclearBL", "HydroBL", "WindBL", "SolarP", "GasP", "HydroP", "OilP", "TnD", "GDT", "HEAT"}


def others(c, sign, n=3):
    """Non-electricity sectors whose output changes in RES-E with the given sign: (all, top n by size)."""
    d = {k: x for k, x in N[f"inter_{c}"]["S2"].items() if k not in _ELEC and x * sign > 0}
    return d, sorted(d.items(), key=lambda kv: -abs(kv[1]))[:n]


def gain_txt(c):
    d, top = others(c, +1)
    if not d:
        return "no other sector gains output"
    return (f"{len(d)} other sectors gain output, {sum(d.values()):.0f} million USD in total, the largest being "
            + ", ".join(f"{N['names'].get(k, k).lower()} ({sg(x, 0)})" for k, x in top))


_wind_art = max(N["tech_fuel_imp"][c].get("WindBL", 0.0) for c in C3) > 0.02     # wind carries imported fuels -> sales placeholder

# household expenditure on all electricity activities as % of household consumption (BAU), from diagnose_results.py ("total electricity exposure")
HH_EXPO = {"EST": 4.27, "LVA": 4.21, "LTU": 2.00}     # all activities of D35 (generation, T&D, gas/steam, heat)
_GENACT = {"CoalBL", "GasBL", "OilBL", "OtherBL", "NuclearBL", "HydroBL", "WindBL", "SolarP", "GasP", "HydroP", "OilP"}


def wavg_imp(c, sign):
    """Output-change-weighted import coefficient of the generating activities that lose (sign=-1) or gain (+1) output under RES-E."""
    d = {k: x for k, x in N[f"inter_{c}"]["S2"].items() if k in _GENACT and x * sign > 0}
    tot = sum(abs(x) for x in d.values())
    return sum(N["s_hat_tech"][c].get(k, 0.0) * abs(x) for k, x in d.items()) / tot if tot else float("nan")


# change in import dependence (%) under RES-E for the four BAU constructions of Table 27 (diag_lithuania.py)
_dl = pd.read_csv(W + "/diag_lithuania.csv")
BAUVAR = {c: (float(_dl[_dl.country == c]["dimport_dependence_S2_%"].min()), float(_dl[_dl.country == c]["dimport_dependence_S2_%"].max())) for c in C3}
_TH_IMP = {"EST": -15.3, "LVA": -2.9, "LTU": -47.2}          # thesis Table 12: change in import dependence, RES-E vs BAU (%)
SIGN_DIFF = [NM[c] for c in C3 if (v(c, "S2", "import_dependence_vs_BAU_%") > 0) != (_TH_IMP[c] > 0)]

# ------------------------------------------------------------------------------------------------ Results
R = r"\section{Results and discussion}" + "\n"

_dr = pd.read_csv(W + "/diag_reseplus.csv").set_index("country")
def _pct(a, b): return 100 * (a / b - 1)
_t = {c: _dr.loc[c] for c in C3}
RESEP = (
    "To test whether this is an artefact of the GTAP final demand, RES-E+ was re-run with the transfer sized on the thesis' Table~C3 (10, 15 and 20\\% of 385, 723 and 862 million USD, i.e. "
    + ", ".join(f"{_t[c]['transfer_M']:.0f}" for c in C3) + " million USD), which raises electricity demand by "
    + ", ".join(f"{_t[c]['uplift_%']:.1f}" for c in C3) + "\\% in Estonia, Latvia and Lithuania. "
    "Even then total emissions differ from RES-E by "
    + ", ".join(sg(_pct(_t[c]['S3_thesisC3_emissions_total'], _t[c]['S2_emissions_total']), 2) for c in C3)
    + "\\% and import dependence by "
    + ", ".join(sg(_pct(_t[c]['S3_thesisC3_import_dependence'], _t[c]['S2_import_dependence']), 2) for c in C3)
    + "\\% (GTAP-based transfer: "
    + ", ".join(sg(_pct(_t[c]['S3_GTAP_emissions_total'], _t[c]['S2_emissions_total']), 2) for c in C3)
    + "\\% and "
    + ", ".join(sg(_pct(_t[c]['S3_GTAP_import_dependence'], _t[c]['S2_import_dependence']), 2) for c in C3)
    + "\\%). The cause lies in how the sector is sized. The thesis splits the OECD sector D35 into electricity and gas, steam and air conditioning with production-value weights (Wolsky, 1984; Marriott, 2007; thesis Appendix~1), which give the gas, steam and air-conditioning sector 38.1, 45.1 and 53.9\\% of D35 in Estonia, Latvia and Lithuania, and its final demand is the same share of the D35 final demand. In the GTAP-based tables the sector is GTAP's gas manufacture and distribution only, 1.6, 0.2 and 0.3\\% of the D35 block (generating activities, T\\&D and GDT); the value of district heat is then contained in the generating activities, and the final demand left to move is 15, 0.2 and 2.5 million USD. Appendix~E re-sizes the sector with the thesis weights (model script \\texttt{gdt\\_resize.py}): RES-E+ then differs from RES-E in electricity demand but still only marginally in emissions and import dependence, as in the thesis. "
    "The thesis' own RES-E+ results also differ only marginally from RES-E in emissions and import dependence. The near-identity of those indicators therefore reflects the scenario design, a shift of demand towards generation that has no combustion emissions, whereas the size of the electricity-demand uplift (and so of the RES-E+ effect on output) depends on how gas, steam and air conditioning is sized. The diagnostic is reproduced by \\texttt{diag\\_reseplus.py} (Appendix~D).")
R += r"""This section reports the results of the revised implementation. Section~\ref{sec:base} describes the 2030 baseline and the scenario demand, Section~\ref{sec:macro} the economy-wide effects, and Sections~\ref{sec:env} and~\ref{sec:sec} the environmental and energy security dimensions of the trilemma. The energy equity dimension, which depends on the electricity price scenarios and their empirical sensitivity, is treated in Section~\ref{sec:price}. Section~\ref{sec:rel} tests the quantity results against reliability constraints, and Section~\ref{sec:synth} synthesises the three dimensions. Appendix~E compares every headline result with the thesis on which the baseline study was built.
"""
R += r"\subsection{Baseline conditions and electricity transition pathways}\label{sec:base}" + "\n"
R += (f"Electricity generation by technology under the 2030 baseline and the two renewable cases is reported in Table~\\ref{{tab:generation}} and Figure~\\ref{{fig:mix}}; the corresponding domestic electricity demand is in Table~\\ref{{tab:demand}}. "
      f"In the GTAP12-Power tables Estonia, Latvia and Lithuania have a 2030 domestic electricity demand of {N['T6']['EST']['S1']['wind']+N['T6']['EST']['S1']['solar']+N['T6']['EST']['S1']['hydro']+N['T6']['EST']['S1']['other']:.0f}, "
      f"{sum(N['T6']['LVA']['S1'].values()):.0f} and {sum(N['T6']['LTU']['S1'].values()):.0f} million USD, "
      f"which is the 2022 demand grown with the factors of Table~C1 (+{EL['EST']:.1f}\\%, +{EL['LVA']:.1f}\\% and +{EL['LTU']:.1f}\\%). "
      f"Conventional (``other'') generation supplies {gs('EST','S1','other'):.0f}\\% of baseline generation in Estonia, {gs('LTU','S1','other'):.0f}\\% in Lithuania and {gs('LVA','S1','other'):.0f}\\% in Latvia, where hydropower supplies {gs('LVA','S1','hydro'):.0f}\\%. "
      "The technology split of the disaggregated tables follows the GTAP-Power output of each activity; Table~\\ref{tab:outshare} in Appendix~E compares it with the JRC-IDEES generation shares used in the thesis.\n\n")
R += snip("tab_generation") + snip("tab_demand") + fig("fig_mix", "Share of electricity generation by technology: 2030 BAU, RES-E and RES-E+.", "fig:mix", "0.95")
R += (f"The RES-E column shows the size of the reallocation. Every buyer of electricity keeps its quantity and buys it at the NECP generation mix, so conventional generation falls from {gs('EST','S1','other'):.1f}, {gs('LVA','S1','other'):.1f} and {gs('LTU','S1','other'):.1f}\\% to {gs('EST','S2','other'):.1f}, {gs('LVA','S2','other'):.1f} and {gs('LTU','S2','other'):.1f}\\%, and wind rises to {gs('EST','S2','wind'):.1f}, {gs('LVA','S2','wind'):.1f} and {gs('LTU','S2','wind'):.1f}\\% of generation in Estonia, Latvia and Lithuania. "
      f"Total generation changes by {sg(100*N['G_total_change']['EST']['S2'])}\\%, {sg(100*N['G_total_change']['LVA']['S2'])}\\% and {sg(100*N['G_total_change']['LTU']['S2'])}\\%, because the technologies have different input requirements and the electricity used by the generators themselves is re-mixed as well. ")
if gs('LVA', 'S2', 'hydro') < 54.0:
    R += (f"Latvia is the exception to the NECP mix. Hydropower never expands, so it keeps its BAU share of {gs('LVA','S2','hydro'):.1f}\\% of generation, which is below the 54.7\\% of the JRC-IDEES statistics used in Table~4; renewable technologies then supply {100-gs('LVA','S2','other'):.1f}\\% of Latvian generation against the NECP requirement of at least 80\\%, and conventional generation is {gs('LVA','S2','other'):.1f}\\% instead of 20.0\\%. "
          "The Latvian RES-E scenario therefore understates the shift that the NECP implies.\n\n")
else:
    R += (f"Hydropower cannot expand, so its RES-E generation share is the smaller of its BAU share and its NECP share. In Latvia the BAU share in the GTAP-based table ({gs('LVA','S1','hydro'):.1f}\\%) is above the NECP share of 54.7\\%, so Latvian hydropower is capped at {gs('LVA','S2','hydro'):.1f}\\% and its output falls (Table~\\ref{{tab:inter_LVA}}), whereas Estonian hydropower keeps its BAU share and Lithuanian hydropower falls to the NECP value of 2\\%. "
          f"With this cap Latvian conventional generation is {gs('LVA','S2','other'):.1f}\\%, the NECP value of 20.0\\%. Latvia is the only country in which the 2022 table departs from the JRC-IDEES shares (hydropower {gs('LVA','S1','hydro'):.1f}\\% against 54.7\\%, conventional generation {gs('LVA','S1','other'):.1f}\\% against 40.1\\%; Table~\\ref{{tab:outshare}}). "
          "The RES-E+ generation shares of Table~4 are not imposed separately: RES-E+ adds the transferred demand to the RES-E mix, so its shares stay within half a point of those of RES-E and below the thesis values for Latvian wind (24.4\\%) and solar PV (9.6\\%).\n\n")
RQ = N["REQ"]
_gw = lambda c, g, sc: RQ[c][g][sc]
_tot = lambda c, sc: RQ[c]["total"][sc]
R += (r"\paragraph{Can the NECP generation be delivered?} Because output is endogenous and the NECP mix is imposed on generation, the model returns the output that each technology must produce to supply the 2030 demand. "
      r"Table~\ref{tab:required} converts it to energy with the 2022 unit value of each group (2022 output divided by the 2022 JRC-IDEES generation, real unit values held constant; the price model gives only relative prices) and compares it with the NECP volumes. "
      f"Under RES-E, Estonian wind must generate {_gw('EST','wind','S2'):,.0f} GWh, solar PV {_gw('EST','solar','S2'):,.0f} GWh and hydropower {_gw('EST','hydro','S2'):,.0f} GWh, against the NECP volumes of 8,655, 1,668 and 22 GWh: "
      f"wind is {100*_gw('EST','wind','S2')/8655:.0f}\\% and solar PV {100*_gw('EST','solar','S2')/1668:.0f}\\% of the stated volume. "
      f"Total generation of {_tot('EST','S2'):,.0f}, {_tot('LVA','S2'):,.0f} and {_tot('LTU','S2'):,.0f} GWh in Estonia, Latvia and Lithuania is {100*_tot('EST','S2')/N['CONS_2030_GWH']['EST']:.0f}\\%, {100*_tot('LVA','S2')/N['CONS_2030_GWH']['LVA']:.0f}\\% and {100*_tot('LTU','S2')/N['CONS_2030_GWH']['LTU']:.0f}\\% of projected national consumption; "
      "the difference is the net effect of exports, which the central case projects below their 2022 level, and of imports, which are held at their 2022 level. "
      "A generation requirement below the NECP volume means that the NECP wind and solar build-out exceeds what the projected demand and export path absorb at the stated mix; a requirement above it means that the NECP volumes would not cover the demand. "
      "The test is one of energy only: it does not check capacity, availability or the hourly balance (Section~8).\n\n")
R += snip("tab_required")
R += (f"\\emph{{The RES-E+ scenario is almost identical to RES-E in the revised tables.}} RES-E+ moves 10, 15 and 20\\% of final demand for gas, steam and air conditioning to renewable electricity. "
      f"In the thesis this raised total electricity demand by 5.5\\%, 13.2\\% and 20.3\\% because gas, steam and air-conditioning final demand was large (385, 723 and 862 million USD in Table~C3). "
      f"In the GTAP-based tables, final demand for GDT is small, so the same percentage reductions raise electricity demand by only {100*N['rese_uplift']['EST']:.2f}\\%, {100*N['rese_uplift']['LVA']:.3f}\\% and {100*N['rese_uplift']['LTU']:.2f}\\% (Table~\\ref{{tab:demand}}). "
      "RES-E+ therefore reproduces the thesis design but not its magnitude. "
      + RESEP + "\n\n")
R += snip("tab_bau")
R += (f"Table~\\ref{{tab:bau}} gives the macroeconomic reference values. Output grows by "
      f"{100*(v('EST','S1','output')/v('EST','S0','output')-1):.1f}\\%, {100*(v('LVA','S1','output')/v('LVA','S0','output')-1):.1f}\\% and {100*(v('LTU','S1','output')/v('LTU','S0','output')-1):.1f}\\% between 2022 and 2030 in Estonia, Latvia and Lithuania. "
      f"Lithuania is the largest of the three economies, with a 2030 output of about {v('LTU','S1','output')/1000:.0f} billion USD against {v('EST','S1','output')/1000:.0f} and {v('LVA','S1','output')/1000:.0f} billion USD in Estonia and Latvia. "
      "Estonia faces the largest transition, since conventional generation supplies most of its electricity; Latvia starts from a hydropower base that is kept in the RES-E mix; "
      "in Lithuania the transition adds wind and solar to a mix in which wind already supplies almost a third of demand.\n\n")

# ---------------- macro
R += r"\subsection{Economy-wide effects}\label{sec:macro}" + "\n" + r"\subsubsection{Macroeconomic effects}" + "\n"
_mx = max(abs(v(c, 'S2', k)) for c in C3 for k in ('d_output_vs_BAU_%', 'd_GDP_vs_BAU_%', 'd_employment_vs_BAU_%'))
R += (f"Table~\\ref{{tab:macro}} reports the changes in output, GDP and employment relative to the 2030 BAU baseline. Under RES-E output changes by {pc('EST','S2','d_output_vs_BAU_%')}\\%, {pc('LVA','S2','d_output_vs_BAU_%')}\\% and {pc('LTU','S2','d_output_vs_BAU_%')}\\%, GDP by {pc('EST','S2','d_GDP_vs_BAU_%')}\\%, {pc('LVA','S2','d_GDP_vs_BAU_%')}\\% and {pc('LTU','S2','d_GDP_vs_BAU_%')}\\%, and employment by {pc('EST','S2','d_employment_vs_BAU_%')}\\%, {pc('LVA','S2','d_employment_vs_BAU_%')}\\% and {pc('LTU','S2','d_employment_vs_BAU_%')}\\% in Estonia, Latvia and Lithuania; no effect exceeds {_mx:.2f}\\%. "
      "Every buyer keeps the quantity of electricity it buys, so the effects come from the technology mix alone: wind and solar PV replace coal, oil shale, gas and the thermal activities grouped as other generation, and the cost structures of the two groups differ. "
      "RES-E+ adds almost nothing because of the small electricity uplift described above.\n\n")
R += snip("tab_macro")
R += ("The thesis reported small gains in output and employment. The reason lies in the cost structures. In the thesis every generating technology had the intermediate-input share of the aggregated electricity sector, so moving demand between technologies changed output only through the composition of inputs. "
      "In the GTAP12-Power tables each technology has its own cost structure, and the output multiplier of the activities that gain generation differs from that of the activities that lose it, whereas the GDP effect depends on the value added per unit of output. "
      "A diagnostic of the final-demand channel that imposes the thesis' equal intermediate-input share on all technologies (\\texttt{diagnose\\_results.py}) gives a positive output effect in Estonia and Latvia and a small negative one in Lithuania, so the cost structure explains most of the difference with the thesis but not all of it; the GDP effect of the equal-share case is reported in Table~\\ref{tab:cases} (Appendix~F). ")
if _wind_art:
    R += (f"One caveat concerns the data. The imported inputs of the aggregate electricity column are shared over the technology columns by their electricity sales, so wind and solar PV carry imported fuels in the tables ({100*N['tech_fuel_imp']['EST']['WindBL']:.0f}, {100*N['tech_fuel_imp']['LVA']['WindBL']:.0f} and {100*N['tech_fuel_imp']['LTU']['WindBL']:.0f}\\% of wind output in Estonia, Latvia and Lithuania) which GTAP-Power does not show for them. "
          f"This lowers their value-added share (wind: {N['tech_va']['EST']['WindBL']:.2f}, {N['tech_va']['LVA']['WindBL']:.2f} and {N['tech_va']['LTU']['WindBL']:.2f}) and raises their import content, so the GDP and import results below are sensitive to it (Appendix~E). ")
R += ("The macroeconomic results should be read as small effects of the operating structure of the economy. "
      "\\emph{Investment is not modelled.} The scenarios replace the operation of conventional plants by the operation of wind and solar PV plants, but the model contains no demand for building the new capacity: final demand for construction, machinery and electrical equipment stays at its BAU level. "
      "Reaching the NECP mix requires such investment, which would raise output and GDP in the construction and equipment sectors, whereas the financing costs and the early retirement of conventional plants, which are also omitted, would lower them. "
      "The macroeconomic effects reported here are therefore the effect of changing the generation mix at a given capital stock and not a net assessment of the transition; the emissions and security results do not depend on this omission.\n\n")
R += r"\subsubsection{Inter-industry effects}" + "\n"
ie = {c: N[f"inter_{c}"]["S2"] for c in C3}
ng = {c: N[f"inter_neg_{c}"]["S2"] for c in C3}
def _loss_top(c, n=2):
    d = {k: x for k, x in N[f"inter_{c}"]["S2"].items() if k not in _ELEC and x < 0}
    return sorted(d.items(), key=lambda kv: kv[1])[:n]


R += (f"Tables~\\ref{{tab:inter_EST}}--\\ref{{tab:inter_LTU}} list the largest output gains and losses. Wind output changes by {sg(ie['EST']['WindBL'], 0)}, {sg(ie['LVA']['WindBL'], 0)} and {sg(ie['LTU']['WindBL'], 0)} million USD in Estonia, Latvia and Lithuania, and solar PV by {sg(ie['EST']['SolarP'], 0)}, {sg(ie['LVA']['SolarP'], 0)} and {sg(ie['LTU']['SolarP'], 0)} million USD. "
      + (("Outside the generating activities no sector gains output in any of the three countries. ") if not any(others(c, +1)[0] for c in C3) else
         f"Outside the generating activities, in Estonia {gain_txt('EST')}; in Latvia {gain_txt('LVA')}; and in Lithuania {gain_txt('LTU')}. ") +
      
      "The thesis found positive spillovers in wood products, trade and IT services; here any spillover depends on the domestic input content of the technologies that gain generation relative to those that lose it.\n\n")
_lt = {c: _loss_top(c) for c in C3}
R += (f"In Estonia the reallocation is the largest. Other (base-load) electricity changes by {sg(ng['EST']['OtherBL'], 0)} million USD, coal-fired generation by {sg(ng['EST']['CoalBL'], 0)} million USD and gas-fired generation by {sg(ng['EST']['GasBL'], 0)} million USD. "
      + ("The losses propagate to the domestic fossil chain: " + " and ".join(f"{N['names'].get(k, k).lower()} ({x:.0f} million USD)" for k, x in _lt['EST']) + " are the largest losses outside the generating activities. " if _lt['EST'] else "")
      + f"In Latvia other generation changes by {sg(ng['LVA']['OtherBL'], 0)} million USD, gas-fired base-load by {sg(ng['LVA']['GasBL'], 0)} and peak-load generation by {sg(ng['LVA']['GasP'], 0)}, and hydropower by {sg(ng['LVA']['HydroBL'], 0)} million USD, because hydropower never expands and is held at its BAU share while wind and solar replace the conventional activities. "
      f"In Lithuania other generation changes by {sg(ng['LTU']['OtherBL'], 0)} million USD, hydropower by {sg(ng['LTU']['HydroBL'], 0)}, and gas and oil peak generation by {sg(ng['LTU']['GasP'], 0)} and {sg(ng['LTU']['OilP'], 0)} million USD. "
      "The pattern is a substitution between generation technologies with little effect on the rest of the economy.\n\n")
for c in C3:
    R += snip(f"tab_inter_{c}")

# ---------------- environment
R += r"\subsection{Environmental sustainability results}\label{sec:env}" + "\n"
R += (f"Total emissions are the emissions induced by final demand (Eq.~4), decomposed into a direct component generated in the sector that supplies the final demand and an indirect component embodied in its supply chain. "
      f"Because the BAU scenario scales the 2022 economy to 2030 without changing the generation structure, it isolates the effect of growth, while RES-E and RES-E+ isolate the effect of reallocating electricity generation. The 2022 baseline emissions are {v('EST','S0','emissions_total'):.1f}, {v('LVA','S0','emissions_total'):.1f} and {v('LTU','S0','emissions_total'):.1f} Mt CO$_2$e in Estonia, Latvia and Lithuania.\n\n")
R += r"\subsubsection{Emissions under alternative electricity scenarios}" + "\n"
R += (f"Projected growth raises total emissions under BAU by {bg['EST']:.1f}\\% in Estonia, {bg['LVA']:.1f}\\% in Latvia and {bg['LTU']:.1f}\\% in Lithuania relative to 2022 (Figure~\\ref{{fig:emis}}). "
      f"The Estonian increase is the largest because domestic electricity consumption is projected to grow by {EL['EST']:.0f}\\% (Table~C1), much faster than the economy as a whole ({100*(v('EST','S1','output')/v('EST','S0','output')-1):.1f}\\%); Estonian electricity generation emits {v('EST','S1','emissions_electricity'):.1f} Mt in 2030 against {v('EST','S0','emissions_electricity'):.1f} Mt in 2022 (+{eg['EST']:.0f}\\%), a smaller rise than consumption because the central case projects exports below their 2022 level. "
      f"Under RES-E total emissions fall by {abs(v('EST','S2','d_emissions_total_vs_BAU_%')):.1f}\\% relative to BAU in Estonia, {abs(v('LVA','S2','d_emissions_total_vs_BAU_%')):.1f}\\% in Latvia and {abs(v('LTU','S2','d_emissions_total_vs_BAU_%')):.1f}\\% in Lithuania. "
      f"Estonian emissions under RES-E ({v('EST','S2','emissions_total'):.1f} Mt) are therefore {abs(100*(v('EST','S2','emissions_total')/v('EST','S0','emissions_total')-1)):.1f}\\% {'above' if v('EST','S2','emissions_total')>v('EST','S0','emissions_total') else 'below'} the 2022 level, "
      f"and Latvian and Lithuanian emissions are {abs(100*(v('LVA','S2','emissions_total')/v('LVA','S0','emissions_total')-1)):.1f}\\% {'above' if v('LVA','S2','emissions_total')>v('LVA','S0','emissions_total') else 'below'} and {abs(100*(v('LTU','S2','emissions_total')/v('LTU','S0','emissions_total')-1)):.1f}\\% {'above' if v('LTU','S2','emissions_total')>v('LTU','S0','emissions_total') else 'below'} their 2022 baselines. "
      f"The electricity transition equals {100*(v('EST','S1','emissions_total')-v('EST','S2','emissions_total'))/(v('EST','S1','emissions_total')-v('EST','S0','emissions_total')):.0f}\\%, {100*(v('LVA','S1','emissions_total')-v('LVA','S2','emissions_total'))/(v('LVA','S1','emissions_total')-v('LVA','S0','emissions_total')):.0f}\\% and {100*(v('LTU','S1','emissions_total')-v('LTU','S2','emissions_total'))/(v('LTU','S1','emissions_total')-v('LTU','S0','emissions_total')):.0f}\\% of the growth-driven increase in Estonia, Latvia and Lithuania. "
      "The thesis, which applied the NECP shares to final demand only, reported reductions of 15.6\\%, 0.7\\% and 0.7\\% relative to BAU. The reductions are larger here because the generation basis changes the technology mix of all electricity, including the electricity bought by industries, transmission and distribution and exports, so that all electricity-related emissions respond to the NECP mix and not only the part supplied to final demand. "
      f"RES-E+ changes total emissions by a further {sg(v('EST','S3','d_emissions_total_vs_BAU_%')-v('EST','S2','d_emissions_total_vs_BAU_%'),2)}, {sg(v('LVA','S3','d_emissions_total_vs_BAU_%')-v('LVA','S2','d_emissions_total_vs_BAU_%'),2)} and {sg(v('LTU','S3','d_emissions_total_vs_BAU_%')-v('LTU','S2','d_emissions_total_vs_BAU_%'),2)} percentage points.\n\n")
R += fig("fig_emissions", "Emissions under alternative electricity scenarios: (a) change in total emissions relative to BAU, (b) level of economy-wide emissions.", "fig:emis")
R += (f"Figure~\\ref{{fig:dir}} separates the direct and indirect components. In Estonia direct emissions fall from {v('EST','S1','emissions_direct_final_demand'):.1f} Mt under BAU to {v('EST','S2','emissions_direct_final_demand'):.1f} Mt under RES-E ({100*(v('EST','S2','emissions_direct_final_demand')/v('EST','S1','emissions_direct_final_demand')-1):.0f}\\%), "
      f"while indirect emissions change from {v('EST','S1','emissions_indirect'):.2f} to {v('EST','S2','emissions_indirect'):.2f} Mt. "
      f"In Latvia and Lithuania the direct component falls by {v('LVA','S1','emissions_direct_final_demand')-v('LVA','S2','emissions_direct_final_demand'):.2f} and {v('LTU','S1','emissions_direct_final_demand')-v('LTU','S2','emissions_direct_final_demand'):.2f} Mt and the indirect component by {v('LVA','S1','emissions_indirect')-v('LVA','S2','emissions_indirect'):.2f} and {v('LTU','S1','emissions_indirect')-v('LTU','S2','emissions_indirect'):.2f} Mt. "
      "The response is concentrated in the electricity sector because the transition changes only the technology mix of the electricity bought; the quantities of all other inputs are unchanged. "
      f"Lithuanian direct emissions ({v('LTU','S1','emissions_direct_final_demand'):.1f} Mt in BAU) are high because the OECD accounts attribute large emissions to land transport, much of which is supplied to final demand including exports.\n\n")
R += fig("fig_direct_indirect", "Total, direct and indirect emissions by scenario (Mt CO$_2$e).", "fig:dir")
R += r"\subsubsection{Sectoral composition of the emissions effects}" + "\n"
ts = N["top_sectors"]
R += ("Figure~\\ref{fig:secshare} shows the main sectoral contributors to BAU emissions. In Estonia the largest source is electricity generation, followed by agriculture, refined petroleum and land transport. "
      "In Latvia, agriculture, land transport and non-metallic minerals dominate, with electricity generation fourth; in Lithuania land transport, agriculture and refined petroleum dominate and electricity generation ranks fourth. "
      "This explains the divergence between the countries: in Estonia the activity targeted by the reallocation is also the largest emitter, whereas in Latvia and Lithuania the largest emitters are not affected by it.\n\n")
R += fig("fig_sector_share", "Main sectoral contributors to BAU 2030 emissions (\\% of total CO$_2$e emissions); electricity generation is the sum of the generating activities.", "fig:secshare")
R += (f"Figure~\\ref{{fig:secscen}} compares sectoral emissions under BAU, RES-E and RES-E+. Estonian electricity generation falls from {N['elec_em']['EST']['S1']:.1f} to {N['elec_em']['EST']['S2']:.1f} Mt, which is {100*(N['elec_em']['EST']['S1']-N['elec_em']['EST']['S2'])/(v('EST','S1','emissions_total')-v('EST','S2','emissions_total')):.0f}\\% of the national reduction, while the other large emitters change little. "
      f"In Latvia and Lithuania the electricity sector falls from {N['elec_em']['LVA']['S1']:.1f} to {N['elec_em']['LVA']['S2']:.1f} Mt and from {N['elec_em']['LTU']['S1']:.1f} to {N['elec_em']['LTU']['S2']:.1f} Mt, which is small relative to agriculture and transport. "
      "These results are in line with the evidence that energy efficiency and non-electricity sectors, rather than the power mix, drive most of the remaining decarbonisation in Latvia and Lithuania (Dolge \\& Blumberga, 2021; Mi\\v{s}kinis et al., 2021), and that the largest benefit of removing oil shale generation accrues in Estonia (Lu et al., 2021).\n\n")
R += (r"\begin{figure}[!htbp]\centering \includegraphics[width=0.92\textwidth]{fig_sector_scen_ELT}\\[4pt]\includegraphics[width=0.55\textwidth]{fig_sector_scen_LVA}"
      r"\caption{Sectoral emissions under BAU and the renewable electricity scenarios (Mt CO$_2$e); electricity generation is the sum of the generating activities. Estonia and Lithuania are drawn on the same vertical axis; Latvia, whose sectoral emissions are much smaller, is shown separately below on its own scale.}\label{fig:secscen}\end{figure}" + "\n")

# ---------------- security
R += r"\subsection{Energy security results}\label{sec:sec}" + "\n"
R += r"\subsubsection{Renewable electricity expansion and import dependence}" + "\n"
R += (f"Table~\\ref{{tab:imp}} reports the import dependence of domestic electricity supply (Eq.~5--6). The 2030 BAU ratios are {v('EST','S1','import_dependence'):.2f} for Estonia, {v('LVA','S1','import_dependence'):.2f} for Latvia and {v('LTU','S1','import_dependence'):.2f} for Lithuania, so the baseline ranking (Estonia lowest, Lithuania highest) is unchanged. "
      f"The renewable transition changes the ratio by {sg(v('EST','S2','import_dependence_vs_BAU_%'))}\\% in Estonia, {sg(v('LVA','S2','import_dependence_vs_BAU_%'))}\\% in Latvia and {sg(v('LTU','S2','import_dependence_vs_BAU_%'))}\\% in Lithuania under RES-E. "
      f"Import dependence therefore {imp_lab('EST')} in Estonia, {imp_lab('LVA')} in Latvia and {imp_lab('LTU')} in Lithuania.\n\n")
R += snip("tab_imp")
sh = N["s_hat_tech"]
R += ("The reason is the import content of the technologies, which the revised tables take from the GTAP-Power import values by activity. "
      f"In Estonia the activities that lose demand are the most import-intensive: imported intermediate inputs amount to {sh['EST']['CoalBL']:.2f} of output for coal-fired generation and {sh['EST']['GasBL']:.2f} for gas, against {sh['EST']['WindBL']:.2f} for wind and {sh['EST']['SolarP']:.2f} for solar PV, so the shift improves the ratio. "
      + (f"In Lithuania the activities that lose output (other generation, gas, oil and hydropower) have an output-weighted import coefficient of {wavg_imp('LTU', -1):.2f}, against {wavg_imp('LTU', +1):.2f} for the activities that gain (wind {sh['LTU']['WindBL']:.2f}, solar PV {sh['LTU']['SolarP']:.2f}), so that moving generation to wind and solar {'raises' if N['emb_tot']['LTU']['S2']>N['emb_tot']['LTU']['S1'] else 'lowers'} embodied imports from {N['emb_tot']['LTU']['S1']:.0f} to {N['emb_tot']['LTU']['S2']:.0f} million USD. ") +
      f"Latvia lies in between (wind {sh['LVA']['WindBL']:.2f}, other {sh['LVA']['OtherBL']:.2f}, gas {sh['LVA']['GasBL']:.2f}); gains from displaced gas generation are offset by imports embodied in new wind and solar capacity. "
      f"This matches the argument that renewable expansion does not remove import reliance because it replaces imported fuels by imported equipment and materials (Gueye et al., 2025). The Lithuanian reduction is {abs(v('LTU','S2','import_dependence_vs_BAU_%')):.0f}\\% against 47\\% in the thesis; Appendix~E explains that the thesis built technology imports from trade flows and partner generation mixes, which assigned much higher imports to the displaced conventional supply. "
      + (f"The import content of wind and solar PV in these tables is partly an allocation artefact: wind carries imported fuels equal to {100*N['tech_fuel_imp']['LTU']['WindBL']:.0f}\\% of its output in Lithuania, because the imported inputs of the aggregate electricity column are shared by electricity sales, so the Lithuanian and Latvian results overstate the import content of the new capacity.\n\n" if _wind_art else "\n\n"))
R += r"\subsubsection{Sensitivity analysis: adjusted import coefficients}" + "\n"
sr = {c: (SM[c]["S4_all"]["import_dependence"], SM[c]["S4_renewable"]["import_dependence"], SM[c]["S2"]["import_dependence"]) for c in C3}
def _conv(c):
    """Share (%) of the S4 reduction in import dependence that comes from the conventional electricity sectors (all minus renewable-only)."""
    return 100 * (1 - (sr[c][1] / sr[c][2] - 1) / (sr[c][0] / sr[c][2] - 1))


R += (f"Scenario S4 re-estimates the RES-E ratios after lowering the import coefficients of the electricity sectors by 40\\%, 27\\% and 50\\% (Table~C4; the Estonian value in the text and thesis is 40\\%, whereas Table~C4 prints 20\\%). "
      f"Table~\\ref{{tab:s4}} shows that the ratio falls by {abs(100*(sr['EST'][0]/sr['EST'][2]-1)):.1f}\\% in Estonia, {abs(100*(sr['LVA'][0]/sr['LVA'][2]-1)):.1f}\\% in Latvia and {abs(100*(sr['LTU'][0]/sr['LTU'][2]-1)):.1f}\\% in Lithuania when all electricity sectors are adjusted, and by {abs(100*(sr['EST'][1]/sr['EST'][2]-1)):.1f}\\%, {abs(100*(sr['LVA'][1]/sr['LVA'][2]-1)):.1f}\\% and {abs(100*(sr['LTU'][1]/sr['LTU'][2]-1)):.1f}\\% when only the renewable sectors are adjusted. "
      "The responses are much larger than in the thesis, because in the revised tables almost all embodied imports arise in the electricity activities themselves; the import content of the rest of the supply chain is small. "
      f"The conventional sectors account for {_conv('EST'):.0f}\\%, {_conv('LVA'):.0f}\\% and {_conv('LTU'):.0f}\\% of the reduction in Estonia, Latvia and Lithuania and the renewable sectors for the rest, so the renewable sectors dominate in Latvia and above all in Lithuania, where wind and solar carry the highest import coefficients. "
      "The sensitivity shows that the security result depends on the import coefficients of the electricity sectors much more than on the generation mix: with lower coefficients, all three countries record an import dependence below the BAU level.\n\n")
R += snip("tab_s4")
R += r"\subsubsection{Sources of embodied imports}" + "\n"
et = N["emb_top"]
R += ("Figure~\\ref{fig:emb} decomposes the embodied imports by supplying sector. Electricity generation itself accounts for "
      f"{et['EST_S2'][1][0]:.0f}\\%, {et['LVA_S2'][1][0]:.0f}\\% and {et['LTU_S2'][1][0]:.0f}\\% of the embodied imports under RES-E in Estonia, Latvia and Lithuania; transmission and distribution is second in Latvia ({et['LVA_S2'][1][1]:.0f}\\%) and Lithuania. "
      "Fuel suppliers contribute little because the generating activities themselves import the fuel and equipment. "
      "The indicator measures imports embodied in electricity supply chains rather than the net physical balance of trade or other dimensions of security such as supplier concentration, diversification and adequacy (Section~\\ref{sec:rel}); "
      "a country can lower the import content of its domestic electricity while importing more finished electricity \\citep{Putkonen2022}.\n\n")
R += fig("fig_embodied", "Top sectors contributing to embodied imports (\\% of total embodied imports), BAU and RES-E.", "fig:emb", "1.0")

# ------------------------------------------------------------------------------------------------ Prices
R += snip("sec_uncertainty")

P = r"\section{Electricity prices, household affordability and price sensitivity}\label{sec:price}" + "\n"
P += (r"This section reports the energy equity dimension. Section~\ref{sec:p1} presents the four tariff scenarios of the thesis (P1--P4) with the household price index, its direct and indirect components, the most affected sectors and the monetary burden. "
      r"Section~\ref{sec:p2} adds the empirical price sensitivity, which replaces the assumed tariff shocks with the dispersion of the projected 2030 electricity price, and Section~\ref{sec:p3} compares the monetary burden under the different tariff bases." + "\n")
P += r"\subsection{Tariff scenarios of the thesis}\label{sec:p1}" + "\n"
pr = N["price"]
P += (f"Figure~\\ref{{fig:hpi}} and Table~\\ref{{tab:hpi}} report the change in the household price index. The effects are modest in all countries: the combined pressure scenario P3 raises the cost of living by {pr['EST']['P3']['dHPI_%']:.2f}\\% in Estonia, {pr['LVA']['P3']['dHPI_%']:.2f}\\% in Latvia and {pr['LTU']['P3']['dHPI_%']:.2f}\\% in Lithuania. "
      f"P1 is slightly larger than P3 in Estonia ({pr['EST']['P1']['dHPI_%']:.2f}\\%), whereas in Latvia and Lithuania P3 is larger than P1 ({pr['LVA']['P1']['dHPI_%']:.2f}\\% and {pr['LTU']['P1']['dHPI_%']:.2f}\\%). "
      f"Under policy support (P4) the household price index changes by {sg(pr['EST']['P4']['dHPI_%'],2)}\\% in Estonia, {sg(pr['LVA']['P4']['dHPI_%'],2)}\\% in Latvia and {sg(pr['LTU']['P4']['dHPI_%'],2)}\\% in Lithuania; only in Lithuania does the reduction in renewable tariffs outweigh the remaining conventional pressure, whereas in the thesis it did so in Estonia as well ($-0.33$\\%). "
      "The technology weights of the GTAP-based tables differ from the four-group weights of the thesis, so the renewable tariff reductions of P4 no longer outweigh the conventional increase in Estonia and Latvia.\n\n")
P += fig("fig_hpi", "Household price index under the tariff scenarios ($\\Delta$HPI, \\%), direct and indirect components.", "fig:hpi") + snip("tab_hpi")
ind = {c: 100 * pr[c]["P3"]["indirect_%"] / pr[c]["P3"]["dHPI_%"] for c in C3}
P += (f"The indirect, supply-chain channel accounts for {ind['EST']:.0f}\\%, {ind['LVA']:.0f}\\% and {ind['LTU']:.0f}\\% of the total effect under P3 in Estonia, Latvia and Lithuania, against 73\\%, 83\\% and 88\\% in the thesis. "
      f"The direct channel is therefore larger than in the thesis in all three countries; household expenditure on the activities of the electricity and heat sector (generation, transmission and distribution, gas, steam and heat) is {HH_EXPO['EST']:.1f}\\%, {HH_EXPO['LVA']:.1f}\\% and {HH_EXPO['LTU']:.1f}\\% of household consumption in the GTAP-based tables. "
      "The indirect channel nevertheless accounts for most of the total effect in every country.\n\n")
tp = N["topsector"]
P += (f"Figure~\\ref{{fig:top}} shows the single sector whose price responds most, electricity generation activities excluded. Under P3 it is {tp['EST_P3'][0].lower()} in Estonia ({tp['EST_P3'][1]:.1f}\\%), {tp['LVA_P3'][0].lower()} in Latvia ({tp['LVA_P3'][1]:.1f}\\%) and {tp['LTU_P3'][0].lower()} in Lithuania ({tp['LTU_P3'][1]:.1f}\\%). "
      "In the thesis the corresponding sectors were wood products in Estonia (4.6\\%) and gas, steam and air conditioning in Latvia and Lithuania (9.4\\% and 6.2\\%), so the magnitudes are smaller here, and in Estonia and Latvia the sector is no longer the same, because district heat is a separate activity of its own in the revised tables and the gas, steam and air-conditioning sector is small. "
      "These sectors are electricity-intensive and transmit electricity costs to the household basket, and the response is larger in the sectors for which electricity is a large share of costs.\n\n")
P += fig("fig_topsector", "Most affected sector under the electricity price scenarios (price change, \\%; electricity generation activities excluded).", "fig:top")

P += r"\subsection{Monetary household burden and subsidy requirement}" + "\n"
mp = {c: pd.read_csv(f"{RES}/{c}_monetary_block_paper_inputs.csv", index_col=0) for c in C3}
P += (f"Using the weighted tariff shocks of Table~C6 and the thesis baseline tariffs, the renewable cost scenarios (P2, P3) add {mp['EST'].loc['P2','extra_EUR_per_hh']:.0f} to {mp['EST'].loc['P3','extra_EUR_per_hh']:.0f} EUR per household and year in Estonia, "
      f"{mp['LVA'].loc['P2','extra_EUR_per_hh']:.0f} to {mp['LVA'].loc['P3','extra_EUR_per_hh']:.0f} EUR in Latvia and {mp['LTU'].loc['P2','extra_EUR_per_hh']:.0f} to {mp['LTU'].loc['P3','extra_EUR_per_hh']:.0f} EUR in Lithuania (Table~\\ref{{tab:money}}, columns~(a)). "
      f"Fully compensating the households at risk of poverty would cost {mp['EST'].loc['P2','subsidy_EUR_m']:.1f}, {mp['LVA'].loc['P2','subsidy_EUR_m']:.1f} and {mp['LTU'].loc['P2','subsidy_EUR_m']:.1f} million EUR under P2 and {mp['EST'].loc['P3','subsidy_EUR_m']:.1f}, {mp['LVA'].loc['P3','subsidy_EUR_m']:.1f} and {mp['LTU'].loc['P3','subsidy_EUR_m']:.1f} million EUR under P3. "
      "These figures are computed from the direct effect only and are upper bounds for the targeted support, since they assume full compensation. "
      "Columns (a) reproduce the thesis for Estonia and Latvia. For Lithuania the printed weighted shocks of Table~C6 for P3 and P4 (11.83\\% and $-5.83$\\%) are inconsistent with the 4\\% conventional share of Table~4 (which implies 9.43\\% and $-8.23$\\%); the figures here use the values implied by Table~4. "
      "Estonian P1 and Lithuanian P1 are shown for completeness; the thesis reports subsidies only for P2--P4.\n\n")
P += snip("tab_money")
# policy comparison
kwh = {"EST": 3617.4, "LVA": 2061.9, "LTU": 3147.3}
hh = {c: mp[c].loc["P1", "households_at_risk"] for c in C3}
T0 = {"EST": 0.2746, "LVA": 0.2733, "LTU": 0.2544}
estmax = max(mp["EST"].loc[s, "tariff_EUR_kWh"] - T0["EST"] for s in ("P1", "P2", "P3"))
lvmax = max(mp["LVA"].loc[s, "extra_EUR_per_hh"] for s in ("P1", "P2", "P3", "P4")) / 12
lt = {s: mp["LTU"].loc[s, "tariff_EUR_kWh"] - 0.20 for s in ("P2", "P3", "P4")}
ltm = {s: lt[s] * kwh["LTU"] * hh["LTU"] / 1e6 for s in lt}
P += r"\subsection{Subsidy assessment}" + "\n"
P += ("The question is whether existing or recently used household support mechanisms would absorb the modelled burdens. As of early 2026 no general scheme is in force in Estonia or Latvia, so the most recent measures are used as benchmarks. "
      f"In Estonia the 2022--2023 compensation of up to 0.05 EUR/kWh exceeds the largest modelled tariff increase of {estmax:.3f} EUR/kWh, and the package of about 125 million EUR in that period exceeds the 9 to 12 million EUR needed under P2 and P3. "
      f"In Latvia the 2024--2025 tariff support cap of 2 to 6 EUR per month exceeds the largest modelled monthly burden of {lvmax:.2f} EUR. "
      f"In Lithuania the scenario tariffs exceed the proposed regulated tariff for vulnerable consumers (0.20 EUR/kWh) by {lt['P2']:.3f}, {lt['P3']:.3f} and {lt['P4']:.3f} EUR/kWh under P2, P3 and P4, so keeping the regulated tariff for all households at risk would cost about {ltm['P2']:.0f}, {ltm['P3']:.0f} and {ltm['P4']:.0f} million EUR per year. "
      "These figures assume full compensation of at-risk households and ignore the households above the poverty threshold that absorb the same price increases, so the aggregate welfare cost exceeds the subsidy figures.\n\n")

P += r"\subsection{Empirical price sensitivity}\label{sec:p2}" + "\n"
sd = N["sd"]
P += (f"The tariff scenarios assume shocks of 5--15\\% on technology tariffs. To see how large the price uncertainty is relative to those assumptions, the 2030 household electricity price is projected with an ARIMA model on Eurostat data and its dispersion estimated with a wild bootstrap (Appendix~D.2). "
      f"The model selects a driftless random walk in the log price in all three countries, so the projected 2030 mean is close to the latest observed level: {sd['EST']['mean']:.3f}, {sd['LVA']['mean']:.3f} and {sd['LTU']['mean']:.3f} EUR/kWh for Estonia, Latvia and Lithuania. "
      f"These means are below the trend values of the thesis (0.275, 0.273 and 0.254 EUR/kWh), which extrapolate the 2015--2021 upward drift. The bootstrap standard deviation is {sd['EST']['sd']:.3f}, {sd['LVA']['sd']:.3f} and {sd['LTU']['sd']:.3f} EUR/kWh, "
      f"i.e.\\ {sd['EST']['cv']:.0f}\\%, {sd['LVA']['cv']:.0f}\\% and {sd['LTU']['cv']:.0f}\\% of the mean, which is much larger than the conventional-tariff shocks of P1 (10--15\\%).\n\n")
P += (f"A price deviation of one standard deviation applied to all generating technologies raises the household price index by {sd['EST']['m']*sd['EST']['cv']:.1f}, {sd['LVA']['m']*sd['LVA']['cv']:.1f} and {sd['LTU']['m']*sd['LTU']['cv']:.1f}\\% (Table~\\ref{{tab:sd}}, Figure~\\ref{{fig:sd}}). "
      f"The multiplier $m$, the percentage-point change of the household price index per 100\\% change in the electricity price, is {100*sd['EST']['m']:.1f} in Estonia, {100*sd['LVA']['m']:.1f} in Latvia and {100*sd['LTU']['m']:.1f} in Lithuania. "
      f"It is lowest in Lithuania because household expenditure on electricity activities is lowest there ({HH_EXPO['LTU']:.1f}\\% of household consumption against {HH_EXPO['EST']:.1f}\\% and {HH_EXPO['LVA']:.1f}\\% in Estonia and Latvia); in Estonia and Latvia the price index responds about one and a half times as strongly. "
      f"The direct effect on household electricity expenditure is about {HH_EXPO['EST']/(100*sd['EST']['m']):.0f}\\%, {HH_EXPO['LVA']/(100*sd['LVA']['m']):.0f}\\% and {HH_EXPO['LTU']/(100*sd['LTU']['m']):.0f}\\% of the response, so most of it arrives through the prices of other goods and services. "
      f"A $+1\\hat\\sigma$ price implies an additional bill of about {sd['EST']['bill1']:.0f}, {sd['LVA']['bill1']:.0f} and {sd['LTU']['bill1']:.0f} EUR per household and year in Estonia, Latvia and Lithuania, so a single standard deviation of the projected price produces a larger bill than the whole renewable integration shock P2 ({mp['EST'].loc['P2','extra_EUR_per_hh']:.0f}, {mp['LVA'].loc['P2','extra_EUR_per_hh']:.0f} and {mp['LTU'].loc['P2','extra_EUR_per_hh']:.0f} EUR). "
      "The lower bands are not meaningful for the normal approximation: at $-3\\hat\\sigma$ the projected price becomes negative in Latvia and Lithuania; percentile bands of the bootstrap distribution should be used for the downside.\n\n")
P += snip("tab_sd") + fig("fig_sdbands", "Empirical price sensitivity: household price index (a) and household electricity bill (b) for deviations of $k$ standard deviations from the projected 2030 mean price.", "fig:sd")
P += r"\subsection{Monetary burden under alternative tariff bases}\label{sec:p3}" + "\n"
gwt = N["gw_th"]
P += (f"Columns~(b) of Table~\\ref{{tab:money}} replace the four-group weights of Table~4 by the generation weights of the recomputed output mix. The weighted shock under P1 is {gwt['EST']['dT_%']['P1']:.1f}\\% in Estonia, "
      f"{gwt['LVA']['dT_%']['P1']:.1f}\\% in Latvia and {gwt['LTU']['dT_%']['P1']:.1f}\\% in Lithuania, against 12.4\\%, 4.0\\% and 6.2\\% in Table~C6. "
      f"The two bases agree except in Latvia, where hydropower, which is never shocked, has a larger BAU weight in the GTAP-based table than in the thesis. Under RES-E the generation weights equal the NECP shares by construction (wind carries {100*N['gw']['EST']['WindBL']['P2']:.0f}\\% of Estonian generation output, the NECP share being {gs('EST','S2','wind'):.0f}\\%), so the shocks of P2--P4 reproduce Table~C6 and columns~(a) and~(b) differ only for P1 in Latvia. "
      "Columns~(c) apply the generation-weighted shocks to the own-projected 2030 tariff, which is lower than the thesis tariff in all three countries; "
      "the burden then falls by about 12 to 23\\% relative to columns~(b) in every scenario. "
      "Figure~\\ref{fig:money} shows that the choice of tariff basis moves the household burden by as much as the choice between scenarios, so the monetary results should be presented as a range.\n\n")
P += fig("fig_money", "Additional annual household electricity cost under three tariff bases: (a) Table~C6 shocks and thesis tariff, (b) generation-weighted shocks and thesis tariff, (c) generation-weighted shocks and own-projected tariff.", "fig:money")

# ------------------------------------------------------------------------------------------------ Reliability
rel = N["rel"]
RE = r"\section{Reliability sensitivities}\label{sec:rel}" + "\n"
RE += (r"The quantity scenarios assume that electricity supply meets demand in every hour. This section tests how far reliability constraints on the supply side could change the macroeconomic results. "
       r"Section~\ref{sec:r1} turns published capacity shortfalls into unserved energy and output losses, and Section~\ref{sec:r2} tests whether the capital stock is sufficient for the BAU growth that underlies all scenarios." + "\n")
RE += r"\subsection{Resource adequacy: capacity margin and loss of load}\label{sec:r1}" + "\n"
RE += (f"The reliability criteria are a capacity margin of 10\\% for Estonia and loss-of-load expectations of 3 and 8 hours per year for Latvia and Lithuania. "
       f"The capacity shortfalls come from the transmission system operators and ENTSO-E (Appendix~D.4): the baseline case uses Elering's 2030 market-only gap of {rel['EST']['baseline']['shortfall']:.0f} MW for Estonia, no shortfall for Latvia (ERAA LOLE is 0.3 h/yr in 2035, inside the 3 h standard) and 0.4 GW of remedial capacity for Lithuania; "
       f"the stress case uses the 2035 Estonian gap ({rel['EST']['stress']['shortfall']:.0f} MW), AST's deficit scenario for Latvia ({rel['LVA']['stress']['shortfall']:.0f} MW) and 0.8 GW for Lithuania with short HVDC outages; the severe case raises Lithuania to 2.6 GW (long HVDC outages). "
       f"With the loss-of-load hours of the standards, the expected unserved-energy share $\\epsilon$ is {100*rel['EST']['baseline']['eps']:.3f}\\%, {100*rel['LVA']['baseline']['eps']:.3f}\\% and {100*rel['LTU']['baseline']['eps']:.3f}\\% in the baseline and at most {100*rel['LVA']['stress']['eps']:.3f}\\% in Latvia and {100*rel['LTU']['severe']['eps']:.3f}\\% in Lithuania in the severe case (Table~\\ref{{tab:rel}}).\n\n")
RE += snip("tab_rel")
RE += (f"Mapped to output with the inoperability model, the baseline shortfall costs {rel['EST']['baseline']['loss_inop']:.1f} million USD in Estonia ({100*rel['EST']['baseline']['loss_inop']/rel['EST']['baseline']['out']:.4f}\\% of BAU output), nothing in Latvia and {rel['LTU']['baseline']['loss_inop']:.1f} million USD in Lithuania; "
       f"the stress case costs {rel['EST']['stress']['loss_inop']:.1f}, {rel['LVA']['stress']['loss_inop']:.1f} and {rel['LTU']['stress']['loss_inop']:.1f} million USD and the severe case {rel['LTU']['severe']['loss_inop']:.1f} million USD in Lithuania. "
       f"The corresponding GDP losses are about {rel['EST']['baseline']['gdp_loss']:.1f} million USD in Estonia (baseline) and {rel['LTU']['severe']['gdp_loss']:.1f} million USD in Lithuania (severe). "
       "The output losses are below 0.02\\% of output in every case, comparable to the small output effects of the renewable reallocation reported in Table~\\ref{tab:macro} and one to two orders of magnitude smaller than its GDP effects, so the quantity results do not depend on the adequacy assumption. "
       "The result follows from the small unserved-energy shares of published standards: $\\epsilon$ is proportional to the loss-of-load hours, so the loss scales linearly with the shortfall (Figure~\\ref{fig:adeq}). "
       f"A demand-side calculation that cuts electricity final demand by $\\epsilon$ gives smaller losses ({rel['EST']['baseline']['loss_dem']:.1f} million USD in Estonia), since it omits the loss that propagates through the supply chains of the electricity sectors. "
       "The sectors that bear the loss are the generating activities and transmission and distribution themselves, followed by fuel suppliers (Figure~\\ref{fig:adeqsec}).\n\n")
RE += fig("fig_adequacy", "Output loss from capacity inadequacy as a function of the capacity shortfall, for three loss-of-load hours; points are the baseline, stress and severe cases.", "fig:adeq")
RE += fig("fig_adequacy_sectors", "Sectors bearing the output loss in the stress case (inoperability model).", "fig:adeqsec", "1.0")
RE += (r"The adequacy module is deliberately simple: it is a single-region (copper-plate) assessment per country with shortfalls from published studies, and it excludes storage, line outages and cross-border network flows, which matter for the synchronised Baltic system. "
       r"The result should be read as an upper-level indication that reliability constraints at the published standards are macroeconomically small, not as a replacement for the system adequacy studies." + "\n\n")
RE += r"\subsection{Capital sufficiency}\label{sec:r2}" + "\n"
cp = N["cap"]
RE += (f"Capital is projected to 2030 with a perpetual-inventory model, which has the lowest rolling-origin error in all three countries (mean absolute percentage error {100*cp['EST']['mape']['PIM']:.1f}\\%, {100*cp['LVA']['mape']['PIM']:.1f}\\% and {100*cp['LTU']['mape']['PIM']:.1f}\\%). "
       f"The capital stock grows by {100*cp['EST']['k_annual']:.1f}\\%, {100*cp['LVA']['k_annual']:.1f}\\% and {100*cp['LTU']['k_annual']:.1f}\\% a year in Estonia, Latvia and Lithuania, while the BAU output growth implies {100*(cp['EST']['gY']**(1/8)-1):.1f}\\%, {100*(cp['LVA']['gY']**(1/8)-1):.1f}\\% and {100*(cp['LTU']['gY']**(1/8)-1):.1f}\\% a year. "
       f"Capital therefore grows faster than required in Estonia and Lithuania ($\\kappa=${cp['EST']['kappa']:.2f} and {cp['LTU']['kappa']:.2f} against $g_Y=${cp['EST']['gY']:.2f} and {cp['LTU']['gY']:.2f}) and the constraint does not bind. "
       f"In Latvia it does ($\\kappa=${cp['LVA']['kappa']:.2f}, $g_Y=${cp['LVA']['gY']:.2f}): with an output elasticity of capital of {cp['LVA']['alpha']:.2f}, 2030 output is {abs(cp['LVA']['d']):.2f}\\% below BAU in every sector (Table~\\ref{{tab:cap}}, Figure~\\ref{{fig:cap}}). "
       f"A shortfall of this size is about {abs(cp['LVA']['d'])/abs(v('LVA','S2','d_output_vs_BAU_%')):.0f} times the output effect of the Latvian RES-E scenario ({pc('LVA','S2','d_output_vs_BAU_%')}\\%), so the Latvian BAU baseline, and with it the scale of every scenario, is more sensitive to the capital assumption than to the electricity transition itself. "
       "The elasticity is estimated from the Penn World Table income shares and the sensitivity is one-sided: surplus capital does not raise output above BAU. "
       "Because the Penn World Table builds capital with a perpetual-inventory method, the advantage of the perpetual-inventory projection is partly by construction.\n\n")
RE += snip("tab_cap") + fig("fig_capital", "Capital-sufficiency sensitivity: change in 2030 output relative to BAU as a function of the capital growth factor $\\kappa$ for three values of the output elasticity of capital; points mark the projected $\\kappa$.", "fig:cap")

# ------------------------------------------------------------------------------------------------ Synthesis
SY = r"\section{Synthesis of the energy trilemma results}\label{sec:synth}" + "\n"
SY += (f"The revised results point in the same direction as the thesis on the structure of the trilemma but differ in magnitude" + (f" and, for energy security in {' and '.join(SIGN_DIFF)}, in sign. " if SIGN_DIFF else "; the signs of the energy security results agree with the thesis in all three countries. ") +
       "The transition leaves the scale of economic activity largely unchanged, so its effects are distributive: renewable generation expands while conventional generation and its fuel chains contract, and the rest of the economy gains little. "
       "Table~\\ref{tab:synth} summarises the three dimensions by country.\n\n")
SY += rf"""
\begin{{table}}[!htbp]\centering\small
\caption{{Summary of energy trilemma results by country (RES-E relative to BAU unless stated).}}\label{{tab:synth}}
\begin{{tabular}}{{@{{}}p{{1.9cm}}p{{3.3cm}}p{{3.5cm}}p{{3.3cm}}p{{2.7cm}}@{{}}}}\toprule
 & Environmental & Energy security & Affordability (P3) & Trilemma characteristic\\\midrule
Estonia & Largest reduction ({sg(v('EST','S2','d_emissions_total_vs_BAU_%'))}\%) & {imp_word('EST')} ({sg(v('EST','S2','import_dependence_vs_BAU_%'))}\%) & {pr['EST']['P3']['dHPI_%']:.2f}\% ($\Delta$HPI); highest per-household cost & Largest emissions response; affordability remains a constraint\\
Latvia & Small ({sg(v('LVA','S2','d_emissions_total_vs_BAU_%'))}\%) & {imp_word('LVA')} ({sg(v('LVA','S2','import_dependence_vs_BAU_%'))}\%); {sg(100*(sr['LVA'][0]/sr['LVA'][2]-1))}\% with lower import coefficients & {pr['LVA']['P3']['dHPI_%']:.2f}\%; lowest burden & Hydropower base; gas and imports remain the constraint\\
Lithuania & Small ({sg(v('LTU','S2','d_emissions_total_vs_BAU_%'))}\%) & {imp_word('LTU')} ({sg(v('LTU','S2','import_dependence_vs_BAU_%'))}\%); {sg(100*(sr['LTU'][0]/sr['LTU'][2]-1))}\% with lower import coefficients & {pr['LTU']['P3']['dHPI_%']:.2f}\%; largest fiscal cost & Security depends on the import content of wind and solar\\\bottomrule
\end{{tabular}}\end{{table}}
"""
SY += ("Environmental sustainability improves in all three countries, but only in Estonia is the effect large, because electricity generation is the main emitter there; in Latvia and Lithuania the largest emitters are agriculture and land transport, which a reallocation within electricity does not affect, "
       "and growth to 2030 outweighs the reduction. "
       f"Energy security improves in all three countries, most in Estonia ({sg(v('EST','S2','import_dependence_vs_BAU_%'))}\\%) and less in Latvia ({sg(v('LVA','S2','import_dependence_vs_BAU_%'))}\\%) and Lithuania ({sg(v('LTU','S2','import_dependence_vs_BAU_%'))}\\%); the size of the improvement depends on the import coefficients of the technologies, and lowering those of the new capacity (scenario S4) reduces import dependence further than the generation mix alone, by {abs(100*(sr['EST'][0]/sr['EST'][2]-1)):.0f}\\%, {abs(100*(sr['LVA'][0]/sr['LVA'][2]-1)):.0f}\\% and {abs(100*(sr['LTU'][0]/sr['LTU'][2]-1)):.0f}\\% relative to RES-E. "
       f"Affordability remains the constraint: the household price index rises by {pr['EST']['P3']['dHPI_%']:.1f}\\% in Estonia and {min(pr['LVA']['P3']['dHPI_%'],pr['LTU']['P3']['dHPI_%']):.1f}--{max(pr['LVA']['P3']['dHPI_%'],pr['LTU']['P3']['dHPI_%']):.1f}\\% in the other countries under combined pressure, mostly through the electricity-intensive sectors, and an empirical price dispersion of one standard deviation is worth more to households than the whole integration cost of renewables. "
       "The reliability sensitivities show that published adequacy shortfalls change output by less than 0.02\\%, while the capital stock constrains BAU growth only in Latvia. "
       "Two policy implications follow. Renewable electricity expansion is necessary but not sufficient: it addresses the emissions of Estonia but not those of Latvia and Lithuania, whose targets require measures in transport and agriculture. "
       "And affordability, together with the import content of the new generation capacity, are the main constraints on implementation; protecting households requires measures broader than tariff caps because most of the price effect reaches them through the general price level.\n")
