"""
ARMA/ARIMA(p,d,q) price model with optional exogenous regressors, a self-built wild bootstrap and
projection to 2030 - numpy/scipy only (no statsmodels, no library bootstrap).

Model (y = log price):   phi(L) (D^d y_t - c - x_t'b) = theta(L) e_t
Estimation:  conditional sum of squares (Box & Jenkins 1976), covariance sigma^2 (J'J)^-1 from the
             numerical Jacobian of the residual vector (Gauss-Newton; Davidson & MacKinnon 2004, ch. 6-7, 10).
Bootstrap:   wild bootstrap of Davidson & MacKinnon (2004, Econometric Theory and Methods, Sec. 4.6 and
             the wild bootstrap of Sec. 4.6 / Eq. for u*_t = f(u_t) v*_t): the bootstrap DGP re-creates y*
             recursively from the estimated parameters with innovations e*_t = s * e_hat_t * v_t, where v_t
             are independent draws with E v = 0, E v^2 = 1 (Rademacher 'F2' or Mammen 'F1') and s = sqrt(n/(n-k))
             rescales the residuals (the book's f(.) with the degrees-of-freedom correction).  Future
             innovations for the forecast paths are drawn from the (rescaled) residuals times v.
Selection:   BIC over a (p,q) grid; d from an ADF test unless supplied.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.signal import lfilter


def diff(y, d):
    for _ in range(d):
        y = np.diff(y)
    return y


def adf_tstat(y, lags=4):
    """Augmented Dickey-Fuller t-statistic (constant, no trend) by OLS; 5% critical value about -2.86."""
    dy = np.diff(y)
    X = [y[lags:-1], np.ones(len(dy) - lags)] + [dy[lags - i - 1:len(dy) - i - 1] for i in range(lags)]
    X = np.column_stack(X)
    Y = dy[lags:]
    b, *_ = np.linalg.lstsq(X, Y, rcond=None)
    r = Y - X @ b
    s2 = r @ r / (len(Y) - X.shape[1])
    se = np.sqrt(s2 * np.linalg.inv(X.T @ X)[0, 0])
    return b[0] / se


def _unpack(theta, p, q, k):
    c = theta[0]
    phi = theta[1:1 + p]
    th = theta[1 + p:1 + p + q]
    beta = theta[1 + p + q:1 + p + q + k]
    return c, phi, th, beta


def css_residuals(theta, w, X, p, q):
    c, phi, th, beta = _unpack(theta, p, q, 0 if X is None else X.shape[1])
    z = w - c - (0 if X is None else X @ beta)
    e = lfilter(np.r_[1.0, th], np.r_[1.0, -phi], z)         # phi(L) z = theta(L) e  =>  e = A/B z
    return e[max(p, 1) if p else 0:]


def _penalised(theta, w, X, p, q):
    c, phi, th, beta = _unpack(theta, p, q, 0 if X is None else X.shape[1])
    pen = 0.0
    for poly in (np.r_[1.0, -phi] if p else None, np.r_[1.0, th] if q else None):
        if poly is not None and len(poly) > 1:
            m = np.abs(np.roots(poly)).min() if len(poly) > 1 else 2
            if m < 1.001:
                pen += 1e3 * (1.001 - m + 1e-3)
    e = css_residuals(theta, w, X, p, q)
    return np.r_[e, pen * np.ones(1)]


@dataclass
class ARIMAFit:
    p: int; d: int; q: int
    theta: np.ndarray
    resid: np.ndarray
    sigma2: float
    cov: np.ndarray
    names: list
    y: np.ndarray
    X: np.ndarray | None
    nobs: int
    bic: float
    aic: float

    def table(self):
        se = np.sqrt(np.diag(self.cov))
        return pd.DataFrame({"coef": self.theta, "se": se, "t": self.theta / se}, index=self.names)


def fit_arima(y, p=1, d=1, q=1, X=None, start=None):
    y = np.asarray(y, float)
    w = diff(y, d)
    Xw = None if X is None else diff(np.asarray(X, float), d) if d else np.asarray(X, float)
    if Xw is not None and Xw.ndim == 1:
        Xw = Xw[:, None]
    k = 0 if Xw is None else Xw.shape[1]
    th0 = np.zeros(1 + p + q + k)
    th0[0] = w.mean()
    if start is not None:
        th0 = start
    res = least_squares(_penalised, th0, args=(w, Xw, p, q), method="lm", xtol=1e-10, ftol=1e-10)
    theta = res.x
    e = css_residuals(theta, w, Xw, p, q)
    n = len(e)
    kk = len(theta)
    sigma2 = float(e @ e / (n - kk))
    J = res.jac[:-1]
    try:
        cov = sigma2 * np.linalg.inv(J.T @ J)
    except np.linalg.LinAlgError:
        cov = sigma2 * np.linalg.pinv(J.T @ J)
    ll = -0.5 * n * (np.log(2 * np.pi * sigma2) + 1)
    names = ["const"] + [f"AR{i + 1}" for i in range(p)] + [f"MA{i + 1}" for i in range(q)] + \
            [f"x{i + 1}" for i in range(k)]
    return ARIMAFit(p, d, q, theta, e, sigma2, cov, names, y, None if Xw is None else np.asarray(X, float),
                    n, -2 * ll + kk * np.log(n), -2 * ll + 2 * kk)


def select_order(y, d=None, max_p=3, max_q=3, X=None):
    y = np.asarray(y, float)
    if d is None:
        d = 0 if adf_tstat(y) < -2.86 else 1
    best, rows = None, []
    for p in range(max_p + 1):
        for q in range(max_q + 1):
            try:
                f = fit_arima(y, p, d, q, X)
            except Exception:
                continue
            rows.append((p, d, q, f.bic, f.aic))
            if best is None or f.bic < best.bic:
                best = f
    return best, pd.DataFrame(rows, columns=["p", "d", "q", "BIC", "AIC"]).sort_values("BIC")


# ------------------------------------------------------------------ forecasting
def _w_path(fit: ARIMAFit, eps_future, Xf=None):
    """Forecast of the (differenced) series given future innovations (zeros = point forecast)."""
    p, q = fit.p, fit.q
    c, phi, th, beta = _unpack(fit.theta, p, q, 0 if fit.X is None else fit.X.shape[1])
    w = diff(fit.y, fit.d)
    Xw = None if fit.X is None else (diff(fit.X, fit.d) if fit.d else fit.X)
    e_hist = lfilter(np.r_[1.0, th], np.r_[1.0, -phi], w - c - (0 if Xw is None else Xw @ beta))
    e_all = np.r_[e_hist, eps_future]
    # z solves phi(L) z = theta(L) e  ->  z = theta/phi e
    z_full = lfilter(np.r_[1.0, th], np.r_[1.0, -phi], e_all)
    z_f = z_full[len(e_hist):]
    xf = 0 if Xf is None else (np.diff(np.vstack([fit.X[-fit.d:], Xf]), axis=0) @ beta if fit.d else Xf @ beta)
    return c + xf + z_f


def forecast(fit: ARIMAFit, h, eps_future=None, Xf=None):
    eps = np.zeros(h) if eps_future is None else eps_future
    wf = _w_path(fit, eps, Xf)
    if fit.d == 0:
        return wf
    y = fit.y
    if fit.d == 1:
        return y[-1] + np.cumsum(wf)
    if fit.d == 2:
        d1 = np.diff(y)[-1] + np.cumsum(wf)
        return y[-1] + np.cumsum(d1)
    raise ValueError("d must be 0, 1 or 2")


def analytic_forecast_se(fit: ARIMAFit, h):
    """Innovation-only forecast standard errors from the psi-weights (no parameter uncertainty)."""
    p, q = fit.p, fit.q
    _, phi, th, _ = _unpack(fit.theta, p, q, 0 if fit.X is None else fit.X.shape[1])
    ar = np.r_[1.0, -phi]
    for _ in range(fit.d):
        ar = np.convolve(ar, [1.0, -1.0])
    imp = np.zeros(h)
    imp[0] = 1
    psi = lfilter(np.r_[1.0, th], ar, imp)
    return np.sqrt(fit.sigma2 * np.cumsum(psi ** 2))


# ------------------------------------------------------------------ wild bootstrap
def _multipliers(rng, n, kind):
    if kind == "rademacher":                      # DM (2004) 'F2'
        return rng.choice([-1.0, 1.0], size=n)
    if kind == "mammen":                          # DM (2004) 'F1'
        a = (np.sqrt(5) + 1) / (2 * np.sqrt(5))
        return np.where(rng.random(n) < a, -(np.sqrt(5) - 1) / 2, (np.sqrt(5) + 1) / 2)
    if kind == "normal":
        return rng.standard_normal(n)
    raise ValueError(kind)


def wild_bootstrap(fit: ARIMAFit, h, B=999, kind="rademacher", seed=0, refit=True, Xf=None,
                   transform=np.exp):
    """
    Returns dict(params [B x k], paths [B x h] of the (level) forecast, ...).
    Each replicate: (1) e* = s e_hat v, (2) y* rebuilt recursively from the fitted DGP, (3) model re-estimated
    on y*, (4) h-step path simulated from the re-estimated model with future innovations
    e*_{T+j} = s e_hat_{r} v_j (r drawn at random), returned in levels via `transform`.
    """
    rng = np.random.default_rng(seed)
    n = len(fit.resid)
    s = np.sqrt(n / (n - len(fit.theta)))
    c, phi, th, beta = _unpack(fit.theta, fit.p, fit.q, 0 if fit.X is None else fit.X.shape[1])
    w_hat = diff(fit.y, fit.d)
    lead = len(w_hat) - n
    Xw = None if fit.X is None else (diff(fit.X, fit.d) if fit.d else fit.X)
    mean_w = c + (0 if Xw is None else Xw @ beta)
    e_full = np.r_[np.zeros(lead), fit.resid]
    params, paths, ok = [], [], 0
    for b in range(B):
        eb = s * e_full * _multipliers(rng, len(e_full), kind)
        wb = mean_w + lfilter(np.r_[1.0, th], np.r_[1.0, -phi], eb)
        yb = None
        if fit.d == 0:
            yb = wb
        else:
            yb = np.r_[fit.y[:fit.d], fit.y[fit.d - 1] + np.cumsum(wb)] if fit.d == 1 else None
            if fit.d == 2:
                d1 = fit.y[1] - fit.y[0] + np.cumsum(wb)
                yb = np.r_[fit.y[:2], fit.y[1] + np.cumsum(d1)]
        try:
            fb = fit_arima(yb, fit.p, fit.d, fit.q, fit.X, start=fit.theta) if refit else fit
        except Exception:
            continue
        pool = s * fb.resid
        eps_f = rng.choice(pool, size=h) * _multipliers(rng, h, kind)
        paths.append(transform(forecast(fb, h, eps_f, Xf)) if transform else forecast(fb, h, eps_f, Xf))
        params.append(fb.theta)
        ok += 1
    return {"params": np.array(params), "paths": np.array(paths), "ok": ok, "kind": kind}


# ------------------------------------------------------------------ projection to a target year
def project_to_year(series: pd.Series, target_year=2030, d=None, max_p=3, max_q=3, X=None, B=999,
                    kind="rademacher", seed=0, annual_agg="mean", Xf=None):
    """
    series : log-or-level price with a PeriodIndex/DatetimeIndex (monthly or quarterly or semiannual 'YYYY-Sn').
    Returns dict with the fit, selection table, annual projection (point, bootstrap mean, SD) and bands.
    """
    s = series.dropna()
    idx = s.index
    if isinstance(idx, pd.DatetimeIndex):
        idx = idx.to_period("M")
    freq = idx.freqstr[0]
    per_year = {"M": 12, "Q": 4, "S": 2, "A": 1}.get(freq, 12)
    y = np.log(s.to_numpy(float))
    fit, table = select_order(y, d, max_p, max_q, X)
    last = idx[-1]
    if per_year == 12:
        h = (target_year - last.year) * 12 + (12 - last.month)
        fut = pd.period_range(last + 1, periods=h, freq="M")
    elif per_year == 4:
        h = (target_year - last.year) * 4 + (4 - last.quarter)
        fut = pd.period_range(last + 1, periods=h, freq="Q")
    else:
        raise ValueError("monthly or quarterly series expected (use freq conversion for semesters)")
    point = np.exp(forecast(fit, h, None, Xf))
    bs = wild_bootstrap(fit, h, B, kind, seed, Xf=Xf)
    yr = np.array([p.year for p in fut])
    sel = yr == target_year
    ann_point = point[sel].mean()
    ann_paths = bs["paths"][:, sel].mean(axis=1)
    sd_boot = ann_paths.std(ddof=1)
    se_an = analytic_forecast_se(fit, h)[sel].mean()
    return {"fit": fit, "order_table": table, "horizon": fut, "point_path": pd.Series(point, index=fut),
            "annual_point": ann_point, "annual_boot_mean": ann_paths.mean(), "annual_boot_sd": sd_boot,
            "annual_analytic_se_log": se_an, "bootstrap": bs, "ann_paths": ann_paths,
            "param_sd_boot": bs["params"].std(axis=0, ddof=1), "param_se_asymptotic": np.sqrt(np.diag(fit.cov))}


def sd_bands(mean, sd, ks=(1, 2, 3)):
    rows = []
    for k in ks:
        rows.append({"k": -k, "price": mean - k * sd, "delta": -k * sd / mean})
    rows.append({"k": 0, "price": mean, "delta": 0.0})
    for k in ks:
        rows.append({"k": k, "price": mean + k * sd, "delta": k * sd / mean})
    return pd.DataFrame(rows).sort_values("k").reset_index(drop=True)
