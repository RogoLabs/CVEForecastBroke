#!/usr/bin/env python3
"""The forecast and the outturn: counts, pace, and where the year can still land."""
import numpy as np
import pandas as pd

import common as c


def main():
    df = c.records()
    a = c.as_of()
    cy = a.year
    by_year = df.groupby("year").size()
    ytd = df[c.ytd_mask(df)].groupby("year").size()
    s = c.monthly("2006-01")
    F = c.FIRST_2026

    daily = df[df.year == cy].groupby(df["pub"].dt.normalize()).size()
    daily = daily.reindex(pd.date_range(f"{cy}-01-01", a), fill_value=0)
    cum = daily.cumsum()

    def crossed(v):
        hit = cum[cum >= v]
        return str(hit.index[0].date()) if len(hit) else None

    days_left = (pd.Timestamp(f"{cy}-12-31") - a).days
    bd_left = c.bdays_between(a + pd.Timedelta(days=1), f"{cy}-12-31")
    last30 = float(daily.iloc[-30:].sum()) / 30
    t3 = s.iloc[-3:]
    rate_t3 = float(t3.n.sum() / t3.bd.sum())
    rate_last = float(s.rate.iloc[-1])
    n_cy = float(ytd[cy])

    # How much of a year has historically landed after this date.
    tail_share = {}
    for y in range(cy - 5, cy):
        tail_share[y] = float(1 - ytd[y] / by_year[y])
    proj = {
        "nothing_more_published": n_cy,
        "last_30_days_calendar_rate": n_cy + last30 * days_left,
        "trailing_3_month_business_day_rate": n_cy + rate_t3 * bd_left,
        "last_complete_month_business_day_rate": n_cy + rate_last * bd_left,
        "same_tail_share_as_prior_5y_min": n_cy / (1 - min(tail_share.values())),
        "same_tail_share_as_prior_5y_max": n_cy / (1 - max(tail_share.values())),
    }
    lo = min(proj["last_30_days_calendar_rate"], proj["trailing_3_month_business_day_rate"],
             proj["last_complete_month_business_day_rate"])
    hi = max(proj["last_30_days_calendar_rate"], proj["trailing_3_month_business_day_rate"],
             proj["last_complete_month_business_day_rate"])

    need_per_day = (F["hi90"] - n_cy) / days_left
    cross_hi = (a + pd.Timedelta(days=int(np.ceil((F["hi90"] - n_cy) / last30)))
                if last30 > 0 else None)

    yoy = {int(y): float(by_year[y] / by_year[y - 1] - 1)
           for y in range(2007, cy) if by_year.get(y - 1)}
    doubled = [y for y, g in yoy.items() if g >= 1.0]

    out = {
        "as_of": str(a.date()),
        "as_of_long": f"{a.day} {a.strftime('%B %Y')}",
        "ytd_window": f"1 January to {a.day} {a.strftime('%B')}",
        "corpus": c.json.loads((c.DATA / "corpus.json").read_text()),
        "by_year": {int(y): int(n) for y, n in by_year.items() if y >= 2006},
        "yoy_growth": yoy,
        "years_that_doubled": doubled,
        "yoy_2018_2023_min": min(yoy[y] for y in range(2018, 2024)),
        "yoy_2018_2023_max": max(yoy[y] for y in range(2018, 2024)),
        "ytd": {int(y): int(ytd[y]) for y in range(cy - 4, cy + 1)},
        "ytd_growth": float(ytd[cy] / ytd[cy - 1] - 1),
        "ytd_net_growth": int(ytd[cy] - ytd[cy - 1]),
        "ytd_multiple_of_prev_year": float(ytd[cy] / by_year[cy - 1]),
        "prev_year_total": int(by_year[cy - 1]),
        "first": F,
        "first_2027": c.FIRST_2027,
        "ytd_over_first_median": float(n_cy / F["median"]),
        "ytd_minus_first_median": int(n_cy - F["median"]),
        "first_hi90_minus_ytd": int(F["hi90"] - n_cy),
        "date_passed_first_median": crossed(F["median"]),
        "date_passed_prev_year_total": crossed(by_year[cy - 1]),
        "date_passed_first_hi90": crossed(F["hi90"]),
        # top of the "70,000 to 100,000 realistic" line in FIRST's 11 February post
        "date_passed_100000": crossed(100000),
        "days_left": int(days_left), "business_days_left": int(bd_left),
        "rate_last30_per_calendar_day": last30,
        "rate_trailing3_per_business_day": rate_t3,
        "rate_last_month_per_business_day": rate_last,
        "rate_needed_to_reach_first_hi90_per_calendar_day": float(need_per_day),
        "date_crossing_first_hi90_at_last30_rate": str(cross_hi.date()) if cross_hi is not None else None,
        "tail_share_prior_years": tail_share,
        "projection": proj,
        "projection_range": [lo, hi],
        "projection_over_first_median": [lo / F["median"], hi / F["median"]],
        "monthly": {str(p): int(n) for p, n in s.n.loc["2023-01":].items()},
        "monthly_rate": {str(p): float(r) for p, r in s.rate.loc["2023-01":].items()},
        "partial_month": dict(zip(("period", "count", "bd_elapsed", "bd_total"),
                                  (str(c.partial_month()[0]),) + c.partial_month()[1:])),
        "peak_month": {"period": str(s.n.idxmax()), "count": int(s.n.max())},
        "first_month_above_any_2025_month": str(
            s.n[(s.index.year == cy) & (s.n > s.n[s.index.year == cy - 1].max())].index[0]),
        "max_2025_month": int(s.n[s.index.year == cy - 1].max()),
        "rate_oct_over_jan": float(s.rate.iloc[-1] / s.rate[pd.Period(f"{cy}-01")]),
        "last_complete_month": str(s.index[-1]),
    }
    c.save("a01_outturn", out)
    for k, v in out.items():
        if k not in ("by_year", "monthly", "monthly_rate", "yoy_growth", "corpus"):
            print(k, v)


if __name__ == "__main__":
    main()
