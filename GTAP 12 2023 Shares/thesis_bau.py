"""
Thesis-style BAU table and the common-column test.

thesis_style_bau  (thesis Eq. 68-71)
    y_2030 = g (.) y_2022 with FIXED technical, import and value-added coefficients; output follows as x = (I-A)^-1 y.
    This differs from projection.py, which grows every sector OUTPUT by g (Table C1 factor, enforced by RAS).  For
    electricity that matters: g is a final-demand growth factor, but most electricity output is sold to other
    industries, so x_elec = L y grows far less than g.  Forcing x_elec = g x_elec,2022 (the RAS route) inflates
    thermal output and emissions.
    Electricity final demand is then split across technologies as in the thesis: the group totals of Table 4 (BAU)
    with technologies inside a group in proportion to their 2022 output ("thesis"), or every technology in
    proportion to its 2022 output ("output").  Total electricity final demand is unchanged by the split.

common_column_table
    Gives every generating technology the output-weighted average input column (DOM_*, IMP_*, taxes) of the
    technologies, so technologies differ only by what they are called and by their final demand.  If the Table 8
    sign then matches the thesis, technology-specific cost structures are the cause.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import scenarios as S
from projection import ACCOUNT_ROWS, NON_SECTOR_ROWS, table_layout, growth_vectors


def set_tech_demand(table: pd.DataFrame, target: pd.Series, exclude=("EXPO",)) -> pd.DataFrame:
    """Rescale every domestic FD column of each generating technology so that its total equals `target`."""
    out = table.copy().astype(float)
    cols = S.fd_domestic_columns(table, exclude)
    demand = S.electricity_demand(table, exclude)
    col_mix = table.loc[[f"DOM_{t}" for t in target.index], cols].sum(axis=0)
    col_mix = col_mix / col_mix.sum() if col_mix.sum() > 0 else pd.Series(1 / len(cols), index=cols)
    for t, v in target.items():
        row = f"DOM_{t}"
        if demand[t] > 0:
            out.loc[row, cols] = table.loc[row, cols].to_numpy(float) * v / demand[t]
        else:
            out.loc[row, cols] = v * col_mix.to_numpy(float)
    return out


def bau_tech_targets(s0: pd.DataFrame, table: pd.DataFrame, country: str, basis: str = "thesis") -> pd.Series:
    """Technology demand totals: total of `table`, split by thesis group shares (+ 2022 output) or by 2022 output."""
    techs = S.generation_techs(table)
    total = float(S.electricity_demand(table).sum())
    out = s0.loc["OUTPUT", techs].astype(float).clip(lower=0)
    if basis == "output":
        w = out / out.sum()
    elif basis == "thesis":
        sh = np.array(S.SHARES_PCT[country]["BAU"], float)
        sh = pd.Series(sh / sh.sum(), index=S.GROUPS)
        w = pd.Series(0.0, index=techs)
        for g in S.GROUPS:
            members = [t for t in techs if S.group_of(t) == g]
            if not members:
                continue
            m = out[members]
            w[members] = (m / m.sum() if m.sum() > 0 else pd.Series(1 / len(members), index=members)) * sh[g]
        w = w / w.sum()
    else:
        raise ValueError("basis must be 'thesis' or 'output'")
    return w * total


def thesis_style_bau(s0: pd.DataFrame, country: str, basis: str = "thesis", g_row: pd.Series | None = None,
                     impose_shares: bool = True, g_fd: pd.DataFrame | None = None,
                     calibrate_elec: float | None = None) -> pd.DataFrame:
    """Balanced 2030 table from the 2022 table: y grows by g, coefficients fixed, x = L y (see module doc)."""
    m0 = S.IOModel(s0)
    _, industry_cols, fd_cols = table_layout(s0)
    if g_row is None and g_fd is None:
        _, g_row, _ = growth_vectors(s0, country)
    body = [r for r in s0.index if r not in ACCOUNT_ROWS]
    t = s0.copy().astype(float)
    # 1. final demand grows by the supplier's factor (free rows: |value|-weighted, as projection.py)
    if g_fd is not None:
        # per-cell growth (demand_growth.fd_growth_matrix): every FD column grows by its own demand aggregate
        for f in fd_cols:
            t[f] = s0[f].astype(float) * g_fd[f].reindex(s0.index).fillna(1.0)
        sector_rows, free_rows = [], []
    else:
        sector_rows = [r for r in body if r in g_row.index and not np.isnan(g_row[r])]
        free_rows = [r for r in body if r not in sector_rows]
    for f in (fd_cols if g_fd is None else []):
        vals = s0.loc[sector_rows, f].to_numpy(float)
        t.loc[sector_rows, f] = vals * g_row[sector_rows].to_numpy()
        w = np.abs(vals)
        gf = (w * g_row[sector_rows].to_numpy()).sum() / w.sum() if w.sum() > 0 else 1.0
        t.loc[free_rows, f] = s0.loc[free_rows, f].to_numpy(float) * gf
    # 2. technology split of electricity final demand
    if impose_shares:
        t = set_tech_demand(t, bau_tech_targets(s0, t, country, basis))
    if calibrate_elec is not None:
        # scale electricity final demand (domestic columns) so that total generation output (intermediate + final use)
        # grows by `calibrate_elec` = C2030/C2022; x_gen is linear in the scale k, so two evaluations solve it
        techs_ = S.generation_techs(s0)
        dom = S.fd_domestic_columns(s0)
        rows_ = [f"DOM_{x}" for x in techs_]

        def _xgen(k):
            tk = t.copy()
            tk.loc[rows_, dom] = t.loc[rows_, dom].to_numpy(float) * k
            yk = pd.Series(tk.loc[[f"DOM_{s}" for s in m0.sectors], fd_cols].sum(axis=1).to_numpy(float), index=m0.sectors)
            return float(m0.output(yk)[techs_].sum())
        a1, a2 = _xgen(1.0), _xgen(2.0)
        k = (calibrate_elec * float(m0.x0[techs_].sum()) - a1) / (a2 - a1) + 1.0 if a2 != a1 else 1.0
        t.loc[rows_, dom] = t.loc[rows_, dom].to_numpy(float) * k
        t.attrs["elec_fd_scale"] = k
    # 3. output from the Leontief inverse with the 2022 coefficients
    y = pd.Series(t.loc[[f"DOM_{s}" for s in m0.sectors], fd_cols].sum(axis=1).to_numpy(float), index=m0.sectors)
    x = m0.output(y)
    ratio = (x / m0.x0.where(m0.x0 > 0)).fillna(1.0)
    # 4. industry columns scale with own output (coefficients fixed); OUTPUT = x
    cols = [c for c in industry_cols if c in ratio.index]
    t.loc[body, cols] = s0.loc[body, cols].to_numpy(float) * ratio[cols].to_numpy()[None, :]
    for r in ("TTL_INT_FNL", "OUTPUT"):
        if r in s0.index:
            t.loc[r, cols] = s0.loc[r, cols].to_numpy(float) * ratio[cols].to_numpy()
    return t


def common_column_table(table: pd.DataFrame) -> pd.DataFrame:
    """Every generating technology gets the output-weighted average input column; VALU absorbs the difference."""
    t = table.copy().astype(float)
    techs = S.generation_techs(t)
    rows = [r for r in t.index if r not in ("TTL_INT_FNL", "OUTPUT", "VALU")]
    out = t.loc["OUTPUT", techs]
    coef = t.loc[rows, techs].sum(axis=1) / out.sum()
    t.loc[rows, techs] = np.outer(coef.to_numpy(), out.to_numpy())
    t.loc["TTL_INT_FNL", techs] = t.loc[rows, techs].sum(axis=0)
    t.loc["VALU", techs] = out - t.loc["TTL_INT_FNL", techs]
    return t


def balance_generation_rows(table: pd.DataFrame, extra=("GDT", "HEAT", "TnD"), verbose: bool = True):
    """
    Make the electricity activities row-balanced: for every generating technology (and GDT / TnD) the sales row
    DOM_i (intermediate sales + all final demand incl. exports) is rescaled to equal the column OUTPUT_i.
    Diagnosed in the 2022 tables: x = (I-A)^-1 y was 2.5x OUTPUT for coal and 0.4x for oil, because the technology
    columns (cost side, split by JRC output) and the technology rows (sales side) of the disaggregated table were not
    split consistently.  After the row scaling A = Z/OUTPUT and y satisfy OUTPUT = A OUTPUT + y exactly for these
    activities; value added of the buying columns absorbs the change in their input costs (OUTPUT is unchanged).
    Returns (table, report DataFrame[activity, row_sum/OUTPUT before, min VALU/OUTPUT after]).
    """
    t = table.copy().astype(float)
    m = S.IOModel(t)
    fd = [c for c in t.columns if c not in m.sectors and c != "TOTAL"]
    acts = [a for a in list(S.generation_techs(t)) + [e for e in extra if e in m.sectors] if f"DOM_{a}" in t.index]
    rep = []
    for a in acts:
        row = f"DOM_{a}"
        rs = float(t.loc[row, m.sectors].sum() + t.loc[row, fd].sum())
        out = float(t.loc["OUTPUT", a])
        if out > 0 and rs > 0:
            t.loc[row, :] = t.loc[row, :].astype(float) * (out / rs)
        elif out <= 0 and rs > 0:
            t.loc[row, :] = 0.0
        rep.append({"activity": a, "row_sum_over_OUTPUT_before": rs / out if out > 0 else np.nan})
    body = [r for r in t.index if r not in ("TTL_INT_FNL", "OUTPUT", "VALU")]
    cols = m.sectors
    t.loc["TTL_INT_FNL", cols] = t.loc[body, cols].sum(axis=0)
    t.loc["VALU", cols] = t.loc["OUTPUT", cols] - t.loc["TTL_INT_FNL", cols]
    rep = pd.DataFrame(rep).set_index("activity")
    va_share = (t.loc["VALU", cols] / t.loc["OUTPUT", cols].where(t.loc["OUTPUT", cols] > 0)).dropna()
    rep.attrs["min_va_share"] = float(va_share.min())
    rep.attrs["negative_va"] = [c for c in va_share.index if va_share[c] < 0]
    if verbose:
        print("  balance_generation_rows: row sum / OUTPUT before ->",
              {k: round(v, 3) for k, v in rep.row_sum_over_OUTPUT_before.items()},
              "| lowest value-added share after: %.3f" % rep.attrs["min_va_share"],
              ("| NEGATIVE value added in " + str(rep.attrs["negative_va"])) if rep.attrs["negative_va"] else "")
    return t, rep
