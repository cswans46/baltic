"""
Capital-stock projection to 2030 and the capital-constrained growth sensitivity.

Projection models (compared by rolling-origin pseudo-out-of-sample error, the usual forecast-evaluation
design; the lowest mean absolute percentage error over h-year horizons is chosen per country):
  PIM   perpetual inventory  K_{t+1} = (1-delta) K_t + I_t, I_t = i * Y_t, with delta and the investment ratio i
        estimated on the most recent window (Berlemann & Wesselhoeft 2014; Kamps 2006; Feenstra, Inklaar &
        Timmer 2015 for the Penn World Table capital stock; this is also the capital-accumulation block of the
        European Commission's production-function method, Havik et al. 2014).
  KY    constant capital-output ratio (balanced growth, Solow/Kaldor) K_t = k * Y_t.
  TREND log-linear trend in K.
Inputs are annual series: real GDP (Y), real gross fixed capital formation (I) and the net capital stock (K)
from AMECO (OKND/OIGT/OVGD), Eurostat (nama_10_gdp, nama_10_nfa_st) or PWT (rnna, rgdpna, csh_i).

Sensitivity ("capital sufficiency"): output growth g_Y implies a required capital growth; if projected
capital grows slower (kappa < g_Y), Cobb-Douglas output elasticity alpha transmits the shortfall:
    g_cap = g * min(1, ((1+kappa)/(1+g_Y)) ** alpha)  or two-sided with `two_sided=True`.
"""
from __future__ import annotations
import numpy as np
import pandas as pd


def pim_path(K0, Y_path, delta, inv_ratio):
    K = [K0]
    for y in Y_path:
        K.append((1 - delta) * K[-1] + inv_ratio * y)
    return np.array(K[1:])


def estimate_pim_params(K: pd.Series, Y: pd.Series, I: pd.Series, window=8):
    """delta from the accounting identity  K_{t+1}-K_t = I_t - delta K_t  (OLS through the origin) and mean I/Y."""
    df = pd.concat({"K": K, "Y": Y, "I": I}, axis=1).dropna().tail(window + 1)
    dK = df.K.diff().shift(-1).dropna()
    Kt = df.K.loc[dK.index]
    It = df.I.loc[dK.index]
    z = (It - dK)
    delta = float((z * Kt).sum() / (Kt ** 2).sum())
    return float(np.clip(delta, 0.005, 0.15)), float((df.I / df.Y).mean())


def _forecast(model, K, Y, I, h, g_Y, window=8):
    if model == "PIM":
        d, i = estimate_pim_params(K, Y, I, window)
        Yp = Y.iloc[-1] * (1 + g_Y) ** np.arange(1, h + 1)
        return pim_path(K.iloc[-1], Yp, d, i)
    if model == "KY":
        k = (K / Y).tail(window).mean()
        return k * Y.iloc[-1] * (1 + g_Y) ** np.arange(1, h + 1)
    if model == "TREND":
        t = np.arange(len(K)); b = np.polyfit(t[-window - 1:], np.log(K.to_numpy()[-window - 1:]), 1)
        return np.exp(np.polyval(b, len(K) - 1 + np.arange(1, h + 1)))
    raise KeyError(model)


def backtest(K: pd.Series, Y: pd.Series, I: pd.Series, horizons=(3, 5), min_train=15, window=8):
    """Rolling-origin MAPE of each model using the realised GDP growth over the horizon (isolates K dynamics)."""
    res = {m: [] for m in ("PIM", "KY", "TREND")}
    idx = K.dropna().index
    for end in range(min_train, len(idx) - min(horizons)):
        for h in horizons:
            if end + h >= len(idx):
                continue
            tr = idx[:end + 1]
            g = (Y.loc[idx[end + h]] / Y.loc[idx[end]]) ** (1 / h) - 1
            for m in res:
                f = _forecast(m, K.loc[tr], Y.loc[tr], I.loc[tr], h, g, window)
                res[m].append(abs(f[-1] / K.loc[idx[end + h]] - 1))
    return pd.Series({m: float(np.mean(v)) if v else np.nan for m, v in res.items()}, name="MAPE")


def project_capital(K, Y, I, g_Y: float, target_year=2030, window=8, horizons=(3, 5)):
    """Choose the best model by backtest and project K to target_year. Returns dict."""
    score = backtest(K, Y, I, horizons, window=window)
    best = score.idxmin()
    last = int(K.dropna().index[-1])
    h = target_year - last
    path = _forecast(best, K.dropna(), Y.dropna(), I.dropna(), h, g_Y, window)
    return {"model": best, "backtest_mape": score, "path": pd.Series(path, index=range(last + 1, target_year + 1)),
            "growth_to_target": path[-1] / float(K.dropna().iloc[-1]) - 1, "annual_rate": (path[-1] / float(K.dropna().iloc[-1])) ** (1 / h) - 1}


def capital_constrained_factors(g: pd.Series, g_Y: float, kappa: float, alpha: float = 0.35,
                                two_sided: bool = False) -> pd.Series:
    """
    g      : cumulative 2022->2030 growth factors by sector (Table C1)
    g_Y    : cumulative aggregate output growth factor
    kappa  : cumulative capital-stock growth factor (K2030/K2022)
    alpha  : output elasticity of capital (capital income share, ~0.3-0.4 for the Baltics in AMECO)
    """
    phi = (kappa / g_Y) ** alpha
    if not two_sided:
        phi = min(1.0, phi)
    return g * phi
