import os as _os
W = _os.path.dirname(_os.path.abspath(__file__)).replace("\\", "/")
MODEL = _os.path.normpath(_os.path.join(W, "..")).replace("\\", "/")
import sys, re, json, unicodedata
sys.path.insert(0, W + "")
from build1 import *
from build2 import *
from build2 import _wind_art
from prose import esc
from concl import CONCL

art = open(W + "/art.txt", encoding="utf8").read().split("\n")
L = lambda a, b: art[a - 1:b]
NUM = re.compile(r"^[-+−–$]?[\d.,]+%?$|^[-–]$")

# ------------------------------------------------------------------ appendix A-C tables
def cells(line):
    return [c.strip() for c in re.split(r"\s{2,}", line.strip()) if c.strip()]

def mk_table(tid, cap, rows, ncol, note, widths=None, fs="\\scriptsize"):
    spec = "@{}" + ("p{%s}" % widths[0] if widths else "l") + ("r" * (ncol - 1) if not widths else "".join("p{%s}" % w for w in widths[1:])) + "@{}"
    rb = ncol >= 5 and not widths
    out = f"\\begin{{table}}[!htbp]\\centering{fs}\n\\caption*{{Table {tid}. {esc(cap)}}}\n" + ("\\resizebox{\\textwidth}{!}{" if rb else "") + f"\\begin{{tabular}}{{{spec}}}\\toprule\n"
    for i, r in enumerate(rows):
        r = list(r) + [""] * (ncol - len(r))
        out += " & ".join(esc(x) for x in r[:ncol]) + r"\\" + ("\\midrule" if i == 0 else "") + "\n"
    out += "\\bottomrule\\end{tabular}" + ("}" if rb else "") + "\n"
    if note:
        out += "\\\\[2pt]\\parbox{0.97\\textwidth}{\\footnotesize " + esc(note) + "}\n"
    return out + "\\end{table}\n"

def block(tid):
    """lines of the table whose title line is 'Table <tid>' in appendix range"""
    for i in range(549, 927):
        if art[i].strip() == f"Table {tid}":
            j = i + 1
            while art[j].strip() == "": j += 1
            cap = art[j].strip(); j += 1
            body = []
            while j < 927 and not re.match(r"^\s*(Table [A-C]\d|Appendix [A-C]\.)", art[j]):
                body.append(art[j]); j += 1
            return cap, body
    raise KeyError(tid)

def split_notes(body):
    rows, notes = [], []
    mode = "r"
    for l in body:
        s = l.strip()
        if not s: continue
        if s.startswith(("Note:", "Source:")): mode = "n"
        if mode == "n": notes.append(s)
        else: rows.append(l)
    return rows, " ".join(notes)

def generic(tid, ncol, widths=None, merge=None, fix=None, fs="\\scriptsize"):
    cap, body = block(tid)
    rows, note = split_notes(body)
    out = []
    for l in rows:
        c = cells(l)
        if not c: continue
        if len(c) < ncol and out and (merge is None or merge(c, out)):
            # continuation: append to last row's first non-numeric cell
            k = 0 if not NUM.match(c[0]) and len(c)==1 else None
            if k is None:
                out.append(c)
            else:
                for idx in range(len(out[-1]) - 1, -1, -1):
                    if out[-1][idx] and not NUM.match(out[-1][idx].replace(" GWh","")):
                        out[-1][idx] += " " + c[0]; break
            continue
        out.append(c)
    if fix: out = fix(out)
    return mk_table(tid, cap, out, ncol, note, widths, fs)

# Table A1: five cols layout: country, subsector, volume, price, value, share
def a1():
    cap, body = block("A1"); rows, note = split_notes(body)
    out = []; cur = ""
    for l in rows:
        c = cells(l)
        if c[0] in ("Country",): out.append(["Country", "Subsector", "Volume", "Average price", "Value (M€)", "Share (%)"]); continue
        if len(c) == 6: cur = c[0]; out.append(c)
        elif len(c) == 5: out.append([""] + c)
        elif len(c) == 3: out.append(["", c[0], "", "", c[1], c[2]])
    return mk_table("A1", cap, out, 6, note, None, "\\small")
def a2():
    cap, body = block("A2"); rows, note = split_notes(body)
    out = [cells(l) for l in rows]
    return mk_table("A2", cap, out, 7, note, None, "\\small")
def b1():
    cap, body = block("B1"); rows, note = split_notes(body)
    out = []
    for l in rows:
        c = cells(l)
        if c[0].startswith("Sector"): 
            if out: continue
            out.append(["Sector", "Estonia", "Share (%)", "Latvia", "Share (%)", "Lithuania", "Share (%)"]); continue
        if len(c) == 1: out.append([c[0]] + [""] * 6); continue
        out.append(c)
    return mk_table("B1", cap, out, 7, note, None, "\\small")
def b2():
    cap, body = block("B2"); rows, note = split_notes(body)
    out = [["Country", "Carrier", "Imports", "Exports", "Price", "Imports (M€)", "Share (%)", "Exports (M€)", "Share (%)"]]
    for l in rows[2:]:
        c = cells(l)
        if c == ["GWh"]: out[-1][2] += " GWh"; continue
        if len(c) == 8: c = [""] + c
        if len(c) == 9: out.append(c)
    return mk_table("B2", cap + " (imports and exports in GWh or TJ)", out, 9, note, None, "\\scriptsize")
def b3():
    cap, body = block("B3"); rows, note = split_notes(body)
    out = [["Country", "Partner (import share, %)", "Wind", "Solar PV", "Hydropower", "Other"]]
    for l in rows[1:]:
        c = cells(l)
        if len(c) == 5: c = [""] + c
        out.append(c)
    return mk_table("B3", cap, out, 6, note, None, "\\small")
def b4():
    cap, body = block("B4"); rows, note = split_notes(body)
    out = []
    for l in rows:
        c = cells(l)
        if len(c) == 5: c = [""] + c
        out.append(c)
    return mk_table("B4", cap, out, 6, note, None, "\\small")
def b5():
    cap, body = block("B5"); rows, note = split_notes(body)
    out = [cells(l) for l in rows]
    return mk_table("B5", cap, out, 4, note, None, "\\small")

def c1():
    cap, body = block("C1"); rows, note = split_notes(body)
    G = [("Agriculture and hunting; Forestry and logging; Fishing and aquaculture",(1.253,0.959,1.101)),
     ("Mining and quarrying (coal and lignite; crude petroleum and natural gas; metal ores; other; support services)",(0.893,1.104,1.126)),
     ("Manufacturing (food, textiles, wood, paper, coke and refined petroleum, chemicals, pharmaceuticals, rubber and plastic, non-metallic minerals, basic metals, fabricated metal, computer and electronic, electrical equipment, machinery, motor vehicles, ships, other transport equipment, manufacturing nec)",(0.979,1.060,1.213)),
     ("Gas, steam and air conditioning supply",(0.979,1.104,1.126)),
     ("Electricity: wind; solar PV; hydro; other",(1.460,1.427,1.553)),
     ("Water supply; sewerage, waste management and remediation",(0.979,1.104,1.126)),
     ("Construction",(0.895,1.200,1.416)),
     ("Wholesale and retail trade; Accommodation and food service activities",(1.209,1.178,1.111)),
     ("Transport (land, water, air, warehousing, postal and courier); Publishing, audiovisual and broadcasting; Telecommunications",(0.996,1.033,1.276)),
     ("IT and other information services; Financial and insurance; Real estate; Professional, scientific and technical; Administrative and support services",(1.113,1.130,1.200)),
     ("Public administration and defence; Education; Human health and social work; Arts, entertainment and recreation; Households as employers",(1.064,1.163,1.198)),
     ("Other service activities",(1.133,1.145,1.215))]
    rows2 = [["I-O sectors (grouped by growth factor)", "Estonia", "Latvia", "Lithuania"]] + [[n]+[f"{x:.3f}" for x in v] for n,v in G]
    note2 = "Sources: MarketLine industry forecasts by aggregate (agriculture, hunting, forestry and fishing; mining, manufacturing and utilities; construction; wholesale, retail trade, restaurants and hotels; transport, storage and communications; services; other services); IMF GDP growth for public administration, education, health, arts and households; national electricity demand projections for the electricity activities (Estonia: Energy sector development plan; Latvia: KPMG study; Lithuania: Litgrid). " + note + " The thesis table lists each of the 59 sectors separately; sectors with identical factors are grouped here."
    return mk_table("C1", cap, rows2, 4, note2, ["9.5cm","1.8cm","1.8cm","1.8cm"], "\\scriptsize")
def c2():
    cap = "NECP renewable targets and generation assumptions for 2030."
    rows = [["Country", "Renewable share of gross final energy consumption", "Renewable electricity target and generation assumptions"],
            ["Estonia", "65%", "100% of gross final electricity consumption; expansion mainly through wind (8,655 GWh) and solar PV (1,668 GWh), with limited hydropower (22 GWh)"],
            ["Latvia", "61%", "More than 80% of final electricity consumption; new wind capacity (800-1,000 MW) and rapid solar PV deployment; existing hydropower maintained"],
            ["Lithuania", "55%", "100% of gross final electricity consumption; wind (about 75%), solar PV (about 19%), biofuels (about 3%), hydropower (about 2%) and biogas (about 1%)"]]
    return mk_table("C2", cap, rows, 3, "Source: Republic of Estonia (2025); Republic of Latvia (2024); Republic of Lithuania (2024).", ["2cm", "3.6cm", "9cm"], "\\small")
def c3():
    cap, body = block("C3"); rows, note = split_notes(body)
    out = [["Country", "Gas imports 2022 (TJ)", "Gas imports 2025 (TJ)", "Change (%)", "BAU demand (M USD)", "RES-E+ demand (M USD)", "Reduction (%)"]]
    out += [cells(l) for l in rows[2:]]
    return mk_table("C3", cap, out, 7, note, None, "\\small")
def c4():
    cap, body = block("C4"); rows, note = split_notes(body)
    out = [["Country", "Electricity imports 2022 (GWh)", "Electricity imports 2025 (GWh)", "Change (%)", "Import coefficient reduction (%)"]]
    out += [cells(l) for l in rows[2:]]
    note += " [Estonia: the text and thesis (Appendix 11.2) and the code use -40%; the value printed here is -20%.]"
    return mk_table("C4", cap, out, 5, note, None, "\\small")
def c5():
    cap, body = block("C5"); rows, note = split_notes(body)
    out = [["Scenario", "EE Wind", "EE Solar PV", "EE Other", "LV Wind", "LV Solar PV", "LV Other", "LT Wind", "LT Solar PV", "LT Other"]]
    out += [cells(l) for l in rows[2:]]
    return mk_table("C5", cap, out, 10, note, None, "\\small")
def c6():
    cap, body = block("C6"); rows, note = split_notes(body)
    out = [cells(l) for l in rows]
    note += " [Lithuania P3/P4: printed 11.83 and -5.83; recomputed from Table 4 shares 9.43 and -8.23 (see Section 6.2 and Appendix D.1).]"
    return mk_table("C6", cap, out, 4, note, None, "\\small")


# ------------------------------------------------------------------ concordance (Table A3) as a legible LaTeX longtable
sys.path.insert(0, MODEL)
import mapping as MP
GN = {"PDR": "Paddy rice", "WHT": "Wheat", "GRO": "Cereal grains nec", "V_F": "Vegetables, fruit, nuts", "OSD": "Oil seeds",
 "C_B": "Sugar cane, sugar beet", "PFB": "Plant-based fibres", "OCR": "Crops nec", "CTL": "Bovine cattle, sheep, goats, horses",
 "OAP": "Animal products nec", "RMK": "Raw milk", "WOL": "Wool, silk-worm cocoons", "FRS": "Forestry", "FSH": "Fishing",
 "COA": "Coal", "OIL": "Oil", "GAS": "Natural gas", "OXT": "Other extraction (minerals nec)", "CMT": "Bovine meat products",
 "OMT": "Meat products nec", "VOL": "Vegetable oils and fats", "MIL": "Dairy products", "PCR": "Processed rice", "SGR": "Sugar",
 "OFD": "Food products nec", "B_T": "Beverages and tobacco products", "TEX": "Textiles", "WAP": "Wearing apparel", "LEA": "Leather products",
 "LUM": "Wood products", "PPP": "Paper products, publishing", "P_C": "Petroleum, coal products", "CHM": "Chemical products",
 "BPH": "Basic pharmaceutical products", "RPP": "Rubber and plastic products", "NMM": "Mineral products nec", "I_S": "Ferrous metals",
 "NFM": "Metals nec", "FMP": "Metal products", "ELE": "Computer, electronic and optical products", "EEQ": "Electrical equipment",
 "OME": "Machinery and equipment nec", "MVH": "Motor vehicles and parts", "OTN": "Transport equipment nec", "OMF": "Manufactures nec",
 "GDT": "Gas manufacture, distribution", "WTR": "Water", "CNS": "Construction", "TRD": "Trade", "AFS": "Accommodation, food and service activities",
 "OTP": "Transport nec", "WTP": "Water transport", "ATP": "Air transport", "WHS": "Warehousing and support activities", "CMN": "Communication",
 "OFI": "Financial services nec", "INS": "Insurance", "RSA": "Real estate activities", "OBS": "Business services nec",
 "ROS": "Recreational and other services", "OSG": "Public administration and defence", "EDU": "Education", "HHT": "Human health and social work",
 "DWE": "Dwellings",
 "NuclearBL": "Nuclear, base load", "CoalBL": "Coal, base load", "GasBL": "Gas, base load", "WindBL": "Wind, base load", "HydroBL": "Hydro, base load",
 "OilBL": "Oil, base load", "OtherBL": "Other generation, base load", "GasP": "Gas, peak load", "HydroP": "Hydro, peak load", "OilP": "Oil, peak load",
 "SolarP": "Solar PV, peak load", "TnD": "Electricity transmission and distribution"}
ON = dict(MP.OECD_NAMES)
ON.update({"B07": "Mining of metal ores", "B08": "Other mining and quarrying", "B09": "Mining support service activities",
           "H53": "Postal and courier activities", "J58T60": "Publishing, audiovisual and broadcasting activities", "J61": "Telecommunications",
           "J62_63": "IT and other information services", "M": "Professional, scientific and technical activities",
           "N": "Administrative and support service activities", "S": "Other service activities", "T": "Activities of households as employers",
           "D_Wind": "D35 Electricity, wind", "D_Solar": "D35 Electricity, solar", "D_Hydro": "D35 Electricity, hydro",
           "D_Other": "D35 Electricity, other (thermal, nuclear, T\\&D)", "D_Gas": "D35 Gas, steam and air conditioning supply"})
inv = {}
for g, o in MP.GTAP_TO_OECD.items():
    for k in ([] if o is None else (o if isinstance(o, list) else [o])):
        inv.setdefault(k, []).append(g)
inv["(none)"] = [g for g, o in MP.GTAP_TO_OECD.items() if o is None]
ON["(none)"] = "Not mapped (excluded)"
order = [k for k in ON if k in inv]
order += [k for k in inv if k not in order]
def CONC():
    t = "\\begingroup\\scriptsize\\setlength{\\tabcolsep}{3pt}\n\\begin{longtable}{@{}p{1.6cm}p{5.4cm}p{9.0cm}@{}}\n"
    t += "\\caption*{Table A3. Concordance between GTAP 12 Power sectors (65 commodities and 12 power activities) and the OECD input-output sectors used in the national tables. Combined OECD groups are listed under each member. Source: Chepeliev (2023); OECD (2025); Authors' elaboration (mapping.py).}\\\\\n"
    t += "\\toprule OECD code & OECD sector & GTAP sectors (code: description)\\\\\\midrule\\endfirsthead\n\\toprule OECD code & OECD sector & GTAP sectors (code: description)\\\\\\midrule\\endhead\n\\bottomrule\\endlastfoot\n"
    for k in order:
        gl = "; ".join(f"{g}: {GN.get(g, g)}" for g in inv[k])
        t += f"{esc(k)} & {esc(ON.get(k, k))} & {esc(gl)}\\\\\n"
    return t + "\\end{longtable}\\endgroup\n"

AP = r"\appendix" + "\n"
AP += r"\section{Disaggregation of the energy sector}" + "\n" + a1() + snip("tab_A2")
AP += CONC()
AP += r"\section{Indicator data}" + "\n" + snip("tab_B1") + b2() + snip("tab_B3") + b4() + b5()
AP += r"\section{Scenario Input}" + "\n" + c1() + c2() + c3() + c4() + snip("tab_C5") + c6()

# ------------------------------------------------------------------ Appendix D from repo
D = open(W + "/inputs/methodology_appendix_scenarios.tex", encoding="utf8").read()
D = D.split(r"\begin{thebibliography}")[0]
D = re.sub(r"^%.*\n", "", D, flags=re.M)
D = re.sub(r"\\subsection\{D\.\d ", r"\\subsection{", D)
D = D.replace(r"\section{Appendix D. Scenario design, price projection, capital and adequacy extensions}",
              r"\section{Scenario design, price projection, capital and adequacy extensions}\label{app:D}")
# update D.5 capital and ARIMA lines to the current run
sd_ = N["sd"]; cp_ = N["cap"]
i = D.index(r"\item ARIMA selection")
D = D[:i] + (
 r"\item ARIMA selection (BIC over $p,q\le2$, drift and no drift, with a 2022--23 crisis dummy): a driftless random walk in log price is selected for all three countries. "
 f"The projected 2030 mean is therefore close to the latest observed level ({sd_['EST']['mean']:.3f}, {sd_['LVA']['mean']:.3f} and {sd_['LTU']['mean']:.3f} EUR/kWh for EE, LV and LT), with a bootstrap standard deviation of {sd_['EST']['sd']:.3f}, {sd_['LVA']['sd']:.3f} and {sd_['LTU']['sd']:.3f} EUR/kWh, "
 r"i.e.\ well below the thesis' extrapolation of the 2015--2021 upward drift." "\n"
 r"\item Capital: PIM wins the rolling-origin backtest in all three countries (MAPE "
 f"{100*min(cp_[c]['mape']['PIM'] for c in C3):.1f}--{100*max(cp_[c]['mape']['PIM'] for c in C3):.1f}\\%); capital growth to 2030 of {100*cp_['EST']['k_annual']:.2f}\\%, {100*cp_['LVA']['k_annual']:.2f}\\% and {100*cp_['LTU']['k_annual']:.2f}\\% a year (EE, LV, LT), with output elasticities of capital {cp_['EST']['alpha']:.2f}, {cp_['LVA']['alpha']:.2f} and {cp_['LTU']['alpha']:.2f} (country-specific, from the Penn World Table labour share; the default 0.35 of D.3 is replaced). "
 r"Because PWT builds its capital stock by a perpetual-inventory method, the PIM advantage is partly by construction." "\n"
 r"\end{itemize}" "\n")
D = D.replace(r"$p,q\le3$", r"$p,q\le2$").replace("(default 0.35;", "(country-specific, $1-$labour share, in the revised analysis; 0.35 default;")

# ------------------------------------------------------------------ forecasting text (exports; price model) into Appendix D
_fm = open(W + "/forecasting_methods_section.tex", encoding="utf8").read()
_fm_body, _fm_bib = _fm.split("% ---------------------------------------------------------------- bibliography entries")[0], _fm.split("% ---------------------------------------------------------------- bibliography entries")[1]
_fm_body = re.sub(r"^%.*\n", "", _fm_body, flags=re.M)
_j = _fm_body.index(r"\paragraph{Own price projection")
_exp_sub, _price_par = _fm_body[:_j], _fm_body[_j:].replace(" (replaces the ``Own projection'' and ``Wild bootstrap'' paragraphs)", "")
_exp_sub = _exp_sub.replace(r"\subsection{Projection of electricity exports", r"\subsection{Projection of electricity exports", 1)
if r"\paragraph{Own projection.}" in D and r"\paragraph{SD bands.}" in D:
    _a, _b = D.index(r"\paragraph{Own projection.}"), D.index(r"\paragraph{SD bands.}")
    D = D[:_a] + _price_par + "\n" + D[_b:]
_k = D.index(r"\subsection{Capital stock")
D = D[:_k] + _exp_sub + "\n" + D[_k:]
FM_BIB = _fm_bib

# ------------------------------------------------------------------ Appendix E
cmp_ = snip("tab_compare")
E = r"\section{Comparison of the revised results with the thesis}\label{app:E}" + "\n"
E += (r"This appendix lists the changes in implementation that separate the revised results from the thesis results on which the Introduction and the abstract are based, and compares the headline indicators. "
      r"The comparison separates three groups of causes: the technology cost structures (GTAP12-Power instead of the equal intermediate-input share), the technology imports (GTAP import values by activity instead of trade flows weighted by partner generation mixes), and the emissions data (OECD air-emission accounts with GTAP infill instead of the thesis' energy-sector emissions and JRC-IDEES technology splits). "
      r"These three are differences of data. Two further differences change the definition of the scenarios and are described in Section~\\ref{sec:m_diff}: the NECP shares are applied to generation (the output of the generating activities) instead of to the final demand for electricity, and the 2030 baseline is built by growing sector output with re-balanced coefficients instead of growing final demand with fixed coefficients. "
      r"The first is the largest single source of difference in the emission results (Tables~\\ref{tab:compare} and~\\ref{tab:cases})." "\n\n")
E += cmp_ + fig("fig_compare", "Headline indicators: thesis versus revised results.", "fig:compare", "1.0") + fig("fig_compare_macro", "Macroeconomic effects of RES-E relative to BAU: thesis versus revised results.", "fig:comparemacro", "0.9")
E += (r"\paragraph{Generation shares.} Table~\ref{tab:outshare} compares the generation-output shares of the disaggregated tables with the JRC-IDEES shares of Table~A2 used in the thesis. "
      r"In the revised tables the shares follow the output of the GTAP-Power activities: wind and solar are scaled by their GTAP output values, and ``other'' is the sum of the conventional activities and the remainder." "\n")
OS = N.get("gw", {})
_th_imp = {"EST": -15.3, "LVA": -2.9, "LTU": -47.2}      # thesis: change in import dependence, RES-E vs BAU (%)
_imp_diff = [NM[c] for c in C3 if (v(c, "S2", "import_dependence_vs_BAU_%") > 0) != (_th_imp[c] > 0)]
E += (r"\paragraph{Validation counts.} The validation report lists every comparison with the thesis' results tables. The revised implementation reproduces the signs of the environmental results and of the price results in all three countries; "
      + ("the signs of the energy security results differ in " + " and ".join(_imp_diff) + ", and " if _imp_diff else "the signs of the energy security results agree, but ")
      + r"the output and employment effects of RES-E differ in sign (Section~\ref{sec:macro}). The magnitudes differ more widely: the thesis' Lithuanian import dependence falls by 47\%, and its emission reductions are smaller because the shares were applied to final demand only." + "\n")
E += (r"\paragraph{Quantity basis of the NECP shares.} The thesis applies the NECP shares to the domestic final demand for electricity (Table~4). The revised scenarios apply them to generation: every buyer keeps its quantity and buys at the NECP mix (Eq.~\ref{eq:resE}), so that the generation shares equal the NECP shares. The demand variant remains available in the model (\texttt{--necp\_basis demand}); it moves the final-demand part only, changes generation by much less, and gives emission reductions close to the thesis' (about 16\% in Estonia). "
      r"Hydropower is the only group that cannot grow: its RES-E share is the smaller of its BAU share and its NECP share, which caps Latvian hydropower at the NECP value of 54.7\% (its BAU share in the GTAP-based table is higher) and leaves Latvian conventional generation at the NECP value of 20\% (Section~\ref{sec:base})." + "\n")
if _wind_art:
    E += (r"\paragraph{Cost structure of the wind and solar columns.} The disaggregation shares the imported inputs of the aggregate electricity column (imported fuels, other imported inputs and taxes) over the technology columns by their electricity sales. "
          f"Wind therefore carries imported fuels equal to {100*N['tech_fuel_imp']['EST']['WindBL']:.0f}, {100*N['tech_fuel_imp']['LVA']['WindBL']:.0f} and {100*N['tech_fuel_imp']['LTU']['WindBL']:.0f}\\% of its output in Estonia, Latvia and Lithuania, although GTAP-Power shows no fuel input for it, and its value-added share is {N['tech_va']['EST']['WindBL']:.2f}, {N['tech_va']['LVA']['WindBL']:.2f} and {N['tech_va']['LTU']['WindBL']:.2f}. "
          r"The value added itself is GTAP's: it is the denominator, the output of the technology after the JRC split, that is inflated. The distortion lowers the GDP effect and raises the import content of the new capacity. The disaggregation can instead share each imported input by the technology's GTAP VMFB purchases (\texttt{--import\_weights vmfb}), which assigns fuel imports only to the technologies that burn fuel; this option is reported as a sensitivity." + "\n")
_dl = pd.read_csv(W + "/diag_lithuania.csv")
_rows = ""
for _v in _dl["variant"].unique():
    _sub = _dl[_dl.variant == _v].set_index("country")
    _rows += _v.replace("&", "\\&") + " & " + " & ".join(f"{_sub.loc[c,'elec_growth_output']:.3f}" for c in C3) + " & " + " & ".join(sg(_sub.loc[c, 'dimport_dependence_S2_%'], 1) for c in C3) + " & " + " & ".join(sg(_sub.loc[c, 'demissions_total_S2_%'], 1) for c in C3) + r"\\" + "\n"
E += (r"\paragraph{Sensitivity to the BAU construction.} "
      "The security result could be an artefact of how the BAU grows electricity, for instance of growing electricity with the capital stock instead of with output. "
      "Table~\\ref{tab:bauvar} therefore repeats RES-E against four BAU constructions: (A)~the revised BAU (RAS, output growth of Table~C1), (B)~the thesis-style BAU (final demand grows by the Table~C1 factors with fixed coefficients), (C)~as (B) but with electricity final demand growing with the Penn World Table capital growth factor $\\kappa$ of Section~\\ref{sec:m_cap}, and (D)~as (B) without electricity growth. "
      f"The change in import dependence is {BAUVAR['EST'][0]:+.1f}\\% to {BAUVAR['EST'][1]:+.1f}\\% in Estonia, {BAUVAR['LVA'][0]:+.1f}\\% to {BAUVAR['LVA'][1]:+.1f}\\% in Latvia and {BAUVAR['LTU'][0]:+.1f}\\% to {BAUVAR['LTU'][1]:+.1f}\\% in Lithuania across the four constructions, so the sign of the security result does not depend on how electricity grows in the baseline. "
      "Under the generation basis every buyer keeps its quantity and only the supplier mix changes, so the ratio of embodied imports to electricity delivered is largely independent of the growth of electricity; what matters is the composition of the displaced demand and the import coefficients of the technologies (imported inputs per unit of output), "
      + f"which for Lithuania are wind {N['s_hat_tech']['LTU']['WindBL']:.2f}, solar PV {N['s_hat_tech']['LTU']['SolarP']:.2f}, hydropower {N['s_hat_tech']['LTU']['HydroBL']:.2f} and other generation {N['s_hat_tech']['LTU']['OtherBL']:.2f} (Section~\\ref{{sec:sec}}). "
      "The emission results are more sensitive to the construction than the security results, because the electricity growth factor sets how much emitting generation there is to displace. "
      "The equal intermediate-input shares of the thesis (Appendix~F) change the Lithuanian security result more than any BAU construction, so the cost structure of the technologies is the main source of the difference with the thesis.\n\n")
E += r"""
\begin{table}[!htbp]\centering\small
\caption{RES-E relative to BAU under four BAU constructions: electricity growth factor, change in import dependence (\%) and in total emissions (\%).}\label{tab:bauvar}
\begin{tabular}{@{}lrrrrrrrrr@{}}\toprule
 & \multicolumn{3}{c}{Electricity growth} & \multicolumn{3}{c}{$\Delta$ import dep.} & \multicolumn{3}{c}{$\Delta$ emissions}\\\cmidrule(lr){2-4}\cmidrule(lr){5-7}\cmidrule(lr){8-10}
 & EST & LVA & LTU & EST & LVA & LTU & EST & LVA & LTU\\\midrule
""" + _rows + r"\bottomrule\end{tabular}\end{table}" + "\n"


A2S = {"EST": (8.88, 7.92, 0.31, 82.89), "LVA": (3.78, 1.49, 54.66, 40.07), "LTU": (38.38, 8.68, 11.78, 41.17)}
rows = ""
for c in C3:
    t = N["T6"][c]["S1"]; tot = sum(t.values())
    new = [100 * t[k] / tot for k in ("wind", "solar", "hydro", "other")]
    rows += f"{NM[c]} & " + " & ".join(f"{x:.1f}" for x in A2S[c]) + " & " + " & ".join(f"{x:.1f}" for x in new) + r"\\" + "\n"
E += r"""
\begin{table}[!htbp]\centering\small
\caption{Electricity generation shares by technology group (\%): JRC-IDEES (thesis, Table A2) and the revised disaggregated tables (BAU electricity demand).}\label{tab:outshare}
\begin{tabular}{@{}lrrrrrrrr@{}}\toprule
 & \multicolumn{4}{c}{Thesis (JRC-IDEES)} & \multicolumn{4}{c}{Revised (GTAP12-Power)}\\\cmidrule(lr){2-5}\cmidrule(lr){6-9}
 & Wind & Solar & Hydro & Other & Wind & Solar & Hydro & Other\\\midrule
""" + rows + r"\bottomrule\end{tabular}\end{table}" + "\n"


# ---- imported equipment of new wind and solar capacity (lifecycle import dependence)
import os as _os2
_HAS_EQ = "import_dependence_equip_central_vs_BAU_%" in SM["EST"]["S2"]
_EQKEY = _os2.environ.get("BALTIC_KEY", "")
_STRUCT = _EQKEY.startswith("gtapeq")
if _STRUCT:
    _case = _EQKEY[len("gtapeq"):] or "central"
    if _case == "exiobase":
        E += (r"\paragraph{Imported equipment of new wind and solar capacity.} The tables of this run take the total import coefficients of wind and solar from EXIOBASE~3 (2024) instead of from the capex and import-share assumptions: "
              r"before the projection, the imports of the wind and solar columns are raised to the direct import coefficients of the corresponding EXIOBASE activities (Estonia 0.18 and 0.24, Latvia 0.20 and 0.19, Lithuania 0.35 and 0.15 for wind and solar; the Latvian solar value is the mean of the other two countries), "
              r"with the same offsetting changes in value added and in the imports of the other generating technologies as in the equipment cases. EXIOBASE applies a generic cost structure to electricity activities, so this case is an upper bound for the renewables and is reported as a sensitivity (Appendix~\ref{app:E}).""\n\n")
    else:
      E += (r"\paragraph{Imported equipment of new wind and solar capacity.} The tables of this run contain the imported equipment of wind and solar structurally (" + _case + r" case). "
          r"Turbines and PV modules are capital goods and are not bought as intermediate inputs by the technology columns of the GTAP-based table, which therefore makes wind and solar look almost import free. "
          r"Before the projection to 2030, the non-fuel imports of the wind and solar columns are raised by the annualised imported equipment (installed cost $\kappa_g$ per kW, imported share $\mu_g$, capital recovery factor $\mathrm{CRF}=0.078$ for 6\% over 25 years, capacity factor $h_g/8760$ and 2022 generation $G_g$): "
          "\n" r"\begin{align}" "\n" r"M^{eq}_g=\frac{\kappa_g\,\mu_g\,\mathrm{CRF}}{h_g}\,G_g, \label{eq:equip}" "\n" r"\end{align}" "\n"
          r"in million USD per year, which does not depend on the electricity price of the table. The same amount is taken out of the value added (capital income) of the column, and the non-fuel imports of the other generating technologies are lowered row by row by the amount added, so that the import row totals, the aggregate of the electricity activities and all column outputs are unchanged. "
          r"The 2030 projection and the RAS then grow the new shares like all other coefficients. Capex is 1,050 to 1,700 USD/kW for wind and 800 to 1,000 USD/kW for PV, with imported shares of 45 to 70\% and 45 to 65\% (low, central and high; IRENA 2025, JRC 2025, WindEurope and UN Comtrade imports of PV modules; the wind share is an assumption, see Section~\ref{sec:m_data}). "
          r"The scenario-stage overlay of the same equipment is switched off in these runs so that it is not counted twice.""\n\n")
if _HAS_EQ:
    _eqk = {"low": "Low", "central": "Central", "high": "High", "central_cost": "Central, valued at cost"}
    _er = ""
    for c in C3:
        row = f"{NM[c]} & {v(c,'S2','import_dependence_vs_BAU_%'):+.1f}"
        for k in ("low", "central", "high", "central_cost"):
            row += f" & {v(c, 'S2', 'import_dependence_equip_' + k + '_vs_BAU_%'):+.1f}"
        _er += row.replace("-", "$-$") + r"\\" + "\n"
    E += (r"\paragraph{Imported equipment of new wind and solar capacity.} The import coefficients of the table measure the imported inputs that a technology buys while it operates. "
          r"Turbines and PV modules are capital goods: they belong to investment demand, outside the static table, and they are almost all imported. "
          r"UN Comtrade records imports of PV cells and modules (HS 854142 and 854143) of about 330 to 375 USD per kW of PV capacity added in 2022--23 in all three countries (JRC-IDEES capacity), 97\% of them from China in Estonia, "
          r"which is some 40 to 50\% of the installed cost of 691 USD/kW (global weighted average, IRENA, 2025; European costs are higher). "
          r"Wind turbines are made by European manufacturers outside the Baltic countries (European makers supply 88\% of the onshore market of the EU and 81\% of the nacelles needed in 2030, JRC, 2025), but the trade codes do not identify them (HS 850231 and 850300 cover a small part of the components), "
          r"so their import share of capex is an assumption (45 to 70\%, central 60\%). "
          r"The model therefore uses assumed import shares of capex (wind 45, 60 and 70\% and PV 45, 55 and 65\% in the low, central and high cases; installed costs of 1,050, 1,300 and 1,700 USD/kW for wind and 800, 900 and 1,000 USD/kW for PV, against 1,041 and 691 USD/kW globally, IRENA, 2025); Comtrade and the cost sources inform them but are not inputs. "
          r"As a cross-check of the coefficients of the table, EXIOBASE~3 (2024) gives direct import coefficients of 0.18 to 0.35 for wind and 0.15 to 0.24 for PV (Estonia and Lithuania), against 0.07 and 0.05 in the Estonian GTAP-based table; its generic cost structure makes it an upper bound for renewables, and it is not used in the scenarios. "
          r"Equation~\ref{eq:equip} annualises the imported equipment like capital and adds it to the import coefficient of the wind and solar activities,"
          "\n" r"\begin{align}"
          "\n" r"e_k=\frac{\kappa_g\,\mu_g\,\mathrm{CRF}}{h_g\,u_g},\qquad \mathrm{ID}^{eq}=\frac{(\hat{\mathbf s}+\mathbf e)'(\mathbf I-\mathbf A)^{-1}\mathbf y^{e}}{\mathbf 1'\mathbf y^{e}}, \label{eq:equip}"
          "\n" r"\end{align}"
          "\n" r"where $\kappa_g$ is the installed cost of group $g$ (wind or solar) per kW, $\mu_g$ the imported share of it, $\mathrm{CRF}=0.078$ the capital recovery factor (6\% over 25 years), $h_g$ the annual hours of generation of one kW (capacity factors of 28\% and 11\%), "
          r"and $u_g$ the unit value of the group's output, that is the 2022 table output divided by the 2022 JRC-IDEES generation (Table~\ref{tab:required}). "
          r"Because the 2022 table values electricity at the crisis-year price, $u_g$ is several times the cost of supply, which makes $e_k$ conservative; the last case values the output at the annual cost of supply and is an upper bound. "
          r"Table~\ref{tab:equip} gives the change in import dependence of RES-E relative to BAU, with and without the equipment. "
          + (f"With the central case the change is {v('EST','S2','import_dependence_equip_central_vs_BAU_%'):+.1f}\\%, {v('LVA','S2','import_dependence_equip_central_vs_BAU_%'):+.1f}\\% and {v('LTU','S2','import_dependence_equip_central_vs_BAU_%'):+.1f}\\% in Estonia, Latvia and Lithuania, against {v('EST','S2','import_dependence_vs_BAU_%'):+.1f}\\%, {v('LVA','S2','import_dependence_vs_BAU_%'):+.1f}\\% and {v('LTU','S2','import_dependence_vs_BAU_%'):+.1f}\\% for the operating indicator. ").replace("-", "$-$").replace("$$-$$", "$-$")
          + (lambda w: (r"The security result of RES-E is therefore conditional on whether the equipment of the new capacity is counted: operating import dependence falls because imported fuel is replaced by capital goods that are not in the table. "
                        + ("Counting those goods weakens the fall in every country" if all(v(c, "S2", "import_dependence_equip_central_vs_BAU_%") > v(c, "S2", "import_dependence_vs_BAU_%") for c in C3) else "Counting those goods changes the fall unevenly across the countries")
                        + (", and it turns the sign in " + ", ".join(NM[c] for c in w) + " (central case)" if w else "") + ". "
                        r"The equipment term is an annualised flow and does not need a separate treatment of the investment years.""\n\n"))(
              [c for c in C3 if (v(c, "S2", "import_dependence_vs_BAU_%") < 0) and (v(c, "S2", "import_dependence_equip_central_vs_BAU_%") > 0)]))
    E += (r"\begin{table}[!htbp]\centering\small" "\n"
          r"\caption{Change in import dependence of RES-E relative to BAU (\%), operating and with annualised imported equipment of wind and solar.}\label{tab:equip}" "\n"
          r"\begin{tabular}{@{}lrrrrr@{}}\toprule" "\n"
          r" & Operating & \multicolumn{4}{c}{With imported equipment}\\\cmidrule(lr){3-6}" "\n"
          r" & (table) & Low & Central & High & Central, at cost\\\midrule" "\n" + _er + r"\bottomrule\end{tabular}\end{table}" "\n\n")

# ---- comparison of the builds (compare_equip_builds.py)
if _os2.path.exists(W + "/paper/snip/tab_equipbuilds.tex"):
    import pandas as _pd2
    _eb = _pd2.read_csv(W + "/paper/equip_builds.csv")
    _bl = {"gtapheat": "operating", "gtapeqlow": "low", "gtapeqcentral": "central", "gtapeqhigh": "high", "gtapeqexiobase": "EXIOBASE"}
    _s = "; ".join(NM[c] + " " + ", ".join(f"{_bl.get(r.build, r.build)} {r['RES-E import dependence vs BAU (%)']:+.1f}" for _, r in _eb[_eb.country == c].iterrows()) for c in C3)
    E += (r"\paragraph{Builds with and without the imported equipment.} Table~\ref{tab:equipbuilds} and Figure~\ref{fig:equipbuilds} compare the 2022 tables with the GTAP operating coefficients and the tables that contain the annualised imported equipment of wind and solar, "
          r"each projected to 2030 with its own RAS. The change in import dependence of RES-E relative to BAU is (\%): " + _s.replace("-", "$-$").replace("+", "$+$") + r". "
          r"The spread between the builds is a measure of how much the security result depends on the import content of the new capacity, which GTAP-Power does not observe; the equipment cases rest on the assumed import shares, and the EXIOBASE case is an upper bound.""\n\n")
    E += fig("fig_equipbuilds", "Change in import dependence of RES-E relative to BAU by build of the 2022 table.", "fig:equipbuilds", "0.8") + snip("tab_equipbuilds") + "\n"

# ---- GDT sized with the thesis weights
_g = pd.read_csv(W + "/diag_gdt.csv")
E += (r"\paragraph{Sizing of gas, steam and air conditioning.} The thesis sizes the gas, steam and air-conditioning sector (GDT) with the production-value weights of its Appendix~1 (38.1, 45.1 and 53.9\% of D35 in Estonia, Latvia and Lithuania; Wolsky, 1984; Marriott, 2007) and gives its final demand the same share of the D35 final demand. "
      "The GTAP-based tables of the revised analysis size GDT with GTAP's gas sector, which is much smaller, and leave the value of district heat in the generating activities and T\\&D. "
      "To test the consequence, the D35 block of the revised tables (eleven generating activities, T\\&D and GDT) is rescaled so that GDT has the thesis share of the block output, with one common factor for the other activities, re-balanced with RAS and projected to 2030 (\\texttt{gdt\\_resize.py}). "
      "Cost structures of the generating activities are unchanged and GDT keeps GTAP's cost structure, whereas the thesis gave it the average D35 structure; the variant is therefore an approximation of the thesis' first-level split and not a replacement for it. "
      "A complete replication needs the OECD tables and the GTAP files and a re-run of \\texttt{application.py} with the thesis weights.\n\n")
_r = ""
for _, r_ in _g.iterrows():
    _r += f"{NM[r_.country]} & {r_.variant} & {r_.gdt_share_D35_pct:.1f} & {r_.gdt_fd_2030:.0f} & {r_.uplift_S3_pct:.1f} & {sg(r_.dEmis_S2, 1)} & {sg(r_.dEmis_S3, 1)} & {sg(r_.dImp_S2, 1)} & {sg(r_.dImp_S3, 1)} & {sg(r_.dOut_S2, 2)}" + r"\\" + "\n"
E += r"""
\begin{table}[!htbp]\centering\scriptsize
\caption{Gas, steam and air conditioning (GDT) sized by GTAP (headline) and with the thesis weights: GDT share of the D35 block output in 2022 (\%), domestic final demand for GDT in 2030 BAU (million USD), increase in electricity demand from RES-E to RES-E+ (\%), and changes from BAU (\%) in total emissions and import dependence under RES-E (S2) and RES-E+ (S3), and in output under RES-E.}\label{tab:gdt}
\begin{tabular}{@{}llrrrrrrrr@{}}\toprule
 & & GDT share & GDT FD & Elec.\ uplift & \multicolumn{2}{c}{$\Delta$ emissions} & \multicolumn{2}{c}{$\Delta$ import dep.} & $\Delta$ output\\\cmidrule(lr){6-7}\cmidrule(lr){8-9}
 & Variant & (\%) & 2030 & S3 (\%) & S2 & S3 & S2 & S3 & S2\\\midrule
""" + _r + r"\bottomrule\end{tabular}\end{table}" + "\n"
E += ("With the thesis weights, RES-E+ raises electricity demand materially, as in the thesis, but the effect on emissions and import dependence relative to RES-E remains small, and the headline signs (a large emissions reduction in Estonia and falling import dependence in all three countries) are unchanged. "
      "The remaining differences with the thesis' uplift (5.5, 13.2 and 20.3\\%) arise because the revised model reports electricity demand for the generating activities only (T\\&D is a separate sector), because GDT final demand is larger than in the thesis (about twice its 385, 723 and 862 million USD), and because GDT keeps GTAP's cost structure.\n\n")

# ------------------------------------------------------------------ references
ref = [l for l in art[927:1187]]
ents, cur = [], []
START = re.compile(r"^[A-Z\u00c0-\u024f].{0,200}?\((\d{4}[a-z]?|n\.d\.(-[a-z])?)[,)]")
for l in ref:
    if not l.strip(): continue
    if re.match(r"^\S", l) and cur and re.search(r"\((\d{4}[a-z]?|n\.d\.(-[a-z])?)[,)]", " ".join(cur)) and not re.match(r"^(https?:|doi|www)", l) and re.match(r"^[A-Z\u00c0-\u024f]", l):
        ents.append(" ".join(x.strip() for x in cur)); cur = []
    cur.append(l)
if cur: ents.append(" ".join(x.strip() for x in cur))
ents = [e for e in ents if not e.startswith("References")]
# thesis reference list (items left out of the article's list)
th = open(W + "/th.txt", encoding="utf8").read().split("\n")
i0 = [i for i, l in enumerate(th) if l.strip() == "References" and i > 4300][0]
i1 = min(i for i, l in enumerate(th) if i > i0 and l.startswith("Appendix 1 "))
tref = [l for l in th[i0 + 1:i1] if not re.match(r"^\s*\d{3}\s*$", l)]
tents, cur = [], []
for l in tref:
    if not l.strip(): continue
    if re.match(r"^\S", l) and cur and re.search(r"\((\d{4}[a-z]?|n\.d\.(-[a-z])?)[,)]", " ".join(cur)) and not re.match(r"^(https?:|doi|www)", l) and re.match(r"^[A-Z\u00c0-\u024f]", l):
        tents.append(" ".join(x.strip() for x in cur)); cur = []
    cur.append(l)
if cur: tents.append(" ".join(x.strip() for x in cur))
def _key0(e):
    m = re.search(r"\((\d{4}[a-z]?|n\.d\.(?:-[a-z])?)[,)]", e); yr = m.group(1) if m else "nd"
    au = e.split("(")[0].strip().rstrip(".,")
    f = re.sub(r"[^A-Za-z]", "", unicodedata.normalize("NFKD", re.split(r"[,&]", au)[0]).encode("ascii", "ignore").decode().replace(" ", ""))
    return f + re.sub(r"[^0-9a-z]", "", yr.replace("n.d.", "nd")), e[:200]
have = {_key0(e)[0] for e in ents}
newt = [e for e in tents if _key0(e)[0] not in have]
print("thesis refs:", len(tents), "added:", len(newt), file=sys.stderr)
ents += newt
def ascii_(s): return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
bib, used = "", {}
for e in ents:
    m = re.search(r"\((\d{4}[a-z]?|n\.d\.(?:-[a-z])?)[,)]", e)
    yr = m.group(1) if m else "nd"
    au = e.split("(")[0].strip().rstrip(".,")
    first = ascii_(re.split(r"[,&]", au)[0]).replace(" ", "")
    first = re.sub(r"[^A-Za-z]", "", first)
    key = first + re.sub(r"[^0-9a-z]","",yr.replace("n.d.","nd"))
    k0 = key; n = 0
    while key in used: n += 1; key = k0 + chr(96 + n)
    used[key] = 1
    names = [x.strip() for x in re.split(r",\s*(?:&\s*)?|&", au) if x.strip()]
    short = first if au.count(",") < 2 else first + " et al."
    if " & " in au and au.count(",") <= 1: short = ascii_(au.split(" & ")[0].split(",")[0]) + " \\& " + ascii_(au.split(" & ")[1].split(",")[0])
    short = short.replace("&amp;", "")
    lab = esc(short).replace("[","").replace("]","")
    bib += f"\\bibitem[{lab}({yr}){lab}]{{{key}}} {esc(e)}\n"
print(len(ents), "bib entries", file=sys.stderr)
# add extra keys that don't exist in the original list
extra = {
 "Bacharach1970": ("Bacharach", "1970", "Bacharach, M. (1970). \\emph{Biproportional Matrices and Input-Output Change}. Cambridge University Press."),
 "EurostatPrices": ("Eurostat", "2025", "Eurostat (2025). Electricity prices for household consumers, bi-annual data (nrg\\_pc\\_204). European Commission, Luxembourg."),
 "EurostatHICP": ("Eurostat", "2025", "Eurostat (2025). Harmonised index of consumer prices, electricity (HICP, CP0451; prc\\_hicp\\_midx). European Commission, Luxembourg."),
 "OECDIO2025": ("OECD", "2025", "OECD (2025). Inter-Country Input-Output Tables. OECD Publishing, Paris."),
 "OECDAEA2025": ("OECD", "2025", "OECD (2025). Air Emissions Accounts (AEA). OECD Data Explorer, OECD Publishing, Paris."),
 "OECDTiM2025": ("OECD", "2025", "OECD (2025). Trade in Employment (TiM), 2025 edition. OECD Publishing, Paris."),
 "Feenstra2015": ("Feenstra et al.", "2015", "Feenstra, R. C., Inklaar, R., \\& Timmer, M. P. (2015). The next generation of the Penn World Table. \\emph{American Economic Review}, 105(10)."),
}
for k_, (sh_, yr_, tx_) in extra.items():
    if k_ not in used:
        used[k_] = 1
        bib += "\\bibitem[%s(%s)%s]{%s} %s\n" % (sh_, yr_, sh_, k_, tx_)
keys_cited = set(re.findall(r"\\cite[pt]?\*?(?:\[[^\]]*\])*\{([^}]*)\}", INTRO + LIT + METH + DATA + SCEN + R + P + RE + SY + CONCL + AP + D + E))
keys_cited = {k.strip() for g in keys_cited for k in g.split(",")}
for line in FM_BIB.strip().split("\n"):
    m = re.match(r"\\bibitem\[[^\]]*\]\{([^}]*)\}", line)
    if m and m.group(1) not in used:
        used[m.group(1)] = 1; bib += line + "\n"
Dbib = open(W + "/inputs/methodology_appendix_scenarios.tex", encoding="utf8").read().split(r"\begin{thebibliography}{99}")[1].split(r"\end{thebibliography}")[0]
for line in Dbib.strip().split("\n"):
    m = re.match(r"\\bibitem\[[^\]]*\]\{([^}]*)\}", line)
    if m and m.group(1) not in used:
        used[m.group(1)] = 1
        if m.group(1) in ("Kamidelivand2018", "Llop2020"): continue
        if not re.match(r"\\bibitem\[[^\]]*\(", line): line = re.sub(r"^\\bibitem\[([^\]]*)\]", lambda m: "\\bibitem[%s(n.d.)%s]" % (m.group(1), m.group(1)), line)
        bib += line + "\n"
missing = [k for k in keys_cited if k not in used]
print("missing keys:", missing, file=sys.stderr)
print("keys:", [k for k in used if k.startswith(("Kamid","Llop","Putk","Chep","Feen"))], file=sys.stderr)
BIB = "\\section*{References}\n\\begin{thebibliography}{999}\n\\setlength{\\itemsep}{0pt}\\small\n" + bib + "\\end{thebibliography}\n"

E += (r"\section{Sensitivity cases: formal comparison}\label{app:F}" + "\n"
      r"Each column of Table~\ref{tab:cases} is a complete re-run of the scenario model (\texttt{run\_cases.py}) on the same tables; only the stated assumption differs. "
      r"The cases are: (i)~exports at the median of the forecast (central); (ii)~and (iii)~exports at its 10th and 90th percentiles; (iv)~exports growing like national final electricity consumption (REF2020, group TOTAL); (v)~like exports of goods and services (EC Autumn 2025); (vi)~kept at their 2022 level; (vii)~final demand and exports grown at the thesis rates (Eq.~67--71, Table~4 baseline shares, no sector-level electricity growth); (viii)~the NECP mix imposed on final demand only (the thesis basis) instead of on generation; (ix)~equal intermediate input shares for all generating technologies (thesis Eq.~17--18); (x)~the price model with imported inputs at a fixed price instead of priced like the domestic product. "
      r"Remaining uncertainty that is not varied here and is documented in the text: the S4 reduction of electricity import coefficients (Estonia 20\% in Table~C4 against 40\% in the thesis text), the base of the RES-E+ transfer (Section~\ref{sec:base}; thesis Table~C3), the D35 split between generating activities, T\&D and gas/steam (Appendix~E), the treatment of imports in the baseline (residual against fixed at 2022), the treatment of T\&D, and the allocation of heat and CHP in the JRC data." + "\n")
E += snip("tab_cases")

DOC = PRE + INTRO + LIT + METH + DATA + SCEN + R + P + RE + SY + BIB.replace("\\section*{References}", "\\section*{References}") 
DOC = PRE + INTRO + LIT + METH + DATA + SCEN + R + P + RE + SY + CONCL + AP + D + E + BIB + "\n\\end{document}\n"
DOC = unicodedata.normalize("NFKC", DOC)
DOC = DOC.replace("δ", r"$\delta$").replace("∑", r"\sum ").replace("′", "'").replace("\u0302","")
DOC = re.sub(r"\\\$([-_\\a-z0-9{}]{1,12})\\\$", r"$\1$", DOC)
DOC = re.sub(r"\n[^\n]*\(\d\)\s*\n\n(?=\\begin\{(?:equation|align)\})", "\n\n", DOC)

def _fit_tabulars(doc):
    """Wrap every top-level tabular that is not already scaled in \\fitwidth{...}: the table keeps its natural size when it fits
    the text width and is scaled down to the text width when it is wider (no table runs into the margin)."""
    out, i, n = [], 0, len(doc)
    tok = re.compile(r"\\begin\{tabular\}|\\end\{tabular\}")
    depth, start = 0, None
    pos = 0
    res = []
    for m in tok.finditer(doc):
        if m.group().startswith("\\begin"):
            if depth == 0:
                start = m.start()
            depth += 1
        else:
            depth -= 1
            if depth == 0 and start is not None:
                pre = doc[max(0, start - 12):start]
                already = pre.rstrip().endswith("{!}{")
                res.append((start, m.end(), already))
    for a, b, already in reversed(res):
        if already:
            continue
        doc = doc[:a] + "\\fitwidth{" + doc[a:b] + "}" + doc[b:]
    return doc
DOC = _fit_tabulars(DOC)
DOC = DOC.replace("\\begin{document}", "\\newcommand{\\fitwidth}[1]{\\resizebox{\\ifdim\\width>\\linewidth\\linewidth\\else\\width\\fi}{!}{#1}}\n\\begin{document}", 1)
open(W + "/paper/article.tex", "w", encoding="utf8").write(DOC)
print("written", len(DOC), file=sys.stderr)
