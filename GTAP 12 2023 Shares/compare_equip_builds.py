"""Compare the builds with and without the imported equipment of wind and solar inside the tables (structural cases).

    python compare_equip_builds.py [--variant mixedsec] [--root .] [--keys gtapheat gtapeqlow gtapeqcentral gtapeqhigh gtapeqexiobase]

Reads  <root>/scenario_results_<key>_<variant>/<ISO3>_quantity_scenarios.csv  for each key that exists (the default key gtapheat is the
operating-only reference, in which the GTAP import shares are used and, unless BALTIC_EQUIP_OVERLAY=off, the overlay sensitivity is reported separately).
Writes <root>/equip_builds.csv (country, build, indicators) and, for the article, article/paper/equip_builds.csv, article/paper/snip/tab_equipbuilds.tex
and article/paper/fig/fig_equipbuilds.png.  The article's abstract and conclusion take the range of the import-dependence change over these builds.
"""
import argparse, os
import numpy as np, pandas as pd

C3 = ["EST", "LVA", "LTU"]; NM = {"EST": "Estonia", "LVA": "Latvia", "LTU": "Lithuania"}
LAB = {"gtapheat": "Operating (GTAP)", "gtapeqlow": "Equipment, low", "gtapeqcentral": "Equipment, central",
       "gtapeqhigh": "Equipment, high", "gtapeqexiobase": "EXIOBASE"}


def row(q):
    g = lambda sc, k: float(q.loc[sc, k])
    return {"BAU import dependence": g("S1", "import_dependence"), "RES-E import dependence": g("S2", "import_dependence"),
            "RES-E import dependence vs BAU (%)": 100 * (g("S2", "import_dependence") / g("S1", "import_dependence") - 1),
            "S4 import dependence vs RES-E (%)": 100 * (g("S4_all", "import_dependence") / g("S2", "import_dependence") - 1) if "S4_all" in q.index else np.nan,
            "RES-E emissions vs BAU (%)": 100 * (g("S2", "emissions_total") / g("S1", "emissions_total") - 1),
            "RES-E GDP vs BAU (%)": 100 * (g("S2", "GDP") / g("S1", "GDP") - 1),
            "RES-E output vs BAU (%)": 100 * (g("S2", "output") / g("S1", "output") - 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="."); ap.add_argument("--variant", default="mixedsec")
    ap.add_argument("--keys", nargs="+", default=list(LAB))
    ap.add_argument("--article", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "article"))
    a = ap.parse_args()
    rows = []
    for k in a.keys:
        d = os.path.join(a.root, f"scenario_results_{k}_{a.variant}")
        for c in C3:
            f = os.path.join(d, f"{c}_quantity_scenarios.csv")
            if os.path.exists(f):
                rows.append({"country": c, "build": k, **row(pd.read_csv(f, index_col=0))})
    if not rows:
        raise SystemExit(f"no scenario_results_<key>_{a.variant} folders found under {a.root}")
    R = pd.DataFrame(rows); R.to_csv(os.path.join(a.root, "equip_builds.csv"), index=False)
    print(R.round(3).to_string(index=False))
    pap = os.path.join(a.article, "paper"); sn = os.path.join(pap, "snip"); fg = os.path.join(pap, "fig")
    for d in (pap, sn, fg): os.makedirs(d, exist_ok=True)
    R.to_csv(os.path.join(pap, "equip_builds.csv"), index=False)
    T = [r"\begin{table}[!htbp]\centering\small",
         r"\caption{Import dependence of the 2030 BAU and of RES-E for the builds of the 2022 table: GTAP operating coefficients, and the annualised imported equipment of wind and solar inside the table (low, central and high capex and import shares; EXIOBASE import coefficients).}\label{tab:equipbuilds}",
         r"\begin{tabular}{@{}llrrrrr@{}}\toprule", r"Country & Build & BAU & RES-E & Change (\%) & S4 vs RES-E (\%) & Emissions (\%)\\\midrule"]
    fx = lambda x, d=1: "--" if pd.isna(x) else (f"{x:.{d}f}".replace("-", "$-$"))
    for c in C3:
        s = R[R.country == c]
        for j, (_, r) in enumerate(s.iterrows()):
            T.append(f"{NM[c] if j == 0 else ''} & {LAB.get(r.build, r.build)} & {r['BAU import dependence']:.3f} & {r['RES-E import dependence']:.3f} & "
                     f"{fx(r['RES-E import dependence vs BAU (%)'])} & {fx(r['S4 import dependence vs RES-E (%)'])} & {fx(r['RES-E emissions vs BAU (%)'])}\\\\")
        T.append(r"\addlinespace")
    T.append(r"\bottomrule\end{tabular}\end{table}")
    open(os.path.join(sn, "tab_equipbuilds.tex"), "w", encoding="utf8").write("\n".join(T) + "\n")
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    builds = [b for b in a.keys if b in set(R.build)]
    COL = ["#888888", "#9ecae1", "#3182bd", "#08519c", "#d94801"]
    fig, ax = plt.subplots(figsize=(7.5, 3.2)); w = 0.8 / max(1, len(builds))
    for i, b in enumerate(builds):
        v = [R[(R.country == c) & (R.build == b)]["RES-E import dependence vs BAU (%)"].mean() for c in C3]
        ax.bar(np.arange(3) + i * w - 0.4 + w / 2, v, w, label=LAB.get(b, b), color=COL[i % len(COL)])
    ax.axhline(0, color="k", lw=.6); ax.set_xticks(range(3)); ax.set_xticklabels([NM[c] for c in C3])
    ax.set_ylabel("RES-E vs BAU, import dependence (%)"); ax.legend(fontsize=7, frameon=False, ncol=2)
    fig.tight_layout(); fig.savefig(os.path.join(fg, "fig_equipbuilds.png"), dpi=300); plt.close(fig)
    print("written: equip_builds.csv, article/paper/{equip_builds.csv, snip/tab_equipbuilds.tex, fig/fig_equipbuilds.png}")


if __name__ == "__main__":
    main()
