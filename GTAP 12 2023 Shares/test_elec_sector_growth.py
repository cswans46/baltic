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


def test_export_factor_percentiles(tmp_path):
    p = tmp_path / "g.csv"
    pd.DataFrame([dict(country="XXX", group="EXPORTS", growth_2022_2030=0.8, growth_p10=0.5, growth_p90=1.2)]).to_csv(p, index=False)
    assert E.load_export_factor(str(p), "XXX") == 0.8
    assert E.load_export_factor(str(p), "XXX", "growth_p10") == 0.5
    assert E.load_export_factor(str(p), "XXX", "growth_p90") == 1.2
    assert E.load_export_factor(str(p), "YYY") is None
    assert E.load_export_factor(str(p), "XXX", "no_such_column") is None


def test_collect_cases_ranges(tmp_path):
    import collect_cases as CC
    sc = ["S0", "S1", "S2", "S3", "S4_all"]
    for case, e in (("est", 100.), ("est_lo", 90.), ("est_hi", 110.), ("natfd", 105.), ("ec", 102.), ("flat", 99.), ("thesis", 98.), ("demandbasis", 100.), ("thesiscost", 100.)):
        d = tmp_path / case; d.mkdir()
        for c in CC.C3:
            q = pd.DataFrame({"emissions_total": [100., e, e * .9, e * .89, e * .9], "output": [1000., 1100, 1100, 1100, 1100], "GDP": [500., 550, 551, 551, 551],
                              "import_dependence": [.4, .4, .42, .42, .38]}, index=sc)
            q.to_csv(d / f"{c}_quantity_scenarios.csv")
            pd.DataFrame({"dHPI_%": [1., 2., 3., 4.]}, index=["P1", "P2", "P3", "P4"]).to_csv(d / f"{c}_price_scenarios.csv")
    import sys
    old = sys.argv; sys.argv = ["collect_cases", "--cases", str(tmp_path)]
    try:
        CC.main()
    finally:
        sys.argv = old
    r = pd.read_csv(tmp_path / "ranges.csv").set_index(["country", "metric"])
    x = r.loc[("EST", "BAU emissions (Mt)")]
    assert x.central == 100 and x.export_lo == 90 and x.export_hi == 110 and x.demand_min == 98 and x.demand_max == 105
