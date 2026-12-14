PY ?= .venv/bin/python
export PYTHONPATH := src:.

.PHONY: setup test attacks formal bench demo all clean
setup:            ## create the virtualenv and install dependencies
	python3 -m venv --system-site-packages .venv && $(PY) -m pip install -r requirements.txt
test:             ## run the pytest suite
	$(PY) -m pytest
attacks:          ## run every attack against both schemes (prints SUCCESS / BLOCKED)
	$(PY) -m attacks.run_all
formal:           ## run the Dolev-Yao symbolic checker (AVISPA: see formal/avispa/README.md)
	$(PY) -m formal.dolev_yao.models
bench:            ## measure computation and communication cost, draw plots
	$(PY) -m bench.benchmark
demo:             ## multi-process TCP demo (BS, CH, SN, attacker)
	$(PY) -m iotauth.entities.demo
all: test attacks formal bench demo
clean:
	rm -rf .state .pytest_cache **/__pycache__
