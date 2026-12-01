#!/usr/bin/env python3
"""Where the growth came from: per-CNA decomposition, earlier big years, timing."""
import numpy as np
import pandas as pd

import common as c


def profile(cur: pd.Series, prev: pd.Series):
    """Growth profile from two per-CNA count Series."""
    names = cur.index.union(prev.index)
    cur, prev = cur.reindex(names, fill_value=0), prev.reindex(names, fill_value=0)
    delta = (cur - prev).sort_values(ascending=False)
    net = float(delta.sum())
    gain, loss = float(delta[delta > 0].sum()), float(delta[delta < 0].sum())
    existing = float(delta[prev > 0].sum())
    cs = delta.cumsum()
    return {
        "total": int(cur.sum()), "prev": int(prev.sum()), "net": int(net),
        "growth": float(cur.sum() / prev.sum() - 1),
        "active_cnas": int((cur > 0).sum()),
        "active_prev": int((prev > 0).sum()),
        "new_cnas": int(((cur > 0) & (prev == 0)).sum()),
        "gross_gain": gain, "gross_loss": loss,
        "cnas_growing": int((delta > 0).sum()), "cnas_shrinking": int((delta < 0).sum()),
        "top": [{"cna": k, "cur": int(cur[k]), "prev": int(prev[k]), "delta": int(v),
                 "share": float(v / net), "multiple": float(cur[k] / prev[k]) if prev[k] else None}
                for k, v in delta.head(10).items()],
        "bottom": [{"cna": k, "cur": int(cur[k]), "prev": int(prev[k]), "delta": int(v)}
                   for k, v in delta.tail(5).items()],
        "top1_share": float(delta.iloc[0] / net),
        "top5_share": float(delta.head(5).sum() / net),
        "top10_share": float(delta.head(10).sum() / net),
        "n_for_half": int((cs >= 0.5 * net).values.argmax() + 1),
        "n_for_80pct": int((cs >= 0.8 * net).values.argmax() + 1),
        "from_existing_share": float(existing / net),
        "without_top5_growth": float((cur.sum() - delta.head(5).sum()) / prev.sum() - 1),
        "without_top5_total": int(cur.sum() - delta.head(5).sum()),
    }


def main():
    df = c.records()
    a = c.as_of()
    cy = a.year
    full = df.groupby(["year", "cna"]).size().unstack(fill_value=0)
    ytd = df[c.ytd_mask(df)].groupby(["year", "cna"]).size().unstack(fill_value=0)

    cur_profile = profile(ytd.loc[cy], ytd.loc[cy - 1])
    by_year = df.groupby("year").size()
    yoy = by_year / by_year.shift(1) - 1
    big = {}
    for y in range(2008, cy):
        if yoy[y] >= 0.20:
            big[y] = profile(full.loc[y], full.loc[y - 1])

    # same-year IDs
    g = df.groupby("year")
    same = (g.apply(lambda d: float((d.id_year == d.year).mean()))).loc[2006:]
    old2 = (g.apply(lambda d: float((d.year - d.id_year >= 2).mean()))).loc[2006:]

    # the aggregate against the same month a year earlier, split into gainers and decliners
    M = c.cna_monthly("2015-01")
    s = c.monthly("2015-01")
    cancel = {}
    for p in pd.period_range(f"{cy - 1}-07", s.index[-1], freq="M"):
        d = M.loc[p] - M.loc[p - 12]
        cancel[str(p)] = {
            "yoy": float(s.n[p] / s.n[p - 12] - 1),
            "yoy_rate": float(s.rate[p] / s.rate[p - 12] - 1),
            "gainers": float(d[d > 0].sum()), "decliners": float(d[d < 0].sum()),
            "net": float(d.sum()),
            "n_gainers": int((d > 0).sum()), "n_decliners": int((d < 0).sum()),
        }
    t3 = {}
    for p in pd.period_range(f"{cy - 1}-07", s.index[-1], freq="M"):
        w = s.loc[p - 2:p]
        w0 = s.loc[p - 14:p - 12]
        t3[str(p)] = float((w.n.sum() / w.bd.sum()) / (w0.n.sum() / w0.bd.sum()) - 1)

    # timing: when did each top driver's run begin?
    # onset = first month of the unbroken run, ending at the last complete month,
    # in which the trailing-3-month rate is at least 1.5x the same months a year earlier.
    origin = pd.Period(f"{cy}-01", "M")
    rate = M.div(s.bd, axis=0)
    r3 = rate.rolling(3).mean()
    ratio = r3 / r3.shift(12)
    onset = []
    for row in cur_profile["top"]:
        k = row["cna"]
        x = ratio[k]
        run_start = None
        for p in reversed(x.index):
            if np.isfinite(x[p]) and x[p] >= 1.5:
                run_start = p
            else:
                break
        base = float(rate[k].loc[f"{cy - 1}-01":f"{cy - 1}-12"].mean())
        last3 = float(rate[k].iloc[-3:].mean())
        jan_view = float(ratio[k][origin]) if np.isfinite(ratio[k][origin]) else None
        onset.append({
            "cna": k, "delta": row["delta"], "share": row["share"],
            "onset": str(run_start) if run_start is not None else None,
            "before_origin": bool(run_start is not None and run_start <= origin),
            "trailing3_yoy_at_origin": jan_view,
            "rate_2025_mean": base, "rate_last3": last3,
            "last3_over_2025": last3 / base if base else None,
        })
    before = [o for o in onset if o["before_origin"]]

    # Of the current-year growth, how much had already happened by the forecast origin?
    jan = profile(M.loc[origin], M.loc[origin - 12])
    top5 = [r["cna"] for r in cur_profile["top"][:5]]
    series = {k: {str(p): int(v) for p, v in M[k].loc["2024-01":].items()} for k in top5}
    rest = M.drop(columns=top5).sum(axis=1)
    series["all other CNAs"] = {str(p): int(v) for p, v in rest.loc["2024-01":].items()}
    rest_growth = float(rest.loc[f"{cy}-02":].sum()
                        / rest.loc[f"{cy - 1}-02":str(s.index[-1] - 12)].sum() - 1)

    w = df[c.ytd_mask(df)]
    older = {int(y): int(((w.year == y) & (w.id_year < y)).sum()) for y in (cy - 1, cy)}
    out = {
        "as_of": str(a.date()),
        "older_identifier_count_ytd": older,
        "current": cur_profile,
        "big_years": big,
        "same_year_id_share": {int(y): v for y, v in same.items()},
        "id_two_or_more_years_old_share": {int(y): v for y, v in old2.items()},
        "same_year_2022_2025_min": float(same.loc[2022:cy - 1].min()),
        "same_year_2022_2025_max": float(same.loc[2022:cy - 1].max()),
        "same_year_last_higher": int(max(y for y in same.index if y < cy and same[y] >= same[cy])),
        "monthly_gainers_decliners": cancel,
        "trailing3_yoy_rate": t3,
        "january": jan,
        "onset": onset,
        "onset_before_origin_n": len(before),
        "onset_before_origin_share_of_growth": float(sum(o["share"] for o in before)),
        "top5_series": series,
        "rest_growth_feb_to_last": rest_growth,
        "cna_roster_note": "active = published at least one CVE in the window",
    }
    c.save("a03_decomposition", out)
    cp = cur_profile
    print({k: v for k, v in cp.items() if k not in ("top", "bottom")})
    print(pd.DataFrame(cp["top"]).to_string(index=False))
    print(pd.DataFrame(cp["bottom"]).to_string(index=False))
    for y, b in big.items():
        print(y, f"{b['growth']:+.1%}", b["net"], b["active_cnas"], b["top"][0]["cna"],
              f"{b['top1_share']:.1%}", f"top5 {b['top5_share']:.1%}",
              f"existing {b['from_existing_share']:.1%}", "n50", b["n_for_half"])
    print(pd.DataFrame(onset).to_string(index=False))
    print("january", {k: v for k, v in jan.items() if k not in ("top", "bottom")})
    print("jan cancel", cancel[f"{cy}-01"], "t3", t3[f"{cy}-01"])
    print("same-year", {y: round(v, 3) for y, v in same.items()})
    print("rest growth", rest_growth)


if __name__ == "__main__":
    main()
