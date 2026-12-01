#!/usr/bin/env python3
"""What cveforecast.org itself was showing on the day FIRST published.

Reads web/data.json from the CVEForecast repository at the last commit before
noon UTC on 11 February 2026. Set CVEFORECAST to the
clone's path. The extract is cached in data/ so the paper builds without the clone.
"""
import json
import os
import subprocess
from pathlib import Path

import common as c

REPO = Path(os.environ.get("CVEFORECAST", Path.home() / "Documents/Github/CVEForecast"))
CACHE = c.DATA / "cveforecast_snapshots.json"
NAIVE = {"NaiveDrift", "NaiveSeasonal", "NaiveMean"}


def snapshot(until=None):
    args = ["git", "-C", str(REPO), "log", "-1", "--format=%H %cI"]
    if until:
        args.insert(5, f"--until={until}")
    args += ["--", "web/data.json"]
    sha, when = subprocess.run(args, capture_output=True, text=True, check=True).stdout.split()
    d = json.loads(subprocess.run(["git", "-C", str(REPO), "show", f"{sha}:web/data.json"],
                                  capture_output=True, text=True, check=True).stdout)
    return {"commit": sha, "commit_time": when, "generated_at": d.get("generated_at"),
            "yearly_forecast_totals": d.get("yearly_forecast_totals")}


def summarise(snap, year):
    t = {k: v for k, v in snap["yearly_forecast_totals"][str(year)].items()}
    combined = t.pop("all_models", None)
    models = {k: v for k, v in t.items() if k not in NAIVE}
    lo = min(models, key=models.get)
    hi = max(models, key=models.get)
    return {"combined": combined, "n_models": len(models),
            "min": models[lo], "min_model": lo, "max": models[hi], "max_model": hi}


def main():
    if (REPO / ".git").exists():
        snaps = {"publication_day": snapshot("2026-02-11T12:00:00Z")}
        CACHE.write_text(json.dumps(snaps, indent=2))
    snaps = json.loads(CACHE.read_text())
    out = {"snapshots": {k: {kk: vv for kk, vv in v.items() if kk != "yearly_forecast_totals"}
                         for k, v in snaps.items()}}
    for k, v in snaps.items():
        for y in (2026, 2027):
            if str(y) in (v["yearly_forecast_totals"] or {}):
                out[f"{k}_{y}"] = summarise(v, y)
    c.save("a08_cveforecast", out)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
