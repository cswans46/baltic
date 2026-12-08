"""
Whole-economy emissions: build the non-electricity part of the environmental extension from the GTAP GDX files.

Why: the thesis' emission results (Sect. 5.3.1, Fig. 7, Fig. 8) are economy-wide.  The pipeline only writes D35 rows
(electricity technologies + gas/steam/AC), so every other sector has zero emissions and these comparisons cannot match.
Thesis Fig. 8 'indirect' emissions (EST 9.3, LVA 6.5 Mt) alone exceed the model's entire D35 total.

What it does: reads CO2 (MDF + MMF) and non-CO2 (EMI_IO, AR5 GWP) activity totals for every GTAP activity from the
same GDX files the build uses, maps GTAP activities to the table's sector codes (mapping.GTAP_TO_OECD), splits groups
over their member columns in proportion to the 2022 table OUTPUT, and writes <stem>_<EST|LVA|LTU>.csv with rows
CO2 / nonCO2 / GHG in tonnes.  Units are calibrated on D35: scale = (D35 tonnes in <code>2023_AEA_D35_GTAP_emissions.csv)
/ (GTAP D35 total in GDX units), so the GDX unit does not matter; the scale is printed and should be ~1 (tonnes) or
~1e6 (Mt in the GDX).

Use:  python make_other_emissions.py --tables_dir <dir with <code>2022_*_disaggregated.csv> --aea_dir <dir with
      <code>2023_AEA_D35_GTAP_emissions.csv> --out other_emissions   then   application.py --emissions_file other_emissions.csv
"""
from __future__ import annotations

import argparse
import glob
import os

import pandas as pd

from mapping import GTAP_TO_OECD

D35_PREFIXES = ("D_",)


def read_all_activity_totals(co2_gdx, nonco2_gdx, country_code, system_directory):
    """(co2, nonco2) Series indexed by GTAP activity (upper-case) for ALL activities of the country (GDX units)."""
    from gams import GamsWorkspace
    from jrc_allocation import _load_gwp_ar5

    ws = GamsWorkspace(system_directory=system_directory)
    gwp = _load_gwp_ar5(nonco2_gdx, country_code, system_directory)

    def collect(gdx, names, use_gwp):
        db = ws.add_database_from_gdx(str(gdx))
        syms = {str(s.name).upper(): s for s in db}
        out: dict[str, float] = {}
        for n in names:
            s = syms.get(n.upper())
            if s is None:
                continue
            for rec in s:
                k = tuple(str(x) for x in rec.keys)
                if len(k) == 3:
                    act, reg, gas = k[1], k[2], None
                elif len(k) == 4:
                    act, reg, gas = k[2], k[3], k[0]
                else:
                    continue
                if reg != country_code:
                    continue
                v = float(rec.value)
                if use_gwp and gas is not None:
                    if gas.upper() == "CO2":
                        continue
                    g = gwp.get(gas.upper())
                    if g is None:
                        continue
                    v *= g
                out[act.upper()] = out.get(act.upper(), 0.0) + v
        return pd.Series(out, dtype=float)

    return collect(co2_gdx, ["MDF", "MMF"], False), collect(nonco2_gdx, ["EMI_IO"], True)


def other_sector_emissions(co2, nonco2, table, d35_tonnes, d35_activities):
    """Rows CO2/nonCO2/GHG (tonnes) for the non-D35 columns of `table` (see module doc)."""
    cols = list(table.columns)
    out_row = table.loc["OUTPUT"].astype(float)
    res = {"CO2": pd.Series(0.0, index=cols), "nonCO2": pd.Series(0.0, index=cols)}
    scales = {}
    for key, ser in (("CO2", co2), ("nonCO2", nonco2)):
        ref = float(ser.reindex([a.upper() for a in d35_activities]).fillna(0.0).sum())
        if key == "CO2":
            scales[key] = d35_tonnes[key] / ref if ref > 0 else float("nan")
        else:
            # D35 non-CO2 is ~0 in the AEA file (scale would be 0), and the GDX unit factor is common to both gases
            scales[key] = scales["CO2"]
        mapped = {}
        for gtap, sector in GTAP_TO_OECD.items():
            if sector is None:
                continue
            members = sector if isinstance(sector, list) else [sector]
            if all(str(m).startswith(D35_PREFIXES) for m in members):
                continue
            mapped[gtap] = [m for m in members if m in cols]
        for gtap, members in mapped.items():
            v = float(ser.get(gtap.upper(), 0.0)) * (scales[key] if scales[key] == scales[key] else 0.0)
            if not members or v == 0.0:
                continue
            w = out_row[members].clip(lower=0)
            w = w / w.sum() if w.sum() > 0 else pd.Series(1 / len(members), index=members)
            res[key][members] += v * w.to_numpy()
    ext = pd.DataFrame(res).T
    ext.loc["GHG"] = ext.loc["CO2"] + ext.loc["nonCO2"]
    return ext, scales


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tables_dir", required=True)
    ap.add_argument("--aea_dir", required=True)
    ap.add_argument("--out", default="other_emissions.csv", help="stem; writes <stem>_<code>.csv")
    ap.add_argument("--key", default="eia_full_baseline")
    ap.add_argument("--co2_gdx", required=True)
    ap.add_argument("--nonco2_gdx", required=True)
    ap.add_argument("--gams_system_directory", default=r"C:\GAMS\51")
    ap.add_argument("--countries", default="EST,LVA,LTU")
    a = ap.parse_args(argv)
    # GAMS resolves relative paths against its temp workspace, so make them absolute first
    from pathlib import Path
    a.co2_gdx = str(Path(a.co2_gdx).resolve())
    a.nonco2_gdx = str(Path(a.nonco2_gdx).resolve())
    stem, ext = os.path.splitext(a.out)
    for c in a.countries.split(","):
        tf = sorted(glob.glob(os.path.join(a.tables_dir, f"{c}2022_{a.key}_disaggregated.csv")))
        if not tf:
            print(f"{c}: no 2022 table, skipped")
            continue
        table = pd.read_csv(tf[0], index_col=0)
        aea = pd.read_csv(os.path.join(a.aea_dir, f"{c}2023_AEA_D35_GTAP_emissions.csv"), index_col="GTAP_activity")
        d35 = {"CO2": float(aea["CO2_tonnes"].sum()), "nonCO2": float(aea["nonCO2_tCO2e"].sum())}
        co2, nonco2 = read_all_activity_totals(a.co2_gdx, a.nonco2_gdx, c, a.gams_system_directory)
        e, sc = other_sector_emissions(co2, nonco2, table, d35, list(aea.index))
        path = f"{stem}_{c}{ext or '.csv'}"
        e.to_csv(path)
        print(f"{c}: wrote {path}; unit scale CO2 {sc['CO2']:.4g}, nonCO2 {sc['nonCO2']:.4g}; "
              f"other-sector GHG {e.loc['GHG'].sum() / 1e6:.2f} Mt vs D35 {(d35['CO2'] + d35['nonCO2']) / 1e6:.2f} Mt")


if __name__ == "__main__":
    main()
