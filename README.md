# The Year the CVE Forecast Broke

Analysis code and data behind a talk and working paper for the Security Research Group
at Abertay University, 2 December 2026.

In February 2026 FIRST forecast a median of 59,427 CVEs for the year, with a 90%
interval of 30,012 to 117,673. By 30 November, 107,085 had been published. This
repository holds the analysis that asks two questions: would any ordinary forecasting
method have seen that coming, and where did the extra CVEs come from?

I am Jerry Gamblin, and RogoLabs is my own lab. I co-wrote FIRST's mid-year update in June and I am working on
its 2027 edition, so I am not a bystander to the forecast examined here. The analysis
and the views are mine.

## What it finds

Data through 30 November 2026. Every number below is in `results/`.

- **The count.** 107,085 CVEs published from 1 January to 30 November 2026, against
  42,657 in the same window of 2025: 64,428 more, or +151% (`a01_outturn.json`).
- **The replay.** I replayed the February forecasting task with 32 standard
  single-series methods, each given only the months through January. Their full-year
  forecasts for 2026 run from 38,297 to 62,633. On February to November every one was
  low, by a factor of 1.98 to 3.36 (`a02_replay.json`).
- **Where the growth came from.** 96.9% of the net growth came from CNAs that were
  already publishing in 2025. Five CNAs made 57.0% of it and four made half
  (`a03_decomposition.json`).
- **Whether it could have been seen.** Of four change detectors run month by month on
  the total, the earliest fired in June 2026, four months after the forecast. A simple
  per-CNA monitor raised seven alerts in the year before the forecast, two of them on
  VulnCheck and GitHub, which became the year's two largest contributors
  (`a04_detect.json`).
- **The interval.** FIRST's 90% interval has not been passed. Intervals built
  mechanically from three reference methods' own past errors have upper bounds of about
  78,000 to 97,000, and the count passed all three (`a05_intervals.json`).
- **The count is not the workload.** CISA added 45% more entries to its Known Exploited
  Vulnerabilities catalog than in the same window of 2025, while publications grew 151%
  (`a07_workload.json`).

## What is not here

The paper that goes with this code ends with an early preview of a model for 2027. That
model, its results and the paper itself are not in this repository yet. They will follow
FIRST's February 2027 forecast.

## Run it

```bash
make setup      # venv and dependencies (Python 3.13)
make all        # the seven analyses and the three figures, from the files in data/
```

`make data` rebuilds `data/records.parquet` from a `cvelistV5` clone; set `CVELIST` to
the clone's path. It does not pull, so run `git pull` in the clone first when you want
newer data. A newer cut will move every number above.

`src/a08_cveforecast.py` reads the CVEForecast repository's history when `CVEFORECAST`
points at a clone of it. The extract it needs is cached in
`data/cveforecast_snapshots.json`.

## Counting rules

- A CVE counts in month M if its record state is PUBLISHED and
  `cveMetadata.datePublished` falls in M, in UTC. REJECTED records are excluded.
- The corpus is cut at the last full UTC day before the newest record. Year-to-date
  comparisons use the same 1 January to cut-date window in each year.
- A CNA is the record's `assignerShortName`. "Active in Y" means it published at least
  one CVE in Y.
- Rates are per business day (Monday to Friday, no holiday calendar).

## Layout

| Path | What it is |
|---|---|
| `src/extract.py` | cvelistV5 clone to `data/records.parquet` |
| `src/common.py` | counting rules, loaders, FIRST's published numbers |
| `src/methods.py` | the 32 forecasting methods |
| `src/a01_outturn.py` | the forecast against the count, pace, year-end arithmetic |
| `src/a02_replay.py` | the February task replayed for 2012 to 2026 |
| `src/a03_decomposition.py` | growth by CNA, earlier big years, when each run began |
| `src/a04_detect.py` | aggregate detectors, early-February signal, per-CNA monitor |
| `src/a05_intervals.py` | empirical intervals by error-pool length |
| `src/a07_workload.py` | KEV and enrichment coverage |
| `src/a08_cveforecast.py` | cveforecast.org's own totals on 11 February 2026 |
| `src/figures.py` | the three figures |
| `nvd_status.py` | NVD enrichment shares from a full NVD mirror; writes `data/nvd_status.json` |
| `results/` | one JSON file per analysis, plus the replay in long form as CSV |
| `figures/` | the figures as PDF and PNG |
| `fonts/` | Inter 4.1 static fonts (SIL Open Font License, see `Inter-LICENSE.txt`), used by the figures |

## Data

| File | Source |
|---|---|
| `data/records.parquet` | One row per CVE record, extracted from [cvelistV5](https://github.com/CVEProject/cvelistV5) at commit `3271b43fd9` (1 December 2026) |
| `data/corpus.json` | The commit and record counts for that extract |
| `data/kev.json` | CISA Known Exploited Vulnerabilities catalog, version 2026.11.30 |
| `data/nvd_status.json` | NVD status and enrichment shares by NVD publication year, from an NVD mirror whose newest record is dated 23 November 2026 |
| `data/cveforecast_snapshots.json` | What [cveforecast.org](https://cveforecast.org) was showing on 11 February 2026, from the [CVEForecast](https://github.com/RogoLabs/CVEForecast) repository's history |

## Limits

- 2026 is not over. Its errors are measured on February to November, or against a count
  that is still rising.
- The replay uses today's corpus, not the records as they stood each February.
- The 32 methods are ordinary on purpose. There are no machine-learning, pretrained or
  per-CNA models, and this is not FIRST's own method.
- The decomposition shows which CNAs published more. It cannot show why.
- The monitor's thresholds were set once and not tuned, but by someone who already knew
  which CNAs mattered.
- The NVD figures come from a separate mirror and are a week older than the rest.
- KEV is a curated list, so it undercounts exploitation.

## Licence

Code: Apache-2.0, see `LICENSE`. The CVE records are the CVE Program's, used under its
terms of use. The KEV catalog is CISA's. Inter is under the SIL Open Font License.

More from the lab at [rogolabs.net](https://rogolabs.net).
