#!/usr/bin/env python3
"""Recompute NVD coverage by NVD publish year and write data/nvd_status.json.

    python3 nvd_status.py                      # reads the CVEGraphs NVD mirror
    python3 nvd_status.py <nvd.json>           # reads another copy of the mirror
    python3 nvd_status.py <nvd.json> <out.json>

Input: the full NVD JSON mirror (a JSON array of NVD API 2.0 items, about 2 GB).
CVEGraphs keeps one at ~/Documents/Github/CVEGraphs/data/nvd.json (NVD_JSON env
var to override); a fresh copy is at https://nvd.handsonhacking.org/nvd.json.
Loading it takes about 15 GB of memory.

Counting rules, the same as the 17 November 2026 file:
  - Year = the year of NVD's `published` timestamp.
  - status_by_pub_year: vulnStatus counts per year, rejected included.
  - nvd_cvss: rejected records excluded. `with_nvd_cvss` counts records with any
    CVSS metric (v2, v3.0, v3.1 or v4.0) whose source is nvd@nist.gov.
    `with_cpe` counts records with a non-empty `configurations` list.

Checked on 23 November 2026: run against that day's mirror, it reproduced the
17 November file exactly for 2022 to 2024, and for 2025 except one CPE record.
"""
import collections
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "nvd_status.json"
NVD_JSON = Path(os.environ.get(
    "NVD_JSON", Path.home() / "Documents/Github/CVEGraphs/data/nvd.json"))
YEARS = ("2022", "2023", "2024", "2025", "2026")
METRICS = ("cvssMetricV2", "cvssMetricV30", "cvssMetricV31", "cvssMetricV40")


def main(src, out):
    with open(src) as f:
        items = json.load(f)
    status = collections.defaultdict(collections.Counter)
    tally = {y: {"n": 0, "with_nvd_cvss": 0, "with_cpe": 0} for y in YEARS}
    last_pub = ""
    for it in items:
        c = it.get("cve", {})
        pub = c.get("published", "")
        last_pub = max(last_pub, pub)
        y = pub[:4]
        if y not in YEARS:
            continue
        st = c.get("vulnStatus", "")
        status[y][st] += 1
        if st == "Rejected":
            continue
        t = tally[y]
        t["n"] += 1
        m = c.get("metrics", {})
        if any(x.get("source") == "nvd@nist.gov" for k in METRICS for x in m.get(k, [])):
            t["with_nvd_cvss"] += 1
        if c.get("configurations"):
            t["with_cpe"] += 1
    res = {
        "nvd_last_published": last_pub,
        "status_by_pub_year": {y: dict(status[y].most_common()) for y in YEARS},
        "nvd_cvss": {
            y: {
                "n": t["n"],
                "with_nvd_cvss": t["with_nvd_cvss"],
                "pct": round(100 * t["with_nvd_cvss"] / t["n"], 1) if t["n"] else None,
                "with_cpe": t["with_cpe"],
                "cpe_pct": round(100 * t["with_cpe"] / t["n"], 1) if t["n"] else None,
            }
            for y, t in tally.items()
        },
    }
    Path(out).write_text(json.dumps(res, indent=1))
    print(f"wrote {out}")
    for y in YEARS:
        r = res["nvd_cvss"][y]
        print(f"  {y}: NVD CVSS {r['with_nvd_cvss']:,} of {r['n']:,} ({r['pct']}%), "
              f"CPE {r['cpe_pct']}%")


if __name__ == "__main__":
    args = sys.argv[1:]
    main(args[0] if args else NVD_JSON, args[1] if len(args) > 1 else OUT)
