import pandas as pd, scenarios as S
t = pd.read_csv(r"<tables folder>\EST2022_gtap_full_baseline_disaggregated.csv", index_col=0)
techs = S.generation_techs(t)
out = t.loc["OUTPUT", techs].astype(float); ow = out / out.sum()
rows = [r for r in t.index if r.startswith("IMP_") and r not in ("IMP_D", "IMP_OTHER")]
d = [abs(t.loc[r, techs].astype(float) / t.loc[r, techs].astype(float).sum() - ow).max()
     for r in rows if t.loc[r, techs].astype(float).sum() > 0]
print(len(d), "rows; max gap to output shares:", max(d), "; rows over 1pp:", sum(x > 0.01 for x in d))