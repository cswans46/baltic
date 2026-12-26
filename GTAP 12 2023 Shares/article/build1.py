import os as _os
W = _os.path.dirname(_os.path.abspath(__file__)).replace("\\", "/")
MODEL = _os.path.normpath(_os.path.join(W, "..")).replace("\\", "/")
import sys, json
sys.path.insert(0, W + "")
from prose import prose, esc

OUT = W + "/paper"
N = json.load(open(f"{OUT}/numbers.json", encoding="utf8"))


def snip(name):
    return open(f"{OUT}/snip/{name}.tex", encoding="utf8").read()


PRE = r"""\documentclass[11pt]{article}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{lmodern}
\usepackage{textcomp}
\usepackage{amsmath,amsfonts,amssymb}
\usepackage{graphicx}
\usepackage{booktabs,longtable,array,multirow}
\usepackage{float}
\usepackage{xcolor}
\usepackage{url}
\usepackage[authoryear,round]{natbib}
\usepackage[font=small,labelfont=bf,labelsep=period]{caption}
\usepackage[a4paper,margin=2.5cm]{geometry}
\usepackage{setspace}
\usepackage[hidelinks]{hyperref}
\setstretch{1.08}
\setlength{\parindent}{1.2em}
\setlength{\parskip}{0.2em}
\renewcommand{\floatpagefraction}{0.8}
\newcommand{\COtwo}{CO$_2$}
\newcommand{\todo}[1]{\textcolor{red}{[#1]}}
\graphicspath{{fig/}}

\title{Renewable energy expansion in the Baltic States: An input-output analysis of the energy trilemma---energy security, equity, and environmental sustainability}
\author{Daria Mytnik\thanks{McGill University, Montr\'eal, Qu\'ebec, Canada.}
\and Carl Swanson\thanks{Environment and Climate Change Canada, Gatineau, Qu\'ebec, Canada.}
\and Kakali Mukhopadhyay\thanks{McGill University, Montr\'eal, Qu\'ebec, Canada.}}
\date{}

\begin{document}
\maketitle

\noindent\textbf{Note.} This file contains the article as revised: the thesis text (Introduction to Scenario Development, appendices A--C) with the revised Results, price, reliability and synthesis sections, an extended methodology with numbered equations (Section~\ref{sec:ext}), the Conclusion (thesis Chapter~6, revised), Appendix~D (scenario design and extensions) and Appendix~E (comparison with the thesis). The Abstract and the Introduction have been updated with the revised results. The severe adequacy cases for Estonia and Latvia are constructed assumptions.

\onehalfspacing
"""


def fig(name, cap, label, w="0.95"):
    if N.get("split", {}).get(name):      # panels with very different scales are not juxtaposed: one graph per country
        inc = "".join(rf"\includegraphics[width=0.62\textwidth]{{{name}_{c}}}\\[2pt]" for c in ("EST", "LVA", "LTU"))
        return (rf"\begin{{figure}}[!htbp]\centering {inc}"
                rf"\caption{{{cap} Each country is drawn on its own scale because the magnitudes differ too much to juxtapose.}}\label{{{label}}}\end{{figure}}" + "\n")
    return (rf"\begin{{figure}}[!htbp]\centering\includegraphics[width={w}\textwidth]{{{name}}}"
            rf"\caption{{{cap}}}\label{{{label}}}\end{{figure}}" + "\n")



# --------------------------------------------------------------------------------------------- Abstract (numbers from the results)
def _sg(x, d=1): return (f"{x:+.{d}f}").replace("-", "$-$").replace("+", "$+$")
_S = N["summ"]; _C = ["EST", "LVA", "LTU"]
def _rel(c, sc, k): return 100 * (_S[c][sc][k] / _S[c]["S1"][k] - 1)
_gdp = [_rel(c, "S2", "GDP") for c in _C]; _emp = [_rel(c, "S2", "employment") for c in _C]
_em = {c: _S[c]["S2"]["d_emissions_total_vs_BAU_%"] for c in _C}
_im = {c: _S[c]["S2"]["import_dependence_vs_BAU_%"] for c in _C}
_s4 = {c: _rel(c, "S4_all", "import_dependence") for c in _C}
_hp = {c: N["price"][c]["P3"]["dHPI_%"] for c in _C}
_rl = {c: 100 * N["rel"][c]["severe"]["loss_inop"] / N["rel"][c]["severe"]["out"] for c in _C}
_cf = {c: 100 * (1 - min(1, (N["cap"][c]["kappa"] / N["cap"][c]["gY"]) ** N["cap"][c]["alpha"])) for c in _C}
_sd = {c: 100 * N["sd"][c]["m"] * N["sd"][c]["sd"] / N["sd"][c]["mean"] for c in _C}
import rangeval as RV
_ALLIMP = [RV.M_IMP] + list(RV.M_IMP_EQ.values())
_NMC = {"EST": "Estonia", "LVA": "Latvia", "LTU": "Lithuania"}
def _rgt(c, mets, d=1, **k):
    t = RV.rtxt(c, mets, d, **k)
    return f" (range {t}\\%)" if t else ""
_g_all = [RV.lohi(c, RV.M_GDP) for c in _C]
_gdp_rng = (f" (range over the demand, export and structural cases {_sg(min(r[0] for r in _g_all), 2)}\\% to {_sg(max(r[1] for r in _g_all), 2)}\\%)" if all(_g_all) else "")
_eb = " and the builds of the 2022 table with and without the imported equipment of wind and solar" if RV.EB is not None else ""
_robust = [c for c in _C if RV.lohi(c, _ALLIMP) and RV.lohi(c, _ALLIMP)[1] < 0]
_nonrob = [_NMC[c] for c in _C if c not in _robust]
def _pr_rng(c):
    r = RV.price_range(c)
    return f" (range {r[0]:.2f} to {r[1]:.2f}\\%)" if r else ""
def _emr(c):
    t = RV.rtxt(c, RV.M_EMI, 1, sign=False, neg=True) if RV.OK else ""
    return f" (range {t}\\%)" if t else ""
if not RV.OK:
    _sec = "Energy security improves in all three countries, but unevenly"
elif not _nonrob:
    _sec = "Energy security improves in all three countries on the operating measure, and the sign survives every case and the imported-equipment sensitivities"
elif RV.HAVE_IMP:
    _sec = "Energy security improves on the operating measure in all three countries, but the sign is not robust in " + " and ".join(_nonrob) + " once the imported equipment of new wind and solar capacity is counted"
else:
    _sec = "Energy security improves in all three countries, but the sign is not robust across the sensitivity cases in " + " and ".join(_nonrob)
_eqtxt = ("The ranges cover the demand, export and structural cases and the annualised imported equipment (turbines and modules) of the new wind and solar capacity, which the operating indicator leaves out; "
          if RV.HAVE_IMP else "The ranges cover the demand, export and structural cases, and the tables include the annualised imported equipment (turbines and modules) of the new wind and solar capacity; "
          if _os.environ.get("BALTIC_KEY", "").startswith("gtapeq") else "The ranges cover the demand, export and structural cases; ")
_ABS = rf"""
\begin{{abstract}}
\noindent The European Union has accelerated the deployment of renewable energy to reduce greenhouse gas emissions and
dependence on imported fossil fuels. However, the effects of renewable electricity expansion may differ across
countries depending on their energy systems and economic structures. Although the Baltic States' energy transitions
have been widely studied, existing research generally examines the dimensions of the energy trilemma separately.
In particular, few studies capture how renewable electricity expansion simultaneously affects economy-wide emissions,
embodied import dependence, and the transmission of electricity costs to households through interconnected
production sectors. This study addresses this gap by applying an integrated input-output framework to examine
the energy trilemma implications of renewable electricity expansion in Estonia, Latvia, and Lithuania for
environmental sustainability, energy security, and household affordability.

We disaggregate the electricity sector in the 2022 OECD input-output table using
GTAP12-Power peak and base-load renewable and fossil electricity generating types and environmentally extend
the table using the OECD's air emission accounts (AEA). We then construct
renewable electricity transition scenarios aligned with the National Energy and Climate Plans of
the Baltic States. Disaggregating electricity into the 11 GTAP12-Power generation sectors and
keeping the split between peak and base-load generation enables
the estimation of economy-wide effects on emissions, import dependence,
household affordability, capacity adequacy, and macroeconomic indicators under a 2030 business-as-usual (BAU) baseline and
alternative renewable energy scenarios. Unlike the thesis on which the study builds, which applied the National Energy and Climate Plan (NECP) renewable shares to the final demand for electricity only, we apply them to generation, so that every buyer of electricity keeps its quantity but buys it at the NECP generation mix and the output shares of the generating activities equal the NECP shares. We assess capacity adequacy through
country-specific sensitivities benchmarked against published reliability criteria and
transmission system operator projections, applying Estonia's 10\% capacity-margin criterion and
considering Latvia's 3-hour and Lithuania's 8-hour annual loss-of-load expectation (LOLE) standards.

Our results indicate that renewable electricity expansion generates limited aggregate macroeconomic effects,
with GDP changes between {_sg(min(_gdp),2)}\% and {_sg(max(_gdp),2)}\% and employment changes of at most {max(abs(x) for x in _emp):.2f}\% under the RES-E scenario{_gdp_rng}.
Environmental benefits are greatest in Estonia, where economy-wide CO$_2$-equivalent emissions decline by {abs(_em['EST']):.1f}\%{_emr('EST')},
compared with {abs(_em['LVA']):.1f}\%{_emr('LVA')} in Latvia and {abs(_em['LTU']):.1f}\%{_emr('LTU')} in Lithuania, primarily reflecting the displacement of carbon-intensive oil shale generation.
{_sec}: embodied import dependence in domestic electricity supply changes by {_sg(_im['EST'])}\%{_rgt('EST', _ALLIMP, 1)} in Estonia, {_sg(_im['LVA'])}\%{_rgt('LVA', _ALLIMP, 1)} in Latvia and {_sg(_im['LTU'])}\%{_rgt('LTU', _ALLIMP, 1)} in Lithuania. {_eqtxt.replace('structural cases', 'structural cases' + _eb, 1)}the outcome depends on whether the imported inputs of wind and solar PV exceed those of the displaced conventional generation. If the import coefficients of the new capacity fall in line with observed trends,
import dependence declines by {abs(_s4['EST']):.0f}\% in Estonia, {abs(_s4['LVA']):.0f}\% in Latvia, and {abs(_s4['LTU']):.0f}\% in Lithuania relative to BAU. Affordability impacts remain relatively modest: under the combined electricity-price-pressure
scenario, household price indices increase by {_hp['LVA']:.2f}\%{_pr_rng('LVA')} in Latvia, {_hp['EST']:.2f}\%{_pr_rng('EST')} in Estonia, and {_hp['LTU']:.2f}\%{_pr_rng('LTU')} in Lithuania (the ranges cover the sensitivity cases and the 5th to 95th percentile of the 2030 price), although a deviation of one standard deviation of the projected 2030 electricity price would move them by {_sd['LTU']:.1f}--{_sd['LVA']:.1f}\%.
The reliability sensitivities show small output effects: with the severe capacity shortfalls, 2030 output falls by {_rl['LTU']:.3f}\% in Lithuania, {_rl['LVA']:.3f}\% in Latvia, and {_rl['EST']:.3f}\% in Estonia,
and a capital-stock constraint on baseline growth binds only in Latvia ({_cf['LVA']:.1f}\% of output).
Overall, our findings highlight the contribution of renewable electricity expansion to the energy trilemma
and to progress toward the UN Sustainable Development Goals, particularly SDG 7 (Affordable and Clean Energy),
SDG 9 (Industry, Innovation and Infrastructure), and SDG 13 (Climate Action). However, uneven
effects across countries and energy-trilemma dimensions underscore the need for complementary policies
to advance the Paris Agreement's climate objectives while safeguarding household affordability.
\end{{abstract}}
"""
PRE = PRE.replace(r"\onehalfspacing", _ABS + r"\onehalfspacing", 1)

# --------------------------------------------------------------------------------------------- 1 Introduction
INTRO = r"\section{Introduction}" + "\n"
INTRO += prose(2, 13) + "\n" + prose(14, 26) + "\n"
INTRO += (r"\begin{figure}[!htbp]\centering\includegraphics[width=0.8\textwidth]{fig1_partners}"
          r"\caption{Evolution of the shares of the EU's main partners in petroleum oils, coal, liquefied natural gas, and natural gas in gaseous state from the first quarter of 2021 onwards. Source: Eurostat (2025c).}\label{fig:partners}\end{figure}" + "\n")
INTRO += prose(30, 36) + "\n" + prose(37, 46) + "\n"
INTRO += (r"\begin{figure}[!htbp]\centering\includegraphics[width=0.85\textwidth]{fig_gen2022}"
          r"\caption{Electricity production mix of the Baltic States in 2022 by generating activity (share of GTAP12-Power output value). The thesis figure grouped the activities into wind, solar PV, hydropower and other (JRC-IDEES, Rozsai et al., 2025). Source: GTAP 12 Power Data Base (Chepeliev, 2023); Authors' calculations.}\label{fig:mix2022}\end{figure}" + "\n")
INTRO += prose(53, 60) + "\n"
INTRO += r"""\begin{table}[!htbp]\centering\small
\caption{NECP 2030 targets: renewable share of gross final energy consumption, and renewable share of electricity generation, for EE / LV / LT. Source: Republic of Estonia, 2025; Republic of Latvia, 2024; Republic of Lithuania, 2024.}\label{tab:necp}
\begin{tabular}{@{}lccc@{}}\toprule Indicator & Estonia & Latvia & Lithuania\\\midrule
Renewable share of gross final energy consumption, 2030 target (\%) & 65 & 61 & 55\\
Renewable share of gross final electricity consumption, 2030 target (\%) & 100 & $>$80 & 100\\\bottomrule
\end{tabular}\end{table}
"""
INTRO += prose(72, 77) + "\n" + prose(78, 86) + "\n" + prose(87, 91) + "\n"

# --------------------------------------------------------------------------------------------- 2 Literature

INTRO = INTRO.replace("is disaggregated into wind, solar PV, hydropower and conventional generation technologies.",
    "is disaggregated into the eleven peak- and base-load generating technologies of the GTAP12-Power data base, which are grouped into wind, solar PV, hydropower and conventional generation in the scenarios, and is environmentally extended with the OECD air emission accounts. "
    "The study extends the thesis on which it is built by adding technology-specific cost and import structures, an empirical electricity price forecast with bootstrap uncertainty bands, a capital-sufficiency test, and capacity-adequacy sensitivities benchmarked against published reliability criteria and transmission system operator projections. The main change in the scenarios is the basis of the NECP shock: the NECP mixes are shares of the electricity generated and are applied to generation (the output of the generating activities), whereas the thesis applied them to the final demand for electricity only (Section~\ref{sec:m_diff}).")
INTRO = INTRO.replace("The paper ends with the Conclusion and policy implications section.",
    "The Results and discussion section reports the macroeconomic, environmental, energy security, energy equity and reliability results and synthesises them. The paper ends with the Conclusion and policy implications section; the appendices document the data, the scenario code and the comparison with the thesis.")

LIT = r"\section{Literature Review}" + "\n" + prose(95, 98) + "\n" + prose(99, 176) + "\n" + prose(177, 191) + "\n" + prose(192, 204) + "\n"

# --------------------------------------------------------------------------------------------- 3 Methodology
METH = r"\section{Methodological framework}" + "\n"
METH += r"\subsection{The basic input-output model}" + "\n"
METH += prose(209, 211) + "\n" + r"\begin{align}a_{ij}=\frac{z_{ij}}{x_j}\end{align}" + "\n"
METH += prose(216, 216) + "\n" + r"\begin{align}\mathbf{x}=(\mathbf{I}-\mathbf{A})^{-1}\mathbf{y}\end{align}" + "\n"
_p2 = prose(218, 219) + "\n" + prose(221, 223) + "\n"
for _a, _c in (("The accounting equation x = Ax + y has the solution:", r"The accounting equation $\mathbf{x}=\mathbf{A}\mathbf{x}+\mathbf{y}$ has the solution:"),
               ("A = n $\\times$ n matrix", r"$\mathbf{A}$ = $n\times n$ matrix"), ("x = n $\\times$ 1 vector", r"$\mathbf{x}$ = $n\times 1$ vector"),
               ("y = n $\\times$ 1 vector", r"$\mathbf{y}$ = $n\times 1$ vector"), (" ; ", "; ")):
    _p2 = _p2.replace(_a, _c)
METH += _p2
METH += r"\subsection{Disaggregation of the electricity sector}" + "\n" + prose(227, 240) + "\n"
METH += r"\subsection{Energy trilemma and macroeconomic indicators}" + "\n" + r"\subsubsection{Environmental sustainability}" + "\n"
METH += prose(245, 248) + "\n" + r"\begin{align}E_k=E_{elec}\cdot\frac{x_k r_k}{\sum_k x_k r_k}\end{align}" + "\n"
METH += prose(253, 253) + "\n" + r"\begin{align}\mathbf{g}=\hat{\mathbf{e}}(\mathbf{I}-\mathbf{A})^{-1}\mathbf{y}\end{align}" + "\n"
METH += prose(255, 258).replace("; g = vector of emissions", r"; $\mathbf{g}$ = vector of emissions") + "\n" + prose(259, 260) + "\n"
METH += r"\subsubsection{Energy security}" + "\n" + prose(264, 268) + "\n"
METH += r"\begin{align}M_e=\mathbf{1}'\hat{\mathbf{s}}(\mathbf{I}-\mathbf{A}^{D})^{-1}\mathbf{y}^{e}_{dom}\label{eq:Me}\end{align}" + "\n" + prose(270, 270) + "\n"
METH += r"\begin{align}ID_e=\frac{M_e}{\mathbf{1}'\mathbf{y}^{e}_{dom}}\label{eq:IDe}\end{align}" + "\n"
METH += (r"where $M_e$ is the import content embodied in the domestic supply of electricity (a scalar, in the currency unit of the input--output tables); "
         r"$\mathbf{1}$ is the $n\times 1$ column vector of ones, so that its transpose $\mathbf{1}'=(1,1,\dots,1)$ is a $1\times n$ row vector and $\mathbf{1}'\mathbf{v}=\sum_j v_j$ adds up the elements of any $n\times 1$ vector $\mathbf{v}$ (it replaces the sum over sectors); "
         r"$\hat{\mathbf{s}}$ is the $n\times n$ diagonal matrix of import coefficients, $\hat s_{jj}=s_j=m_j/x_j$, where $m_j$ are the imported intermediate inputs of sector $j$ and $x_j$ its output, so that $\hat{\mathbf{s}}\mathbf{x}$ gives the imported inputs used by each sector; "
         r"$\mathbf{A}^{D}$ is the $n\times n$ matrix of domestic technical coefficients, $a^{D}_{ij}=z^{D}_{ij}/x_j$, built from domestic purchases only (imported inputs are excluded), so that $(\mathbf{I}-\mathbf{A}^{D})^{-1}$ is the domestic Leontief inverse; "
         r"$\mathbf{y}^{e}_{dom}$ is the $n\times 1$ vector of final demand for domestically produced electricity (households, government, investment and inventories, excluding exports), which is non-zero only for the electricity-generating activities and zero for all other sectors; and "
         r"$ID_e$ is the import dependence of electricity consumption, a dimensionless ratio. "
         r"Reading Eq.~\eqref{eq:Me} from the right: $(\mathbf{I}-\mathbf{A}^{D})^{-1}\mathbf{y}^{e}_{dom}$ is the domestic output that every sector must produce, directly and indirectly, to deliver the electricity demand; premultiplying by $\hat{\mathbf{s}}$ converts this output into the imported inputs it requires, sector by sector; and $\mathbf{1}'$ adds these over all sectors. "
         r"In Eq.~\eqref{eq:IDe} the same operator in the denominator, $\mathbf{1}'\mathbf{y}^{e}_{dom}=\sum_k y^{e}_{dom,k}$, is the total final demand for domestically produced electricity, so that $ID_e$ is the import content per unit of electricity delivered." + "\n")
METH += prose(279, 282) + "\n"
METH += r"\subsubsection{Energy equity}" + "\n" + prose(284, 286) + "\n" + r"\begin{align}\mathbf{p}=(\mathbf{I}-\mathbf{A}')^{-1}\mathbf{v}^{c}\end{align}" + "\n"
METH += prose(287, 288) + "\n" + r"\begin{align}HPI^{s}=\sum_i w_i p_i^{s},\qquad \Delta HPI^{s}=HPI^{s}-1\end{align}" + "\n"
METH += prose(290, 292).replace("where, p = vector of sectoral prices", r"where, $\mathbf{p}$ = vector of sectoral prices").replace("v$^{c}$", r"$\mathbf{v}^{c}$") + "\n" + prose(293, 302) + "\n"
METH += r"\subsubsection{Macroeconomic indicators}" + "\n" + prose(306, 309) + "\n"

from meth_ext import METH_EXT
METH += METH_EXT

# --------------------------------------------------------------------------------------------- 4 Data
DATA = r"\section{Data compilation and sources}" + "\n" + r"\subsection{Input-output tables}" + "\n" + prose(315, 320) + "\n"
DATA += r"\subsection{Energy sector disaggregation}" + "\n" + prose(324, 335) + "\n" + prose(336, 341) + "\n"
DATA += r"\subsection{Energy trilemma and macroeconomic data}" + "\n" + prose(345, 348) + "\n" + prose(349, 357) + "\n" + prose(358, 369) + "\n"
DATA += r"""
\begin{longtable}{@{}p{3.0cm}p{4.2cm}p{7.3cm}@{}}
\caption{Data sources}\label{tab:sources}\\\toprule
Component & Data & Source\\\midrule\endfirsthead
\toprule Component & Data & Source\\\midrule\endhead
Input-output tables & 2022 tables, 50 sectors, domestic and import matrices & OECD (2025b)\\
Energy sector disaggregation & Electricity and heat volumes by technology & Rozsai et al. (2025) -- JRC-IDEES-2023\\
 & Natural gas volumes & Statistics Estonia (2026a); Official Statistics Portal of Latvia (2026c); State Data Agency of Lithuania (2026b)\\
 & Energy prices for enterprises & Statistics Estonia (2026c); Official Statistics Portal of Latvia (2026a, 2026b, 2026d); State Data Agency of Lithuania (2026a, 2026e); Lithuanian National Energy Regulatory Council (2026)\\
 & Input structure, output and imports by technology & GTAP-Power (Aguiar et al., 2023; Chepeliev, 2023); revised analysis: GTAP12-Power\\
Environmental sustainability & Sectoral GHG emissions & OECD (2025a) -- Air Emissions Accounts\\
 & Electricity emissions & Rozsai et al. (2025) -- JRC-IDEES-2023\\
 & Relative life cycle emission intensities & UNECE (2022)\\
Energy security & Gas and electricity trade flows & IEA (2025b, 2025c)\\
 & Generation mix of trading partners & Rozsai et al. (2025) -- JRC-IDEES-2023; IEA (2025d)\\
Energy equity & Household energy consumption & Statistics Estonia (2026b); Official Statistics Portal of Latvia (2026c); State Data Agency of Lithuania (2026c)\\
 & Household energy prices & Eurostat (2025b, 2025d); Utilitas (2022); R\={\i}gas Siltums (2022); Lithuanian National Energy Regulatory Council (2026)\\
 & Population, household size, at risk of poverty rate & Statistics Estonia (n.d.-a, n.d.-b); Official Statistics Portal of Latvia (n.d.); State Data Agency of Lithuania (n.d.); Eurostat (2025a)\\
Macroeconomic & Employment by sector & OECD (2026) -- Trade in Employment\\
Scenarios & Sectoral growth, 2023--2030 & MarketLine (2026); International Monetary Fund (2025)\\
 & Electricity demand, 2030 & Ministry of Climate Estonia (2025); KPMG Baltics SIA (2024); Litgrid (2024)\\
 & Renewable targets and generation mix, 2030 & NECPs (Republic of Estonia, 2025; Republic of Latvia, 2024; Republic of Lithuania, 2024)\\
 & Gas and electricity import trends, 2022--2025 & IEA (2025b, 2025c)\\
Price sensitivity & Household electricity prices; HICP electricity index & Eurostat nrg\_pc\_204 (band DC) and prc\_hicp\_midx\\
Reliability sensitivities & Capital stock, GDP, depreciation & Penn World Table 11.0 (Feenstra et al., 2015)\\
 & Capacity shortfalls, LOLE & Elering (2025); AST (2025); Litgrid/Artelys; ENTSO-E ERAA\\\bottomrule
\end{longtable}
"""

# --------------------------------------------------------------------------------------------- 5 Scenarios
RESE_TXT = (r"Following the substitution approach of Kamidelivand et al. (2018), the RES-E scenario moves electricity generation from conventional to renewable technologies, primarily wind and solar PV, while the quantity of electricity that each user buys is unchanged. "
            r"The magnitude is set by the 2030 generation mix reported in the NECPs (Table C2 in Appendix C). Because these mixes describe where the electricity supplied in 2030 is generated, they are applied to generation: every buyer of electricity, that is industries, transmission and distribution, households and exports, keeps its quantity but buys it at the NECP mix, so that the output shares of the generating activities equal the NECP shares (Section~\ref{sec:m_disagg}, Eq.~\ref{eq:resE}). "
            r"The thesis applied the same shares to the final demand for electricity only, which leaves the electricity bought by industries and by transmission and distribution at the BAU supplier mix and therefore changes generation by much less than the NECPs imply; that variant is reported in Appendix~E. "
            r"As shown in Table 4, the share of conventional generation declines from 82.9\% to 12.5\% in Estonia and from 41.2\% to 4.0\% in Lithuania. Hydropower cannot expand: its RES-E share is the smaller of its BAU share and its NECP share, so Estonian hydropower keeps its BAU share, Latvian hydropower is capped at its NECP generation share of 54.7\% (its BAU share in the GTAP-based table is higher, Table~\ref{tab:outshare}), and Lithuanian hydropower declines to 2.0\%, in line with the NECP generation mix. "
            r"Latvia's NECP requires renewables to supply at least 80\% of generation; with hydropower capped at 54.7\%, the Latvian RES-E mix reproduces the NECP value of 20.0\% for conventional generation (Section~\ref{sec:base}). The RES-E+ shares of Table~4 are not imposed on generation: RES-E+ adds the transferred demand to the RES-E mix, so its generation shares stay close to those of RES-E. "
            r"The remaining conventional share, 12.5\% in Estonia and 4.0\% in Lithuania, comprises thermal generation, including biomass, biogas and waste, which count towards the renewable electricity targets. In Estonia, the NECP also foresees a need for 1,000 MW of controlled capacity until 2030 in order to ensure security of supply (Republic of Estonia, 2025). "
            r"The scenarios change only the operating structure of the economy: the model has no demand for the construction of the new capacity, so the investment needed to reach the NECP mix is not part of any macroeconomic effect reported below (Section~\ref{sec:base}).")
SCEN = r"\section{Scenario Development}" + "\n" + prose(435, 438) + "\n"
SCEN += r"""
\begin{table}[!htbp]\centering\small
\caption{Scenarios}\label{tab:scen}
\begin{tabular}{@{}p{3.6cm}p{6.6cm}p{4.2cm}@{}}\toprule
Scenario & Description & Indicators\\\midrule
S0: 2022 baseline & Observed 2022 economy & Emissions, import dependence\\
S1: 2030 BAU & 2022 sector output projected to 2030 with the growth factors of Table~C1 and re-balanced with RAS, with the 2022 generation structure & Reference for all indicators\\
S2: 2030 RES-E & Electricity generation reallocated from conventional to renewable technologies at the NECP generation mix, with every buyer's electricity quantity unchanged & Macroeconomic, emissions, import dependence\\
S3: 2030 RES-E+ & RES-E with part of the gas, steam and air conditioning demand transferred to renewable electricity & Macroeconomic, emissions, import dependence\\
S4: RES-E with adjusted import coefficients & RES-E with reduced import coefficients of the electricity sectors & Import dependence (sensitivity)\\
P0: Baseline & No price shock & Household cost of living\\
P1: Conventional tariff pressure & Increase in conventional electricity tariffs & Household cost of living\\
P2: Renewable integration cost & Increase in wind and solar PV tariffs & Household cost of living\\
P3: Combined pressure & P1 and P2 combined & Household cost of living\\
P4: Policy support & Decrease in wind and solar PV tariffs; conventional tariffs remain elevated & Household cost of living\\\bottomrule
\end{tabular}\end{table}
"""
SCEN += r"\subsection{The 2030 business as usual scenario}" + "\n" + prose(473, 483).replace("projecting the 2022 final demand to 2030 with cumulative sectoral growth factors", "projecting the 2022 sector output to 2030 with cumulative sectoral growth factors and re-balancing the technical coefficients with RAS (Section~\\ref{sec:m_disagg}); the thesis instead grew final demand with fixed coefficients, a construction reported in Appendix~E") + "\n"
SCEN += r"\subsection{Renewable electricity scenarios}" + "\n" + RESE_TXT + "\n" + prose(497, 505).replace("to 28.3 \\% in Latvia", "to 30.7 \\% in Latvia").replace("As a result, total electricity demand exceeds the BAU level by 5.5 \\% in Estonia, 13.2 \\% in Latvia and 20.3 \\% in Lithuania (Table 4).", "In the thesis, total electricity demand therefore exceeded the BAU level by 5.5 \\% in Estonia, 13.2 \\% in Latvia and 20.3 \\% in Lithuania (Table 4). In the GTAP12-Power tables the final demand for gas, steam and air conditioning is much smaller, so the same percentage reductions raise electricity demand by only " + ", ".join(f"{100*N['rese_uplift'][c]:.1f}" for c in _C) + " \\% in Estonia, Latvia and Lithuania (Section~\\ref{sec:base}).") + "\n" + prose(506, 510) + "\n"
SCEN += r"""
\begin{table}[!htbp]\centering\small
\caption{Thesis Table~4: domestic electricity demand by technology and scenario (share in \%).}\label{tab:necp_shares}
\begin{tabular}{@{}l rrr rrr rrr@{}}\toprule
 & \multicolumn{3}{c}{Estonia} & \multicolumn{3}{c}{Latvia} & \multicolumn{3}{c}{Lithuania}\\
\cmidrule(lr){2-4}\cmidrule(lr){5-7}\cmidrule(lr){8-10}
Technology & BAU & RES-E & RES-E+ & BAU & RES-E & RES-E+ & BAU & RES-E & RES-E+\\\midrule
Wind & 8.9 & 73.2 & 73.7 & 3.8 & 18.2 & 24.4 & 38.4 & 75.0 & 75.5\\
Solar PV & 7.9 & 14.1 & 14.2 & 1.5 & 7.2 & 9.6 & 8.7 & 19.0 & 19.1\\
Hydropower & 0.3 & 0.3 & 0.3 & 54.7 & 54.7 & 48.3 & 11.8 & 2.0 & 2.0\\
Other & 82.9 & 12.5 & 11.8 & 40.1 & 20.0 & 17.7 & 41.2 & 4.0 & 3.3\\\midrule
Total (million USD) & 700.3 & 700.3 & 738.8 & 823.5 & 823.5 & 931.9 & 851.3 & 851.3 & 1023.6\\\bottomrule
\end{tabular}\\[2pt]
\footnotesize Source: Thesis Table~4: shares of domestic electricity demand, 2022 OECD input-output tables and the NECPs. The revised analysis applies the RES-E shares to generation; Table~\ref{tab:generation} reports the generation recomputed on the GTAP12-Power tables and Table~\ref{tab:demand} the corresponding demand.
\end{table}
"""
SCEN += r"\subsection{Price scenarios}" + "\n" + prose(535, 545) + "\n"
SCEN += r"The next section presents the results and discussion of the study." + "\n"
