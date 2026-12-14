PY ?= .venv/bin/python

.PHONY: venv test test-all demo bench plots report clean

venv:
	python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

test:            ## fast test-suite (arkworks backend)
	$(PY) -m pytest -q

test-all:        ## also runs the slow pure-Python backend test
	$(PY) -m pytest -q -m ""

demo:            ## owner -> cloud -> users story, with extensions
	PYTHONPATH=src $(PY) demo/cloud_demo.py

bench:           ## performance experiments -> bench/results/*.csv
	PYTHONPATH=src $(PY) bench/bench.py

plots:           ## CSV -> PNG plots + results table
	PYTHONPATH=src $(PY) bench/plots.py

report: bench plots

clean:
	rm -rf .pytest_cache **/__pycache__ demo/cloud_storage
