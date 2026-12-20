"""
Published capacity-inadequacy figures for Estonia, Latvia and Lithuania and their conversion to the expected unserved-energy
share eps that run_scenarios.py maps to output (inoperability IO model / demand cut).

    eps = LOLE_h x shortfall_MW / (8760 x average_load_MW)        (shortfall assumed constant in the loss-of-load hours)

LOLE hours are *parameters* (the reliability standards of the abstract): Latvia 3 h, Lithuania 8 h; Estonia 9 h (Elering's
recommended standard; the abstract's 10 % capacity-margin criterion is reported alongside as margin = shortfall / need).
Average load (MW) = 2022 domestic electricity balance of the article (generation + imports - exports, Tables A2/B2) / 8.76.

Sources (retrieved 30/11/2026; figures transcribed from the cited documents, check against the originals):
 EST  Elering, Security of supply report, Dec 2025 (reported by ERR News, 9 Dec 2025, news.err.ee/1609880713): dispatchable
      capacity needed 1,200 MW (2028), 1,300 MW (2030), 2,100 MW (2035) vs 851 / 751 / 976 MW secured by the market alone
      -> shortfall 349 / 549 / 1,124 MW.  Elering (4 Dec 2020), 'Studies indicate Estonia's security of supply is guaranteed up
      to 2030': recommended reliability standard 9 h, 1,000 MW controllable capacity need.
 LVA  AST Annual Report 2025 (ast.lv/sites/default/files/editor/PSO_Zinojums_2025_ENG.cleaned.pdf), p.12-17, 26-28: ERAA 2024
      LOLE for Latvia only in 2035, 0.3 h/yr (< 3 h standard) -> no inadequacy against the standard; stress case: AST 'optimistic EU2030'
      scenario deficit 349-617 MW (2030-2035).  Capacity surplus +307 MW (2030, conservative scenario A).
 LTU  Litgrid / Artelys national resource adequacy assessment (artelys.com/news/lithuania-energy-security-nraa-fna): central
      scenario meets 8 h in 2028 and exceeds it from 2030; remedial capacity to meet 8 h: 0.4 GW (central), 0.8 GW (short HVDC
      outages), up to 2.6 GW (long HVDC outages).  ENTSO-E ERAA 2025 Annex 6: Lithuania LOLE peaks in 2033 at 35.6-47.0 h/yr.
"""
from __future__ import annotations
import argparse, json

LOLE_H = {"EST": 9.0, "LVA": 3.0, "LTU": 8.0}
# GWh: generation + imports - exports, 2022 (article Tables A2, B2)
DEMAND_GWH = {"EST": 7524 + 7183 - 6172, "LVA": 5031 + 5308 - 2997, "LTU": 3940 + 12934 - 4366}
# shortfall MW by case and year
SHORTFALL_MW = {
    "baseline": {"EST": 549.0, "LVA": 0.0, "LTU": 400.0},        # EE 2030 market-only gap; LV ERAA 0.3 h < 3 h; LT central scenario
    "stress":   {"EST": 1124.0, "LVA": 617.0, "LTU": 800.0},     # EE 2035 gap; LV EU2030 deficit upper; LT short HVDC outages
    # severe: LT long HVDC outages (published); EE and LV have no published severe study, so it is constructed as the stress deficit plus the
    # capacity flagged as at risk (Elering webinar 2025): EE 236 MW of ancillary-service plants procured for 2027-2030, LV Riga CHP-2 (884 MW)
    "severe":   {"EST": 1124.0 + 236.0, "LVA": 617.0 + 884.0, "LTU": 2600.0},
}
NEED_MW = {"EST": 1300.0}                                       # Elering dispatchable need 2030 (margin = shortfall / need)


def eps(country: str, case: str = "baseline", lole_h: float | None = None) -> float:
    h = LOLE_H[country] if lole_h is None else lole_h
    avg_mw = DEMAND_GWH[country] * 1000.0 / 8760.0
    return h * SHORTFALL_MW[case][country] / (8760.0 * avg_mw)


def table(case="baseline"):
    return {c: {"eps": eps(c, case), "shortfall_MW": SHORTFALL_MW[case][c], "lole_h": LOLE_H[c],
                "avg_load_MW": DEMAND_GWH[c] * 1000 / 8760, "margin_shortfall_share_of_need": (
                    SHORTFALL_MW[case][c] / NEED_MW[c] if c in NEED_MW else None)} for c in LOLE_H}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--case", default="baseline", choices=list(SHORTFALL_MW))
    ap.add_argument("--out", default="scenario_data/adequacy_eps.json"); a = ap.parse_args()
    t = table(a.case); json.dump(t, open(a.out, "w"), indent=1)
    for c, v in t.items():
        print(c, {k: (round(x, 6) if isinstance(x, float) else x) for k, x in v.items()})
