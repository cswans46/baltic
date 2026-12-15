"""Synthetic check: group electricity use follows the group rates; national total is reproduced as the weighted mean."""
import numpy as np
import pandas as pd
import elec_sector_growth as E


def test_buyer_group():
    blk = {"WindBL"}
    assert E.buyer_group("C20", blk) == "EII"
    assert E.buyer_group("C19", blk) is None
    assert E.buyer_group("H49", blk) == "TRANSPORT"
    assert E.buyer_group("F", blk) == "OTHER_IND"
    assert E.buyer_group("Q", blk) == "SERVICES"
    assert E.buyer_group("WindBL", blk) is None


def test_uplift_matches_total(tmp_path, monkeypatch):
    w = pd.Series({"EII": 10., "OTHER_IND": 20., "SERVICES": 40., "TRANSPORT": 10., "HOUSEHOLDS": 20.})
    e = {"EII": 1.1, "OTHER_IND": 1.3, "SERVICES": 1.0, "TRANSPORT": 1.05, "HOUSEHOLDS": 0.8}
    rows = [dict(country="XXX", group=g, growth_2022_2030=v) for g, v in e.items()] + [dict(country="XXX", group="TOTAL", growth_2022_2030=1.2)]
    p = tmp_path / "g.csv"; pd.DataFrame(rows).to_csv(p, index=False)
    monkeypatch.setattr(E, "group_use", lambda s0: w)
    out = E.sector_electricity_growth(None, "XXX", str(p))
    assert abs((w * out["electricity_growth"]).sum() / w.sum() - 1.2) < 1e-12
    r = out["electricity_growth"] / pd.Series(e)
    assert np.allclose(r, r.iloc[0])
