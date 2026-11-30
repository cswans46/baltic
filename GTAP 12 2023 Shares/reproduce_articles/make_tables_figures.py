"""
Recreates the tables and figures of the article (Mytnik, Mukhopadhyay & Swanson) and the thesis (Mytnik 2026).

Run from the 'GTAP 12 2023 Shares' folder:
    python reproduce_articles/make_tables_figures.py --results scenario_results --out reproduce_articles/output

Tables that are pure inputs (Table 4 shares, C3-C6, B5, thesis Tables 13-14 targets) are rebuilt from scenarios.py
parameters; model-driven tables/figures (thesis Tables 6-13, Figs 7-13, article Tables A-B shares) are rebuilt from the
CSVs written by run_scenarios.py and are side by side with the printed thesis values (validation columns).
"""
import argparse, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import scenarios as S

NAMES = {"EST": "Estonia", "LVA": "Latvia", "LTU": "Lithuania"}


def table4():
    rows = []
    for c in S.COUNTRIES:
        for g_i, g in enumerate(S.GROUPS):
            rows.append({"country": NAMES[c], "technology": g, **{k: S.SHARES_PCT[c][k][g_i] for k in ("BAU", "RES-E", "RES-E+")}})
    return pd.DataFrame(rows)


def tableC5():
    rows = []
    for c in S.COUNTRIES:
        for sc, d in S.TARIFF_SHOCKS_PCT[c].items():
            rows.append({"country": NAMES[c], "scenario": sc, **d})
    return pd.DataFrame(rows)


def tableC6():
    rows = []
    for c in S.COUNTRIES:
        mb = S.monetary_block(c)
        for sc in ("P1", "P2", "P3", "P4"):
            rows.append({"country": NAMES[c], "scenario": sc, "dT_%_recomputed": mb.loc[sc, "dT_%"],
                         "dT_%_printed": S.TABLE_C6["dT_pct"][c][sc],
                         "tariff_printed": S.TABLE_C6["T_scn"][c][sc],
                         "extra_EUR_hh_printed_inputs": S.monetary_block(c, dT_pct=S.TABLE_C6["dT_pct"][c]).loc[sc, "extra_EUR_per_hh"],
                         "thesis_Table14_EUR_hh": S.THESIS_TABLE14[c][sc][0]})
    return pd.DataFrame(rows)


def tableB5():
    return pd.DataFrame({NAMES[c]: {"population": S.POVERTY[c]["pop"], "hh_size": S.POVERTY[c]["hh_size"],
                                    "at_risk_%": S.POVERTY[c]["rate"],
                                    "households_at_risk": S.POVERTY[c]["pop"] * S.POVERTY[c]["rate"] / 100 / S.POVERTY[c]["hh_size"]}
                         for c in S.COUNTRIES})


def table12_13(results):
    rows12, rows13 = [], []
    for c in S.COUNTRIES:
        f = os.path.join(results, f"{c}_quantity_scenarios.csv")
        if not os.path.exists(f):
            continue
        q = pd.read_csv(f, index_col=0)
        for sc in ("S1", "S2", "S3"):
            rows12.append({"country": NAMES[c], "scenario": sc, "ID_model": q.loc[sc, "import_dependence"],
                           "ID_thesis": S.THESIS_IMPORT_DEP[c].get({"S1": "BAU", "S2": "RES-E", "S3": "RES-E+"}[sc])})
        rows13.append({"country": NAMES[c], "RES-E": q.loc["S2", "import_dependence"], "S4_all": q.loc["S4_all", "import_dependence"],
                       "S4_renewable": q.loc["S4_renewable", "import_dependence"], "thesis": S.THESIS_S4[c]})
    return pd.DataFrame(rows12), pd.DataFrame(rows13)


def fig12(results, out):
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.6), sharey=True)
    any_ = False
    for ax, c in zip(axes, S.COUNTRIES):
        f = os.path.join(results, f"{c}_price_scenarios.csv")
        if not os.path.exists(f):
            continue
        p = pd.read_csv(f, index_col=0).loc[["P1", "P2", "P3", "P4"]]
        ax.bar(p.index, p["direct_%"], label="direct", color="#1f77b4")
        ax.bar(p.index, p["indirect_%"], bottom=p["direct_%"].clip(lower=0), label="indirect", color="#ff7f0e")
        ax.axhline(0, color="k", lw=.6); ax.set_title(NAMES[c]); any_ = True
    if any_:
        axes[0].set_ylabel("dHPI (%)"); axes[0].legend(frameon=False)
        fig.suptitle("Household cost-of-living impact under electricity tariff scenarios (thesis Fig. 12)")
        fig.tight_layout(); fig.savefig(os.path.join(out, "fig12_hpi.png"), dpi=200)
    plt.close(fig)


def fig_emissions(results, out):
    fig, ax = plt.subplots(figsize=(7, 3.6)); w = .2; ok = False
    for i, c in enumerate(S.COUNTRIES):
        f = os.path.join(results, f"{c}_quantity_scenarios.csv")
        if not os.path.exists(f) or "emissions_total" not in pd.read_csv(f, index_col=0):
            continue
        q = pd.read_csv(f, index_col=0)
        ax.bar(np.arange(4) + i * 0.27 - 0.27, q.loc[["S1", "S2", "S3", "S4_all"], "emissions_total"], 0.25, label=NAMES[c]); ok = True
    if ok:
        ax.set_xticks(range(4)); ax.set_xticklabels(["BAU", "RES-E", "RES-E+", "S4"]); ax.legend(frameon=False)
        ax.set_ylabel("Emissions (table units)"); ax.set_title("Emissions by scenario (thesis Fig. 7/8)")
        fig.tight_layout(); fig.savefig(os.path.join(out, "fig7_emissions.png"), dpi=200)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--results", default="scenario_results")
    ap.add_argument("--out", default="reproduce_articles/output"); a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    for name, df in {"article_table4_shares": table4(), "article_tableC5_tariff_shocks": tableC5(),
                     "article_tableC6_thesis_table14_validation": tableC6(), "article_tableB5_poverty": tableB5()}.items():
        df.to_csv(os.path.join(a.out, name + ".csv"), index=name == "article_tableB5_poverty")
    t12, t13 = table12_13(a.results)
    t12.to_csv(os.path.join(a.out, "thesis_table12_import_dependence.csv"), index=False)
    t13.to_csv(os.path.join(a.out, "thesis_table13_S4.csv"), index=False)
    fig12(a.results, a.out); fig_emissions(a.results, a.out)
    print("written to", a.out)


if __name__ == "__main__":
    main()
