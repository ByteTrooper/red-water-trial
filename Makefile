.PHONY: check lint test evals redwater replay diagram stats providers clean

# one command, and it leaves a record: the report lands in logs/checks/
check:
	python -m team.cli check

lint:
	python -m ruff check team redwater tests evals

test:
	python -m pytest -q

evals:
	python -m evals.run --offline

stats:
	python -m team.cli stats

# not part of `check`: it needs keys, and a clone with no keys must stay green
providers:
	python scripts/check_providers.py

# break the repo ten ways and require the gate to notice; ~2 minutes
gate-selftest:
	python scripts/gate_selftest.py

redwater:
	python -m redwater --port 8765

replay:
	python -m redwater.replay --help

diagram:
	python scripts/render_diagram.py

clean:
	rm -rf .pytest_cache .ruff_cache **/__pycache__ __pycache__
