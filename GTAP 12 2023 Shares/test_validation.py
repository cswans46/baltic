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
