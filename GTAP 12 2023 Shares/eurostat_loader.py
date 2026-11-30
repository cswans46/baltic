"""Tidy loader for Eurostat 'Data browser' spreadsheet downloads (nrg_pc_204 and nrg_pc_204_h)."""
from __future__ import annotations
import re
import warnings
import pandas as pd

GEO = {"Estonia": "EE", "Latvia": "LV", "Lithuania": "LT"}


def load_eurostat_xlsx(path: str, countries=GEO) -> pd.DataFrame:
    """Return long frame: geo, period (e.g. 2023-S1), year, semester, band, tax, currency, value."""
    warnings.filterwarnings("ignore")
    xl = pd.ExcelFile(path)
    out = []
    for sh in xl.sheet_names:
        if sh == "Summary":
            continue
        d = xl.parse(sh, header=None)
        meta = {}
        for i in range(0, 12):
            k, v = d.iat[i, 0], d.iat[i, 2]
            if isinstance(k, str) and isinstance(v, str):
                meta[k.strip()] = v
        trow = d.index[d[0].astype(str).str.strip() == "TIME"][0]
        periods = {j: v for j, v in d.iloc[trow].items() if isinstance(v, str) and re.match(r"\d{4}-S[12]", v)}
        for _, r in d.iloc[trow + 1:].iterrows():
            g = str(r[0]).strip()
            if g not in countries:
                continue
            for j, p in periods.items():
                v = pd.to_numeric(r[j], errors="coerce")
                if pd.notna(v):
                    out.append(dict(geo=countries[g], period=p, year=int(p[:4]), semester=int(p[-1]),
                                    band=meta.get("Energy consumption", "")[-8:].strip(),
                                    tax=meta.get("Taxes", ""), currency=meta.get("Currency", ""), value=float(v)))
    return pd.DataFrame(out).drop_duplicates()


def household_series(frames, band="band DC", tax="All taxes and levies included", currency="Euro"):
    """Concatenate the old (_h) and new methodology files into one semiannual series per country."""
    df = pd.concat(frames, ignore_index=True)
    df = df[(df.band.str.contains(band)) & (df.tax.str.startswith(tax[:20])) & (df.currency == currency)]
    return df.sort_values(["geo", "year", "semester"]).drop_duplicates(["geo", "period"], keep="last")
