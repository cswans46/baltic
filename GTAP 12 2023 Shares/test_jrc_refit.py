import numpy as np
import pandas as pd

from jrc_refit import refit_generation, _ipf


def _table():
    cols = ["A", "B", "CoalBL", "WindBL", "HEAT", "FD"]
    rows = ["DOM_A", "DOM_B", "DOM_CoalBL", "DOM_WindBL", "DOM_HEAT", "IMP_OTHER", "VALU"]
    rng = np.random.default_rng(3)
    seed = rng.uniform(0.5, 2.0, (len(rows), len(cols)))
    out = np.array([100.0, 80.0, 60.0, 30.0, 10.0])
    fd = 40.0
    row_t = np.r_[out, 20.0, 0.0]
    row_t[-1] = out.sum() + fd - row_t[:-1].sum()
    col_t = np.r_[out, fd]
    m = _ipf(seed, row_t, col_t, floor=0.0)
    t = pd.DataFrame(m, index=rows, columns=cols)
    t.loc["TTL_INT_FNL"] = np.r_[t.loc[[r for r in rows if r != "VALU"], cols[:-1]].sum().to_numpy(), 0.0]
    t.loc["OUTPUT"] = np.r_[(t.loc["TTL_INT_FNL", cols[:-1]] + t.loc["VALU", cols[:-1]]).to_numpy(), 0.0]
    t["TOTAL"] = t[cols].sum(axis=1)
    return t


def test_refit_hits_jrc_shares_and_keeps_table_balanced():
    t = _table()
    shares = pd.Series({"CoalBL": 0.25, "WindBL": 0.75})
    n = refit_generation(t, shares, "TST", verbose=False)
    gen = ["CoalBL", "WindBL"]
    out = n.loc["OUTPUT", gen]
    assert np.allclose(out / out.sum(), [0.25, 0.75])
    assert np.isclose(out.sum(), t.loc["OUTPUT", gen].sum())
    cols = ["A", "B", "CoalBL", "WindBL", "HEAT"]
    body = [r for r in n.index if r not in ("TTL_INT_FNL", "OUTPUT")]
    assert np.allclose(n.loc[body, cols].sum(), n.loc["OUTPUT", cols])                       # columns balance
    assert np.allclose(n.loc[[f"DOM_{c}" for c in cols], "TOTAL"], n.loc["OUTPUT", cols])    # sales = output
    for c in ["A", "B", "HEAT", "FD"]:                                                        # other columns unchanged in total
        assert np.isclose(n.loc[body, c].sum(), t.loc[body, c].sum())
    other = [r for r in body if r not in ("DOM_CoalBL", "DOM_WindBL")]
    assert np.allclose(n.loc[other, "TOTAL"], t.loc[other, "TOTAL"])                         # other rows keep their totals
