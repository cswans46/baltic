"""
Forecast of gross electricity exports and imports (EST, LVA, LTU) from the IEA Monthly Electricity Statistics.

    python forecast_electricity_trade.py [--iea <IEA_-_Monthly_Electricity_Statistics.csv>]   (default: found in 'Trilemma metrics data/1. Energy security') [--out elec_trade_forecast.csv] [--year 2030]
                                         [--diag elec_trade_forecast_diagnostics.csv] [--sims 2000]

Steps (numpy/scipy only; statsmodels is not required):
  1. Monthly series (GWh), log transformed.
  2. SEASONAL ADJUSTMENT: classical additive decomposition of the log series (centred 2x12 moving-average trend, month effects = mean detrended value per calendar
     month, normalised to sum to zero).  The adjusted series is checked for remaining seasonality (F-test of month dummies on the first difference of the raw and of the
     adjusted series); the factors are re-estimated on the training sample at every backtest origin (no look-ahead).
  3. UNIT-ROOT TESTS on the adjusted log series: ADF (constant, lag by AIC, 5 % critical value -2.86, t-statistic from the HC3 covariance matrix) and KPSS (level, 5 %
     critical value 0.463), on the level and on the first difference.  Reported in the diagnostics file; they inform but do not decide the choice of differencing -
     the backtest does.
  4. MODELS on the adjusted log series, parameters estimated by conditional least squares (scipy): random walk ARIMA(0,1,0), ARIMA(0,1,1), ARIMA(1,1,0), ARIMA(1,1,1),
     AR(1) with mean, AR(2) with mean, ARMA(1,1) with mean, and exponential smoothing with damped trend (alpha, beta, phi estimated by least squares).
  5. BACKTEST: expanding window, origins every 6 months (at least 5 years of training); error = log(forecast / actual) of the 12-month total 1, 3 and 5 years ahead
     (months 1-12, 25-36, 49-60), re-seasonalised.  The model with the lowest mean RMSE over the three leads is used for each series.
  6. COVARIANCE: every covariance matrix is the MacKinnon-White / Davidson-MacKinnon HCCME 3, V = (J'J)^-1 J' diag(e_t^2 / (1-h_t)^2) J (J'J)^-1, with J the Jacobian of the
     residual vector (the regressor matrix for linear regressions) and h_t = J_t (J'J)^-1 J_t'.
  7. FORECAST of the calendar-year total for --year by the WILD BOOTSTRAP of Davidson and MacKinnon (2004, Sec. 4.6; Rademacher draws, Davidson and Flachaire 2008): bootstrap
     innovations u*_t = e_t v_t / (1 - h_t), the series is rebuilt recursively from the fitted model, the model is RE-ESTIMATED on every bootstrap sample (parameter uncertainty), and the
     future path is simulated with innovations drawn from the HC3-transformed residuals times fresh Rademacher draws, conditional on the observed history (Pascual, Romo and Ruiz 2004).
     The reported forecast pools the bootstrap totals of the TOP_K best backtest models with equal weight (forecast combination; Stock and Watson 2004, Timmermann 2006, Makridakis et
     al. 2020); median and 10-90 % range are given as ratios to 2022.  A sensitivity with the training sample starting in 2016 is also reported.
The series contain structural breaks (2022 energy crisis, Baltic synchronisation with the continental grid in February 2025, new interconnectors), so the intervals are wide
and the result is a statistical extrapolation, not a structural projection.
"""
from __future__ import annotations

import argparse
import warnings

import numpy as np
import pandas as pd
from scipy import optimize, stats
from scipy.signal import lfilter

CODE = {"Estonia": "EST", "Latvia": "LVA", "Lithuania": "LTU"}
FLOWS = {"Total Exports": "exports", "Total Imports": "imports"}
MODELS = ["RW", "ARIMA011", "ARIMA110", "ARIMA111", "AR1", "AR2", "ARMA11", "ETS_damped"]
TOP_K = 3
LEADS = (0, 24, 48)                      # months before the start of the 12-month target window
rng = np.random.default_rng(12345)


# ------------------------------------------------------------------------------------------------ data
def find_iea_file(path: str | None = None) -> str:
    """Resolve the IEA Monthly Electricity Statistics CSV.  Order: explicit --iea path; else the data folder
    <cwd>/Trilemma metrics data/1. Energy security (also <script folder>/../..., or $BALTIC_DATA if set) is searched,
    case-insensitively, for a .csv whose name contains 'monthly' and 'electricity'; the newest match wins."""
    import glob, os
    if path and os.path.isfile(path):
        return path
    here = os.path.dirname(os.path.abspath(__file__))
    roots = [os.environ.get("BALTIC_DATA"), os.getcwd(), os.path.dirname(here), here]
    names = ("1. Energy security", "Energy security", "Energy Security")
    hits, tried = [], []
    for r in [x for x in roots if x]:
        for sub in [os.path.join("Trilemma metrics data", n) for n in names] + [""]:
            folder = os.path.join(r, sub) if sub else r
            tried.append(folder)
            for f in glob.glob(os.path.join(folder, "*.csv")):
                b = os.path.basename(f).lower().replace("_", " ")
                if "monthly" in b and "electricity" in b and not b.startswith("~$"):
                    hits.append(f)
        if hits:
            break
    if not hits:
        raise FileNotFoundError("IEA monthly electricity CSV not found; pass --iea <file> or set BALTIC_DATA. Searched: " + "; ".join(tried))
    best = max(hits, key=os.path.getmtime)
    print(f"Using IEA file: {best}")
    return best


def load_monthly(path: str | None = None) -> dict:
    path = find_iea_file(path)
    df = pd.read_csv(path, skiprows=8)
    df = df[df.Country.isin(CODE) & (df.Product == "Electricity") & df.Balance.isin(FLOWS)].copy()
    df["m"] = pd.to_datetime(df.Time, format="%B %Y")
    out = {}
    for c, k in CODE.items():
        for b, n in FLOWS.items():
            x = df[(df.Country == c) & (df.Balance == b)].set_index("m").Value.sort_index().astype(float)
            idx = pd.date_range(x.index.min(), x.index.max(), freq="MS")
            if len(idx) != len(x) or (x <= 0).any():
                raise ValueError(f"{k} {n}: gaps or non-positive values")
            out[(k, n)] = x
    return out


# ------------------------------------------------------------------------------------------------ HC3 and wild-bootstrap helpers
def hc3(J: np.ndarray, e: np.ndarray):
    """MacKinnon-White / Davidson-MacKinnon HCCME 3 for a (nonlinear) least-squares fit.
    J: n x k Jacobian of the fitted values (= regressor matrix X in a linear regression); e: residuals.
    Returns (covariance k x k, leverage h_t).  V = (J'J)^-1 J' diag(e^2/(1-h)^2) J (J'J)^-1."""
    J = np.atleast_2d(J)
    if J.shape[1] == 0:
        return np.zeros((0, 0)), np.zeros(len(e))
    A = np.linalg.pinv(J.T @ J)
    h = np.clip(np.einsum("ij,jk,ik->i", J, A, J), 0.0, 0.98)       # leverage, capped away from 1 for stability
    meat = (J * (e / (1 - h))[:, None]).T @ (J * (e / (1 - h))[:, None])
    return A @ meat @ A, h


def wild_innovations(e: np.ndarray, h: np.ndarray, rng) -> np.ndarray:
    """Wild bootstrap innovations u*_t = e_t v_t / (1 - h_t), v_t Rademacher (Davidson-MacKinnon 2004, Sec. 4.6; Davidson-Flachaire 2008)."""
    return e / (1 - h) * rng.choice([-1.0, 1.0], size=len(e))


def num_jac(fun, x, step=1e-6):
    x = np.asarray(x, float)
    cols = []
    for i in range(len(x)):
        d = step * max(1.0, abs(x[i]))
        xp, xm = x.copy(), x.copy(); xp[i] += d; xm[i] -= d
        cols.append((fun(xp) - fun(xm)) / (2 * d))
    return np.column_stack(cols) if cols else np.zeros((len(fun(x)), 0))


# ------------------------------------------------------------------------------------------------ seasonal adjustment
def seasonal_factors(ly: pd.Series) -> pd.Series:
    """Additive month effects of a log series (classical decomposition); index 1..12, sum zero."""
    y = ly.values
    w = np.r_[0.5, np.ones(11), 0.5] / 12.0
    tr = np.full(len(y), np.nan)
    for i in range(6, len(y) - 6):
        tr[i] = np.dot(w, y[i - 6:i + 7])
    dt = pd.Series(y - tr, index=ly.index).dropna()
    f = dt.groupby(dt.index.month).mean().reindex(range(1, 13))
    return f - f.mean()


def deseasonalise(ly: pd.Series, f: pd.Series) -> pd.Series:
    return ly - f.reindex(ly.index.month).values


def seasonality_ftest(z: pd.Series) -> float:
    """p-value of the joint test of the 11 month dummies (with constant) on z: Wald statistic with the HC3 covariance, F(11, n-12) reference."""
    z = z.dropna()
    X = np.c_[np.ones(len(z)), pd.get_dummies(z.index.month).astype(float).values[:, 1:]]
    b, *_ = np.linalg.lstsq(X, z.values, rcond=None)
    e = z.values - X @ b
    V, _ = hc3(X, e)
    R = np.c_[np.zeros(11), np.eye(11)]
    W = float((R @ b) @ np.linalg.solve(R @ V @ R.T, R @ b)) / 11
    return float(1 - stats.f.cdf(W, 11, len(z) - 12))


# ------------------------------------------------------------------------------------------------ unit-root tests
def adf(z, maxlag: int = 12):
    """Augmented Dickey-Fuller with constant; lag chosen by AIC; t-statistic from the HC3 covariance matrix. Returns (t, lag)."""
    z = np.asarray(z, float)
    dz = np.diff(z)
    best = None
    for k in range(0, maxlag + 1):
        n = len(dz) - k
        Y = dz[k:]
        X = [np.ones(n), z[k:-1][:n]]
        for i in range(1, k + 1):
            X.append(dz[k - i:len(dz) - i][:n])
        X = np.column_stack(X)
        b, *_ = np.linalg.lstsq(X, Y, rcond=None)
        e = Y - X @ b
        aic = n * np.log(float(e @ e) / n) + 2 * X.shape[1]
        if best is None or aic < best[0]:
            V, _ = hc3(X, e)
            best = (aic, float(b[1] / np.sqrt(V[1, 1])), k)
    return best[1], best[2]


def kpss(z) -> float:
    """KPSS level-stationarity statistic, Bartlett kernel."""
    z = np.asarray(z, float); n = len(z)
    e = z - z.mean(); S = np.cumsum(e)
    L = int(np.ceil(12 * (n / 100) ** 0.25))
    s2 = float(e @ e) / n
    for l in range(1, L + 1):
        s2 += 2 * (1 - l / (L + 1)) * float(e[l:] @ e[:-l]) / n
    return float((S @ S) / (n ** 2 * s2))


# ------------------------------------------------------------------------------------------------ models
SPEC = dict(RW=(0, 0, 1, False), ARIMA011=(0, 1, 1, False), ARIMA110=(1, 0, 1, False), ARIMA111=(1, 1, 1, False),
            AR1=(1, 0, 0, True), AR2=(2, 0, 0, True), ARMA11=(1, 1, 0, True))          # (p, q, d, mean)


def arma_resid(par, z, p, q, mean):
    c = par[0] if mean else 0.0
    k = 1 if mean else 0
    phi, th = par[k:k + p], par[k + p:k + p + q]
    return lfilter(np.r_[1.0, -phi], np.r_[1.0, th], z - c)       # phi(L)(z-c) = theta(L) e  ->  e = phi(L)/theta(L) (z-c), zero pre-sample


def _par_from_free(x, p, q, mean):
    c = [x[0]] if mean else []
    k = 1 if mean else 0
    xs = x[k:]
    if p == 1:
        phi = [np.tanh(xs[0]) * 0.98]
    elif p == 2:
        r1, r2 = np.tanh(xs[0]) * 0.98, np.tanh(xs[1]) * 0.98
        phi = [r1 * (1 - r2), r2]
    else:
        phi = []
    th = [np.tanh(v) * 0.98 for v in xs[p:p + q]]
    return np.array(c + phi + th, float)


class Fit:
    """Estimated model on the adjusted log series ya (order of integration d)."""
    def __init__(self, model, ya):
        self.model, self.ya = model, np.asarray(ya, float)
        if model == "ETS_damped":
            self._fit_ets()
        else:
            self._fit_arma()

    # ---- ARMA / ARIMA
    def _fit_arma(self):
        p, q, d, mean = SPEC[self.model]
        self.p, self.q, self.d, self.mean = p, q, d, mean
        z = np.diff(self.ya) if d else self.ya
        self.z = z
        npar = (1 if mean else 0) + p + q
        self.k = npar
        if npar == 0:
            self.par = np.array([]); self.e = z.copy()
        else:
            x0 = np.zeros(npar)
            if mean:
                x0[0] = z.mean()
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                r = optimize.minimize(lambda x: float(np.sum(arma_resid(_par_from_free(x, p, q, mean), z, p, q, mean) ** 2)), x0,
                                      method="Nelder-Mead", options=dict(maxiter=1200, xatol=1e-5, fatol=1e-9))
            self.par = _par_from_free(r.x, p, q, mean)
            self.e = arma_resid(self.par, z, p, q, mean)
        n = len(self.e)
        self.n = n
        self.s2 = float(self.e @ self.e) / max(n - npar, 1)
        J = num_jac(lambda x: arma_resid(x, z, p, q, mean), self.par) if npar else np.zeros((n, 0))
        self.cov, self.h = hc3(J, self.e) if npar else (np.zeros((0, 0)), np.zeros(n))
        self.aic = n * np.log(self.s2) + 2 * npar

    # ---- damped-trend exponential smoothing
    @staticmethod
    def _ets_filter(y, a, b, ph):
        l, bt = y[0], y[1] - y[0]
        e = np.zeros(len(y))
        for t in range(1, len(y)):
            pred = l + ph * bt
            e[t] = y[t] - pred
            l = pred + a * e[t]
            bt = ph * bt + a * b * e[t]
        return e, l, bt

    def _fit_ets(self):
        y = self.ya
        tr = lambda x: (1 / (1 + np.exp(-np.clip(x[0], -30, 30))), 1 / (1 + np.exp(-np.clip(x[1], -30, 30))), 0.8 + 0.19 / (1 + np.exp(-np.clip(x[2], -30, 30))))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            r = optimize.minimize(lambda x: float(np.sum(self._ets_filter(y, *tr(x))[0][1:] ** 2)), np.array([0.0, -2.0, 0.0]),
                                  method="Nelder-Mead", options=dict(maxiter=600, xatol=1e-4, fatol=1e-9))
        self.par = np.array(tr(r.x))
        e, self.l, self.b = self._ets_filter(y, *self.par)
        self.e = e[1:]
        self.n, self.k, self.d = len(self.e), 3, 0
        self.s2 = float(self.e @ self.e) / (self.n - 3)
        J = num_jac(lambda x: self._ets_filter(y, *x)[0][1:], self.par, step=1e-5)
        self.cov, self.h = hc3(J, self.e)
        self.aic = self.n * np.log(self.s2) + 2 * 3

    # ---- forecasts (levels of the adjusted log series), shocks array (S,H) or None for the point forecast
    def forecast(self, H, shocks=None, history=None):
        S = 1 if shocks is None else shocks.shape[0]
        sh = np.zeros((S, H)) if shocks is None else shocks
        if self.model == "ETS_damped":
            a, b, ph = self.par
            _, l, bt = self._ets_filter(self.ya if history is None else history, a, b, ph) if history is not None else (None, self.l, self.b)
            l = np.full(S, l); bt = np.full(S, bt)
            out = np.zeros((S, H))
            for h in range(H):
                pred = l + ph * bt
                out[:, h] = pred + sh[:, h]
                l = pred + a * sh[:, h]
                bt = ph * bt + a * b * sh[:, h]
            return out
        z = self.z if history is None else (np.diff(history) if self.d else history)
        c = self.par[0] if self.mean else 0.0
        k = 1 if self.mean else 0
        phi, th = self.par[k:k + self.p], self.par[k + self.p:k + self.p + self.q]
        e_hist = lfilter(np.r_[1.0, -phi], np.r_[1.0, th], z - c)
        out = np.zeros((S, H))
        for s_ in range(S):
            e_all = np.r_[e_hist, sh[s_]]
            zf = c + lfilter(np.r_[1.0, th], np.r_[1.0, -phi], e_all)[len(e_hist):]
            out[s_] = zf
        y_last = (self.ya if history is None else history)[-1]
        return y_last + np.cumsum(out, axis=1) if self.d else out

    # ---- wild bootstrap of the forecast paths
    def bootstrap(self, H, B, rng):
        """B paths of the adjusted log series over H months: model re-estimated on each wild-bootstrap sample (HC3 innovations)."""
        paths = []
        pool = self.e / (1 - self.h)
        for _ in range(B):
            u = wild_innovations(self.e, self.h, rng)
            if self.model == "ETS_damped":
                a, b, ph = self.par
                yb = np.zeros(len(self.ya)); yb[0], yb[1] = self.ya[0], self.ya[1]
                l, bt = self.ya[0], self.ya[1] - self.ya[0]
                for t in range(1, len(self.ya)):
                    pred = l + ph * bt
                    yb[t] = pred + u[t - 1]
                    l = pred + a * u[t - 1]
                    bt = ph * bt + a * b * u[t - 1]
                try:
                    fb = Fit(self.model, yb)
                except Exception:
                    continue
            else:
                c = self.par[0] if self.mean else 0.0
                k = 1 if self.mean else 0
                phi, th = self.par[k:k + self.p], self.par[k + self.p:k + self.p + self.q]
                zb = c + lfilter(np.r_[1.0, th], np.r_[1.0, -phi], u)
                yb = np.r_[self.ya[0], self.ya[0] + np.cumsum(zb)] if self.d else zb
                fb = Fit(self.model, yb)
            shocks = rng.choice(pool, size=(1, H)) * rng.choice([-1.0, 1.0], size=(1, H))
            if self.model == "ETS_damped":
                fb2 = fb
                paths.append(fb2.forecast(H, shocks, history=self.ya)[0])
            else:
                fb.ya = self.ya
                paths.append(fb.forecast(H, shocks, history=self.ya)[0])
        return np.array(paths)


# ------------------------------------------------------------------------------------------------ backtest and forecast
def backtest(y: pd.Series, origin_every: int = 6, min_train: int = 60) -> pd.DataFrame:
    ly = np.log(y)
    n = len(ly)
    Hmax = max(LEADS) + 12
    errs = {m: {L: [] for L in LEADS} for m in MODELS}
    for t0 in range(min_train, n - 12, origin_every):
        train = ly.iloc[:t0]
        f = seasonal_factors(train)
        ya = deseasonalise(train, f).values
        idx = pd.date_range(train.index[-1] + pd.offsets.MonthBegin(1), periods=Hmax, freq="MS")
        seas = f.reindex(idx.month).values
        for m in MODELS:
            p = Fit(m, ya).forecast(Hmax)[0]
            for L in LEADS:
                if t0 + L + 12 > n:
                    continue
                tot = np.exp(p[L:L + 12] + seas[L:L + 12]).sum()
                errs[m][L].append(np.log(tot / y.iloc[t0 + L:t0 + L + 12].sum()))
    return pd.DataFrame({m: {L: (np.sqrt(np.mean(np.square(v))) if v else np.nan) for L, v in d.items()} for m, d in errs.items()})


def forecast_year(y: pd.Series, models: list, year: int, B: int, rng, start: str | None = None):
    """Pooled wild-bootstrap totals of the calendar year for the given models (equal weights)."""
    ly = np.log(y if start is None else y[y.index >= start])
    f = seasonal_factors(ly)
    ya = deseasonalise(ly, f).values
    last = ly.index[-1]
    H = (year - last.year) * 12 + (12 - last.month)
    idx = pd.date_range(last + pd.offsets.MonthBegin(1), periods=H, freq="MS")
    sel = idx.year == year
    seas = f.reindex(idx.month[sel]).values
    tot = []
    for m in models:
        paths = Fit(m, ya).bootstrap(H, B, rng)
        tot.append(np.exp(paths[:, sel] + seas).sum(axis=1))
    return np.concatenate(tot)


def update_sector_csv(path: str, res: list, year: int) -> None:
    """Write the export projections into the `EXPORTS` rows of the sector-growth CSV (elec_sector_growth.load_export_factor reads them).
    growth_2022_2030 = pooled median of the year total / 2022; value_2030_ktoe column holds the forecast GWh; growth_2025_2030 is
    recomputed from the existing value_2025 column when the row already has one (2025 annualised GWh)."""
    import os
    d = pd.read_csv(path) if os.path.isfile(path) else pd.DataFrame(columns=["country", "group", "growth_2022_2030"])
    for r in res:
        if r["flow"] != "exports":
            continue
        m = (d["country"] == r["country"]) & (d["group"] == "EXPORTS")
        row = {"country": r["country"], "group": "EXPORTS", "growth_2022_2030": r["ratio_to_2022"],
               "ref2020_sheet": "IEA Monthly Electricity Statistics + forecast_electricity_trade.py", "ref2020_row": "Total Exports",
               "value_2030_ktoe": float(r["forecast_GWh"]),
               "growth_p10": r["ratio_p10"], "growth_p90": r["ratio_p90"]}
        if m.any():
            old = d.loc[m].iloc[0]
            v25 = pd.to_numeric(old.get("value_2025_ktoe"), errors="coerce")
            row["value_2025_ktoe"] = old.get("value_2025_ktoe")
            if pd.notna(v25) and v25 > 0:
                row["growth_2025_2030"] = round(float(r["forecast_GWh"]) / float(v25), 4)
            d = d.loc[~m]
        d = pd.concat([d, pd.DataFrame([row])], ignore_index=True)
    d.to_csv(path, index=False)
    print(f"EXPORTS rows written to {path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--iea", default=None, help="IEA Monthly Electricity Statistics CSV; default: searched in <cwd>/Trilemma metrics data/1. Energy security")
    HERE = __import__("os").path.dirname(__import__("os").path.abspath(__file__))
    ap.add_argument("--out", default=__import__("os").path.join(HERE, "elec_trade_forecast.csv"))
    ap.add_argument("--diag", default=__import__("os").path.join(HERE, "elec_trade_forecast_diagnostics.csv"))
    ap.add_argument("--year", type=int, default=2030)
    ap.add_argument("--B", type=int, default=399, help="wild-bootstrap replications per model")
    ap.add_argument("--update_csv", default=None, help="sector-growth CSV whose EXPORTS rows are (re)written with the 2030/2022 export ratios")
    ap.add_argument("--seed", type=int, default=12345)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    res, diag, tests = [], [], []
    for (k, n), y in load_monthly(a.iea).items():
        ly = np.log(y); f = seasonal_factors(ly); ya = deseasonalise(ly, f)
        t = dict(country=k, flow=n, months=len(y), first=str(y.index[0].date()), last=str(y.index[-1].date()),
                 seasonal_amplitude_pct=round(100 * (np.exp(f.max() - f.min()) - 1), 1),
                 ftest_p_raw_diff=round(seasonality_ftest(ly.diff()), 4), ftest_p_adjusted_diff=round(seasonality_ftest(ya.diff()), 4),
                 adf_level=round(adf(ya.values)[0], 2), adf_diff=round(adf(np.diff(ya.values))[0], 2),
                 kpss_level=round(kpss(ya.values), 3), kpss_diff=round(kpss(np.diff(ya.values)), 3))
        t["adf_level_rejects_unit_root_5pct"] = bool(t["adf_level"] < -2.86)
        t["kpss_level_rejects_stationarity_5pct"] = bool(t["kpss_level"] > 0.463)
        tests.append(t)
        bt = backtest(y)
        score = bt.mean(axis=0).sort_values()
        top = list(score.index[:TOP_K])
        tot = forecast_year(y, top, a.year, a.B, rng)
        tot16 = forecast_year(y, top, a.year, max(a.B // 2, 50), rng, start="2016-01-01")
        base = float(y[y.index.year == 2022].sum())
        for m in MODELS:
            fm = Fit(m, ya.values)
            se = np.sqrt(np.diag(fm.cov)) if fm.k else np.array([])
            diag.append(dict(country=k, flow=n, model=m, aic=round(float(fm.aic), 1), params=";".join(f"{v:.3f}" for v in fm.par),
                             se_hc3=";".join(f"{v:.3f}" for v in se), **{f"rmse_lead{L}m": round(float(bt.loc[L, m]), 3) for L in LEADS},
                             rmse_mean=round(float(score[m]), 3), in_top_k=(m in top)))
        res.append(dict(country=k, flow=n, models="+".join(top), last_month=t["last"], base_2022_GWh=round(base), forecast_GWh=round(float(np.median(tot))),
                        ratio_to_2022=round(float(np.median(tot)) / base, 4), ratio_p10=round(float(np.percentile(tot, 10)) / base, 3),
                        ratio_p90=round(float(np.percentile(tot, 90)) / base, 3), ratio_start2016=round(float(np.median(tot16)) / base, 3),
                        backtest_rmse_best=round(float(score.iloc[0]), 3)))
        print(res[-1], flush=True)
    pd.DataFrame(res).to_csv(a.out, index=False)
    if a.update_csv:
        update_sector_csv(a.update_csv, res, a.year)
    pd.DataFrame(diag).to_csv(a.diag, index=False)
    pd.DataFrame(tests).to_csv(a.diag.replace(".csv", "_tests.csv"), index=False)
    print(pd.DataFrame(tests).T.to_string())
    print(pd.DataFrame(res).to_string(index=False))


if __name__ == "__main__":
    main()
