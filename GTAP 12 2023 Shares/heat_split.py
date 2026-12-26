"""
Heat split: take district-heat / steam supply out of the thermal generating activities and put it into its own
sector HEAT (default) or into GDT (--heat_sector gdt).

Order of operations:
  1. GDT and the 11 generating activities are split first (application.py / GTAP-Power, unchanged).
  2. For every thermal type f (coal, gas, oil, other), JRC-IDEES 2022 gives the share of the activity that is heat
     (CHP heat + heat-only boilers); the same share is used for base load and peak load of a fuel
     (CoalBL; GasBL, GasP; OilBL, OilP; OtherBL); wind, solar, hydro, nuclear carry no heat.  Two shares:
         s_f   = H_f p_h / (H_f p_h + E_f p_e)       value share (H heat GWh, E net electricity GWh, p EUR/MWh, thesis App. 1 prices)
         phi_f = (CO2_H + theta CO2_CHP) / (CO2_E + CO2_CHP + CO2_H)      fuel-input share, JRC EmissionBalance (fuel burned),
                 theta = CHP heat / (CHP heat + CHP electricity)   (energy method)
     The shares do not come from GTAP's implied MWh x EUR/MWh.
  3. Each thermal activity k is split input by input: fuel-supplier rows r (coal B05; gas B06, GDT; oil C19; other A02, E, C16)
     use phi_f, every other row (materials, services, value added, taxes, imports) uses s_f:
         M[r, T] += s_rk M[r, k];  M[r, k] *= (1 - s_rk)                    T = HEAT or GDT
         moved_k = sum_r s_rk M[r, k]:  x_T += moved_k,  x_k -= moved_k
         cap: moved heat of a fuel group <= JRC heat GWh x thesis heat price (x USD/EUR), i.e. the thesis Appendix 1 heat value
         DOM_T row += (moved_k/dom_k) DOM_k row; DOM_k row *= (1 - moved_k/dom_k)    (domestic sales; exports stay with k)
  4. The 2022 table is RAS-balanced (mode "full", repository routine) to the new output vector.
  5. The 2030 BAU is projected with projection.project_and_rebalance, i.e. RAS is run again after the projection;
     HEAT grows with w g_GDT + (1-w) g_ELEC, w = boiler heat / (boiler heat + CHP heat) (growth.set_heat_boiler_share).
     Emissions are re-projected with constant intensity.
  6. 2022 emissions: the CHP-heat part theta CO2_CHP/(CO2_E + CO2_CHP) of each thermal activity's CO2 moves to HEAT, and so
     do the heat-only boiler emissions that application.py allocated to GDT.

    python heat_split.py --tables_dir <results>/tables --src_key gtap_full --key gtapheat --out <dir> \
        --io_database_root <root> [--jrc_year 2022] [--shares_csv shares.csv] [--heat_sector separate|gdt]

Without the JRC workbooks the shares file (--shares_csv) can be given; columns:
country,fuel,s,s_fuel,s_chp,boiler_share  (fuel in coal,gas,oil,other; s_fuel optional = s; boiler_share per country).
"""
import argparse, glob, os, sys, types
for m in ["gams", "gams.transfer"]:
    sys.modules.setdefault(m, types.ModuleType(m))
import numpy as np
import pandas as pd
import projection as PJ
from jrc_refit import refit_generation
from ras_core import _ras_balance

# thesis Appendix 1 prices (EUR/MWh): (electricity, district heat)
PRICES = {"EST": (174.15, 82.19), "LVA": (220.0, 68.0), "LTU": (194.95, 75.10)}
THESIS_HEAT_MEUR = {"EST": 543.0, "LVA": 501.0, "LTU": 649.0}      # thesis Appendix 1 heat values (for comparison only)
FOLDER = {"EST": "Estonia", "LVA": "Latvia", "LTU": "Lithuania"}
FUEL_ACTIVITIES = {"coal": ["CoalBL"], "gas": ["GasBL", "GasP"], "oil": ["OilBL", "OilP"], "other": ["OtherBL"]}
CHP_FUELS = {"coal": ("Coal", "Lignite"), "gas": ("Gas", "Biogas", "DerivedGas", "RefineryGas"),
             "oil": ("Diesel", "FuelOil"), "other": ("BiomassWaste", "Waste")}
FUEL_ROWS = {"coal": {"B05"}, "gas": {"B06", "GDT"}, "oil": {"C19"}, "other": {"A02", "E", "C16"}}   # fuel-supplier sectors per fuel group
DH_FUELS = {"coal": ("EFCoal", "EFLignite"), "gas": ("EFGas", "EFBiogas", "EFDerivedGas"),
            "oil": ("EFDiesel", "EFFuelOil"), "other": ("EFWoodWaste", "EFWasteNR")}


def jrc_heat_shares(root, country, year, pattern="JRC-IDEES-2023_PowerGen_*.xlsx",
                    eb_pattern="JRC-IDEES-2023_EmissionBalance_*.xlsx"):
    """DataFrame (index fuel): GWh and CO2 by plant type, value share s, fuel-input share s_fuel, CHP-emission share s_chp;
    attrs['boiler_share'] = boiler heat / (boiler + CHP heat)."""
    import jrc_allocation as JA
    folder = FOLDER[country]                                   # JRC workbooks sit in <root>\Estonia, \Latvia, \Lithuania
    wb = JA.find_country_workbook(root, folder, pattern)
    ebw = JA.find_country_workbook(root, folder, eb_pattern)
    elec = JA.load_jrc_generation_groups(wb, year, country, include_heat=False)
    iso2 = JA.JRC_ISO2[country]
    chp = JA._jrc_code_values(pd.read_excel(wb, sheet_name="Thermal_CHP", header=None), year)
    dh = JA._jrc_code_values(pd.read_excel(wb, sheet_name="DistHeat", header=None), year)
    chp_p, dh_p = f"GenStm_CHP.GWh.{iso2}.PG.ConvThermal.CHP.", f"GenStm.GWh.{iso2}.DH.ConvThermal."
    # CHP net electricity by fuel (needed for theta); the code prefix is looked up in the sheet
    el_pref = [c for c in chp if c.startswith("GenNetElc") and f".{iso2}." in c and ".CHP." in c]
    el_prefix = el_pref[0][:el_pref[0].rindex(".") + 1] if el_pref else None
    if el_prefix is None:
        print(f"{country}: WARNING no CHP electricity codes (GenNetElc*.CHP.*) in sheet Thermal_CHP; theta uses total thermal electricity")
    co2 = {sh: JA.load_jrc_emission_balance_co2_groups(ebw, sh, year) for sh in ("TI_EHG_E_E", "TI_EHG_CHP_E", "TI_EHG_H_E")}
    rows = {}
    for f in FUEL_ACTIVITIES:
        hc = sum(chp.get(chp_p + k, 0.0) for k in CHP_FUELS[f])
        hd = sum(dh.get(dh_p + k, 0.0) for k in DH_FUELS[f])
        ec = sum(chp.get(el_prefix + k, 0.0) for k in CHP_FUELS[f]) if el_prefix else float(elec[f])
        rows[f] = dict(elec_GWh=float(elec[f]), chp_heat_GWh=hc, chp_elec_GWh=ec, dh_heat_GWh=hd,
                       co2_E=float(co2["TI_EHG_E_E"][f]), co2_CHP=float(co2["TI_EHG_CHP_E"][f]), co2_H=float(co2["TI_EHG_H_E"][f]))
    df = _shares_from_energy(pd.DataFrame(rows).T, country)
    df.attrs["boiler_share"] = boiler_share(df)
    return df


def boiler_share(df):
    d, c = float(df["dh_heat_GWh"].sum()), float(df["chp_heat_GWh"].sum())
    return d / (d + c) if d + c > 0 else 0.0


def _shares_from_energy(df, country):
    pe, ph = PRICES[country]
    h = df["chp_heat_GWh"] + df["dh_heat_GWh"]
    df = df.copy()
    df["s"] = (h * ph / (h * ph + df["elec_GWh"] * pe)).fillna(0.0).clip(0, 0.95)                    # value share (non-fuel inputs)
    theta = (df["chp_heat_GWh"] / (df["chp_heat_GWh"] + df["chp_elec_GWh"])).fillna(0.0).clip(0, 1)  # CHP heat share of CHP fuel
    tot = df["co2_E"] + df["co2_CHP"] + df["co2_H"]
    df["s_fuel"] = ((df["co2_H"] + theta * df["co2_CHP"]) / tot).fillna(0.0).clip(0, 0.95)           # fuel-input share
    df["s_chp"] = (theta * df["co2_CHP"] / (df["co2_E"] + df["co2_CHP"])).fillna(0.0).clip(0, 0.95)  # CHP heat part of thermal CO2
    return df


def add_heat_sector(s0):
    """Insert an empty HEAT activity (column HEAT, rows DOM_HEAT and IMP_HEAT) right after GDT."""
    M = s0.copy().astype(float)
    cols = list(M.columns); i = cols.index("GDT") + 1
    M.insert(i, "HEAT", 0.0)
    idx = list(M.index)
    for new, after in (("DOM_HEAT", "DOM_GDT"), ("IMP_HEAT", "IMP_GDT")):
        j = idx.index(after) + 1
        M = pd.concat([M.iloc[:j], pd.DataFrame(0.0, index=[new], columns=M.columns), M.iloc[j:]])
        idx = list(M.index)
    return M


def split_heat(s0, country, s_by_fuel, target="HEAT", fuel_by_fuel=None, cap_by_fuel=None):
    """Move heat out of thermal activities into `target` (HEAT = own sector, GDT = merged) and RAS-balance."""
    if target == "HEAT" and "HEAT" not in s0.columns:
        s0 = add_heat_sector(s0)
    techs, industry_cols, fd_cols = PJ.table_layout(s0)
    s = {a: float(s_by_fuel.get(f, 0.0)) for f, acts in FUEL_ACTIVITIES.items() for a in acts if a in s0.columns}
    M = s0.copy().astype(float)
    body = [r for r in M.index if r not in PJ.ACCOUNT_ROWS]      # includes VALU, taxes, IMP rows
    x = M.loc["OUTPUT"].copy()
    removed = {}
    fsrc = fuel_by_fuel if fuel_by_fuel is not None else s_by_fuel
    act_fuel = {a_: f for f, acts in FUEL_ACTIVITIES.items() for a_ in acts}
    vec = {}
    for k, sk in s.items():                       # share of every input row r moved to the heat activity
        f = act_fuel[k]
        v = pd.Series(sk, index=body)
        for r_ in body:
            if r_.startswith(("DOM_", "IMP_")) and r_.split("_", 1)[1] in FUEL_ROWS[f]:
                v[r_] = float(fsrc.get(f, sk))
        vec[k] = v
    moved_k = {k: float((vec[k] * M.loc[body, k]).sum()) for k in s if s[k] > 0 and f"DOM_{k}" in M.index}
    # cap: the heat taken out of a fuel group cannot exceed the JRC heat volume x heat price (thesis Appendix 1 value);
    # GTAP's output of the activities then only decides how that value is shared between the activities of the group
    for f, cap in (cap_by_fuel or {}).items():
        ks = [k for k in moved_k if act_fuel[k] == f]
        tot = sum(moved_k[k] for k in ks)
        if ks and tot > cap >= 0:
            print(f"   {country}: {f}: heat from the GTAP shares {tot:.1f} exceeds the JRC heat value {cap:.1f}; scaled to the JRC value")
            for k in ks:
                vec[k] = vec[k] * (cap / tot); moved_k[k] *= cap / tot
    cols = [c for c in M.columns if c != "TOTAL" and c != "EXPO"]
    for k in list(moved_k):                       # sales rows (domestic deliveries; exports stay with k)
        dom = M.loc[f"DOM_{k}", cols].sum()
        if moved_k[k] > 0.98 * dom:               # heat cannot exceed the domestic sales of k: scale the whole input split down
            print(f"   {country}: {k}: heat value {moved_k[k]:.1f} exceeds 98% of its domestic sales {dom:.1f}; capped")
            vec[k] = vec[k] * (0.98 * dom / moved_k[k]); moved_k[k] = 0.98 * dom
        mv = moved_k[k]
        phi = mv / dom if dom > 0 else 0.0
        M.loc[f"DOM_{target}", cols] += phi * M.loc[f"DOM_{k}", cols]
        M.loc[f"DOM_{k}", cols] *= (1 - phi)
        removed[k] = mv
    new_out = x.copy()
    for k in moved_k:                             # columns: cost structure, input by input
        m_ = M.loc[body, k] * vec[k]
        M.loc[body, target] += m_
        M.loc[body, k] -= m_
        new_out[target] += moved_k[k]
        new_out[k] = x[k] - moved_k[k]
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
    # a sector with positive target but no sales left cannot be scaled by RAS: restore a thin copy of its original sales pattern
    for i, r in enumerate(bal_rows):
        if row_t[i] > 0 and seed[i].sum() <= 0:
            pat = s0.reindex(index=[r], columns=bal_cols).fillna(0.0).to_numpy(float)[0] if r in s0.index else np.zeros(len(bal_cols))
            if pat.sum() <= 0 and "EXPO" in bal_cols:
                pat = np.zeros(len(bal_cols)); pat[bal_cols.index("EXPO")] = 1.0
            seed[i] = pat / max(pat.sum(), 1e-12) * row_t[i] * 1e-6
            print(f"   {country}: row {r} had no sales left after the split (target {row_t[i]:.2f}); thin copy of its original sales pattern restored before RAS")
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
    print(f"{country}: heat split RAS ({it} iterations, max error {err:.2e}); heat moved to {target} "
          f"{sum(removed.values()):.1f} (table units); total output {x[industry_cols].sum():.1f} -> {out.loc['OUTPUT', industry_cols].sum():.1f}")
    return out, s, removed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tables_dir", required=True); ap.add_argument("--src_key", default="gtap_full")
    ap.add_argument("--key", default="gtapheat"); ap.add_argument("--out", required=True)
    ap.add_argument("--io_database_root", default=None, help="folder with <ISO3>/ JRC-IDEES workbooks")
    ap.add_argument("--jrc_year", type=int, default=2022)
    ap.add_argument("--jrc_powergen_pattern", default="JRC-IDEES-2023_PowerGen_*.xlsx")
    ap.add_argument("--jrc_emission_balance_pattern", default="JRC-IDEES-2023_EmissionBalance_*.xlsx")
    ap.add_argument("--no_cap", dest="cap_to_jrc_value", action="store_false", help="do not cap the heat at the JRC heat value (volume x thesis heat price)")
    ap.add_argument("--eur_usd", type=float, default=1.053, help="USD per EUR, 2022 average (table units are million USD)")
    ap.add_argument("--heat_sector", choices=["separate", "gdt"], default="separate", help="heat as its own sector HEAT (default) or merged into GDT")
    ap.add_argument("--jrc_shares_dir", default=None, help="folder with <ISO3>_JRC_output_shares.csv (written by application.py --tech_columns jrc): "
                    "after the split the generating activities are refitted to these electricity-only JRC output shares")
    ap.add_argument("--equip_case", choices=["low", "central", "high", "exiobase"], default=None,
                    help="put the annualised imported equipment of wind and solar into the 2022 table (equipment_imports.apply_structural_equipment) "
                         "before the 2030 projection; use a different --key for the result")
    ap.add_argument("--shares_csv", default=None, help="country,fuel,s,s_chp (skip the JRC workbooks)")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    given = pd.read_csv(a.shares_csv) if a.shares_csv else None
    summ = []
    for c in ["EST", "LVA", "LTU"]:
        g = lambda pat: sorted(glob.glob(os.path.join(a.tables_dir, pat.format(c=c, k=a.src_key))))[0]
        s0 = pd.read_csv(g("{c}2022_{k}_baseline_disaggregated.csv"), index_col=0)
        e22 = pd.read_csv(g("{c}2022_{k}_baseline_emissions_2022.csv"), index_col=0)
        if given is not None:
            gc = given[given.country == c].set_index("fuel")
            sh = gc[["s", "s_chp"]].copy(); sh["s_fuel"] = gc["s_fuel"] if "s_fuel" in gc else gc["s"]
            for col_ in ("chp_heat_GWh", "dh_heat_GWh"):
                if col_ in gc: sh[col_] = gc[col_]
            if "boiler_share" not in gc:
                sys.exit("shares_csv needs a boiler_share column (boiler heat / (boiler + CHP heat))")
            wb_ = float(gc["boiler_share"].iloc[0])
        else:
            if not a.io_database_root:
                sys.exit("need --io_database_root (JRC-IDEES PowerGen workbooks) or --shares_csv")
            sh = jrc_heat_shares(a.io_database_root, c, a.jrc_year, a.jrc_powergen_pattern, a.jrc_emission_balance_pattern)
            wb_ = sh.attrs["boiler_share"]
            sh.to_csv(os.path.join(a.out, f"{c}_heat_shares_JRC{a.jrc_year}.csv"))
        print(c, "heat shares (value share s, fuel-input share s_fuel, CHP emission share s_chp); boiler share w = %.3f:\n" % wb_, sh[["s", "s_fuel", "s_chp"]].round(3).to_string())
        import growth as GR; GR.set_heat_boiler_share(c, wb_)
        tgt = "HEAT" if a.heat_sector == "separate" else "GDT"
        cap = None
        if a.cap_to_jrc_value and {"chp_heat_GWh", "dh_heat_GWh"} <= set(sh.columns):
            ph = PRICES[c][1]                                           # EUR/MWh
            cap = {f: float((sh.loc[f, "chp_heat_GWh"] + sh.loc[f, "dh_heat_GWh"]) * ph / 1000.0 * a.eur_usd) for f in sh.index}   # GWh x EUR/MWh = kEUR -> M EUR -> M USD
            print(f"{c}: JRC heat value by fuel (table units, M USD): " + ", ".join(f"{f} {v:.1f}" for f, v in cap.items()) + f"  | total {sum(cap.values()):.1f} = {sum(cap.values())/a.eur_usd:.1f} M EUR (thesis {THESIS_HEAT_MEUR[c]:.0f})")
        new0, s, removed = split_heat(s0, c, sh["s"].to_dict(), tgt, sh["s_fuel"].to_dict(), cap)
        if a.jrc_shares_dir:
            fn = os.path.join(a.jrc_shares_dir, f"{c}_JRC_output_shares.csv")
            if not os.path.exists(fn):
                sys.exit(f"{fn} not found: build with TECH_COLUMNS=jrc (application.py --tech_columns jrc) before the heat split")
            new0 = refit_generation(new0, pd.read_csv(fn, index_col=0).iloc[:, 0], country=c)
        if a.equip_case:
            import equipment_imports as EQ
            new0 = EQ.apply_structural_equipment(new0, c, a.equip_case)
        # emissions: CHP-heat part of thermal emissions to GDT
        e_new = e22.copy().astype(float)
        if tgt == "HEAT":
            e_new.insert(list(e_new.columns).index("GDT") + 1, "HEAT", 0.0)
            e_new["HEAT"] += e_new["GDT"]; e_new["GDT"] = 0.0     # the CO2 allocated to GDT is that of heat-only boilers
        for f, acts in FUEL_ACTIVITIES.items():
            for k in acts:
                if k in e_new.columns:
                    sc = float(sh["s_chp"].get(f, 0.0))
                    e_new[tgt] += sc * e_new[k]; e_new[k] *= (1 - sc)
        bau, _ = PJ.project_and_rebalance(new0, f"{c} 2030 BAU (heat split)", c, ras_balance=_ras_balance, mode="full")   # RAS after projection
        e30, _ = PJ.project_emissions(e_new, new0, bau)
        base = f"{c}2022_{a.key}_baseline"
        new0.to_csv(os.path.join(a.out, f"{base}_disaggregated.csv")); bau.to_csv(os.path.join(a.out, f"{base}_disaggregated_2030BAU.csv"))
        e_new.to_csv(os.path.join(a.out, f"{base}_emissions_2022.csv")); e30.to_csv(os.path.join(a.out, f"{base}_emissions_2030BAU.csv"))
        summ.append(dict(country=c, heat_moved=sum(removed.values()), GDT_output=new0.loc["OUTPUT", "GDT"], heat_sector_output=new0.loc["OUTPUT", tgt],
                         thesis_heat_MEUR=THESIS_HEAT_MEUR[c]))
    pd.DataFrame(summ).to_csv(os.path.join(a.out, "heat_split_summary.csv"), index=False)
    print(pd.DataFrame(summ).to_string(index=False))
    print("Compare 'heat_moved' (table units: check whether million USD or EUR) with the thesis heat values (M EUR).")


if __name__ == "__main__":
    main()
