"""Smoke/integration test of validate_against_thesis.py on the toy table of test_scenarios.py."""
import os, tempfile
import pandas as pd
import test_scenarios as ts          # builds the toy table `T` (and runs its own checks)
import scenarios as S
import validate_against_thesis as V

tmp = tempfile.mkdtemp()
res, out = os.path.join(tmp, "res"), os.path.join(tmp, "rep")
os.makedirs(res)
e = pd.Series(0.1, index=S.IOModel(ts.T).sectors)
for c in S.COUNTRIES:
    summ, _, _ = S.run_quantity_scenarios(ts.T, ts.T, c, e, e)
    summ.to_csv(f"{res}/{c}_quantity_scenarios.csv")
    ps, pr = S.run_price_set(ts.T, c)
    ps.to_csv(f"{res}/{c}_price_scenarios.csv"); pr.to_csv(f"{res}/{c}_price_by_sector.csv")

assert V.main(["--results", res, "--out", out, "--price_json", "none"]) == 0
df = pd.read_csv(f"{out}/validation_report.csv", keep_default_na=False)
assert set(df.status) <= {"PASS", "WARN", "FAIL", "N/A"}
a = df[df.layer == "A"]
assert (a.status != "FAIL").all(), a[a.status == "FAIL"]                      # parameter layer must be clean
assert (a.status == "PASS").sum() > 70
b = df[df.layer == "B"]
assert (b.status != "N/A").sum() > 40                                         # results layer actually evaluated
assert os.path.exists(f"{out}/validation_report.md")
# strict mode flags the (meaningless) toy results as failures
assert V.main(["--results", res, "--out", out, "--price_json", "none", "--strict"]) == 1
print("validation tests passed")

# ---- diagnose_results.py runs on the toy tables
import diagnose_results as D
d = tempfile.mkdtemp()
for c in S.COUNTRIES:
    ts.T.to_csv(f"{d}/{c}2022_x_disaggregated.csv"); ts.T.to_csv(f"{d}/{c}2022_x_disaggregated_2030BAU.csv")
    em = pd.DataFrame([ts.T.loc["OUTPUT"] * 0.1], index=["GHG"])
    em.to_csv(f"{d}/{c}2022_x_emissions_2022.csv"); em.to_csv(f"{d}/{c}2022_x_emissions_2030BAU.csv")
import contextlib, io
with contextlib.redirect_stdout(io.StringIO()):
    assert D.main(["--tables_dir", d, "--out", d + "/o"]) == 0
assert os.path.exists(f"{d}/o/EST_diag_table8_channels.csv")
t8 = pd.read_csv(f"{d}/o/EST_diag_table8_channels.csv")
# decomposition reproduces the model's own change in output
m = S.IOModel(ts.T); y1 = m.final_demand(ts.T); y2 = m.final_demand(S.scenario_table(ts.T, "EST", "S2"))
assert abs(t8[(t8.scenario == "S2") & t8.structure.str.startswith("GTAP")].d_output.sum() - (m.output(y2).sum() - m.output(y1).sum())) < 1e-6
# T&D handling: P4 must fall when renewables get cheaper and the RES-E weights are used
ps, _ = S.run_price_set(ts.T, "EST", tnd_mode="average")
assert ps.loc["P4", "dHPI_%"] < ps.loc["P1", "dHPI_%"]
print("diagnose tests passed")

# ---- compare_output_shares.py
import compare_output_shares as CO
with contextlib.redirect_stdout(io.StringIO()):
    assert CO.main(["--tables_dir", d, "--out", d + "/o2"]) == 0
for f in ("output_share_comparison.csv", "output_share_heatmap.png", "output_share_heatmap.xlsx", "EST_output_shares.csv", "EST_output_shares_by_activity.csv"):
    assert os.path.exists(f"{d}/o2/{f}"), f
sh = pd.read_csv(f"{d}/o2/EST_output_shares.csv", index_col=0)
assert abs(sh["OUTPUT | model 2030 BAU"].sum() - 100) < 1e-6 and abs(sh["DEMAND | thesis Table 6 RES-E"].sum() - 100) < 1e-6
print("output-share tests passed")
