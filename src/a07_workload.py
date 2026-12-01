#!/usr/bin/env python3
"""Volume against workload: exploitation evidence and enrichment, by publication year.

KEV is read from data/kev.json (CISA Known Exploited Vulnerabilities catalog).
NVD figures are read from data/nvd_status.json, computed separately from an NVD
mirror; they are passed through here with their own as-of date and not recomputed.
"""
import json

import pandas as pd

import common as c


def main():
    df = c.records()
    a = c.as_of()
    cy = a.year
    kev = json.loads((c.DATA / "kev.json").read_text())
    k = pd.DataFrame(kev["vulnerabilities"])
    k["added"] = pd.to_datetime(k.dateAdded)
    k = k[k.added <= a]
    md = k.added.dt.month * 100 + k.added.dt.day
    k_ytd = k[md <= a.month * 100 + a.day].groupby(k.added.dt.year).size()
    k_full = k.groupby(k.added.dt.year).size()
    pub_year = df.set_index("cve_id").year
    k["pub_year"] = k.cveID.map(pub_year)
    on_kev = k.groupby("pub_year").size()
    pub = df.groupby("year").size()
    ytd = df[c.ytd_mask(df)].groupby("year").size()

    g = df[df.year >= 2022].groupby("year")
    enrich = {int(y): {"n": int(len(d)), "cisa_adp": float(d.cisa_adp.mean()),
                       "cna_cvss": float(d.cna_cvss.mean()), "cna_cwe": float(d.cna_cwe.mean()),
                       "no_cna_cvss": int((~d.cna_cvss).sum())}
              for y, d in g}
    nvd = json.loads((c.DATA / "nvd_status.json").read_text())
    out = {
        "as_of": str(a.date()),
        "kev": {
            "catalog_version": kev.get("catalogVersion"), "entries": int(len(k)),
            "added_ytd": {int(y): int(n) for y, n in k_ytd.items() if y >= 2022},
            "added_full_year": {int(y): int(n) for y, n in k_full.items() if y >= 2022},
            "added_ytd_growth": float(k_ytd[cy] / k_ytd[cy - 1] - 1),
            "published_ytd_growth": float(ytd[cy] / ytd[cy - 1] - 1),
            "current_year_cves_on_kev": int(on_kev.get(cy, 0)),
            "current_year_one_in": float(ytd[cy] / on_kev.get(cy, 1)),
            "prev_year_cves_on_kev": int(on_kev.get(cy - 1, 0)),
            "prev_year_one_in": float(pub[cy - 1] / on_kev.get(cy - 1, 1)),
        },
        "enrichment": enrich,
        "nvd": nvd,
    }
    c.save("a07_workload", out)
    print(json.dumps({k_: v for k_, v in out.items() if k_ != "nvd"}, indent=1))


if __name__ == "__main__":
    main()
