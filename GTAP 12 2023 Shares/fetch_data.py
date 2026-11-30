"""
Download the public data series needed by the price, capital and adequacy routines.  Run on a machine with
internet access (the build sandbox cannot reach these hosts):

    python fetch_data.py --out scenario_data [--entsoe_token XXXX]

Eurostat dissemination API (SDMX 2.1 CSV, no key):
    nrg_pc_204    household electricity prices, bi-annual, new methodology (2021-S2 onwards)
    nrg_pc_204_h  household electricity prices, bi-annual, historical methodology (2007-S1 .. 2020-S2)
    prc_hicp_midx HICP monthly index, COICOP CP0451 (electricity), 2015=100, from 1996/97 - longest monthly series
    nama_10_gdp   GDP and GFCF, chain-linked volumes (B1GQ, P51G)   [annual capital block]
    nrg_ind_ren / nrg_bal_c  optional drivers (renewable share, demand)
ENTSO-E Transparency Platform (document A44, day-ahead prices; bidding zones EE, LV, LT; needs a free token):
    https://web-api.tp.entsoe.eu/api  (EIC: EE 10Y1001A1001A39I, LV 10YLV-1001A00074, LT 10YLT-1001A0008Q)
Not automated (licence/format): Penn World Table 10.01 (rug.nl/ggdc), AMECO (economy-finance.ec.europa.eu/ameco),
ERAA / pras-linkage exports for adequacy inputs.
"""
import argparse, os, sys
import requests

ESTAT = "https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/{ds}/{key}?format=SDMX-CSV&startPeriod={start}"
JOBS = {
    "nrg_pc_204": ("S.KWH2500-4999.I_TAX.EUR.EE+LV+LT", "2021-S2"),
    "nrg_pc_204_h": ("S.KWH2500-4999.I_TAX.EUR.EE+LV+LT", "2007-S1"),
    "prc_hicp_midx": ("M.I15.CP0451.EE+LV+LT", "1996-01"),
    "nama_10_gdp": ("A.CLV15_MEUR.B1GQ+P51G.EE+LV+LT", "1995"),
}
# NB: the dimension order differs per dataset; if a key returns 400, open the dataset in the Data Browser, use
# 'Download -> SDMX-CSV -> API query' and paste the key here.


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="scenario_data"); ap.add_argument("--entsoe_token")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    for ds, (key, start) in JOBS.items():
        r = requests.get(ESTAT.format(ds=ds, key=key, start=start), timeout=120)
        path = os.path.join(a.out, f"eurostat_{ds}.csv")
        if r.ok:
            open(path, "wb").write(r.content); print("saved", path)
        else:
            print(f"{ds}: HTTP {r.status_code} - see note in fetch_data.py", file=sys.stderr)
    if a.entsoe_token:
        print("ENTSO-E: implement per your token; see docstring (documentType=A44, processType=A01).")


if __name__ == "__main__":
    main()
