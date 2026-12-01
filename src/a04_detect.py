#!/usr/bin/env python3
"""Could the break have been detected? Aggregate detectors and a per-CNA monitor.

Everything is run as it would have been at the time: each statistic for month t
uses data through month t only.
"""
import numpy as np
import pandas as pd
import ruptures as rpt

import common as c
import methods as M

Z_THRESHOLD = 3.0
CONSECUTIVE = 2
BASELINE_MONTHS = 12
BASELINE_GAP = 2          # months between the end of the baseline and the tested month
MIN_BASELINE_CVES = 24
REARM_MONTHS = 12
MONITOR_FROM = "2021-01"


def aggregate(s, cy):
    origin = pd.Period(f"{cy}-01", "M")
    lr = np.log(s.rate)

    # 1. month-over-month change, z-scored against its own history to date
    d = lr.diff()
    mom = {}
    for p in s.loc[f"{cy - 1}-01":].index:
        past = d.loc[:p - 1].iloc[-120:]
        mom[str(p)] = float((d[p] - past.mean()) / past.std())
    mom_sd = float(d.loc["2016-01":f"{cy - 1}-12"].std())

    # 2. one-step-ahead errors of a rolling seasonal log-linear model, one-sided CUSUM
    errs = {}
    for p in s.loc["2011-01":].index:
        hist = s.loc[:p - 1]
        fc = M.loglin(hist, [p], 48, True)
        errs[p] = float(np.log(s.n[p] / fc[0]))
    e = pd.Series(errs)
    z = {}
    for p in e.loc["2014-01":].index:
        past = e.loc[:p - 1].iloc[-36:]
        z[p] = (e[p] - past.mean()) / past.std()
    z = pd.Series(z)
    k, h = 0.5, 4.0
    S, alarms, path = 0.0, [], {}
    for p, v in z.items():
        S = max(0.0, S + v - k)
        path[str(p)] = float(S)
        if S > h:
            alarms.append(str(p))
            S = 0.0
    alarms_before = [a for a in alarms if a < f"{cy - 1}-07"]
    alarms_recent = [a for a in alarms if a >= f"{cy - 1}-07"]

    # 3. trailing-3-month rate against the same three months a year earlier
    r3 = s.n.rolling(3).sum() / s.bd.rolling(3).sum()
    t3 = (r3 / r3.shift(12) - 1).dropna()
    ref = t3.loc["2018-01":f"{cy - 1}-12"]
    first_above = t3.loc[f"{cy}-01":][t3.loc[f"{cy}-01":] > ref.max()]
    # how often a reading at least as high as the origin's was followed by a big year
    at_origin = float(t3[origin])

    # 4. PELT on the year-over-year log growth of the monthly rate, vintage by vintage
    g = (lr - lr.shift(12)).dropna().loc["2012-01":]
    sigma2 = float(g.loc[:f"{cy - 1}-06"].diff().dropna().var() / 2)
    pelt_first = None
    for v in pd.period_range(f"{cy - 1}-07", s.index[-1], freq="M"):
        x = g.loc[:v].values.reshape(-1, 1)
        bk = rpt.Pelt(model="l2", min_size=3, jump=1).fit(x).predict(
            pen=2 * sigma2 * np.log(len(x)) * 2)
        cps = [g.loc[:v].index[i] for i in bk[:-1]]
        recent = [cp for cp in cps if cp >= pd.Period(f"{cy - 1}-07", "M")]
        if recent:
            pelt_first = {"vintage": str(v), "changepoint": str(recent[0])}
            break

    # the February-to-date signal: the first days of February against a year earlier.
    # FIRST published on 11 February. Two windows, because Patch Tuesday moves.
    df = c.records()
    by_year = df.groupby("year").size()

    def feb_signal(last_day):
        out = {}
        for y in range(2012, cy + 1):
            def rate(yy):
                lo, hi = pd.Timestamp(f"{yy}-02-01"), pd.Timestamp(f"{yy}-02-{last_day:02d}")
                n = ((df["pub"] >= lo) & (df["pub"] < hi + pd.Timedelta(days=1))).sum()
                return n / c.bdays_between(lo, hi)
            out[y] = {"signal": float(rate(y) / rate(y - 1) - 1),
                      "full_year_growth": float(by_year[y] / by_year[y - 1] - 1) if y < cy else None}
        return out

    feb_out = {}
    for last_day in (10, 14):
        f = feb_signal(last_day)
        hist = {y: v for y, v in f.items() if y < cy}
        xs = np.array([v["signal"] for v in hist.values()])
        ys = np.array([v["full_year_growth"] for v in hist.values()])
        keep = np.array([y != 2017 for y in hist])
        # years with a signal of +25% or more, and what followed
        strong = {y: v["full_year_growth"] for y, v in hist.items() if v["signal"] >= 0.25}
        feb_out[f"feb_1_{last_day}"] = {
            "by_year": f, "current": f[cy]["signal"],
            "years_with_larger_signal": [y for y, v in hist.items() if v["signal"] >= f[cy]["signal"]],
            "correlation": float(np.corrcoef(xs, ys)[0, 1]),
            "correlation_without_2017": float(np.corrcoef(xs[keep], ys[keep])[0, 1]),
            "n_years": int(len(xs)),
            "years_signal_at_least_25pct": strong,
        }

    return {
        "mom_z": mom, "mom_sd_log": mom_sd,
        "mom_z_max_current_year": max(v for p, v in mom.items() if p >= f"{cy}-01"),
        "mom_z_max_month": max(((v, p) for p, v in mom.items() if p >= f"{cy}-01"))[1],
        "cusum": {"k": k, "h": h, "alarms_all": alarms,
                  "false_alarms_before": len(alarms_before),
                  "months_monitored_before": int((z.index < pd.Period(f"{cy - 1}-07", "M")).sum()),
                  "first_recent_alarm": alarms_recent[0] if alarms_recent else None,
                  "path": {p: v for p, v in path.items() if p >= f"{cy - 1}-01"}},
        "trailing3_yoy": {str(p): float(v) for p, v in t3.loc[f"{cy - 1}-01":].items()},
        "trailing3_yoy_at_origin": at_origin,
        "trailing3_yoy_2018_2025_max": float(ref.max()),
        "trailing3_yoy_2018_2025_max_month": str(ref.idxmax()),
        "trailing3_yoy_share_of_history_above_origin": float((ref >= at_origin).mean()),
        "trailing3_yoy_first_month_above_history": str(first_above.index[0]) if len(first_above) else None,
        "pelt_first_detection": pelt_first,
        "feb_to_date": feb_out,
    }


def per_cna(s, cy, top):
    Mx = c.cna_monthly("2015-01")
    rate = Mx.div(s.loc[Mx.index].bd, axis=0)
    months = rate.index
    origin = pd.Period(f"{cy}-01", "M")
    start = pd.Period(MONITOR_FROM, "M")
    alerts = []
    zmax = {}
    for k in rate.columns:
        r, n = rate[k].values, Mx[k].values
        streak, last_alert = 0, None
        for i in range(len(months)):
            b1 = i - BASELINE_GAP
            b0 = b1 - BASELINE_MONTHS
            if b0 < 0:
                continue
            base = r[b0:b1]
            if n[b0:b1].sum() < MIN_BASELINE_CVES:
                streak = 0
                continue
            mu, sd = base.mean(), max(base.std(ddof=1), 0.1 * base.mean())
            zz = (r[i] - mu) / sd
            if months[i] >= start and k in top:
                zmax.setdefault(k, {})[str(months[i])] = float(zz)
            streak = streak + 1 if zz > Z_THRESHOLD else 0
            if streak >= CONSECUTIVE and months[i] >= start:
                if last_alert is None or (months[i] - last_alert).n >= REARM_MONTHS:
                    base_n = float(n[b0:b1].sum())
                    nxt = n[i + 1:i + 13]
                    alerts.append({
                        "cna": k, "month": str(months[i]), "z": float(zz),
                        "baseline_12m": base_n,
                        "followup_complete": len(nxt) == 12,
                        "next_12m": float(nxt.sum()) if len(nxt) == 12 else None,
                    })
                    last_alert = months[i]
    A = pd.DataFrame(alerts)
    n_months = len(pd.period_range(start, months[-1], freq="M"))
    done = A[A.followup_complete]
    sustained = done[done.next_12m >= 2 * done.baseline_12m]
    year_before = A[(A.month > str(origin - 12)) & (A.month <= str(origin))]

    drivers = []
    for row in top.values():
        k = row["cna"]
        a = A[(A.cna == k) & (A.month >= f"{cy - 2}-01")]
        first = a.month.min() if len(a) else None
        lead = (origin - pd.Period(first, "M")).n if first else None
        base = rate[k].loc[str(origin - 13):str(origin - 2)]
        drivers.append({
            "cna": k, "share": row["share"],
            "first_alert": first,
            "lead_months_before_origin": lead,
            "warned_before_forecast": bool(first is not None and lead is not None and lead >= 0),
            "baseline_cv_at_origin": float(base.std(ddof=1) / base.mean()) if base.mean() else None,
        })
    warned = [d for d in drivers if d["warned_before_forecast"]]
    return {
        "rule": {"z": Z_THRESHOLD, "consecutive": CONSECUTIVE,
                 "baseline_months": BASELINE_MONTHS, "gap": BASELINE_GAP,
                 "min_baseline_cves": MIN_BASELINE_CVES, "rearm": REARM_MONTHS,
                 "from": MONITOR_FROM},
        "n_alerts": int(len(A)), "n_months": int(n_months),
        "alerts_per_month": float(len(A) / n_months),
        "months_with_alert": int(A.month.nunique()),
        "distinct_cnas_alerted": int(A.cna.nunique()),
        "followed_alerts": int(len(done)),
        "sustained_doubling": int(len(sustained)),
        "precision_sustained_doubling": float(len(sustained) / len(done)) if len(done) else None,
        "alerts_in_year_before_origin": year_before.sort_values("month").to_dict("records"),
        "n_alerts_in_year_before_origin": int(len(year_before)),
        "drivers": drivers,
        "drivers_warned_n": len(warned),
        "drivers_warned_share_of_growth": float(sum(d["share"] for d in warned)),
    }


def main():
    s = c.monthly("2006-01")
    cy = c.as_of().year
    top = {r["cna"]: r for r in c.load("a03_decomposition")["current"]["top"]}
    out = {"as_of": str(c.as_of().date()),
           "aggregate": aggregate(s, cy), "per_cna": per_cna(s, cy, top)}
    c.save("a04_detect", out)
    ag, pc = out["aggregate"], out["per_cna"]
    print({k: v for k, v in ag.items() if k not in ("mom_z", "trailing3_yoy", "feb_to_date", "cusum")})
    for k, v in ag["feb_to_date"].items():
        print(k, {kk: vv for kk, vv in v.items() if kk != "by_year"})
        print({y: round(x["signal"], 3) for y, x in v["by_year"].items()})
    print("cusum", {k: v for k, v in ag["cusum"].items() if k != "path"})
    print("t3", {k: round(v, 3) for k, v in ag["trailing3_yoy"].items()})
    print("momz", {k: round(v, 2) for k, v in ag["mom_z"].items() if k >= f"{cy}-01"})
    print({k: v for k, v in pc.items() if k not in ("drivers", "alerts_in_year_before_origin")})
    print(pd.DataFrame(pc["drivers"]).to_string(index=False))
    print(pd.DataFrame(pc["alerts_in_year_before_origin"]).to_string(index=False))


if __name__ == "__main__":
    main()
