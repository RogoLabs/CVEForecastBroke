#!/usr/bin/env python3
"""Would an empirical interval have covered 2026, and what decides that?

For a fixed method, forecast the next 11 months from every monthly origin (the
February-to-December task, started in any month), and keep the log ratio of
actual to forecast for the 11-month total. An interval for a new forecast is the
point forecast times the 5th and 95th percentile of the ratios available at the
time. The only thing varied is how far back the pool of past errors reaches.
"""
import numpy as np
import pandas as pd

import common as c
import methods as M

H = 11
REFERENCE = ["naive: seasonal", "log-linear trend, 24 months, damped 0.9",
             "log-linear trend + month effects, 48 months"]
POOLS = {"from 2018": "2018-01", "from 2011": "2011-01"}


def errors(s, name):
    rows = []
    for o in s.loc["2010-12":].index:
        fut = [o + k for k in range(1, H + 1)]
        if fut[-1] > s.index[-1]:
            break
        fc = M.run(name, s.loc[:o], fut)
        if fc is None:
            continue
        rows.append((o, fut[0], fut[-1], float(np.log(s.n[fut].sum() / fc.sum()))))
    return pd.DataFrame(rows, columns=["origin", "start", "end", "log_ratio"]).set_index("origin")


def main():
    s = c.monthly("2006-01")
    cy = c.as_of().year
    origin = pd.Period(f"{cy}-01", "M")
    a1 = c.load("a01_outturn")
    ytd = a1["ytd"][str(cy)]
    proj_lo, proj_hi = a1["projection_range"]
    jan = float(s.n[origin])
    out = {"as_of": a1["as_of"], "horizon_months": H, "methods": {}}
    df = c.records()
    cum = df[df.year == cy].groupby(df["pub"].dt.normalize()).size().cumsum()

    def passed(v):
        hit = cum[cum >= v]
        return str(hit.index[0].date()) if len(hit) else None
    for name in REFERENCE:
        e = errors(s, name)
        fut = M.future_months(origin, pd.Period(f"{cy}-12", "M"))
        point = jan + float(M.run(name, s.loc[:origin], fut).sum())
        res = {"point_2026": point, "pools": {}}
        for label, start in POOLS.items():
            # errors whose target window had fully closed by the forecast origin
            pool = e[(e.start >= pd.Period(start, "M")) & (e.end <= origin)].log_ratio
            lo, hi = np.exp(np.quantile(pool, [0.05, 0.95]))
            # prospective coverage: at each origin from 2019, build the interval from
            # what was available then and see whether the next window fell inside it
            hits, n = 0, 0
            for o in e.loc["2019-01":str(origin - H)].index:
                past = e[(e.start >= pd.Period(start, "M")) & (e.end <= o)].log_ratio
                if len(past) < 24:
                    continue
                ql, qh = np.quantile(past, [0.05, 0.95])
                hits += int(ql <= e.log_ratio[o] <= qh)
                n += 1
            f_lo = jan + (c.FIRST_2026["median"] - jan) * lo
            f_hi = jan + (c.FIRST_2026["median"] - jan) * hi
            res["pools"][label] = {
                "n_errors": int(len(pool)),
                "mult_lo": float(lo), "mult_hi": float(hi),
                "max_ratio_in_pool": float(np.exp(pool.max())),
                "interval": [jan + (point - jan) * lo, jan + (point - jan) * hi],
                "count_passed_upper_on": passed(jan + (point - jan) * hi),
                "covers_ytd": bool(jan + (point - jan) * hi >= ytd),
                "covers_projection_low": bool(jan + (point - jan) * hi >= proj_lo),
                "covers_projection_high": bool(jan + (point - jan) * hi >= proj_hi),
                "around_first_median": [f_lo, f_hi],
                "first_centre_covers_projection_high": bool(f_hi >= proj_hi),
                "prospective_coverage": float(hits / n) if n else None,
                "prospective_n": n,
            }
        # the smallest centre that the long pool's upper multiplier would stretch to the outturn
        res["min_centre_long_pool"] = [proj_lo / res["pools"]["from 2011"]["mult_hi"],
                                       proj_hi / res["pools"]["from 2011"]["mult_hi"]]
        out["methods"][name] = res
        print(name, round(point))
        for k, v in res["pools"].items():
            print("  ", k, {kk: (round(vv, 3) if isinstance(vv, float) else
                                 [round(x) for x in vv] if isinstance(vv, list) else vv)
                            for kk, vv in v.items()})
    out["first_interval_ratio"] = [c.FIRST_2026["lo90"] / c.FIRST_2026["median"],
                                   c.FIRST_2026["hi90"] / c.FIRST_2026["median"]]
    print("FIRST multipliers", out["first_interval_ratio"])
    c.save("a05_intervals", out)


if __name__ == "__main__":
    main()
