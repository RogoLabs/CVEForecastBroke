#!/usr/bin/env python3
"""Replay the February forecasting task for every year from 2012.

Stand at the end of January of year Y with every complete month up to then,
forecast February to December, add January's actual, and compare with the
calendar-year total. 2026 is incomplete, so it is scored two ways: on the
February-to-last-complete-month window, which is fully observed, and against the
count already published, which is a lower bound on the year.
"""
import numpy as np
import pandas as pd

import common as c
import methods as M

FIRST_TARGET = 2012
SELECT_FROM = 2019   # the seven complete years before 2026


def main():
    s = c.monthly("2006-01")
    last = s.index[-1]
    cy = c.as_of().year
    rows = []
    for Y in range(FIRST_TARGET, cy + 1):
        origin = pd.Period(f"{Y}-01", "M")
        hist = s.loc[:origin]
        fut = M.future_months(origin, pd.Period(f"{Y}-12", "M"))
        jan = float(s.n[origin])
        obs = [p for p in fut if p <= last]
        for name in M.METHODS:
            fc = M.run(name, hist, fut)
            if fc is None:
                continue
            fcs = pd.Series(fc, index=fut)
            rows.append({
                "year": Y, "method": name,
                "forecast_year": jan + fc.sum(),
                "forecast_observed_window": float(fcs[obs].sum()),
                "actual_observed_window": float(s.n[obs].sum()),
                "complete": len(obs) == len(fut),
            })
    r = pd.DataFrame(rows)
    actual_year = {Y: float(s.n[[p for p in s.index if p.year == Y]].sum())
                   for Y in range(FIRST_TARGET, cy + 1)}
    r["actual_year"] = r.year.map(actual_year)
    r["ratio"] = np.where(r.complete, r.actual_year / r.forecast_year,
                          r.actual_observed_window / r.forecast_observed_window)
    r["abs_log_err"] = np.abs(np.log(r.ratio))
    r["ape"] = np.abs(r.forecast_year - r.actual_year) / r.actual_year

    hist_r = r[r.complete]
    cur = r[r.year == cy].set_index("method")

    def table(years):
        sub = hist_r[hist_r.year.isin(years)]
        g = sub.groupby("method").agg(mape=("ape", "mean"),
                                      male=("abs_log_err", "mean"),
                                      worst=("ape", "max"), n=("ape", "size"))
        return g[g.n == len(years)].sort_values("mape")

    sel_years = list(range(SELECT_FROM, cy))
    all_years = list(range(FIRST_TARGET, cy))
    t_sel, t_all = table(sel_years), table(all_years)

    ytd = float(c.records().query("year == @cy").shape[0])
    window = (f"{cy}-02", str(last))
    actual_window = float(cur.actual_observed_window.iloc[0])
    first_even = c.FIRST_2026["median"] / 12 * len(pd.period_range(*window, freq="M"))

    methods_out = []
    for name in t_all.index.union(cur.index):
        if name not in cur.index:
            continue
        methods_out.append({
            "method": name, "family": M.family(name),
            "mape_sel": float(t_sel.mape.get(name, np.nan)),
            "mape_all": float(t_all.mape.get(name, np.nan)),
            "worst_all": float(t_all.worst.get(name, np.nan)),
            "forecast_2026": float(cur.forecast_year[name]),
            "forecast_window": float(cur.forecast_observed_window[name]),
            "window_ratio": float(cur.ratio[name]),
            "ytd_over_forecast": ytd / float(cur.forecast_year[name]),
        })
    mo = pd.DataFrame(methods_out).sort_values("mape_sel")
    real = mo[mo.family != "naive"]

    def pick(df, col):
        row = df.sort_values(col).iloc[0]
        return {k: (float(v) if isinstance(v, (float, np.floating)) else v)
                for k, v in row.items()}

    # equal-weight combinations chosen on history only
    def combo(names):
        return float(np.mean([cur.forecast_year[n] for n in names])), \
            float(np.mean([cur.forecast_observed_window[n] for n in names]))

    top5 = list(mo.dropna(subset=["mape_sel"]).method[:5])
    combo5, combo5_w = combo(top5)
    combo_all, combo_all_w = combo(list(mo.method))

    # per-year view of the method selected on the seven prior years
    best_sel = pick(mo.dropna(subset=["mape_sel"]), "mape_sel")
    per_year = (hist_r[hist_r.method == best_sel["method"]]
                .set_index("year")[["forecast_year", "actual_year", "ratio"]]
                .round(3).to_dict("index"))

    # the whole set, year by year: how wrong was the best method in each year
    yearly = []
    for Y in all_years + [cy]:
        sub = r[r.year == Y]
        yearly.append({
            "year": Y,
            "actual": actual_year[Y] if Y < cy else None,
            "min_ratio": float(sub.ratio.min()), "median_ratio": float(sub.ratio.median()),
            "max_ratio": float(sub.ratio.max()),
            "share_within_10pct": float((np.abs(sub.ratio - 1) <= 0.10).mean()),
            "n_methods": int(len(sub)),
        })

    out = {
        "as_of": str(c.as_of().date()),
        "n_methods": int(len(mo)),
        "n_real_methods": int(len(real)),
        "selection_years": [sel_years[0], sel_years[-1]],
        "all_years": [all_years[0], all_years[-1]],
        "window": {"from": window[0], "to": window[1], "actual": actual_window,
                   "first_median_spread_evenly": first_even,
                   "ratio_vs_first_even": actual_window / first_even},
        "ytd_2026": ytd,
        "first_median": c.FIRST_2026["median"],
        "ytd_over_first_median": ytd / c.FIRST_2026["median"],
        "forecast_2026": {
            "min": float(mo.forecast_2026.min()), "max": float(mo.forecast_2026.max()),
            "median": float(mo.forecast_2026.median()),
            "max_method": mo.sort_values("forecast_2026").method.iloc[-1],
            "min_method": mo.sort_values("forecast_2026").method.iloc[0],
            "n_above_first_median": int((mo.forecast_2026 > c.FIRST_2026["median"]).sum()),
            "n_above_ytd": int((mo.forecast_2026 > ytd).sum()),
        },
        "window_ratio": {
            "min": float(mo.window_ratio.min()), "max": float(mo.window_ratio.max()),
            "median": float(mo.window_ratio.median()),
        },
        "best_on_selection_years": best_sel,
        "best_on_all_years": pick(mo.dropna(subset=["mape_all"]), "mape_all"),
        "best_real_on_selection_years": pick(real.dropna(subset=["mape_sel"]), "mape_sel"),
        "closest_in_2026": pick(mo, "window_ratio"),
        "top5_combo": {"methods": top5, "forecast_2026": combo5,
                       "window_ratio": actual_window / combo5_w},
        "all_combo": {"forecast_2026": combo_all,
                      "window_ratio": actual_window / combo_all_w},
        "selected_method_by_year": per_year,
        "yearly": yearly,
        "methods": mo.to_dict("records"),
    }
    c.save("a02_replay", out)
    r.to_csv(c.RESULTS / "a02_replay_long.csv", index=False)
    print(mo[["method", "mape_sel", "mape_all", "forecast_2026", "window_ratio"]]
          .to_string(index=False, float_format=lambda v: f"{v:,.3f}"))
    for k in ("forecast_2026", "window_ratio", "window", "top5_combo", "all_combo"):
        print(k, out[k])
    print(pd.DataFrame(yearly).to_string(index=False))


if __name__ == "__main__":
    main()
