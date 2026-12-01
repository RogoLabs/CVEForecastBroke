#!/usr/bin/env python3
"""cvelistV5 clone -> data/records.parquet, one row per CVE record.

    .venv/bin/python src/extract.py            # uses the clone as it is on disk
    CVELIST=/path/to/cvelistV5 .venv/bin/python src/extract.py

Nothing is filtered here. Counting rules live in src/common.py so that every
analysis applies the same ones.
"""
import json
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CVELIST = Path(os.environ.get(
    "CVELIST", Path.home() / "Documents/Github/CVEGraphs/data/cvelistV5"))
OUT = ROOT / "data" / "records.parquet"
META = ROOT / "data" / "corpus.json"


def _has_cvss(metrics):
    for m in metrics or []:
        if isinstance(m, dict) and any(k.startswith("cvssV") for k in m):
            return True
    return False


def _has_cwe(problem_types):
    for pt in problem_types or []:
        for d in (pt or {}).get("descriptions", []) or []:
            if str((d or {}).get("cweId", "")).startswith("CWE-"):
                return True
    return False


def scan(paths):
    rows = []
    for p in paths:
        try:
            with open(p, "rb") as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        m = d.get("cveMetadata", {}) or {}
        c = d.get("containers", {}) or {}
        cna = c.get("cna", {}) or {}
        adp = c.get("adp", []) or []
        rows.append((
            m.get("cveId"),
            m.get("state"),
            m.get("datePublished"),
            m.get("dateReserved"),
            m.get("assignerShortName"),
            _has_cvss(cna.get("metrics")),
            _has_cwe(cna.get("problemTypes")),
            any(((a or {}).get("providerMetadata", {}) or {}).get("shortName") == "CISA-ADP"
                for a in adp),
        ))
    return rows


def main():
    if not (CVELIST / "cves").is_dir():
        sys.exit(f"no cvelistV5 clone at {CVELIST}; set CVELIST")
    head = subprocess.run(
        ["git", "-C", str(CVELIST), "log", "-1", "--format=%H %cI"],
        capture_output=True, text=True).stdout.split()
    files = [str(p) for p in (CVELIST / "cves").rglob("CVE-*.json")]
    chunks = [files[i::64] for i in range(64)]
    rows = []
    with ProcessPoolExecutor(max(2, (os.cpu_count() or 4) - 2)) as ex:
        for r in ex.map(scan, chunks):
            rows.extend(r)
    df = pd.DataFrame(rows, columns=[
        "cve_id", "state", "date_published", "date_reserved", "cna",
        "cna_cvss", "cna_cwe", "cisa_adp"])
    for col in ("date_published", "date_reserved"):
        df[col] = pd.to_datetime(df[col], utc=True, errors="coerce", format="ISO8601")
    df = df.sort_values("cve_id").reset_index(drop=True)
    OUT.parent.mkdir(exist_ok=True)
    df.to_parquet(OUT, index=False)
    META.write_text(json.dumps({
        "cvelist_commit": head[0] if head else None,
        "cvelist_commit_time": head[1] if len(head) > 1 else None,
        "files": len(files), "rows": len(df),
        "published": int((df.state == "PUBLISHED").sum()),
        "rejected": int((df.state == "REJECTED").sum()),
        "published_without_date": int(((df.state == "PUBLISHED")
                                       & df.date_published.isna()).sum()),
    }, indent=2))
    print(META.read_text())


if __name__ == "__main__":
    main()
