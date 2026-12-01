PY := .venv/bin/python -W ignore

.PHONY: all setup data analysis figures clean

# `make analysis figures` reruns everything from the data/ files in this repository.
# `make data` rebuilds data/records.parquet from your own cvelistV5 clone first.
all: analysis figures

setup:
	python3.13 -m venv .venv
	.venv/bin/pip install -q --upgrade pip
	.venv/bin/pip install -q -e .

# Reads the cvelistV5 clone named by CVELIST (see src/extract.py). Does not pull it.
data:
	$(PY) src/extract.py

analysis:
	$(PY) src/a01_outturn.py > /dev/null
	$(PY) src/a02_replay.py > /dev/null
	$(PY) src/a03_decomposition.py > /dev/null
	$(PY) src/a04_detect.py > /dev/null
	$(PY) src/a05_intervals.py > /dev/null
	$(PY) src/a07_workload.py > /dev/null
	$(PY) src/a08_cveforecast.py > /dev/null

figures:
	$(PY) src/figures.py

clean:
	rm -f results/*.json results/*.csv figures/*
