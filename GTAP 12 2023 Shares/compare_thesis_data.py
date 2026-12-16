"""Compare the revised disaggregated tables (and 2030 BAU tables) with the data of the thesis, variable by variable.

    python compare_thesis_data.py --thesis_dir "<...>\\Carl - Baltic states methodology" --tables_dir "<IO_ROOT>\\Disaggregated IO" --key gtapheat [--bau_dir <dir with *_2030BAU.csv>] --out validation_thesis_data

Thesis data (the files received with the thesis):
  Final Disaggregated Vectors (all countries).xlsx   2022 vectors of the disaggregated D35 activities (the five D35 rows and columns of each country sheet): output, value added,
                                                     intermediate consumption, final demand columns (HFCE, NPISH, GGFC, GFCF, INVNT, DPABR, CONS_NONRES, EXPO, IMPO)
  Scenarios Info (all countries).xlsx                sector growth factors of the 2030 BAU (thesis Eq. 67-71), per IO sector
Variables compared (thesis D35 = gas/steam, wind, solar, hydro, other; ours = GDT+HEAT, WindBL, SolarP, HydroBL+HydroP, rest+TnD):
  output, value added, intermediate consumption (by sector); each final demand column (by sector, domestic + imported rows);
  total intermediate sales; the 2030/2022 growth of domestic final demand (ours, from the 2030 BAU table) against the thesis growth factor.
Writes thesis_data_comparison.csv (long) and thesis_data_comparison.md (summary: totals, ratios, rank correlation, ten largest deviations).
"""
import argparse, glob, os, re
import numpy as np, pandas as pd

C3 = {"EST": "Estonia", "LVA": "Latvia", "LTU": "Lithuania"}
THESIS_FD = ["HFCE", "NPISH", "GGFC", "GFCF", "INVNT", "DPABR", "CONS_NONRES", "EXPO", "IMPO"]
REN = {"D36T39": "E", "D41T43": "F", "D45T47": "G", "D49": "H49", "D50": "H50", "D51": "H51", "D52": "H52", "D53": "H53", "D55T56": "I",
       "D58T60": "J58T60", "D61": "J61", "D62T63": "J62_63", "D64T66": "K", "D68": "L", "D69T75": "M", "D77T82": "N", "D84": "O",
       "D85": "P", "D86T88": "Q", "D90T93": "R", "D94T96": "S", "D97T98": "T"}
D35 = {"D35:Gas": ["GDT", "HEAT"], "D35: Wind": ["WindBL"], "D35: Solar": ["SolarP"], "D35: Hydro": ["HydroBL", "HydroP"],
       "D35: Other": ["NuclearBL", "CoalBL", "GasBL", "OilBL", "OtherBL", "GasP", "OilP", "TnD"]}
D35N = {"D35:Gas": "D35 gas, steam and AC", "D35: Wind": "D35 wind", "D35: Solar": "D35 solar", "D35: Hydro": "D35 hydro", "D35: Other": "D35 other (incl. T&D)"}


def code(s):
    s = str(s).split(":")[0].strip()
    return s


def thesis_sector_map(cols):
    """thesis column label -> our column list"""
    out, d35 = {}, list(D35)
    k = 0
    for c in cols:
        c0 = code(c)
        if c0 == "D35":
            key = d35[k]; k += 1; out[(c0, key)] = D35[key]
        elif c0 in REN:
            out[(c0, c0)] = [REN[c0]]
        elif c0.startswith("D"):
            out[(c0, c0)] = [c0[1:] if c0[1:] in OURS else ("C" + c0[1:]) if ("C" + c0[1:]) in OURS else ("A" + c0[1:]) if ("A" + c0[1:]) in OURS else ("B" + c0[1:])]
    return out


def lab(c0, key): return D35N.get(key, c0)


def main():
    import openpyxl
    global OURS
    ap = argparse.ArgumentParser()
    ap.add_argument("--thesis_dir", required=True); ap.add_argument("--tables_dir", required=True); ap.add_argument("--key", default="gtapheat")
    ap.add_argument("--bau_dir", default=None); ap.add_argument("--out", default="validation_thesis_data")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    wb = openpyxl.load_workbook(os.path.join(a.thesis_dir, "Final Disaggregated Vectors (all countries).xlsx"), data_only=True)
    rows_out = []
    for cc, nm in C3.items():
        f = glob.glob(os.path.join(a.tables_dir, f"{cc}2022_{a.key}_baseline_disaggregated.csv")) or glob.glob(os.path.join(a.tables_dir, f"{cc}2022_*{a.key}*disaggregated.csv"))
        if not f: print("no table for", cc); continue
        ours = pd.read_csv(f[0], index_col=0); OURS = set(ours.columns)
        ws = wb[nm]
        hdr = [c.value for c in ws[1]][1:]
        lab_r = {str(ws.cell(i, 1).value).split(":")[0].strip(): i for i in range(2, ws.max_row + 1) if ws.cell(i, 1).value}
        sm = thesis_sector_map([h for h in hdr if h and not str(h).startswith(("HFCE", "NPISH", "GGFC", "GFCF", "INVNT", "DPABR", "CONS", "EXPO", "IMPO", "Total"))])
        colidx = {}
        k35 = 0
        for j, h in enumerate(hdr, start=2):
            c0 = code(h)
            if c0 == "D35":
                key = list(D35)[k35]; k35 += 1; colidx[(c0, key)] = j
            else: colidx[(c0, c0)] = j
        val = lambda r, j: float(ws.cell(r, j).value) if isinstance(ws.cell(r, j).value, (int, float)) else np.nan
        # output / VA / intermediates (rows of the thesis sheet; columns = sectors)
        for var, rk, orow in (("Output", "OUTPUT", "OUTPUT"), ("Value added", "VALU", "VALU"), ("Intermediate consumption", "TTL_INT_FNL", "TTL_INT_FNL")):
            if rk not in lab_r or orow not in ours.index: continue
            for (c0, key), cols in sm.items():
                t = val(lab_r[rk], colidx[(c0, key)]); o = float(ours.loc[orow, [c for c in cols if c in ours.columns]].sum())
                rows_out.append((cc, var, lab(c0, key), t, o))
        # final demand columns, summed over all supplier rows of each sector (thesis: TTL_ rows; ours DOM_ + IMP_)
        for fd in THESIS_FD:
            if (fd, fd) not in colidx or fd not in ours.columns: continue
            j = colidx[(fd, fd)]
            for (c0, key), cols in sm.items():
                trow = {"D35": None}
                rc = "TTL_" + c0[1:] if c0 != "D35" else None
                if c0 == "D35":
                    continue
                t = val(lab_r.get(rc, -1), j) if rc in lab_r else np.nan
                ocols = [x for x in cols]
                o = sum(float(ours.loc[p + x, fd]) for x in ocols for p in ("DOM_", "IMP_") if (p + x) in ours.index and fd in ours.columns)
                rows_out.append((cc, "FD " + fd, lab(c0, key), t, o))
            # D35 rows (thesis TTL_35 rows are five)
            k = 0
            for r in [i for i in range(2, ws.max_row + 1) if str(ws.cell(i, 1).value).startswith("TTL_35")]:
                key = list(D35)[k]; k += 1
                t = val(r, j)
                o = sum(float(ours.loc[p + x, fd]) for x in D35[key] for p in ("DOM_", "IMP_") if (p + x) in ours.index and fd in ours.columns)
                rows_out.append((cc, "FD " + fd, D35N[key], t, o))
        # purchases of each D35 group from every supplier sector (cost structure; thesis column vectors, supplier rows TTL_xx)
        for (c0, key), j in colidx.items():
            if c0 != "D35": continue
            cols = [x for x in D35[key] if x in ours.columns]
            for tl, r in lab_r.items():
                if not tl.startswith("TTL_") or tl.startswith("TTL_35") or tl.startswith("TTL_INT"): continue
                sup = tl[4:]
                oc = REN.get("D" + sup) or next((x for x in (sup, "C" + sup, "A" + sup, "B" + sup) if ("DOM_" + x) in ours.index), None)
                if oc is None: continue
                t = val(r, j)
                o = sum(float(ours.loc[p + oc, cols].sum()) for p in ("DOM_", "IMP_") if (p + oc) in ours.index)
                rows_out.append((cc, "Input purchases of " + D35N[key], tl, t, o))
        # total intermediate sales (row sums over sector columns) of D35 groups
        scols = [c for c in ours.columns if c not in THESIS_FD + ["..", "TOTAL"]]
        k = 0
        for r in [i for i in range(2, ws.max_row + 1) if str(ws.cell(i, 1).value).startswith("TTL_35")]:
            key = list(D35)[k]; k += 1
            t = np.nansum([val(r, j) for (c0, kk), j in colidx.items() if c0.startswith("D") and kk not in THESIS_FD])
            o = sum(float(ours.loc[p + x, scols].sum()) for x in D35[key] for p in ("DOM_", "IMP_") if (p + x) in ours.index)
            rows_out.append((cc, "Intermediate sales", D35N[key], t, o))
    df = pd.DataFrame(rows_out, columns=["country", "variable", "item", "thesis", "ours"])
    df = df.dropna(subset=["thesis"]).reset_index(drop=True)
    df["diff"] = df.ours - df.thesis
    df["ratio"] = np.where(df.thesis.abs() > 1e-9, df.ours / df.thesis, np.nan)
    # growth factors (2030 BAU)
    if a.bau_dir:
        g = []
        wb2 = openpyxl.load_workbook(os.path.join(a.thesis_dir, "Scenarios Info (all countries).xlsx"), data_only=True)
        for cc, nm in C3.items():
            cand = [ws for ws in wb2.worksheets if ws.title == nm]
            if not cand: continue
            ws = cand[0]; fac = {}
            for r in ws.iter_rows(min_row=2, values_only=True):
                if r[0] and str(r[0]).startswith("TTL_") and isinstance(r[2], (int, float)): fac[code(r[0])[4:]] = float(r[2])
            b = sorted(glob.glob(os.path.join(a.bau_dir, f"{cc}*disaggregated*2030BAU*.csv"))); o22 = glob.glob(os.path.join(a.tables_dir, f"{cc}2022_{a.key}_baseline_disaggregated.csv"))
            if not b or not o22: continue
            b = pd.read_csv(b[0], index_col=0); o = pd.read_csv(o22[0], index_col=0)
            fdc = [c for c in ("HFCE", "NPISH", "GGFC", "GFCF", "INVNT", "DPABR", "CONS_NONRES") if c in o.columns]
            for c0, cols in {**{k[1][1:]: [REN.get(k[1], k[1][1:])] for k in []}}.items(): pass
            for tc, ocol in list(REN.items()):
                pass
            for tcode, f in fac.items():
                oc = REN.get("D" + tcode) or next((x for x in (tcode, "C" + tcode, "A" + tcode, "B" + tcode) if x in o.columns), None)
                if oc is None: continue
                r22 = sum(float(o.loc[p + oc, fdc].sum()) for p in ("DOM_", "IMP_") if (p + oc) in o.index)
                r30 = sum(float(b.loc[p + oc, [c for c in fdc if c in b.columns]].sum()) for p in ("DOM_", "IMP_") if (p + oc) in b.index)
                if r22 > 0: g.append((cc, "FD growth 2030/2022 (excl. exports)", tcode, f, r30 / r22))
        if g:
            gd = pd.DataFrame(g, columns=["country", "variable", "item", "thesis", "ours"]); gd["diff"] = gd.ours - gd.thesis; gd["ratio"] = gd.ours / gd.thesis
            df = pd.concat([df, gd], ignore_index=True)
    df.to_csv(os.path.join(a.out, "thesis_data_comparison.csv"), index=False)
    md = ["# Comparison of the revised tables with the thesis data", "",
          "Totals are over all sectors; ratio = ours / thesis. `corr` is the Pearson correlation across sectors, `MAPE` the mean absolute percentage deviation over sectors with a thesis value above 1 million USD.", "",
          "| country | variable | thesis total | ours total | ratio | corr | MAPE (%) |", "|---|---|---:|---:|---:|---:|---:|"]
    for (cc, v), s in df.groupby(["country", "variable"]):
        s = s.dropna(subset=["thesis", "ours"]); big = s[s.thesis.abs() > 1]
        corr = np.corrcoef(s.thesis, s.ours)[0, 1] if len(s) > 2 else np.nan
        mape = 100 * (big["diff"].abs() / big.thesis.abs()).mean() if len(big) else np.nan
        md.append(f"| {cc} | {v} | {s.thesis.sum():,.1f} | {s.ours.sum():,.1f} | {s.ours.sum() / s.thesis.sum() if s.thesis.sum() else np.nan:.3f} | {corr:.3f} | {mape:.1f} |")
    md += ["", "## Ten largest absolute deviations per country (output and final demand)", ""]
    for cc in C3:
        s = df[(df.country == cc) & (df.variable.isin(["Output"]) | df.variable.str.startswith(("FD ", "Input")))].copy()
        s = s.reindex(s["diff"].abs().sort_values(ascending=False).index).head(10)
        md += [f"**{cc}**", "", "| variable | item | thesis | ours | diff |", "|---|---|---:|---:|---:|"] + [f"| {r.variable} | {r.item} | {r.thesis:,.1f} | {r.ours:,.1f} | {r['diff']:+,.1f} |" for _, r in s.iterrows()] + [""]
    open(os.path.join(a.out, "thesis_data_comparison.md"), "w", encoding="utf8").write("\n".join(md))
    print("\n".join(md[:60]))


if __name__ == "__main__":
    main()
