"""
Employment coefficients as used in the thesis (Section 3.3.4, Eq. 66; data: Table 5 / Section 4.3).

Thesis method: sectoral employment for 2022 from the OECD Trade in Employment (TiM) database, 2025 edition
(ISIC Rev. 4, https://data-explorer.oecd.org/ -> 'Trade in employment (TiM) 2025 edition', dataset
DSD_TIM_2025@DF_TIM_2025), matched to the OECD input-output sectors; direct coefficient vector
e_c = employment_2022 / output_2022 (fixed production and employment structure), E = e_c (I-A)^-1 y.
The thesis reports jobs in thousands (Table 7), so the coefficient here is thousand jobs per USD million of output.

Check values (thesis Appendix 14.3, 2022 total employment, thousand jobs): EST 665.60, LVA 906.10, LTU 1451.40.

Download (Data Explorer -> Download -> 'Filtered data in tabular text (CSV)'): filter Measure = Employment (EMPN),
Counterpart area = World (W), Unit = persons (PS), Time = 2022, Reference area = EST, LVA, LTU, all activities.

Matching TiM activities to model sectors
  * model sector -> list of 'parts' (e.g. M_N_S = M + N + S); each part has alternative TiM codes in order of preference
    (e.g. A01 -> 'A01' or the combined 'A01_02').
  * a TiM code claimed by several model sectors (combined codes; D35 for all electricity activities) is shared among them
    in proportion to their 2022 output, i.e. they get the same jobs-per-output coefficient.
  * model sectors that match nothing get coefficient 0 and are listed in the coverage report.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ELEC_ACTIVITIES = {"WindBL", "SolarP", "HydroBL", "HydroP", "NuclearBL", "CoalBL", "GasBL", "OilBL", "OtherBL",
                   "GasP", "OilP", "TnD", "GDT", "HEAT"}
ISO = {"EST": "EST", "LVA": "LVA", "LTU": "LTU", "EE": "EST", "LV": "LVA", "LT": "LTU",
       "ESTONIA": "EST", "LATVIA": "LVA", "LITHUANIA": "LTU"}

# model sector (OECD IO code used in the tables) -> parts; each part = alternative TiM codes in order of preference
MODEL_TO_TIM = {
    "A01": [("A01", "A01_02", "A")], "A02": [("A02", "A01_02", "A")], "A03": [("A03", "A")],
    "B05": [("B05", "B05_06", "B")], "B06": [("B06", "B05_06", "B")],
    "B07T09": [("B07", "B07_08", "B07T09", "B"), ("B08", "B07_08", "B07T09"), ("B09", "B07T09", "B09")],
    "B07": [("B07", "B07_08")], "B08": [("B08", "B07_08")], "B09": [("B09",)],
    "C10T12": [("C10T12", "C10_12", "C")], "C13T15": [("C13T15", "C13_15", "C")], "C16": [("C16", "C")],
    "C17_18": [("C17_18", "C17T18", "C")], "C19": [("C19", "C")], "C20": [("C20", "C")], "C21": [("C21", "C")],
    "C22": [("C22", "C")], "C23": [("C23", "C")],
    "C24A": [("C24", "C24A", "C")], "C24B": [("C24", "C24B", "C")], "C25": [("C25", "C")], "C26": [("C26", "C")],
    "C27": [("C27", "C")], "C28": [("C28", "C")], "C29": [("C29", "C")],
    "C301": [("C301", "C30", "C")], "C302T309": [("C302T309", "C30", "C")], "C30": [("C30", "C")],
    "C31T33": [("C31T33", "C31_33", "C")],
    "E": [("E", "E36T39")], "F": [("F",)], "G": [("G",)],
    "H49": [("H49", "H")], "H50": [("H50", "H")], "H51": [("H51", "H")], "H52": [("H52", "H")], "H53": [("H53", "H")],
    "H53_J": [("H53", "H"), ("J58T60", "J58_60", "J"), ("J61", "J"), ("J62_63", "J62T63", "J")],
    "J58T60": [("J58T60", "J")], "J61": [("J61", "J")], "J62_63": [("J62_63", "J")],
    "I": [("I",)], "K": [("K",)], "L": [("L",)],
    "M_N_S": [("M",), ("N",), ("S",)], "M": [("M",)], "N": [("N",)], "S": [("S",)],
    "O": [("O",)], "P": [("P",)], "Q": [("Q",)], "R": [("R",), ("T",)], "T": [("T",)],
}
ELEC_PART = [("D35", "D")]


def parts_for(sector: str):
    if sector in ELEC_ACTIVITIES or sector.startswith("D_") or sector in ("D", "D35"):
        return ELEC_PART
    return MODEL_TO_TIM.get(sector)


# ----------------------------------------------------------------------------------------------
def _pick(cols, *names):
    low = {c.lower().strip(): c for c in cols}
    for n in names:
        if n in low:
            return low[n]
    return None


def find_tim_file(path: str) -> str:
    """`path` if it is a file, else the newest *tim*.csv/.xlsx (or *employment*) in its folder (OECD download names vary)."""
    import glob, os
    if os.path.isfile(path):
        return path
    folder = os.path.dirname(path) or "."
    base = os.path.basename(path).lower()
    hits = [f for f in glob.glob(os.path.join(folder, "*")) if f.lower().endswith((".csv", ".xlsx"))
            and not os.path.basename(f).startswith("~$")
            and any(k in os.path.basename(f).lower() for k in (base, "tim", "employment"))]
    if not hits:
        raise FileNotFoundError(f"No TiM file '{path}' (see employment.py for the OECD download)")
    return max(hits, key=os.path.getmtime)


def load_tim(path: str, year: int = 2022) -> pd.DataFrame:
    """Return DataFrame(country[EST/LVA/LTU], activity, persons) from an OECD Data Explorer CSV/xlsx download."""
    df = pd.read_excel(path) if str(path).lower().endswith((".xlsx", ".xls")) else pd.read_csv(path, low_memory=False)
    c_ref = _pick(df.columns, "ref_area", "reference area", "country", "cou")
    c_act = _pick(df.columns, "activity", "economic activity", "industry", "ind")
    c_val = _pick(df.columns, "obs_value", "value", "observation value")
    c_t = _pick(df.columns, "time_period", "time", "year", "period")
    if not (c_ref and c_act and c_val):
        raise ValueError(f"TiM file: need reference-area, activity and value columns; found {list(df.columns)}")
    c_meas, c_cp, c_unit = (_pick(df.columns, "measure"), _pick(df.columns, "counterpart_area", "counterpart area"),
                            _pick(df.columns, "unit_measure", "unit of measure", "unit"))
    def code(v):                                             # 'A01_02: Crop ...' or 'A01_02' -> 'A01_02'
        s = str(v).strip()
        for sep in (":", " - ", " "):
            if sep in s:
                s = s.split(sep)[0]
        return s
    def first(v):
        return ISO.get(str(v).strip().upper().split(":")[0].split(" ")[0], ISO.get(str(v).strip().upper()))
    d = pd.DataFrame({"country": df[c_ref].map(first), "activity": df[c_act].map(code),
                      "value": pd.to_numeric(df[c_val], errors="coerce")})
    mask = d.country.notna() & d.value.notna()
    if c_t:
        mask &= pd.to_numeric(df[c_t].astype(str).str[:4], errors="coerce") == year
    if c_meas:
        mask &= df[c_meas].astype(str).str.upper().str.split(":").str[0].str.strip().isin(["EMPN", "EMP"]) | df[c_meas].astype(str).str.contains("mploy", case=False)
    if c_cp:
        mask &= df[c_cp].astype(str).str.upper().str.split(":").str[0].str.strip().isin(["W", "WLD", "WORLD"]) | df[c_cp].astype(str).str.contains("World", case=False)
    if c_unit:
        mask &= ~df[c_unit].astype(str).str.contains("thousand|index|percent|%", case=False)
    if c_unit and df[c_unit].astype(str).str.contains("PT_EMP|percent", case=False).all():
        raise ValueError("TiM file holds only percentage indicators (e.g. FFD_DEM 'employment embodied in foreign final demand'); "
                         "download the employment LEVELS by activity (Measure = Employment, Unit = persons/thousands) instead")
    if c_meas and not df[c_meas].astype(str).str.contains("^EMP|^EMPN|Employment$|^Employment ", case=False, regex=True).any():
        raise ValueError(f"TiM file has no plain employment measure; measures found: {sorted(df[c_meas].astype(str).unique())[:6]}")
    d = d[mask].groupby(["country", "activity"], as_index=False).value.first()
    if d.empty:
        raise ValueError("TiM file: no rows left after filtering (year / measure / counterpart / unit)")
    return d.rename(columns={"value": "persons"})


def employment_coefficients(tim: pd.DataFrame, country: str, output: pd.Series, total_codes=("TOTAL", "_T", "T_TOTAL")):
    """
    Thousand jobs per USD million of output, per model sector (index = output.index).
    Returns (coef Series, coverage DataFrame[sector, tim_codes, jobs_thousand, output, coef]).
    """
    t = tim[tim.country == country].set_index("activity").persons
    if t.empty:
        raise ValueError(f"no TiM rows for {country}")
    sector_codes: dict[str, list[str]] = {}
    for s in output.index:
        parts = parts_for(s)
        codes: list[str] = []
        for alts in parts or []:
            hit = next((a for a in alts if a in t.index), None)
            if hit and hit not in codes:
                codes.append(hit)
        sector_codes[s] = codes
    claim: dict[str, list[str]] = {}
    for s, codes in sector_codes.items():
        for c in codes:
            claim.setdefault(c, []).append(s)
    # unit: persons -> thousand; a TiM total below 50 000 is taken to be thousands already
    tot = next((float(t[c]) for c in total_codes if c in t.index), float(t[[i for i in t.index if len(i) == 1]].sum()))
    scale = 1e-3 if tot > 5e4 else 1.0
    jobs = pd.Series(0.0, index=output.index)
    for c, secs in claim.items():
        w = output[secs].clip(lower=0)
        w = w / w.sum() if w.sum() > 0 else pd.Series(1 / len(secs), index=secs)
        jobs[secs] += float(t[c]) * scale * w
    coef = (jobs / output.where(output > 0)).fillna(0.0)
    cov = pd.DataFrame({"tim_codes": {s: "+".join(c) for s, c in sector_codes.items()}, "jobs_thousand": jobs,
                        "output_USDm": output, "coef": coef})
    return coef, cov
