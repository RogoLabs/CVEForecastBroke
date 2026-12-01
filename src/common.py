"""Shared loaders and the counting rules. Every analysis imports from here.

Counting rules
  - A CVE counts in month M if its record state is PUBLISHED and
    cveMetadata.datePublished falls in M, in UTC. REJECTED records are excluded.
  - The corpus is cut at AS_OF, the last full UTC day before the newest record.
    Year-to-date comparisons use the same 1 January to AS_OF window in each year.
  - A CNA is the record's assignerShortName. "Active in Y" means it published at
    least one CVE in Y.
  - Rates are per business day (Monday to Friday, no holiday calendar).
"""
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"

# FIRST, "Vulnerability Forecast for 2026", published 2026-02-11.
# https://www.first.org/blog/20260211-vulnerability-forecast-2026
FIRST_2026 = {"median": 59427, "lo90": 30012, "hi90": 117673, "published": "2026-02-11"}
FIRST_2027 = {"median": 51018, "lo90": 18765, "hi90": 138703}


@lru_cache(maxsize=1)
def records() -> pd.DataFrame:
    df = pd.read_parquet(DATA / "records.parquet")
    df = df[(df.state == "PUBLISHED") & df.date_published.notna()].copy()
    df["pub"] = df.date_published.dt.tz_convert("UTC").dt.tz_localize(None)
    df["res"] = df.date_reserved.dt.tz_convert("UTC").dt.tz_localize(None)
    as_of = (df["pub"].max().normalize() - pd.Timedelta(days=1))
    df = df[df["pub"] < as_of + pd.Timedelta(days=1)].copy()
    df["ym"] = df["pub"].dt.to_period("M")
    df["year"] = df["pub"].dt.year
    df["id_year"] = df.cve_id.str.split("-").str[1].astype(int)
    df["cna"] = df["cna"].fillna("?")
    df.attrs["as_of"] = as_of
    return df


def as_of() -> pd.Timestamp:
    return records().attrs["as_of"]


def bdays(p: pd.Period) -> int:
    return len(pd.bdate_range(p.start_time, p.end_time.normalize()))


def bdays_between(a, b) -> int:
    return len(pd.bdate_range(pd.Timestamp(a), pd.Timestamp(b)))


def monthly(start="2006-01", complete_only=True) -> pd.DataFrame:
    """Monthly counts with business days and the per-business-day rate.

    complete_only drops the month containing AS_OF unless AS_OF is its last day.
    """
    df = records()
    m = df.groupby("ym").size().astype(float)
    idx = pd.period_range(start, m.index.max(), freq="M")
    m = m.reindex(idx, fill_value=0.0)
    if complete_only:
        last = idx[-1]
        if as_of() < last.end_time.normalize():
            m = m.iloc[:-1]
    s = pd.DataFrame({"n": m})
    s["bd"] = [float(bdays(p)) for p in s.index]
    s["rate"] = s.n / s.bd
    return s


def partial_month():
    """(period, count so far, business days elapsed, business days in month)."""
    df = records()
    p = pd.Period(as_of(), freq="M")
    n = int((df.ym == p).sum())
    return p, n, bdays_between(p.start_time, as_of()), bdays(p)


def cna_monthly(start="2015-01") -> pd.DataFrame:
    """Months x CNA count matrix, complete months only."""
    df = records()
    s = monthly(start)
    t = (df[df.ym >= pd.Period(start)]
         .groupby(["ym", "cna"]).size().unstack(fill_value=0))
    return t.reindex(s.index, fill_value=0)


def ytd_mask(df: pd.DataFrame) -> pd.Series:
    """True where the record falls in 1 January..AS_OF's month-day of its own year."""
    a = as_of()
    md = df["pub"].dt.month * 100 + df["pub"].dt.day
    return md <= a.month * 100 + a.day


def save(name: str, obj) -> None:
    RESULTS.mkdir(exist_ok=True)

    def default(o):
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, (pd.Timestamp, pd.Period)):
            return str(o)
        if isinstance(o, np.ndarray):
            return o.tolist()
        raise TypeError(type(o))

    (RESULTS / f"{name}.json").write_text(json.dumps(obj, indent=2, default=default))


def load(name: str):
    return json.loads((RESULTS / f"{name}.json").read_text())
