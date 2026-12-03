PYTHON ?= python3
RUN = PYTHONPATH=src $(PYTHON) -m tipitaka_collation_engine

.PHONY: sandhi all fetch build check sn1 cython clean-cython clean test install

all: fetch build check

fetch:
	$(RUN) fetch

build:
	$(RUN) build

check:
	$(RUN) check

sn1:
	$(RUN) sn1

sandhi:
	$(PYTHON) setup.py build_ext --inplace

cython:
	PYTHONPATH=src $(PYTHON) -m foureditions.cli.build_cython

clean-cython:
	PYTHONPATH=src $(PYTHON) -m foureditions.cli.build_cython --clean

test:
	PYTHONPATH=src $(PYTHON) -m pytest -q

install:
	$(PYTHON) -m pip install -e .

clean:
	$(RUN) clean
