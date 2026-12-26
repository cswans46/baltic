"""Tests for scenarios.py (toy table), the monetary block vs the thesis, and the price/adequacy modules."""
import sys, types
import numpy as np, pandas as pd
try:
    import gams.transfer  # noqa
except ImportError:
    gt = types.ModuleType("gams.transfer"); g = types.ModuleType("gams"); g.transfer = gt
    sys.modules["gams"], sys.modules["gams.transfer"] = g, gt
import scenarios as S
S.set_necp_basis("demand")   # these tests check the thesis (final-demand) basis; the default of the model is the generation basis
import electricity_price_model as E
import adequacy as AD

rng = np.random.default_rng(2)
ind = ["A01", "F", "G", "K", "GDT", "TnD", "WindBL", "SolarP", "HydroBL", "OtherBL"]
fd = ["HFCE", "GGFC", "GFCF", "EXPO"]
n = len(ind)
A = rng.uniform(0, 0.08, (n, n)); A = A / A.sum(0) * rng.uniform(0.35, 0.55, n)
y = rng.uniform(20, 200, (n, len(fd))); y[ind.index("OtherBL")] *= 6; y[ind.index("WindBL")] *= 1.0
x = np.linalg.solve(np.eye(n) - A, y.sum(1)); Z = A * x[None, :]
oth = x * (1 - A.sum(0)); imp, tax = oth * .35, oth * .05; va = oth - imp - tax
rows = [f"DOM_{s}" for s in ind] + ["IMP_GDT", "IMP_D", "IMP_OTHER", "TXS_INT_FNL", "VALU", "TTL_INT_FNL", "OUTPUT"]
T = pd.DataFrame(0.0, index=rows, columns=ind + fd + ["TOTAL"])
T.loc[[f"DOM_{s}" for s in ind], ind] = Z; T.loc[[f"DOM_{s}" for s in ind], fd] = y
T.loc["IMP_GDT", ind] = imp * .5; T.loc["IMP_D", ind] = imp * .5
T.loc["TXS_INT_FNL", ind] = tax; T.loc["VALU", ind] = va
body = [r for r in rows if r not in ("TTL_INT_FNL", "OUTPUT", "VALU")]
T.loc["TTL_INT_FNL", ind] = T.loc[body, ind].sum(); T.loc["OUTPUT", ind] = T.loc["TTL_INT_FNL", ind] + T.loc["VALU", ind]

# ---- demand reallocation: totals preserved, target shares hit
tot0 = S.electricity_demand(T).sum()
for c in S.COUNTRIES:
    t2 = S.scenario_table(T, c, "S2")
    assert abs(S.electricity_demand(t2).sum() - tot0) < 1e-9
    sh = S.group_shares(t2).to_numpy() * 100
    assert np.allclose(sh, np.array(S.SHARES_PCT[c]["RES-E"]) / sum(S.SHARES_PCT[c]["RES-E"]) * 100, atol=1e-8)
    t3 = S.scenario_table(T, c, "S3")
    gas = T.loc["DOM_GDT", ["HFCE", "GGFC", "GFCF"]].sum()
    assert abs(S.electricity_demand(t3).sum() - tot0 - S.GAS_REDUCTION[c] * gas) < 1e-9
    # exports untouched
    assert np.allclose(t3.loc[[f"DOM_{s}" for s in ind], "EXPO"], T.loc[[f"DOM_{s}" for s in ind], "EXPO"])

# ---- the article's RES-E+ shares follow from RES-E shares + the transfer rule (Table 4 consistency)
for c in S.COUNTRIES:
    r, rp = (np.array(S.SHARES_PCT[c][k]) for k in ("RES-E", "RES-E+"))
    tot, tot_p = S.TABLE4_TOTALS[c][1], S.TABLE4_TOTALS[c][2]
    transfer = tot_p - tot
    rec = [S.GROUPS.index(g) for g in S.TRANSFER_GROUPS[c]]
    new = r / 100 * tot
    for i in rec:
        new[i] += transfer * r[i] / r[rec].sum()
    assert np.allclose(new / tot_p * 100, rp, atol=0.15), (c, new / tot_p * 100, rp)

# ---- quantity scenarios run
emi = pd.Series(rng.uniform(0.001, 0.01, n), index=ind)
summ, tabs, outs = S.run_quantity_scenarios(T, T, "EST", emi)
assert abs(summ.loc["S0", "output"] - summ.loc["S1", "output"]) < 1e-6      # same table here
assert summ.loc["S4_all", "import_dependence"] < summ.loc["S2", "import_dependence"]
assert summ.loc["S4_renewable", "import_dependence"] >= summ.loc["S4_all", "import_dependence"] - 1e-12
print(summ.round(4).T)

# ---- price scenarios
ps, prices = S.run_price_set(T, "LTU")
assert abs(ps.loc["P0", "dHPI_%"]) < 1e-9 and ps.loc["P4", "dHPI_%"] < ps.loc["P3", "dHPI_%"]
m = S.PriceModel(T); w = m.household_weights("HFCE")
u = S.uniform_price_shock(m, w, 0.10)
assert 0 < u["multiplier"] and abs(u["dHPI"] - 0.1 * u["multiplier"]) < 1e-12
u2 = S.uniform_price_shock(m, w, -0.10)
assert abs(u2["multiplier"] - u["multiplier"]) < 1e-9                       # linear

# ---- validation: weighted shocks and monetary block reproduce Table C6 / Table 14 (printed rounding)
for c in S.COUNTRIES:
    for sc in ("P1", "P2", "P3", "P4"):
        mine = S.weighted_tariff_shock(c, sc)
        if (c, sc) in S.KNOWN_TABLE_C6_DISCREPANCY:
            assert abs(mine - S.KNOWN_TABLE_C6_DISCREPANCY[(c, sc)]) < 0.01 and abs(mine - S.TABLE_C6["dT_pct"][c][sc]) > 2
        else:
            assert abs(mine - S.TABLE_C6["dT_pct"][c][sc]) < 0.13, (c, sc, mine)
    mb = S.monetary_block(c, dT_pct=S.TABLE_C6["dT_pct"][c])
    for sc in ("P1", "P2", "P3", "P4"):
        assert abs(mb.loc[sc, "tariff_EUR_kWh"] - S.TABLE_C6["T_scn"][c][sc]) < 6e-4
        tgt = S.THESIS_TABLE14[c][sc]
        assert abs(mb.loc[sc, "extra_EUR_per_hh"] - tgt[0]) < 2.5, (c, sc, mb.loc[sc, "extra_EUR_per_hh"], tgt)
        if tgt[1] not in (None,):
            assert abs(mb.loc[sc, "subsidy_EUR_m"] - tgt[1]) < 0.6, (c, sc, mb.loc[sc, "subsidy_EUR_m"], tgt)
print("scenario validation vs thesis Tables C6/14 OK")

# ---- price model
n_=200; e=rng.standard_normal(n_)*0.02; dy=np.zeros(n_)
for t in range(1, n_): dy[t] = 0.002 + 0.4*dy[t-1] + e[t] + 0.3*e[t-1]
s = pd.Series(np.exp(np.log(100)+np.cumsum(dy)), index=pd.period_range("2009-01", periods=n_, freq="M"))
r = E.project_to_year(s, 2030, d=1, max_p=2, max_q=2, B=99)
assert r["annual_boot_sd"] > 0 and len(r["bootstrap"]["paths"]) > 90
b = E.sd_bands(r["annual_point"], r["annual_boot_sd"]); assert (np.diff(b.price) > 0).all()

# ---- adequacy
sysm = AD.demo_system()
res = AD.simulate_lole(sysm, 100, 0); assert res["LOLE_h"] >= 0
pr = AD.prm_sensitivity(sysm, (0, .2), 100); assert pr.LOLE_h.iloc[1] <= pr.LOLE_h.iloc[0] + 1e-9
model = S.IOModel(T)
q = AD.inoperability_output_loss(model.A, model.x0, model.elec, 0.01)
assert (q.output_loss >= 0).all() and q.loc[model.elec, "inoperability"].min() >= 0.01 - 1e-12
print("ALL SCENARIO TESTS PASSED")

# ---- glue: SD bands, capital sensitivity, adequacy mapping, CLI on CSVs
import run_scenarios as R, tempfile, os, json
sd = R.price_sd_scenarios(T, "EST", 0.2746, 0.03, 3617.4)
assert abs(sd.loc[2, "delta_%"] - 2 * 0.03 / 0.2746 * 100) < 1e-9 and (np.diff(sd["dHPI_%"]) > 0).all()
cs = R.capital_sensitivity(T, "LVA", kappa=1.05, alpha=0.35)
assert (cs["d_%"] <= 1e-9).all()
ad = R.adequacy_scenarios(T, "LTU", 0.005)
assert ad["total_loss_inoperability"] > 0 and ad["total_loss_demand_side"] > 0
with tempfile.TemporaryDirectory() as d:
    for c in S.COUNTRIES:
        T.to_csv(f"{d}/{c}2022_x_disaggregated.csv"); T.to_csv(f"{d}/{c}_x_disaggregated_2030BAU.csv")
    json.dump({c: {"mean": 0.27, "sd": 0.03} for c in S.COUNTRIES}, open(f"{d}/p.json", "w"))
    json.dump({c: {"kappa": 1.05} for c in S.COUNTRIES}, open(f"{d}/k.json", "w"))
    json.dump({c: {"eps": 0.004} for c in S.COUNTRIES}, open(f"{d}/a.json", "w"))
    sys.argv = ["x", "--tables_dir", d, "--out", f"{d}/out", "--price_json", f"{d}/p.json",
                "--capital_json", f"{d}/k.json", "--adequacy_json", f"{d}/a.json"]
    R.main()
    assert len(os.listdir(f"{d}/out")) >= 3 * 8
    sys.argv = ["x", "--tables_dir", d, "--out", f"{d}/out_cc", "--common_column"]
    R.main()
    assert os.path.exists(f"{d}/out_cc/tables/EST2022_x_disaggregated.csv")
    assert json.load(open(f"{d}/out_cc/run_manifest.json"))["EST"]["common_column"] is True
print("GLUE TESTS PASSED")

# ---- generation-weighted average price deviation (technology by technology)
for c in S.COUNTRIES:
    for sc in ("P1", "P2", "P3", "P4"):
        g = S.generation_weighted_tariff_shock(T, c, sc)
        assert abs(g["weights"].sum() - 1) < 1e-12 and "TnD" not in g["weights"].index
        lo, hi = g["shocks"].min(), g["shocks"].max()
        assert lo - 1e-9 <= g["dT_pct"] <= hi + 1e-9
print("generation-weighted shock tests passed")

# ---- employment coefficients from a synthetic TiM extract
import employment as EM
import tempfile, os
rows = [dict(REF_AREA="EST", ACTIVITY=a, MEASURE="EMPN", COUNTERPART_AREA="W", UNIT_MEASURE="PS", TIME_PERIOD=2022, OBS_VALUE=v)
        for a, v in [("A01_02", 30000), ("F", 60000), ("G", 90000), ("K", 10000), ("D35", 9000), ("TOTAL", 665000)]]
f = os.path.join(tempfile.mkdtemp(), "tim.csv"); pd.DataFrame(rows).to_csv(f, index=False)
secs = S.IOModel(T).sectors
out0 = T.loc["OUTPUT", secs].astype(float)
coef, cov = EM.employment_coefficients(EM.load_tim(f), "EST", out0)
assert abs(cov.jobs_thousand.sum() - 199.0) < 1e-9                       # all TiM jobs in matched sectors preserved
ge = [t for t in secs if t in EM.ELEC_ACTIVITIES]
assert np.allclose(coef[ge], coef[ge].iloc[0])                           # D35 shared at equal jobs/output
summ, _, _ = S.run_quantity_scenarios(T, T, "EST", None, None, coef)
assert abs(summ.loc["S0", "employment"] - 199.0) < 1e-6 and "d_employment_vs_BAU_%" in summ
print("employment tests passed")

# ---- thesis-style BAU (Eq. 68-71) and the common-column table
import thesis_bau as TB
g1 = pd.Series(1.0, index=T.index)
same = TB.thesis_style_bau(T, "EST", g_row=g1, impose_shares=False)
assert np.allclose(same.loc["OUTPUT", ind], T.loc["OUTPUT", ind]) and np.allclose(same.loc[body, ind], T.loc[body, ind])
g_row = pd.Series(1.0, index=T.index); g_row[[f"DOM_{s}" for s in ind]] = np.linspace(1.0, 1.6, n)
for basis in ("thesis", "output"):
    b = TB.thesis_style_bau(T, "EST", basis, g_row=g_row)
    mb = S.IOModel(b)
    assert np.allclose(mb.output(mb.final_demand()), b.loc["OUTPUT", mb.sectors]), "BAU table must be balanced (x = L y)"
    assert np.allclose(mb.A, S.IOModel(T).A) and np.allclose(mb.va, S.IOModel(T).va)         # fixed coefficients
    if basis == "thesis":
        sh = S.group_shares(b).to_numpy() * 100
        assert np.allclose(sh, np.array(S.SHARES_PCT["EST"]["BAU"]) / sum(S.SHARES_PCT["EST"]["BAU"]) * 100, atol=1e-8)
    # total electricity final demand = grown total, only its split changes
    grown = sum(T.loc[f"DOM_{t}", fd].sum() * g_row[f"DOM_{t}"] for t in S.generation_techs(T))
    assert abs(S.electricity_demand(b, exclude=()).sum() - grown) < 1e-6 * grown
cc = TB.common_column_table(T)
tc = S.generation_techs(cc)
assert np.allclose(cc.loc["OUTPUT", tc], T.loc["OUTPUT", tc])
sh_in = (cc.loc[[r for r in cc.index if r not in ("TTL_INT_FNL", "OUTPUT", "VALU")], tc] / cc.loc["OUTPUT", tc]).round(10)
assert (sh_in.nunique(axis=1) <= 1).all(), "all generating technologies must share one coefficient column"
# demand-driven BAU: a unit growth matrix reproduces the 2022 table; calibrated electricity output grows by the target
import demand_growth as DG
cf = DG.component_factors("EST")
assert abs(cf["private"] - np.prod([1 + p / 100 for p in DG.COMPONENT_PCT["EST"]["private"]]) * 1.02 ** 3) < 1e-9
print("thesis_bau tests passed")

# ---- row balancing of the electricity activities (disaggregated tables were not balanced at technology level)
Tb = T.copy()
techs_ = S.generation_techs(Tb)
f_ = pd.Series(rng.uniform(0.4, 2.5, len(techs_)), index=techs_)
for t_, v_ in f_.items():                                                          # sales side split differently: rows no longer match
    Tb.loc[f"DOM_{t_}", :] = Tb.loc[f"DOM_{t_}", :] * v_
mb_ = S.IOModel(Tb)
assert np.abs(mb_.output(mb_.final_demand()) / mb_.x0 - 1)[techs_].max() > 0.2
Tfix, rep_ = TB.balance_generation_rows(Tb, verbose=False)
mf_ = S.IOModel(Tfix)
assert np.allclose(mf_.output(mf_.final_demand()), mf_.x0, rtol=1e-9), "L y must reproduce OUTPUT after balancing"
assert np.allclose(Tfix.loc["OUTPUT"], Tb.loc["OUTPUT"])
Tid, _ = TB.balance_generation_rows(T, verbose=False)
assert np.allclose(Tid.loc[body, ind], T.loc[body, ind]), "an already balanced table must not change"
print("balance tests passed")

# ---- equipment imports: lifecycle import dependence is never below the operating one and rises with the case
import equipment_imports as EQ
for c in EQ.cases():
    k = f"import_dependence_equip_{c}"
    assert (summ[k] >= summ["import_dependence"] - 1e-12).all(), c
assert (summ["import_dependence_equip_low"] <= summ["import_dependence_equip_central"] + 1e-12).all()
assert (summ["import_dependence_equip_central"] <= summ["import_dependence_equip_high"] + 1e-12).all()
e = EQ.equipment_coefficients(T, "EST", [s for s in ind], S.group_of, "central")
assert e[["WindBL", "SolarP"]].gt(0).all() and e.drop(["WindBL", "SolarP"]).eq(0).all()
# closed form: imported USD per kW and year over the output value of one kW and year
unit = T.loc["OUTPUT", "WindBL"] / EQ.JRC_GWH_2022["EST"]["wind"]
p_ = EQ.CASES["central"]
assert abs(e["WindBL"] - p_["capex_wind"] * p_["imp_wind"] * EQ.CRF / (EQ.CF["wind"] * 8760.0 * unit)) < 1e-12
print("equipment imports ok")

# ---- structural equipment: imports of wind and solar rise, the other generating technologies give them up, nothing else moves
Tq = T.copy()
extra = ["IMP_C27", "IMP_B06"]
Tq = pd.concat([Tq, pd.DataFrame(0.0, index=extra, columns=Tq.columns)])
gen = ["WindBL", "SolarP", "HydroBL", "OtherBL"]
for r_, base_ in (("IMP_C27", 0.5), ("IMP_B06", 0.5)):
    Tq.loc[r_, gen] = np.array([0.4, 0.3, 1.0, 6.0]) * base_ * 10
Tq.loc["IMP_GDT", gen] = [2.0, 1.0, 1.0, 20.0]
Tq.loc["VALU", gen] = Tq.loc["VALU", gen] + Tq.loc[extra, gen].sum()     # keep column balance irrelevant: only differences are checked
Tq.loc["OUTPUT", gen] = Tq.loc["OUTPUT", gen] + Tq.loc[extra, gen].sum()
save = {k: dict(v) for k, v in EQ.JRC_GWH_2022.items()}
EQ.JRC_GWH_2022["EST"] = {"wind": 8.0, "solar": 6.0}
Tn = EQ.apply_structural_equipment(Tq, "EST", "central", verbose=False)
EQ.JRC_GWH_2022.update(save)
imp_rows = [r for r in Tq.index if str(r).startswith("IMP_")]
for g_ in ("WindBL", "SolarP"):
    assert Tn.loc[imp_rows, g_].sum() > Tq.loc[imp_rows, g_].sum()
assert Tn.loc[imp_rows, "OtherBL"].sum() < Tq.loc[imp_rows, "OtherBL"].sum()
assert np.allclose(Tn.loc[imp_rows, gen].sum(axis=1), Tq.loc[imp_rows, gen].sum(axis=1))      # import row totals unchanged
assert np.allclose(Tn.loc["IMP_B06"], Tq.loc["IMP_B06"])                                       # fuel imports not touched
assert np.allclose(Tn.loc["OUTPUT"], Tq.loc["OUTPUT"]) and abs(Tn.loc["VALU", gen].sum() - Tq.loc["VALU", gen].sum()) < 1e-9
add_w = EQ.equipment_import_flow("EST", "wind", "central")
assert abs(add_w - 1300 * 0.60 * EQ.CRF / (0.28 * 8760) * 668) < 1e-9
print("structural equipment ok")

# ---- EXIOBASE case: the total import coefficient of wind and solar reaches the EXIOBASE value (or stays if already above)
Tq = Tq.copy(); _imp = [r for r in Tq.index if str(r).startswith("IMP_") and r != "IMP_OTHER"]
Tq.loc[_imp, "OtherBL"] *= 30; Tq.loc["VALU", "OtherBL"] += 0.0
Tx = EQ.apply_structural_equipment(Tq, "EST", "exiobase", verbose=False)
for g_, grp_ in (("WindBL", "wind"), ("SolarP", "solar")):
    s0_ = Tq.loc[_imp, g_].sum() / Tq.loc["OUTPUT", g_]; s1_ = Tx.loc[_imp, g_].sum() / Tx.loc["OUTPUT", g_]
    assert abs(s1_ - max(s0_, EQ.exiobase_direct("EST", grp_))) < 1e-9, (g_, s0_, s1_)
assert np.allclose(Tx.loc["OUTPUT"], Tq.loc["OUTPUT"])
print("exiobase case ok")
