"""
Run the scenario runner for a set of demand / export growth cases and structural alternatives and collect the results.

    python run_cases.py --out scenario_results_gtapheat_mixedsecdem_cases --sec_csv elec_sector_growth_ref2020_exports.csv \
           -- --tables_dir "<root>\\Disaggregated IO" --key gtapheat --price_json ... --pwt ... --tim ... --adequacy_json ...

Everything after `--` is passed to run_scenarios.py unchanged (inputs shared by all cases); the case-specific options are added here.

Cases (all use the demand-basis NECP mix, balanced technologies, mixed growth closure unless stated):
  est        electricity exports at the median of the monthly-data forecast (central case)
  est_lo     ... at the 10th percentile of the forecast (wild-bootstrap, forecast_electricity_trade.py)
  est_hi     ... at the 90th percentile
  natfd      exports grow like national final electricity consumption (REF2020 group TOTAL)
  ec         exports grow like exports of goods and services (EC Autumn 2025)
  flat       exports kept at their 2022 level
  thesis     final demand AND exports grown at the thesis rates (thesis Eq. 67-71: sector GVA factors, electricity technologies by the
             thesis consumption factor; Table 4 BAU shares); no sector-level electricity growth.  Run on the generation basis like every
             other growth case, so that it isolates the growth assumption; the demand basis is the separate case 'demandbasis'
  demandbasis central case, NECP mix imposed on final demand for electricity only (thesis basis); every other case uses the generation basis
  thesiscost central case, every generating technology given the same intermediate share (thesis Eq. 17-18)
  pricefixed central case, price model with imported inputs at price 1 (legacy; the default prices imports like the domestic product)
"""
import argparse, os, subprocess, sys, json

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = ["--balance_techs", "--thesis_bau", "keep", "--fd_growth", "mixed"]
CASES = {
    "est":       (["--necp_basis", "generation", "--export_case", "est"], True),
    "est_lo":    (["--necp_basis", "generation", "--export_case", "est_lo"], True),
    "est_hi":    (["--necp_basis", "generation", "--export_case", "est_hi"], True),
    "natfd":     (["--necp_basis", "generation", "--export_case", "natfd"], True),
    "ec":        (["--necp_basis", "generation", "--export_case", "ec"], True),
    "flat":      (["--necp_basis", "generation", "--export_case", "flat"], True),
    "thesis":    (["--balance_techs", "--thesis_bau", "thesis", "--necp_basis", "generation"], False),
    "demandbasis": (["--necp_basis", "demand", "--export_case", "est"], True),
    "thesiscost": (["--necp_basis", "generation", "--export_case", "est", "--thesis_cost_structure"], True),
    "pricefixed": (["--necp_basis", "generation", "--export_case", "est", "--price_imports", "fixed"], True),
}


def main():
    argv = sys.argv[1:]
    common = []
    if "--" in argv:
        i = argv.index("--"); common = argv[i + 1:]; argv = argv[:i]
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--sec_csv", required=True)
    ap.add_argument("--only", default=None, help="comma-separated subset of cases")
    a = ap.parse_args(argv)
    names = a.only.split(",") if a.only else list(CASES)
    os.makedirs(a.out, exist_ok=True)
    for n in names:
        extra, uses_csv = CASES[n]
        out = os.path.join(a.out, n)
        cmd = [sys.executable, os.path.join(HERE, "run_scenarios.py"), "--out", out] + common
        cmd += (BASE + ["--elec_sector_csv", a.sec_csv] + extra) if uses_csv else extra
        print(f"======= case {n}: {' '.join(extra)}", flush=True)
        r = subprocess.run(cmd, cwd=HERE)
        if r.returncode:
            print(f"*** case {n} failed (exit {r.returncode}); continuing", flush=True)
    json.dump({n: CASES[n][0] for n in names}, open(os.path.join(a.out, "cases.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
