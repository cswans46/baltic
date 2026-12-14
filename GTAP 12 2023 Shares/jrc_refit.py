"""Post-heat-split refit of the generating activities to the JRC electricity-only output shares.

The heat split (heat_split.py) takes heat out of the thermal activities, so the electricity mix of the 2022 table is no longer the
JRC mix that was imposed before the split.  This module re-imposes it on the split table:

  * for every buyer column (sectors, HEAT, final demand, exports) the total purchase of generation is kept and re-split over the
    generating activities with the JRC shares  -> the sales rows then equal  JRC share x total generation output;
  * the cost structures of the generating columns are refitted (biproportional / RAS) so that the column OUTPUT of every activity
    equals that same amount, while the row totals of all other inputs (materials, imports, value added, taxes) over the
    generating columns are kept.

Nothing outside the generating columns changes in total, so the table stays balanced.  HEAT, GDT and TnD are untouched.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

GENERATING = ["NuclearBL", "CoalBL", "GasBL", "WindBL", "HydroBL", "OilBL", "OtherBL", "GasP", "HydroP", "OilP", "SolarP"]
ACCOUNT_ROWS = ("TTL_INT_FNL", "OUTPUT")


def _ipf(seed, row_t, col_t, iters=20000, tol=1e-10, floor=1e-4):
    S = np.clip(np.asarray(seed, float), 0.0, None).copy()
    r = np.asarray(row_t, float)
    c = np.asarray(col_t, float) * (r.sum() / max(np.sum(col_t), 1e-300))
    S += floor * np.outer(r, c) / max(r.sum(), 1e-300)
    S[:, c <= 0] = 0.0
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


def refit_generation(tab: pd.DataFrame, shares: pd.Series, country: str = "", verbose: bool = True) -> pd.DataFrame:
    """Return a copy of `tab` whose generating activities have OUTPUT shares equal to `shares` (JRC, sum to 1)."""
    tab = tab.copy().astype(float)
    gen = [t for t in GENERATING if t in tab.columns and f"DOM_{t}" in tab.index]
    mix = pd.Series(0.0, index=gen)
    sh = shares.astype(float)
    missing = sh.drop(labels=[t for t in sh.index if t in gen], errors="ignore")
    if missing.sum() > 1e-6:
        raise ValueError(f"{country}: JRC shares for activities that are not in the table: {missing[missing > 0].to_dict()}")
    mix.loc[[t for t in gen if t in sh.index]] = sh.reindex(gen).fillna(0.0)
    mix = mix / mix.sum()

    buyers = [c for c in tab.columns if c != "TOTAL"]
    gen_rows = [f"DOM_{t}" for t in gen]
    supply = tab.loc[gen_rows, buyers].sum(axis=0)                 # generation bought by each column
    X = mix * float(supply.sum())                                   # new OUTPUT of the generating activities
    old_out = tab.loc["OUTPUT", gen].copy()
    before = old_out / old_out.sum()

    new_sales = np.outer(mix.to_numpy(), supply.to_numpy())
    tab.loc[gen_rows, buyers] = new_sales

    other = [r for r in tab.index if r not in ACCOUNT_ROWS and r not in gen_rows]
    seed = tab.loc[other, gen].to_numpy(float)
    tot_r = seed.sum(axis=1)
    gen_purch = pd.Series(new_sales[:, [buyers.index(t) for t in gen]].sum(axis=0), index=gen)   # gen-to-gen purchases per column
    col_t = (X - gen_purch).to_numpy()
    neg = tot_r < 0
    if neg.any():                                                   # subsidy-type rows: spread by output, outside the fit
        neg_part = np.outer(tot_r[neg], (X / X.sum()).to_numpy())
        col_t = col_t - neg_part.sum(axis=0)
    if (col_t < -1e-6).any():
        raise ValueError(f"{country}: JRC output smaller than the generation bought by the activity: "
                         f"{dict(zip(gen, np.round(col_t, 3)))}")
    fit = _ipf(seed[~neg], tot_r[~neg], np.clip(col_t, 0.0, None))
    res = np.zeros_like(seed)
    res[~neg] = fit
    if neg.any():
        res[neg] = neg_part
    tab.loc[other, gen] = res

    parts = [r for r in tab.index if r not in ACCOUNT_ROWS and r != "VALU"]
    tab.loc["TTL_INT_FNL", gen] = tab.loc[parts, gen].sum(axis=0).to_numpy()
    tab.loc["OUTPUT", gen] = (tab.loc["TTL_INT_FNL", gen] + tab.loc["VALU", gen]).to_numpy()
    tab.loc[gen_rows, "TOTAL"] = tab.loc[gen_rows, buyers].sum(axis=1).to_numpy()

    dev = float((tab.loc["OUTPUT", gen] - X).abs().max())
    if verbose:
        after = tab.loc["OUTPUT", gen] / tab.loc["OUTPUT", gen].sum()
        chg = pd.DataFrame({"before_%": 100 * before, "after_%": 100 * after, "JRC_%": 100 * mix}).round(2)
        print(f"{country}: generation refitted to the JRC electricity shares after the heat split "
              f"(max OUTPUT deviation {dev:.2e}; lowest VA share {float((tab.loc['VALU', gen] / tab.loc['OUTPUT', gen].replace(0, np.nan)).min()):.3f})")
        print(chg[(chg > 0).any(axis=1)].to_string())
    return tab
