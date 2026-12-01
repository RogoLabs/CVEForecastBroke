"""Forecasting methods used in the replay.

Each method takes (hist, future) and returns monthly count forecasts.
  hist    DataFrame indexed by monthly Period with columns n, bd, rate
  future  list of monthly Periods to forecast

Everything is fitted on hist only. Methods that model the per-business-day rate
multiply back by the business days of each future month.
"""
import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsforecast.models import AutoARIMA, AutoCES, AutoETS, AutoTheta

from common import bdays

warnings.filterwarnings("ignore")


def _fbd(future):
    return np.array([bdays(p) for p in future], dtype=float)


# ---- naive baselines -------------------------------------------------------

def naive_last(h, f):
    return h.rate.iloc[-1] * _fbd(f)


def naive_mean3(h, f):
    return h.rate.iloc[-3:].mean() * _fbd(f)


def naive_mean12(h, f):
    return h.rate.iloc[-12:].mean() * _fbd(f)


def seasonal_naive(h, f):
    return np.array([h.n.get(p - 12 * int(np.ceil((p - h.index[-1]).n / 12)), np.nan)
                     for p in f], dtype=float)


def drift(h, f):
    y = h.n.values
    slope = (y[-1] - y[0]) / (len(y) - 1)
    return y[-1] + slope * np.arange(1, len(f) + 1)


def yoy_ratio(h, f, k=6):
    """Last year's same months, scaled by the mean year-over-year ratio of the last k."""
    r = [h.rate.iloc[-i] / h.rate.iloc[-i - 12] for i in range(1, k + 1)]
    ratio = float(np.exp(np.mean(np.log(r))))
    base = np.array([h.rate.get(p - 12 * int(np.ceil((p - h.index[-1]).n / 12)))
                     for p in f], dtype=float)
    return base * ratio * _fbd(f)


# ---- regression on the log rate -------------------------------------------

def _design(idx, seasonal):
    t = np.arange(len(idx), dtype=float)
    cols = [np.ones_like(t), t]
    if seasonal:
        mo = np.array([p.month for p in idx])
        cols += [(mo == k).astype(float) for k in range(2, 13)]
    return np.column_stack(cols)


def loglin(h, f, window=None, seasonal=False, phi=1.0):
    d = h.iloc[-window:] if window else h
    X = _design(d.index, seasonal)
    beta, *_ = np.linalg.lstsq(X, np.log(d.rate.values), rcond=None)
    a, g = beta[0], beta[1]
    out, cum = [], 0.0
    for i, p in enumerate(f):
        cum += phi ** (i + 1)
        lv = a + g * (len(d) - 1) + g * cum
        if seasonal and p.month >= 2:
            lv += beta[p.month]
        out.append(np.exp(lv) * bdays(p))
    return np.array(out)


def negbin_glm(h, f, window=48, seasonal=True):
    """Negative binomial GLM, log link, log(business days) offset, linear trend."""
    d = h.iloc[-window:] if window else h
    X = _design(d.index, seasonal)
    off = np.log(d.bd.values)
    pois = sm.GLM(d.n.values, X, family=sm.families.Poisson(), offset=off).fit()
    mu = pois.mu
    aux = ((d.n.values - mu) ** 2 - d.n.values) / mu
    alpha = max(float(sm.OLS(aux, mu).fit().params[0]), 1e-6)
    res = sm.GLM(d.n.values, X, family=sm.families.NegativeBinomial(alpha=alpha),
                 offset=off).fit()
    b = np.asarray(res.params)
    out = []
    for i, p in enumerate(f):
        lv = b[0] + b[1] * (len(d) + i)
        if seasonal and p.month >= 2:
            lv += b[p.month]
        out.append(np.exp(lv) * bdays(p))
    return np.array(out)


def holt_damped(h, f, phi=0.9):
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    y = np.log(h.rate.values)
    fit = ExponentialSmoothing(y, trend="add", damped_trend=True,
                               initialization_method="estimated").fit(
        damping_trend=phi, optimized=True)
    return np.exp(fit.forecast(len(f))) * _fbd(f)


# ---- statsforecast automatic models ---------------------------------------

def _sf(model_cls, h, f, log_rate, **kw):
    y = np.log(h.rate.values) if log_rate else h.n.values.astype(float)
    m = model_cls(season_length=12, **kw).fit(y)
    p = np.asarray(m.predict(len(f))["mean"], dtype=float)
    return np.exp(p) * _fbd(f) if log_rate else p


def build():
    M = {
        "naive: last month's rate": naive_last,
        "naive: mean rate, last 3 months": naive_mean3,
        "naive: mean rate, last 12 months": naive_mean12,
        "naive: seasonal": seasonal_naive,
        "naive: drift": drift,
        "YoY ratio, last 6 months": lambda h, f: yoy_ratio(h, f, 6),
        "YoY ratio, last 12 months": lambda h, f: yoy_ratio(h, f, 12),
        "Holt damped trend, log rate": holt_damped,
    }
    for w in (24, 36, 48, 60, None):
        lbl = f"{w} months" if w else "full history"
        M[f"log-linear trend, {lbl}"] = lambda h, f, w=w: loglin(h, f, w, False)
        M[f"log-linear trend + month effects, {lbl}"] = (
            lambda h, f, w=w: loglin(h, f, w, True))
    for w in (24, 48):
        M[f"log-linear trend, {w} months, damped 0.9"] = (
            lambda h, f, w=w: loglin(h, f, w, False, 0.9))
    for w in (36, 48, 60, None):
        lbl = f"{w} months" if w else "full history"
        M[f"negative binomial GLM, {lbl}"] = lambda h, f, w=w: negbin_glm(h, f, w, True)
    for name, cls in (("AutoARIMA", AutoARIMA), ("AutoETS", AutoETS),
                      ("AutoTheta", AutoTheta), ("AutoCES", AutoCES)):
        M[f"{name}, counts"] = lambda h, f, c=cls: _sf(c, h, f, False)
        M[f"{name}, log rate"] = lambda h, f, c=cls: _sf(c, h, f, True)
    return M


METHODS = build()
FAST = [k for k in METHODS if not k.startswith("Auto") and "Holt" not in k
        and "negative binomial" not in k]


def family(name: str) -> str:
    if name.startswith("naive"):
        return "naive"
    if name.startswith("Auto") or name.startswith("Holt"):
        return "state space / ARIMA"
    if name.startswith("YoY"):
        return "ratio"
    return "regression"


def run(name, hist, future):
    """Forecast, or None if the method fails or returns something unusable."""
    try:
        out = np.asarray(METHODS[name](hist, future), dtype=float)
    except Exception:
        return None
    if out.shape != (len(future),) or not np.all(np.isfinite(out)) or np.any(out < 0):
        return None
    return out


def future_months(origin: pd.Period, through: pd.Period):
    return list(pd.period_range(origin + 1, through, freq="M"))
