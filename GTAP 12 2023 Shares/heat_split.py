"""
Heat split: take district-heat / steam supply out of the thermal generating activities and put it into GDT.

Order of operations (user specification):
  1. GDT and the 11 generating activities are split first (application.py / GTAP-Power, unchanged).
  2. For every thermal type f (coal, gas, oil, other) a JRC-IDEES (2022) share s_f of the activity's output is heat
     (CHP heat + heat-only boilers):
         s_f = H_f p_h / (H_f p_h + E_f p_e)           H = heat GWh, E = net electricity GWh, p = price EUR/MWh
     The same share is used for the base-load and the peak-load activity of a fuel (CoalBL; GasBL, GasP; OilBL, OilP; OtherBL).
     Wind, solar, hydro and nuclear carry no heat.  The share does NOT come from GTAP's implied MWh x EUR/MWh.
  3. For each thermal activity k: its column (inputs) and its sales row (outputs) are split with s_k and moved to GDT:
         M[r, GDT] += s_k M[r, k];  M[r, k] *= (1 - s_k)                (cost structure: heat is produced with k's technology)
         DOM_GDT row += phi_k DOM_k row; DOM_k row *= (1 - phi_k)      (domestic sales; exports stay with k)
  4. The 2022 table is RAS-balanced (mode "full", repository routine) to the new output vector.
  5. The 2030 BAU is projected from the balanced table with projection.project_and_rebalance, i.e. RAS is run again
     after the projection; emissions are re-projected with constant intensity.
  6. 2022 emissions: the CHP-heat part of each thermal activity's emissions is moved to GDT (heat-only boiler
     emissions were allocated to GDT already).  CHP share is energy-based (CHP heat / (CHP heat + electricity)).

    python heat_split.py --tables_dir <results>/tables --src_key gtap_full --key gtapheat --out <dir> \
        --io_database_root <root> [--jrc_year 2022] [--shares_csv shares.csv]

Without the JRC workbooks (`--shares_csv` or `--placeholder`) it can be tested with given shares.  The shares file has
columns: country,fuel,s,s_chp  (fuel in coal,gas,oil,other).
"""
import argparse, glob, os, sys, types
for m in ["gams", "gams.transfer"]:
    sys.modules.setdefault(m, types.ModuleType(m))
import numpy as np
import pandas as pd
import projection as PJ
from ras_core import _ras_balance

# thesis Appendix 1 prices (EUR/MWh): (electricity, district heat)
PRICES = {"EST": (174.15, 82.19), "LVA": (220.0, 68.0), "LTU": (194.95, 75.10)}
THESIS_HEAT_MEUR = {"EST": 543.0, "LVA": 501.0, "LTU": 649.0}      # thesis Appendix 1 heat values (for comparison only)
FUEL_ACTIVITIES = {"coal": ["CoalBL"], "gas": ["GasBL", "GasP"], "oil": ["OilBL", "OilP"], "other": ["OtherBL"]}
CHP_FUELS = {"coal": ("Coal", "Lignite"), "gas": ("Gas", "Biogas", "DerivedGas", "RefineryGas"),
             "oil": ("Diesel", "FuelOil"), "other": ("BiomassWaste", "Waste")}
DH_FUELS = {"coal": ("EFCoal", "EFLignite"), "gas": ("EFGas", "EFBiogas", "EFDerivedGas"),
            "oil": ("EFDiesel", "EFFuelOil"), "other": ("EFWoodWaste", "EFWasteNR")}


def jrc_heat_shares(root, country, year, pattern="JRC-IDEES-2023_PowerGen_*.xlsx"):
    """Return DataFrame (index fuel) with columns elec_GWh, chp_heat_GWh, dh_heat_GWh, s, s_chp (JRC-IDEES PowerGen)."""
    import jrc_allocation as JA
    wb = JA.find_country_workbook(root, country, pattern)
    elec = JA.load_jrc_generation_groups(wb, year, country, include_heat=False)
    iso2 = JA.JRC_ISO2[country]
    chp = JA._jrc_code_values(pd.read_excel(wb, sheet_name="Thermal_CHP", header=None), year)
    dh = JA._jrc_code_values(pd.read_excel(wb, sheet_name="DistHeat", header=None), year)
    chp_p, dh_p = f"GenStm_CHP.GWh.{iso2}.PG.ConvThermal.CHP.", f"GenStm.GWh.{iso2}.DH.ConvThermal."
    rows = {}
    for f in FUEL_ACTIVITIES:
        hc = sum(chp.get(chp_p + k, 0.0) for k in CHP_FUELS[f])
        hd = sum(dh.get(dh_p + k, 0.0) for k in DH_FUELS[f])
        rows[f] = dict(elec_GWh=float(elec[f]), chp_heat_GWh=hc, dh_heat_GWh=hd)
    return _shares_from_energy(pd.DataFrame(rows).T, country)


def _shares_from_energy(df, country):
    pe, ph = PRICES[country]
    h = df["chp_heat_GWh"] + df["dh_heat_GWh"]
    df = df.copy()
    df["s"] = (h * ph / (h * ph + df["elec_GWh"] * pe)).fillna(0.0).clip(0, 0.95)
    df["s_chp"] = (df["chp_heat_GWh"] / (df["chp_heat_GWh"] + df["elec_GWh"])).fillna(0.0).clip(0, 0.95)  # energy basis
    return df


def split_heat(s0, country, s_by_fuel):
    """Move heat out of thermal activities into GDT and RAS-balance. Returns balanced 2022 table and activity shares."""
    techs, industry_cols, fd_cols = PJ.table_layout(s0)
    s = {a: float(s_by_fuel.get(f, 0.0)) for f, acts in FUEL_ACTIVITIES.items() for a in acts if a in s0.columns}
    M = s0.copy().astype(float)
    body = [r for r in M.index if r not in PJ.ACCOUNT_ROWS]      # includes VALU, taxes, IMP rows
    x = M.loc["OUTPUT"].copy()
    removed = {}
    for k, sk in s.items():
        if sk <= 0 or f"DOM_{k}" not in M.index:
            continue
        # sales row: domestic deliveries (all columns except TOTAL; exports stay with k)
        cols = [c for c in M.columns if c != "TOTAL" and c != "EXPO"]
        dom = M.loc[f"DOM_{k}", cols].sum()
        moved = min(sk * x[k], dom)
        phi = moved / dom if dom > 0 else 0.0
        M.loc["DOM_GDT", cols] += phi * M.loc[f"DOM_{k}", cols]
        M.loc[f"DOM_{k}", cols] *= (1 - phi)
        removed[k] = moved
    new_out = x.copy()
    for k, sk in s.items():                                        # columns: cost structure
        if sk <= 0:
            continue
        M.loc[body, "GDT"] += sk * M.loc[body, k]
        M.loc[body, k] *= (1 - sk)
        new_out["GDT"] += sk * x[k]
        new_out[k] = (1 - sk) * x[k]
    # accounting rows
    parts = [r for r in M.index if r not in PJ.ACCOUNT_ROWS and r != "VALU"]
    M.loc["TTL_INT_FNL", industry_cols] = M.loc[parts, industry_cols].sum(axis=0).to_numpy()
    M.loc["OUTPUT", industry_cols] = (M.loc["TTL_INT_FNL", industry_cols] + M.loc["VALU", industry_cols]).to_numpy()

    # RAS to the new output vector (full mode, same margins logic as the projection)
    bal_rows = [r for r in M.index if r not in PJ.ACCOUNT_ROWS]
    bal_cols = industry_cols + fd_cols
    seed = M.loc[bal_rows, bal_cols].to_numpy(float)
    row_t = seed.sum(axis=1)
    for i, r in enumerate(bal_rows):
        if r.startswith("DOM_") and r[4:] in new_out.index:
            row_t[i] = new_out[r[4:]]          # a sector's sales equal its (new) output
    col_t = seed.sum(axis=0)
    n = len(industry_cols)
    col_t[:n] = new_out[industry_cols].to_numpy()
    need = row_t.sum() - col_t[:n].sum()
    fdsum = col_t[n:].sum()
    col_t[n:] *= need / fdsum
    bal, hist, it, err = _ras_balance(seed=seed, row_targets=row_t, col_targets=col_t, country=country, mode="full",
                                      blend=0.0, max_iter=5000, tol=1e-9)
    out = M.copy()
    out.loc[bal_rows, bal_cols] = bal
    out.loc["TTL_INT_FNL", industry_cols] = out.loc[parts, industry_cols].sum(axis=0).to_numpy()
    out.loc["OUTPUT", industry_cols] = (out.loc["TTL_INT_FNL", industry_cols] + out.loc["VALU", industry_cols]).to_numpy()
    for f in fd_cols:
        old = s0.loc[body, f].sum()
        ratio = out.loc[body, f].sum() / old if old else 1.0
        for acc in PJ.ACCOUNT_ROWS:
            out.loc[acc, f] = s0.loc[acc, f] * ratio
    out.loc[body, "TOTAL"] = out.loc[body, bal_cols].sum(axis=1).to_numpy()
    for acc in PJ.ACCOUNT_ROWS:
        old_ind = s0.loc[acc, industry_cols].sum()
        out.loc[acc, "TOTAL"] = s0.loc[acc, "TOTAL"] * (out.loc[acc, industry_cols].sum() / old_ind if old_ind else 1.0)
    print(f"{country}: heat split RAS ({it} iterations, max error {err:.2e}); heat moved to GDT "
          f"{sum(removed.values()):.1f} (table units); total output {x[industry_cols].sum():.1f} -> {out.loc['OUTPUT', industry_cols].sum():.1f}")
    return out, s, removed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tables_dir", required=True); ap.add_argument("--src_key", default="gtap_full")
    ap.add_argument("--key", default="gtapheat"); ap.add_argument("--out", required=True)
    ap.add_argument("--io_database_root", default=None, help="folder with <ISO3>/ JRC-IDEES workbooks")
    ap.add_argument("--jrc_year", type=int, default=2022)
    ap.add_argument("--jrc_powergen_pattern", default="JRC-IDEES-2023_PowerGen_*.xlsx")
    ap.add_argument("--shares_csv", default=None, help="country,fuel,s,s_chp (skip the JRC workbooks)")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    given = pd.read_csv(a.shares_csv) if a.shares_csv else None
    summ = []
    for c in ["EST", "LVA", "LTU"]:
        g = lambda pat: sorted(glob.glob(os.path.join(a.tables_dir, pat.format(c=c, k=a.src_key))))[0]
        s0 = pd.read_csv(g("{c}2022_{k}_baseline_disaggregated.csv"), index_col=0)
        e22 = pd.read_csv(g("{c}2022_{k}_baseline_emissions_2022.csv"), index_col=0)
        if given is not None:
            sh = given[given.country == c].set_index("fuel")[["s", "s_chp"]]
        else:
            if not a.io_database_root:
                sys.exit("need --io_database_root (JRC-IDEES PowerGen workbooks) or --shares_csv")
            sh = jrc_heat_shares(a.io_database_root, c, a.jrc_year, a.jrc_powergen_pattern)
            sh.to_csv(os.path.join(a.out, f"{c}_heat_shares_JRC{a.jrc_year}.csv"))
        print(c, "heat shares (share of each thermal activity's output moved to GDT):\n", sh[["s", "s_chp"]].round(3).to_string())
        new0, s, removed = split_heat(s0, c, sh["s"].to_dict())
        # emissions: CHP-heat part of thermal emissions to GDT
        e_new = e22.copy().astype(float)
        for f, acts in FUEL_ACTIVITIES.items():
            for k in acts:
                if k in e_new.columns:
                    sc = float(sh["s_chp"].get(f, 0.0))
                    e_new["GDT"] += sc * e_new[k]; e_new[k] *= (1 - sc)
        bau, _ = PJ.project_and_rebalance(new0, f"{c} 2030 BAU (heat split)", c, ras_balance=_ras_balance, mode="full")   # RAS after projection
        e30, _ = PJ.project_emissions(e_new, new0, bau)
        base = f"{c}2022_{a.key}_baseline"
        new0.to_csv(os.path.join(a.out, f"{base}_disaggregated.csv")); bau.to_csv(os.path.join(a.out, f"{base}_disaggregated_2030BAU.csv"))
        e_new.to_csv(os.path.join(a.out, f"{base}_emissions_2022.csv")); e30.to_csv(os.path.join(a.out, f"{base}_emissions_2030BAU.csv"))
        summ.append(dict(country=c, heat_moved=sum(removed.values()), GDT_before=s0.loc["OUTPUT", "GDT"], GDT_after=new0.loc["OUTPUT", "GDT"],
                         thesis_heat_MEUR=THESIS_HEAT_MEUR[c]))
    pd.DataFrame(summ).to_csv(os.path.join(a.out, "heat_split_summary.csv"), index=False)
    print(pd.DataFrame(summ).to_string(index=False))
    print("Compare 'heat_moved' (table units: check whether million USD or EUR) with the thesis heat values (M EUR).")


if __name__ == "__main__":
    main()
