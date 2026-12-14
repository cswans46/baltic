import sys
from argparse import ArgumentParser
from pathlib import Path
import matplotlib
matplotlib.use("Agg")   # write PNG files without opening a window
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from import_shares import (
    load_country_eia_workbook,
    create_import_alternatives,
    save_import_alternatives,
)

from shares_gams import ACTIVITIES, FACTOR_INPUTS, main as calculate_shares
from ras_core import _ras_balance
from run_projection import run_projection
from jrc_allocation import (
    allocate_oecd_aea_emissions,
    build_jrc_output_shares,
    find_country_workbook,
    load_gtap_emissions_weights,
    GTAP_GENERATING_ACTIVITIES,
)

COUNTRY_CODES = {
    "Latvia": "LVA",
    "Lithuania": "LTU",
    "Estonia": "EST",
}

# Every GTAP electricity activity (incl. GDT) becomes its own IO sector.
# New IO labels: rows DOM_<tech>, columns <tech>.


def parse_args(args=None):
    parser = ArgumentParser(add_help=True)

    parser.add_argument(
        "--io_database_root",
        default=r"D:\Research\Baltic Paper Daria\Carl - Baltic states methodology",
        help="Root directory containing the country folders.",
    )
    parser.add_argument("--ras_rows_to_output", action="store_true",
                        help="full-mode RAS: row target of every generating technology = its column OUTPUT (row/column balance "
                             "at technology level); the default keeps the row totals produced by the disaggregation")
    parser.add_argument("--year", default="2022", help="Year of the OECD IO tables.")
    parser.add_argument("--jrc_year", type=int, default=2023,
                        help="Calendar year of the JRC-IDEES generation volumes used for the technology split and the "
                             "emissions allocation (default 2023; the thesis used 2022 - see diagnose_electricity_shares.py).")
    parser.add_argument(
        "--countries_to_share",
        default="Latvia Lithuania Estonia",
        help="Countries to disaggregate.",
    )
    parser.add_argument(
        "--drop_inactive",
        action="store_true",
        help="Omit technologies with no activity in a country (default: keep all 13 "
             "as labels, with all-zero rows/columns where inactive).",
    )
    parser.add_argument(
        "--jrc_powergen_pattern",
        default="JRC-IDEES-2023_PowerGen_*.xlsx",
        help="Filename pattern for the country-specific JRC-IDEES PowerGen workbook.",
    )
    parser.add_argument(
        "--jrc_emission_balance_pattern",
        default="JRC-IDEES-2023_EmissionBalance_*.xlsx",
        help="Filename pattern for the country-specific JRC-IDEES EmissionBalance workbook.",
    )
    parser.add_argument(
        "--aea_emissions_pattern",
        default="OECD {country} 2022 emissions.xlsx",
        help="Filename pattern for the country-specific OECD AEA workbook.",
    )
    parser.add_argument(
        "--co2_gdx",
        default=r"..\GDX12aPower23\GSDFEMISS.GDX",
        help="GTAP CO2 emissions GDX file.",
    )
    parser.add_argument(
        "--nonco2_gdx",
        default=r"..\GDX12aPower23\GSDFNCO2.GDX",
        help="GTAP non-CO2 emissions GDX file.",
    )
    parser.add_argument(
        "--gams_system_directory",
        default=r"C:\GAMS\51",
        help="GAMS system directory used to read GTAP GDX files.",
    )
    parser.add_argument("--skip_projection", action="store_true",
                        help="Skip the 2022 -> 2030 BAU projection and second RAS.")
    parser.add_argument("--emissions_file", default=None,
                        help="Optional CSV with the 2022 emissions of the NON-electricity "
                             "sectors (rows = CO2 / nonCO2 / GHG in the same units as the "
                             "D35 allocation, columns = IO sector codes); expects "
                             "<stem>_<EST|LVA|LTU>.csv per country. Electricity and heat "
                             "emissions are read from <code>2023_AEA_D35_GTAP_emissions.csv.")
    parser.add_argument("--household_column", default="HFCE",
                        help="Final-demand column holding household consumption.")
    parser.add_argument(
        "--ras_modes",
        default="full",
        help="RAS mode to run. Only 'full' (value added and final demand inside the balance, row totals vs "
             "column OUTPUT) is supported; the intermediate-only RAS was removed from the command line.",
    )
    parser.add_argument(
        "--ras_sensitivities",
        default="baseline",
        help="Space-separated RAS sensitivities to run, from "
             "baseline / sensitivity_10pct / sensitivity_25pct (default: baseline).",
    )
    parser.add_argument(
        "--import_weights", choices=("sales", "vmfb"), default="sales",
        help="How the imported inputs of the aggregate electricity column are shared over the technology columns: "
             "'sales' (original placeholder: by electricity sales, so wind/solar/hydro carry fuel imports) or "
             "'vmfb' (by GTAP 12 Power imported purchases of each technology, see disaggregate_electricity).",
    )
    parser.add_argument(
        "--heat_value_basis", action="store_true",
        help="Weight the thermal JRC groups by electricity + district-heat value (price ratio of heat_split.PRICES) so that "
             "the later heat split leaves the JRC electricity shares in the 2022 table (use together with the heat split).",
    )
    parser.add_argument(
        "--tech_columns", choices=("gtap", "jrc"), default="gtap",
        help="'gtap' (original): technology columns keep GTAP 12 Power volumes. 'jrc': column OUTPUT of every technology = its JRC "
             "generation share (same shares as the sales rows), GTAP cost structure as seed of a biproportional fit "
             "(see disaggregate_electricity).",
    )
    parser.add_argument(
        "--import_alternatives",
        default="GTAP",
        help="Import-allocation alternative(s) to keep: 'GTAP' (GTAP 12 Power VMFB shares, "
             "all countries; default), 'EIA' (Estonia and Lithuania only), "
             "'preferred' (EIA where an EIA workbook exists, otherwise GTAP) or 'all'.",
    )
    parser.add_argument(
        "--keep_diagnostics",
        action="store_true",
        help="Also write the unbalanced import-alternative CSVs, JRC generation shares, "
             "RAS convergence plots and before/after RAS comparison files.",
    )

    return parser.parse_args(args=args)


def data_in(parsed_args):
    data = {}
    root = Path(parsed_args.io_database_root)

    for country in parsed_args.countries_to_share.split():
        code = COUNTRY_CODES[country]
        file_path = (
            root / country / "1. OECD Tables" / "2. Domestic output & imports"
            / f"{code}{parsed_args.year}dom.csv"
        )
        if not file_path.exists():
            raise FileNotFoundError(f"Could not find IO database for {country}: {file_path}")
        data[country] = {"DOM_D": pd.read_csv(file_path, index_col=0)}

    return data

def format_vmfb_import_shares(import_oecd_row_frames, country_code):
    """
    Convert the dictionary returned by shares_oecd_over_technologies()
    into a technology x OECD purchasing-sector DataFrame.

    Rows:    GTAP electricity activities
    Columns: OECD purchasing sectors
    Values:  VMFB-based import allocation shares
    """
    missing = set(ACTIVITIES) - set(import_oecd_row_frames)

    if missing:
        raise KeyError(
            f"Missing VMFB import-share results for technologies: {sorted(missing)}"
        )

    shares = {}

    for technology in ACTIVITIES:
        frame = import_oecd_row_frames[technology]

        if country_code not in frame.columns:
            raise KeyError(
                f"{technology}: country {country_code} missing from "
                "OECD import-share results."
            )

        if "OECD" not in frame.columns:
            raise KeyError(
                f"{technology}: OECD sector identifier not found."
            )

        shares[technology] = (
            frame.set_index("OECD")[country_code]
            .astype(float)
        )

    result = pd.DataFrame.from_dict(shares, orient="index")
    result = result.reindex(index=ACTIVITIES).fillna(0.0)

    # Validate the technology shares for each purchasing sector.
    totals = result.sum(axis=0)
    valid = totals > 0

    if not np.allclose(
        totals.loc[valid].to_numpy(),
        1.0,
        rtol=1e-9,
        atol=1e-9
    ):
        raise ValueError(
            f"{country_code}: VMFB import technology shares do not sum to one."
        )

    return result

def add_import_alternatives(
    io_domestic_disaggregated,
    country,
    country_code,
    year,
    root,
    output_folder,
    vmfb_import_shares,
    purchaser_to_eia=None,
    save_outputs=True,
    load_eia=True,
):
    """
    Add the available import-allocation alternatives to an already
    domestically disaggregated IO table.

    Latvia: GTAP/VMFB only.
    Lithuania and Estonia: EIA and GTAP/VMFB (the EIA workbook is loaded only
    when load_eia is True, i.e. when EIA is requested).
    """
    if country == "Latvia" or not load_eia:
        print(
            f"{country}: no EIA workbook will be loaded; "
            "using the GTAP 12 Power (VMFB) import allocation only."
        )
        eia_weights = None
        purchaser_mapping = None
    else:
        eia_weights = load_country_eia_workbook(
            root=root,
            country=country,
        )
        purchaser_mapping = purchaser_to_eia
        
    print("\n--- VMFB IMPORT SHARE DIAGNOSTICS ---")
    print("IO purchasing columns:")
    print(list(io_domestic_disaggregated.columns))

    print("\nVMFB share columns:")
    print(list(vmfb_import_shares.columns))

    print("\nMatching columns:")
    print(
        sorted(
            set(io_domestic_disaggregated.columns)
            & set(vmfb_import_shares.columns)
        )
    )

    print("\nVMFB share totals:")
    print(vmfb_import_shares.sum(axis=0).to_string())
    print("------------------------------------\n")

    io_eia, io_gtap = create_import_alternatives(
        io=io_domestic_disaggregated,
        eia_weights=eia_weights,
        vmfb_shares=vmfb_import_shares,
        purchaser_to_eia=purchaser_mapping,
        source_row="IMP_D",
        total_column="TOTAL",
    )

    if save_outputs:
        paths = save_import_alternatives(
            io_eia=io_eia,
            io_gtap=io_gtap,
            output_folder=output_folder,
            country_code=country_code,
            year=year,
        )

        print(f"{country}: saved import alternatives:")
        for method, path in paths.items():
            print(f"  {method}: {path}")

    return io_eia, io_gtap

def _ipf(seed, row_t, col_t, iters=20000, tol=1e-10, floor=1e-4):
    """Biproportional (RAS) fit of a non-negative seed to row and column totals (totals must have equal sums).
    Rows with an all-zero seed are spread by the column totals, columns with an all-zero seed by the row totals."""
    S = np.clip(np.asarray(seed, float), 0.0, None).copy()
    r = np.asarray(row_t, float); c = np.asarray(col_t, float) * (r.sum() / max(np.sum(col_t), 1e-300))
    # tiny floor (0.01 % of the mass) keeps the fit feasible when the zero pattern of the seed cannot reach the totals
    S += floor * np.outer(r, c) / max(r.sum(), 1e-300)
    S[:, c <= 0] = 0.0                      # columns with zero target cannot take mass
    for i in np.where((S.sum(axis=1) <= 0) & (r > 0))[0]:
        S[i, :] = c / c.sum() if c.sum() > 0 else 1.0 / S.shape[1]
    for j in np.where((S.sum(axis=0) <= 0) & (c > 0))[0]:
        S[:, j] = r / r.sum() if r.sum() > 0 else 1.0 / S.shape[0]
    for _ in range(iters):
        rs = S.sum(axis=1); S *= np.where(rs > 0, r / np.where(rs > 0, rs, 1.0), 0.0)[:, None]
        cs = S.sum(axis=0); S *= np.where(cs > 0, c / np.where(cs > 0, cs, 1.0), 0.0)[None, :]
        if np.abs(S.sum(axis=1) - r).max() < tol * max(1.0, r.max()):
            break
    return S


def disaggregate_electricity(
    io, country, row_frames, level_frames, raw_frames,
    drop_inactive=False, jrc_output_shares=None,
    import_levels=None, import_weights="sales", tech_columns="gtap",
):
    """
    Split aggregate electricity (DOM_D row, D column) into one sector per
    GTAP electricity activity.

    row_frames   : OECD row shares   {tech: sector x country shares}
    level_frames : OECD input levels {tech: input  x country levels}
    raw_frames   : raw GTAP levels   {tech: GTAP commodity x country levels}
    import_levels, import_weights : how the aggregate D column's imported inputs (IMP_<sector> rows, IMP_OTHER,
        TXS_INT_FNL) are shared out over the technology columns.
        'sales' (default, the original placeholder): by each technology's share of electricity sales - wind, solar
            and hydro then carry the fuel imports (IMP_B06, IMP_C19, ...) of the gas/coal plants, which depresses
            their value-added share (EST wind 0.43, LTU 0.32 although GTAP-Power wind has no fuel input).
        'vmfb': IMP_<sector> by the technology's GTAP VMFB purchases of that sector (import_levels, OECD sectors x
            country, from shares_gams.main); where GTAP shows no imported purchase of the sector, by its domestic
            VDFB purchases of it, else by its total non-factor intermediate purchases; IMP_OTHER and TXS_INT_FNL by
            total non-factor intermediate purchases.  IMP_D (imported electricity) is untouched here - the
            import-alternative step shares it out afterwards.
    tech_columns : 'gtap' (original): each technology column keeps the GTAP 12 Power volumes, so its OUTPUT differs from the JRC
            sales mix used for the rows.  'jrc': the column OUTPUT of every technology is set to its JRC generation share of the
            aggregate electricity OUTPUT (the same shares that fix the sales rows); the GTAP cost structure of each technology is the
            seed of a biproportional fit (rows keep the aggregate input totals, columns reach the JRC output), and the
            electricity-to-electricity block is fitted so that its supplier totals follow the JRC mix.  Technologies without GTAP cost
            data get the average cost structure.  Row sum and column OUTPUT of every technology then agree.
    """
    if tech_columns not in ("gtap", "jrc"):
        raise ValueError("tech_columns must be 'gtap' or 'jrc'")
    if tech_columns == "jrc" and jrc_output_shares is None:
        raise ValueError("tech_columns='jrc' needs jrc_output_shares")
    if import_weights not in ("sales", "vmfb"):
        raise ValueError("import_weights must be 'sales' or 'vmfb'")
    if import_weights == "vmfb" and import_levels is None:
        raise ValueError("import_weights='vmfb' needs import_levels (GTAP VMFB by technology)")
    # ---- Inputs, all indexed by technology -------------------------------
    # R: tech x purchasing sector, share of each sector's electricity bought
    #    from each technology.
    R = pd.DataFrame({t: row_frames[t].set_index("OECD")[country]
                      for t in ACTIVITIES}).T
    # L: OECD input sector x tech (levels).
    L = pd.DataFrame({t: level_frames[t].set_index("VDFB")[country]
                      for t in ACTIVITIES}).fillna(0.0)
    # E: electricity commodity i (rows) bought by activity j (columns), from
    #    the raw GTAP data so that no technology is grouped.
    E = pd.DataFrame({
        t: raw_frames[t].set_index("VDFB")[country].reindex(ACTIVITIES).fillna(0.0)
        for t in ACTIVITIES
    })

    # Fallback column weights: each tech's share of total intermediate inputs.
    tot = L.loc[~L.index.isin(FACTOR_INPUTS)].sum()
    # Non-electricity input rows only (the D_* rows in L are grouped; E replaces them).
    L = L.loc[[i for i in L.index if not str(i).startswith("D_")]]

    dom = io.loc["DOM_D"]
    sector_cols = [c for c in io.columns if c != "D" and f"DOM_{c}" in io.index]
    fd_cols = [c for c in io.columns
               if c not in sector_cols and c not in ("D", "TOTAL")]

    # ---- Supply-side mix ----------------------------------------------------
    R = R.reindex(columns=sector_cols)

    # Preserve the GTAP split between electricity generation and the
    # non-generating activities (T&D and gas/steam distribution), but use
    # JRC-IDEES 2023 net generation shares to split the generating portion
    # across the 11 GTAP generation technologies.
    if jrc_output_shares is not None:
        jrc_mix = pd.Series(0.0, index=GTAP_GENERATING_ACTIVITIES, dtype=float)
        jrc_mix.loc[jrc_output_shares.index] = jrc_output_shares.astype(float)
        if (jrc_mix < 0).any() or not np.isclose(jrc_mix.sum(), 1.0, atol=1e-9):
            raise ValueError(f"{country}: JRC generation shares must be non-negative and sum to one.")
        generation_total = R.loc[GTAP_GENERATING_ACTIVITIES].sum(axis=0)
        R.loc[GTAP_GENERATING_ACTIVITIES, :] = np.outer(
            jrc_mix.to_numpy(),
            generation_total.to_numpy(),
        )

    mix = R.mul(dom[sector_cols], axis=1).sum(axis=1)
    mix = mix / mix.sum()                       # economy-wide technology mix

    # ---- Which technologies to keep ------------------------------------------
    active = (L.sum() + E.sum() > 0) | (mix > 0)
    techs = [t for t in ACTIVITIES if active[t] or not drop_inactive]
    inactive = [t for t in ACTIVITIES if not active[t]]
    print(f"{country}: technologies with no activity: {inactive} "
          f"({'dropped' if drop_inactive else 'kept as zero rows/columns'})")

    R, L, E = R.loc[techs], L[techs], E.loc[techs, techs]
    mix = mix[techs] / mix[techs].sum()
    fallback = tot[techs] / tot[techs].sum()

    # Sectors without a share (no GTAP electricity purchases) get the mix.
    no_share = list(R.columns[R.isna().any()])
    if no_share:
        print(f"{country}: using economy-wide mix for sectors: {no_share}")    
        for c in no_share:
            R[c] = mix

    def col_weights(code):
        """Share of technology t in the purchases of input `code` (sums to 1)."""
        if code == "D":
            v = E.sum(axis=0)                   # electricity bought by each tech
        else:
            v = L.reindex([code]).iloc[0]
        v = v.fillna(0.0)
        return v / v.sum() if v.sum() > 0 else fallback

    # ---- Output frame with D replaced in place --------------------------------
    new_rows = [f"DOM_{t}" for t in techs]
    base = io.drop(index="DOM_D", columns="D")
    new_index, new_columns = [], []
    for r in io.index:
        new_index += new_rows if r == "DOM_D" else [r]
    for c in io.columns:
        new_columns += techs if c == "D" else [c]
    out = base.reindex(index=new_index, columns=new_columns)

    # Supply row: sector columns and final demand.
    out.loc[new_rows, sector_cols] = R.mul(dom[sector_cols], axis=1).to_numpy()
    out.loc[new_rows, fd_cols] = np.outer(mix.to_numpy(), dom[fd_cols].to_numpy())

    # Electricity-to-electricity block from raw GTAP flows (supplier x buyer).
    M = E.to_numpy()
    M = M / M.sum() if M.sum() > 0 else np.outer(mix, col_weights("D"))
    if tech_columns == "jrc":
        # supplier totals of the block follow the JRC mix (so that row sums = JRC output); buyer totals stay GTAP
        # buyer totals: GTAP electricity purchases per unit of the technology's GTAP cost volume, times its JRC output
        buy_ratio = M.sum(axis=0) / np.where(fallback.to_numpy() > 0, fallback.to_numpy(), np.nan)
        buy_ratio = np.nan_to_num(buy_ratio, nan=float(np.nanmean(buy_ratio)) if np.isfinite(buy_ratio).any() else 0.0)
        b = buy_ratio * mix.to_numpy()
        b = np.minimum(b / b.sum() if b.sum() > 0 else mix.to_numpy(), 0.5 * mix.to_numpy() / max(io.loc["DOM_D", "D"], 1e-12) * float(io.loc["OUTPUT", "D"]))
        b = b / b.sum() if b.sum() > 0 else mix.to_numpy()
        M = _ipf(M, mix.to_numpy(), b)
    out.loc[new_rows, techs] = io.loc["DOM_D", "D"] * M

    # Demand side: new technology columns.
    # Imported inputs, import-related taxes and TXS are NOT yet shared out with GTAP data.
    # Placeholder: split by each technology's share of electricity sales.
    # Replace `pending` with GTAP import-based weights when ready.
    pending = mix

    for r in base.index:
        if r in ("TTL_INT_FNL", "OUTPUT"):
            continue
        if r.startswith("DOM_"):
            w = col_weights(r.split("_", 1)[1])
        elif r == "VALU":
            v = L.loc[L.index.isin(FACTOR_INPUTS)].sum()
            w = v / v.sum() if v.sum() > 0 else fallback
        elif import_weights == "vmfb" and r != "IMP_D":
            w = fallback                         # IMP_OTHER, TXS_INT_FNL: total non-factor intermediate purchases
            if r.startswith("IMP_") and r != "IMP_OTHER":
                code = r.split("_", 1)[1]
                v = pd.Series({t: (float(import_levels[t].at[code, country])
                                   if t in import_levels and code in import_levels[t].index else 0.0)
                               for t in techs})
                if v.sum() > 0:
                    w = v / v.sum()
                elif code in L.index and L.loc[code].sum() > 0:
                    w = col_weights(code)
        else:                                    # IMP_*, IMP_OTHER, TXS_INT_FNL (original placeholder)
            w = pending
        out.loc[r, techs] = (io.loc[r, "D"] * w).to_numpy()

    if tech_columns == "jrc":
        # column OUTPUT of every technology = JRC share x aggregate OUTPUT; GTAP cost structure as seed, aggregate input totals kept
        X = (mix * float(io.loc["OUTPUT", "D"])).to_numpy()
        block_col = out.loc[new_rows, techs].sum(axis=0).to_numpy()
        other_rows = [r for r in base.index if r not in ("TTL_INT_FNL", "OUTPUT")]
        tot_r = io.loc[other_rows, "D"].astype(float).to_numpy()
        seed = out.loc[other_rows, techs].astype(float).to_numpy()
        neg = tot_r < 0
        col_t = X - block_col
        if neg.any():                                           # negative totals (subsidies): spread by output, outside the fit
            neg_part = np.outer(tot_r[neg], X / X.sum())
            col_t = col_t - neg_part.sum(axis=0)
        if (col_t < -1e-9).any():
            raise ValueError(f"{country}: JRC output smaller than the electricity bought by the technology: "
                             f"{dict(zip(techs, np.round(col_t, 3)))}")
        no_cost = [t for t, v, x in zip(techs, seed.sum(axis=0), X) if v <= 0 and x > 0]
        if no_cost:
            print(f"{country}: no GTAP cost data for {no_cost} - they get the average cost structure")
        fit = _ipf(seed[~neg], tot_r[~neg], np.clip(col_t, 0.0, None))
        res = np.zeros_like(seed)
        res[~neg] = fit
        if neg.any():
            res[neg] = neg_part
        out.loc[other_rows, techs] = res
        va = out.loc["VALU", techs].astype(float)
        print(f"{country}: technology columns fitted to JRC output; lowest value-added share "
              f"{(va / np.where(X > 0, X, np.nan)).min():.3f}")
    # Totals for the new columns / rows.
    parts = [r for r in out.index if r not in ("TTL_INT_FNL", "OUTPUT", "VALU")]
    out.loc["TTL_INT_FNL", techs] = out.loc[parts, techs].sum().to_numpy()
    out.loc["OUTPUT", techs] = (
        out.loc["TTL_INT_FNL", techs] + out.loc["VALU", techs]
    ).to_numpy()
    out.loc[new_rows, "TOTAL"] = (
        out.loc[new_rows].drop(columns="TOTAL").sum(axis=1).to_numpy()
    )

    # ---- Conservation checks ----------------------------------------------------
    def ok(a, b):
        return np.allclose(a, b, rtol=1e-6, atol=1e-6)

    cols = [c for c in io.columns if c not in ("D", "TOTAL")]
    assert out.isna().sum().sum() == 0, f"{country}: NaNs left in disaggregated table"
    assert ok(out.loc[new_rows, cols].sum().to_numpy(), dom[cols].to_numpy()), \
        f"{country}: DOM_D supply row not conserved"
    chk = [r for r in base.index if r not in ("TTL_INT_FNL", "OUTPUT")]
    _d = (out.loc[chk, techs].sum(axis=1) - io.loc[chk, "D"]).abs()
    assert ok(out.loc[chk, techs].sum(axis=1).to_numpy(), io.loc[chk, "D"].to_numpy()), \
        f"{country}: D column not conserved: {_d[_d > 1e-6].round(4).to_dict()}"
    assert ok(out.loc[new_rows, techs].to_numpy().sum(), io.loc["DOM_D", "D"]), \
        f"{country}: D-to-D block not conserved"
    # Published totals are rounded to 3 dp, so compare with a rounding-sized tolerance.
    parts_orig = [r for r in io.index if r not in ("TTL_INT_FNL", "OUTPUT", "VALU")]
    resid_ttl = io.loc["TTL_INT_FNL", "D"] - io.loc[parts_orig, "D"].sum()
    resid_out = io.loc["OUTPUT", "D"] - (io.loc["TTL_INT_FNL", "D"] + io.loc["VALU", "D"])
    print(f"{country}: source-table rounding residuals for D: "
          f"TTL_INT_FNL {resid_ttl:.4f}, OUTPUT {resid_out:.4f}")

    tol = 0.05   # about 100 cells rounded to 0.0005 each, worst case
    assert abs(out.loc["TTL_INT_FNL", techs].sum() - io.loc["TTL_INT_FNL", "D"]) < tol, \
        f"{country}: TTL_INT_FNL of D not conserved"
    assert abs(out.loc["OUTPUT", techs].sum() - io.loc["OUTPUT", "D"]) < tol, \
        f"{country}: OUTPUT of D not conserved"
    print(f"{country}: checks passed. OUTPUT(D) original "
          f"{io.loc['OUTPUT', 'D']:.3f} vs new {out.loc['OUTPUT', techs].sum():.3f}")

    return out

RAS_SENSITIVITIES = {
    "baseline": 0.00,
    "sensitivity_10pct": 0.10,
    "sensitivity_25pct": 0.25,
}

def compare_ras_cells(
    before,
    after,
    label,
    out_dir,
    atol=1e-10,
    rtol=1e-9,
):
    """
    Compare every cell in the original IO matrix with its RAS-balanced
    counterpart and export the results to Excel.

    Parameters
    ----------
    before : pd.DataFrame
        Original IO matrix before RAS.
    after : pd.DataFrame
        IO matrix after RAS.
    label : str
        Identifier used in the output filename.
    out_dir : str or Path
        Directory in which to save the Excel comparison.
    atol : float
        Absolute tolerance for identifying changed cells.
    rtol : float
        Relative tolerance for identifying changed cells.

    Returns
    -------
    dict
        DataFrames containing all cell comparisons, changed cells,
        and row/column summaries.
    """

    # Check that both matrices have the same row and column labels.
    missing_rows = before.index.difference(after.index)
    extra_rows = after.index.difference(before.index)
    missing_cols = before.columns.difference(after.columns)
    extra_cols = after.columns.difference(before.columns)

    if (
        len(missing_rows)
        or len(extra_rows)
        or len(missing_cols)
        or len(extra_cols)
    ):
        raise ValueError(
            "The matrices do not have matching row and column labels.\n"
            f"Missing rows: {list(missing_rows)}\n"
            f"Extra rows: {list(extra_rows)}\n"
            f"Missing columns: {list(missing_cols)}\n"
            f"Extra columns: {list(extra_cols)}"
        )

    # Align the matrices to ensure that corresponding cells are compared.
    after = after.reindex(index=before.index, columns=before.columns)

    before_values = before.to_numpy(dtype=float)
    after_values = after.to_numpy(dtype=float)

    # Calculate cell-level changes.
    changes = after_values - before_values

    pct_changes = np.full(before_values.shape, np.nan, dtype=float)

    np.divide(
        changes,
        before_values,
        out=pct_changes,
        where=np.abs(before_values) > atol,
    )
    pct_changes *= 100.0

    # Identify cells that changed beyond the specified numerical tolerance.
    changed = ~np.isclose(
        before_values,
        after_values,
        atol=atol,
        rtol=rtol,
        equal_nan=True,
    )

    # Construct a comparison table containing every cell.
    rows = []
    for i, row in enumerate(before.index):
        for j, col in enumerate(before.columns):
            rows.append(
                {
                    "row": row,
                    "column": col,
                    "before": before_values[i, j],
                    "after": after_values[i, j],
                    "absolute_change": changes[i, j],
                    "percentage_change": pct_changes[i, j],
                    "changed": changed[i, j],
                }
            )

    all_cells = pd.DataFrame(rows)

    # Keep only cells that changed beyond numerical tolerance.
    changed_cells = (
        all_cells.loc[all_cells["changed"]]
        .sort_values(
            "absolute_change",
            key=lambda x: x.abs(),
            ascending=False,
        )
        .reset_index(drop=True)
    )

    # Summarize changes by row.
    row_summary = (
        all_cells.groupby("row", sort=False)
        .agg(
            number_of_cells=("column", "count"),
            number_changed=("changed", "sum"),
            net_change=("absolute_change", "sum"),
            total_absolute_change=(
                "absolute_change",
                lambda x: x.abs().sum(),
            ),
        )
        .reset_index()
    )

    # Summarize changes by column.
    column_summary = (
        all_cells.groupby("column", sort=False)
        .agg(
            number_of_cells=("row", "count"),
            number_changed=("changed", "sum"),
            net_change=("absolute_change", "sum"),
            total_absolute_change=(
                "absolute_change",
                lambda x: x.abs().sum(),
            ),
        )
        .reset_index()
    )

    # Export the results.
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    output_path = out_dir / f"{label}_RAS_cell_comparison.xlsx"

    with pd.ExcelWriter(output_path) as writer:
        all_cells.to_excel(
            writer,
            sheet_name="All cells",
            index=False,
        )
        changed_cells.to_excel(
            writer,
            sheet_name="Changed cells",
            index=False,
        )
        row_summary.to_excel(
            writer,
            sheet_name="Row summary",
            index=False,
        )
        column_summary.to_excel(
            writer,
            sheet_name="Column summary",
            index=False,
        )

    print(f"\nRAS cell comparison saved to: {output_path}")
    print(f"Total cells compared: {len(all_cells):,}")
    print(f"Cells changed: {len(changed_cells):,}")
    print(
        f"Maximum absolute cell change: "        f"{all_cells['absolute_change'].abs().max():.10g}"
    )

    return {
        "all_cells": all_cells,
        "changed_cells": changed_cells,
        "row_summary": row_summary,
        "column_summary": column_summary,
    }


def diagnose_ras(before, after, country, out_dir=None):
    """
    Compare sales-side and cost-side technology allocations before
    and after RAS. Optionally save the diagnostics to Excel.
    """
    techs = [
        c for c in after.columns
        if c in ACTIVITIES and f"DOM_{c}" in after.index
    ]
    new_rows = [f"DOM_{t}" for t in techs]

    cols = [
        c for c in after.columns
        if c not in techs and c != "TOTAL"
    ]
    ind_cols = [c for c in cols if f"DOM_{c}" in after.index]
    fd_cols = [c for c in cols if c not in ind_cols]

    rows = [r for r in after.index if r not in new_rows]
    dom = [r for r in rows if r.startswith("DOM_")]
    imp = [
        r for r in rows
        if r.startswith("IMP_") and r != "IMP_OTHER"
    ]
    tax = [
        r for r in ("IMP_OTHER", "TXS_INT_FNL")
        if r in rows
    ]

    def split(t):
        sales = pd.DataFrame({
            "sales_to_industry": t.loc[new_rows, ind_cols].sum(axis=1).to_numpy(),
            "sales_to_final_demand": t.loc[new_rows, fd_cols].sum(axis=1).to_numpy(),
            "sales_to_electricity": t.loc[new_rows, techs].sum(axis=1).to_numpy(),
        }, index=techs)

        costs = pd.DataFrame({
            "dom_inputs": t.loc[dom, techs].sum(axis=0),
            "imp_inputs": t.loc[imp, techs].sum(axis=0),
            "taxes_other": t.loc[tax, techs].sum(axis=0),
            "value_added": t.loc["VALU", techs],
            "electricity_inputs": t.loc[new_rows, techs].sum(axis=0),
        }, index=techs)

        return sales, costs

    aligned_before = before.reindex(
        index=after.index,
        columns=after.columns,
    )

    sales_before, costs_before = split(aligned_before)
    sales_after, costs_after = split(after)

    sales_change = sales_after - sales_before
    costs_change = costs_after - costs_before

    print(f"\n{country}: ROW side (sales), before | after | change")
    print(
        pd.concat({
            "before": sales_before,
            "after": sales_after,
            "change": sales_change,
        }, axis=1).round(3).to_string()
    )

    print(f"\n{country}: COLUMN side (costs), before | after | change")
    print(
        pd.concat({
            "before": costs_before,
            "after": costs_after,
            "change": costs_change,
        }, axis=1).round(3).to_string()
    )

    if out_dir is not None:
        path = Path(out_dir) / f"{country}_RAS_diagnostics.xlsx"

        with pd.ExcelWriter(path) as writer:
            sales_before.to_excel(writer, sheet_name="Sales before")
            sales_after.to_excel(writer, sheet_name="Sales after")
            sales_change.to_excel(writer, sheet_name="Sales change")

            costs_before.to_excel(writer, sheet_name="Costs before")
            costs_after.to_excel(writer, sheet_name="Costs after")
            costs_change.to_excel(writer, sheet_name="Costs change")

        print(f"{country}: RAS diagnostics saved to {path}")

    return {
        "sales_before": sales_before,
        "sales_after": sales_after,
        "sales_change": sales_change,
        "costs_before": costs_before,
        "costs_after": costs_after,
        "costs_change": costs_change,
    }


RAS_TECH_ROWS_TO_OUTPUT = False   # set from --ras_rows_to_output


def RAS(matrix, country, mode="full", blend=0.0,
        out_dir=None, max_iter=5000, tol=1e-9):
    """
    Balance either:

    mode="intermediate":
        All intermediate supplier rows, including DOM_*, IMP_* and
        intermediate taxes, against all industry purchaser columns.
        VALU and final demand remain outside the RAS.

    mode="full":
        All supplier rows, including VALU, against all industry and
        final-demand columns.
    """
    techs = [
        c for c in matrix.columns
        if c in ACTIVITIES and f"DOM_{c}" in matrix.index
    ]
    new_rows = [f"DOM_{t}" for t in techs]

    # Industry columns are those with a corresponding domestic supplier
    # row, plus the newly disaggregated electricity columns.
    industry_cols = [
        c for c in matrix.columns
        if c != "TOTAL" and (f"DOM_{c}" in matrix.index or c in techs)
    ]
    final_demand_cols = [
        c for c in matrix.columns
        if c not in industry_cols and c != "TOTAL"
    ]

    if mode == "intermediate":
        # All intermediate suppliers, including disaggregated imports
        # and taxes. Exclude value added and accounting rows.
        balance_rows = [
            r for r in matrix.index
            if r not in ("TTL_INT_FNL", "OUTPUT", "VALU")
        ]
        balance_cols = industry_cols

        row_targets = matrix.loc[
            balance_rows, balance_cols
        ].sum(axis=1).to_numpy(float)

        col_targets = matrix.loc[
            "TTL_INT_FNL", balance_cols
        ].to_numpy(float)

    elif mode == "full":
        # Include value added and final demand in the balanced matrix.
        balance_rows = [
            r for r in matrix.index
            if r not in ("TTL_INT_FNL", "OUTPUT")
        ]
        balance_cols = industry_cols + final_demand_cols

        row_targets = matrix.loc[
            balance_rows, "TOTAL"
        ].to_numpy(float).copy()
        if RAS_TECH_ROWS_TO_OUTPUT:
            # A technology must sell what it produces: row total of DOM_<tech> = its column OUTPUT.  Without this the row
            # targets are whatever the disaggregation allocated, and x = (I-A)^-1 y does not reproduce OUTPUT.
            for k, r in enumerate(balance_rows):
                if r in new_rows:
                    row_targets[k] = float(matrix.loc["OUTPUT", r[len("DOM_"):]])

        col_targets = np.array([
            matrix.loc["OUTPUT", c] if c in industry_cols
            else matrix[c].drop(labels=["TTL_INT_FNL", "OUTPUT"],
                                errors="ignore").sum()
            for c in balance_cols
        ], dtype=float)

    else:
        raise ValueError(
            f"Unknown RAS mode {mode!r}. "
            "Choose 'intermediate' or 'full'."
        )

    seed = matrix.loc[balance_rows, balance_cols].to_numpy(float)
    
        # Diagnose negative transactions before balancing.
    negative_positions = np.argwhere(seed < -1e-12)

    if len(negative_positions):
        negative_cells = pd.DataFrame(
            [
                {
                    "row": balance_rows[i],
                    "column": balance_cols[j],
                    "value": seed[i, j],
                }
                for i, j in negative_positions
            ]
        )

        print(
            f"{country}: found {len(negative_cells)} negative "
            f"transactions in the {mode} RAS seed."
        )
        print(negative_cells.to_string(index=False))
        print(
            f"Total negative transactions: "
            f"{negative_cells['value'].sum():.6f}"
        )

    balanced, history, iterations, error = _ras_balance(
        seed=seed,
        row_targets=row_targets,
        col_targets=col_targets,
        country=country,
        mode=mode,
        blend=blend,
        max_iter=max_iter,
        tol=tol,
    )

    out = matrix.copy()
    out.loc[balance_rows, balance_cols] = balanced

    # Recalculate accounting rows for all industry columns.
    parts = [
        r for r in out.index
        if r not in ("TTL_INT_FNL", "OUTPUT", "VALU")
    ]

    out.loc["TTL_INT_FNL", industry_cols] = (
        out.loc[parts, industry_cols].sum(axis=0).to_numpy()
    )
    out.loc["OUTPUT", industry_cols] = (
        out.loc["TTL_INT_FNL", industry_cols]
        + out.loc["VALU", industry_cols]
    ).to_numpy()

    if mode == "full":
        out.loc[balance_rows, "TOTAL"] = (
            out.loc[balance_rows, balance_cols].sum(axis=1).to_numpy()
        )

    # Recalculate the new domestic electricity supplier row totals.
    out.loc[new_rows, "TOTAL"] = (
        out.loc[new_rows]
        .drop(columns="TOTAL")
        .sum(axis=1)
        .to_numpy()
    )
    # Check the margins actually imposed by RAS.
    row_check = out.loc[balance_rows, balance_cols].sum(axis=1).to_numpy()
    col_check = out.loc[balance_rows, balance_cols].sum(axis=0).to_numpy()

    if not np.allclose(row_check, row_targets, rtol=1e-6, atol=1e-6):
        raise AssertionError(f"{country}: {mode} RAS row margins not met.")

    if not np.allclose(
        col_check,
        col_targets * row_targets.sum() / col_targets.sum(),
        rtol=1e-6,
        atol=1e-6,
    ):
        raise AssertionError(f"{country}: {mode} RAS column margins not met.")

    print(
        f"{country}: {mode} RAS completed in {iterations} iterations; "
        f"final maximum error = {error:.2e}."
    )

    # Save a separate convergence plot for each RAS variant.
    fig, ax = plt.subplots(figsize=(8, 5))
    for label, values in history.items():
        ax.semilogy(
            np.arange(1, len(values) + 1),
            np.maximum(values, 1e-16),
            label=label,
        )

    ax.axhline(
        tol, color="grey", linestyle="--", linewidth=1,
        label=f"tolerance ({tol:g})",
    )
    ax.set_xlabel("Iteration")
    ax.set_ylabel("Maximum absolute margin error")
    ax.set_title(
        f"{country}: {mode} RAS "
        f"({iterations} iterations, final error {error:.1e})"
    )
    ax.grid(True, which="both", alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()

    if out_dir is not None:
        path = Path(out_dir) / f"{country}_{mode}_RAS_convergence.png"
        fig.savefig(path, dpi=150)
        print(f"{country}: convergence graph saved to {path}")

    plt.close(fig)

    return out


def compare_ras(before, after, country, out_dir=None, top_n=15, tol=1e-3):
    """
    Compare the disaggregated table before and after RAS.

    Prints: (1) block-level summary, (2) per-technology totals,
    (3) the top_n largest cell changes. Optionally writes an Excel
    workbook with Before / After / Difference / Pct change sheets.
    """
    techs = [c for c in after.columns if c in ACTIVITIES and f"DOM_{c}" in after.index]
    new_rows = [f"DOM_{t}" for t in techs]
    total_rows = ["TTL_INT_FNL", "OUTPUT"]
    base_rows = [r for r in after.index if r not in new_rows and r not in total_rows]
    base_cols = [c for c in after.columns if c not in techs and c != "TOTAL"]

    before = before.reindex(index=after.index, columns=after.columns)
    diff = after - before
    pct = diff / before.where(before.abs() > tol) * 100   # NaN where the base is ~0

    # ---- 1. Block-level summary ------------------------------------------
    blocks = {
        "Supply row -> original columns": (new_rows, base_cols),
        "Electricity -> electricity":     (new_rows, techs),
        "Inputs -> new columns":          (base_rows, techs),
        "Untouched (should be ~0)":       (base_rows, base_cols),
    }
    rows = []
    for name, (r, c) in blocks.items():
        b, a, d = before.loc[r, c].to_numpy(), after.loc[r, c].to_numpy(), diff.loc[r, c].to_numpy()
        rows.append({
            "block": name,
            "cells": d.size,
            "sum_before": b.sum(),
            "sum_after": a.sum(),
            "total_abs_change": np.abs(d).sum(),
            "max_abs_change": np.abs(d).max(),
            "cells_changed": int((np.abs(d) > tol).sum()),
        })
    block_summary = pd.DataFrame(rows).set_index("block")

    print(f"\n{'=' * 70}\n{country}: before vs after RAS\n{'=' * 70}")
    print(block_summary.round(3).to_string())

    # ---- 2. Per-technology totals ----------------------------------------
    tech_summary = pd.DataFrame({
        "row_before": before.loc[new_rows, "TOTAL"].to_numpy(),
        "row_after": after.loc[new_rows, "TOTAL"].to_numpy(),
        "col_before": before.loc["OUTPUT", techs].to_numpy(),
        "col_after": after.loc["OUTPUT", techs].to_numpy(),
    }, index=techs)
    tech_summary["row_change_%"] = (
        (tech_summary.row_after / tech_summary.row_before.where(tech_summary.row_before > tol) - 1) * 100
    )
    tech_summary["col_change_%"] = (
        (tech_summary.col_after / tech_summary.col_before.where(tech_summary.col_before > tol) - 1) * 100
    )
    print("\nPer-technology totals:")
    print(tech_summary.round(3).to_string())

    # ---- 3. Largest cell changes ------------------------------------------
    region = pd.DataFrame(False, index=after.index, columns=after.columns)
    region.loc[new_rows, :] = True
    region.loc[:, techs] = True
    region.loc[total_rows, :] = False
    region["TOTAL"] = False

    s = diff.where(region).stack().dropna()
    top_idx = s.abs().sort_values(ascending=False).head(top_n).index
    top = pd.DataFrame(
        {
            "before": [before.at[r, c] for r, c in top_idx],
            "after": [after.at[r, c] for r, c in top_idx],
            "change": [diff.at[r, c] for r, c in top_idx],
            "change_%": [pct.at[r, c] for r, c in top_idx],
        },
        index=pd.MultiIndex.from_tuples(top_idx, names=["row", "column"]),
    )
    print(f"\nTop {top_n} cell changes:")
    print(top.round(3).to_string())
    
    
    # ---- 3b. Cell-by-cell comparison -------------------------------------
    cell_comparison = pd.DataFrame({
        "row": np.repeat(after.index.to_numpy(), len(after.columns)),
        "column": np.tile(after.columns.to_numpy(), len(after.index)),
        "before": before.to_numpy().ravel(),
        "after": after.to_numpy().ravel(),
        "absolute_change": diff.to_numpy().ravel(),
        "percentage_change": pct.to_numpy().ravel(),
    })

    cell_comparison["changed"] = (
        cell_comparison["absolute_change"].abs() > tol
    )

    changed_cells = (
        cell_comparison.loc[cell_comparison["changed"]]
        .sort_values(
            "absolute_change",
            key=lambda x: x.abs(),
            ascending=False,
        )
        .reset_index(drop=True)
    )

    print(f"\nCell-by-cell comparison:")
    print(f"Total cells: {len(cell_comparison):,}")
    print(f"Changed cells (absolute change > {tol:g}): "
          f"{len(changed_cells):,}")

    # ---- 4. Optional Excel export -----------------------------------------
    if out_dir is not None:
        path = Path(out_dir) / f"{country}_RAS_comparison.xlsx"
        with pd.ExcelWriter(path) as w:
            block_summary.to_excel(w, sheet_name="Block summary")
            tech_summary.to_excel(w, sheet_name="Technology totals")
            top.to_excel(w, sheet_name="Top changes")
            cell_comparison.to_excel(w, sheet_name="All cells", index=False)
            changed_cells.to_excel(w, sheet_name="Changed cells", index=False)
            before.to_excel(w, sheet_name="Before")
            after.to_excel(w, sheet_name="After")
            diff.to_excel(w, sheet_name="Difference")
            pct.to_excel(w, sheet_name="Pct change")

        print(f"\nSaved: {path}")

    return diff, pct

FD_COLS_EXCLUDE = None  # final demand = columns with no matching DOM_ row

def select_import_alternatives(available, choice):
    """
    Keep the requested import-allocation alternative(s).

    available : {"GTAP": table, "EIA": table (only if an EIA workbook exists)}
    choice    : 'preferred' (EIA when available, else GTAP), 'EIA', 'GTAP' or 'all'.
    """
    wanted = choice.strip().lower()
    if wanted == "all":
        return dict(available)
    if wanted == "preferred":
        name = "EIA" if "EIA" in available else "GTAP"
        return {name: available[name]}
    for name in available:
        if name.lower() == wanted:
            return {name: available[name]}
    raise ValueError(
        f"Import alternative {choice!r} is not available here "
        f"(available: {sorted(available)}). Use 'preferred' or 'all'."
    )


def rebalance_alternatives(alternatives_data, modes, sensitivities, output_dir,
                           diagnostics=False):
    """
    Step 4: run RAS for each country / alternative / mode / sensitivity.

    modes           : iterable of 'intermediate' / 'full'
    sensitivities   : {name: blend}, a subset of RAS_SENSITIVITIES
    diagnostics     : if True, also write convergence plots and the
                      before/after comparison files.
    Returns {country: {"<alternative>_<mode>_<sensitivity>": balanced table}}.
    """
    rebalanced_data = {}

    for country, alternatives in alternatives_data.items():
        rebalanced_data[country] = {}

        for alternative, matrix in alternatives.items():
            for mode in modes:
                for sensitivity, blend in sensitivities.items():
                    label = f"{country} - {alternative} - {mode} - {sensitivity}"

                    print(f"\n{'=' * 70}")
                    print(f"{label}: RAS")
                    print(f"{'=' * 70}")

                    balanced = RAS(
                        matrix,
                        label,
                        mode=mode,
                        blend=blend,
                        out_dir=output_dir if diagnostics else None,
                    )

                    if diagnostics:
                        compare_ras_cells(matrix, balanced, label, output_dir)
                        compare_ras(matrix, balanced, label, out_dir=output_dir)
                        diagnose_ras(matrix, balanced, label, out_dir=output_dir)

                    key = f"{alternative}_{mode}_{sensitivity}"
                    rebalanced_data[country][key] = balanced

    return rebalanced_data


def _parse_ras_choices(parsed_args):
    modes = parsed_args.ras_modes.split()
    bad_modes = [m for m in modes if m != "full"]
    if not modes or bad_modes:
        raise ValueError(f"--ras_modes must be 'full' (the intermediate-only RAS is no longer offered); got {modes}.")
    names = parsed_args.ras_sensitivities.split()
    bad = [n for n in names if n not in RAS_SENSITIVITIES]
    if not names or bad:
        raise ValueError(
            f"--ras_sensitivities must be from {list(RAS_SENSITIVITIES)}; got {names}."
        )
    return modes, {n: RAS_SENSITIVITIES[n] for n in names}


def main(args=None):
    parsed_args = parse_args(args)
    global RAS_TECH_ROWS_TO_OUTPUT
    RAS_TECH_ROWS_TO_OUTPUT = parsed_args.ras_rows_to_output

    root = Path(parsed_args.io_database_root)
    output_dir = root / "Disaggregated IO"
    output_dir.mkdir(parents=True, exist_ok=True)

    countries = parsed_args.countries_to_share.split()
    ras_modes, ras_sensitivities = _parse_ras_choices(parsed_args)

    # ---------------------------------------------------------
    # 1. Read the OECD domestic IO tables.
    # ---------------------------------------------------------
    data = data_in(parsed_args)

    # ---------------------------------------------------------
    # 2. Calculate domestic and import allocation shares.
    # ---------------------------------------------------------
    (
        result_col,
        result_row,
        result_oecd_col,
        result_oecd_row,
        oecd_levels,
        raw_levels,
        result_import_row,
        result_import_oecd_row,
        import_levels,
    ) = calculate_shares([
        "--country_columns", "LVA LTU EST",
        "--io_database_root", parsed_args.io_database_root,
        "--year", parsed_args.year,
    ])

    # ---------------------------------------------------------
    # 3. Disaggregate domestic electricity and construct
    #    the available import-allocation alternatives.
    # ---------------------------------------------------------
    alternatives_data = {}

    for country in countries:
        country_code = COUNTRY_CODES[country]

        print(f"\n{'=' * 70}")
        print(f"{country}: domestic electricity disaggregation")
        print(f"{'=' * 70}")

        # Load the country-specific JRC-IDEES generation data and GTAP
        # emissions accounts. The JRC generation mix is used for the 2023
        # output allocation; GTAP emissions distinguish base/peak activities.
        powergen_workbook = find_country_workbook(
            root, country, parsed_args.jrc_powergen_pattern
        )
        emission_balance_workbook = find_country_workbook(
            root, country, parsed_args.jrc_emission_balance_pattern
        )
        
        
        
        aea_workbook = find_country_workbook(
            root, country, parsed_args.aea_emissions_pattern.format(country=country)
        )
        project_root = Path(__file__).resolve().parent

        co2_gdx = (project_root / parsed_args.co2_gdx).resolve()
        nonco2_gdx = (project_root / parsed_args.nonco2_gdx).resolve()

        co2_gtap, nonco2_gtap = load_gtap_emissions_weights(
            co2_gdx,
            nonco2_gdx,
            country_code,
            system_directory=parsed_args.gams_system_directory,
        )
        
        jrc_output_shares = build_jrc_output_shares(
            powergen_workbook,
            country_code,
            raw_levels,
            year=parsed_args.jrc_year,
            heat_value_ratio=(__import__("heat_split").PRICES[country_code][1] / __import__("heat_split").PRICES[country_code][0]
                              if parsed_args.heat_value_basis else None),
        )
        if parsed_args.tech_columns == "jrc":
            # electricity-only JRC shares, read by heat_split.py (--jrc_shares_dir) to refit the generating activities after the split
            plain_shares = (jrc_output_shares if not parsed_args.heat_value_basis else
                            build_jrc_output_shares(powergen_workbook, country_code, raw_levels, year=parsed_args.jrc_year))
            plain_shares.rename("output_share").to_csv(output_dir / f"{country_code}_JRC_output_shares.csv", header=True)
        if parsed_args.keep_diagnostics:
            output_shares_path = output_dir / f"{country_code}2023_JRC_generation_shares.csv"
            jrc_output_shares.rename("output_share").to_csv(output_shares_path, header=True)
            print(f"{country}: saved JRC generation output shares: {output_shares_path}")

        emissions_allocation = allocate_oecd_aea_emissions(
            powergen_workbook,
            aea_workbook,
            co2_gtap,
            nonco2_gtap,
            emission_balance_workbook=emission_balance_workbook,
            year=parsed_args.jrc_year,
            country_code=country_code,
        )
        emissions_path = output_dir / f"{country_code}2023_AEA_D35_GTAP_emissions.csv"
        emissions_allocation.to_csv(emissions_path, index=False)
        print(f"{country}: saved AEA electricity/heat emissions allocation: {emissions_path}")

        # First disaggregate domestic electricity.
        # IMP_D remains available at this stage.
        io_domestic = disaggregate_electricity(
            data[country]["DOM_D"],
            country_code,
            result_oecd_row,
            oecd_levels,
            raw_levels,
            drop_inactive=parsed_args.drop_inactive,
            jrc_output_shares=jrc_output_shares,
            import_levels=import_levels,
            import_weights=parsed_args.import_weights,
            tech_columns=parsed_args.tech_columns,
        )

        # Convert the OECD-level VMFB results into the format
        # expected by create_import_alternatives().
        vmfb_import_shares = format_vmfb_import_shares(
            result_import_oecd_row,
            country_code,
        )

        print(f"\n{'=' * 70}")
        print(f"{country}: import disaggregation")
        print(f"{'=' * 70}")

        io_eia, io_gtap = add_import_alternatives(
            io_domestic_disaggregated=io_domestic,
            country=country,
            country_code=country_code,
            year=parsed_args.year,
            root=root,
            output_folder=output_dir,
            vmfb_import_shares=vmfb_import_shares,
            save_outputs=parsed_args.keep_diagnostics,
            load_eia=parsed_args.import_alternatives.strip().lower() != "gtap",
        )

        # Only alternatives that were actually generated are available;
        # keep the one(s) requested with --import_alternatives.
        available = {"GTAP": io_gtap}
        if io_eia is not None:
            available["EIA"] = io_eia
        alternatives_data[country] = select_import_alternatives(
            available, parsed_args.import_alternatives
        )
        print(f"{country}: keeping import alternative(s): {list(alternatives_data[country])}")

    # ---------------------------------------------------------
    # 4. RAS for the selected modes and sensitivities
    #    (default: full RAS, baseline sensitivity).
    # ---------------------------------------------------------
    rebalanced_data = rebalance_alternatives(
        alternatives_data,
        ras_modes,
        ras_sensitivities,
        output_dir,
        diagnostics=parsed_args.keep_diagnostics,
    )

    # ---------------------------------------------------------
    # 5. Export the final rebalanced alternatives.
    # ---------------------------------------------------------
    for country, alternatives in rebalanced_data.items():
        country_code = COUNTRY_CODES[country]

        for alternative, matrix in alternatives.items():
            output_path = (
                output_dir
                / f"{country_code}{parsed_args.year}_"
                  f"{alternative.lower()}_disaggregated.csv"
            )

            matrix.to_csv(output_path)
            print(f"Saved: {output_path}")

    # ---------------------------------------------------------
    # 6. Project every balanced table to 2030 (BAU) and rebalance
    #    with RAS (same mode / blend as the 2022 balancing).
    #    Runs AFTER the initial disaggregated table is balanced.
    # ---------------------------------------------------------
    if not parsed_args.skip_projection:
        run_projection(
            rebalanced_data,
            COUNTRY_CODES,
            parsed_args.year,
            output_dir,
            ras_balance=_ras_balance,
            ras_sensitivities=RAS_SENSITIVITIES,
            household_column=parsed_args.household_column,
            emissions_file=parsed_args.emissions_file,
        )

    return rebalanced_data

if __name__ == "__main__":
    main(sys.argv[1:])