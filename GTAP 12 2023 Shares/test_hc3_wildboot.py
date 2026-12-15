"""HC3 and wild-bootstrap checks for electricity_price_model and forecast_electricity_trade."""
import numpy as np
import electricity_price_model as pm
import forecast_electricity_trade as ft


def test_hc3_matches_ols_closed_form():
    rng = np.random.default_rng(0)
    X = np.c_[np.ones(80), rng.normal(size=80)]
    e = rng.normal(size=80) * (1 + np.abs(X[:, 1]))
    b = np.linalg.lstsq(X, X @ [1, 2] + e, rcond=None)[0]
    r = X @ [1, 2] + e - X @ b
    V, h = ft.hc3(X, r)
    A = np.linalg.inv(X.T @ X)
    hh = np.diag(X @ A @ X.T)
    V2 = A @ X.T @ np.diag(r ** 2 / (1 - hh) ** 2) @ X @ A
    assert np.allclose(V, V2) and np.allclose(h, hh)


def test_price_fit_and_bootstrap_use_hc3():
    rng = np.random.default_rng(1)
    y = np.cumsum(rng.normal(0.01, 0.05, 60))
    f = pm.fit_arima(y, 1, 1, 0)
    assert f.leverage is not None and f.cov.shape == f.cov_classical.shape
    bs = pm.wild_bootstrap(f, 6, B=30, seed=2)
    assert bs["ok"] > 10 and bs["paths"].shape[1] == 6


def test_trade_models_bootstrap():
    rng = np.random.default_rng(3)
    y = np.cumsum(rng.normal(0, 0.1, 100)) * 0.2 + 5
    for m in ("RW", "AR1", "ARIMA111", "ETS_damped"):
        fit = ft.Fit(m, y)
        assert fit.bootstrap(12, 5, rng).shape == (5, 12)
