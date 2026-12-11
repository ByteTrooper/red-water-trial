.PHONY: check lint test evals redwater replay diagram clean

check: lint test evals
	@echo "OK: lint, tests and evals passed"

lint:
	python -m ruff check team redwater tests evals

test:
	python -m pytest -q

evals:
	python -m evals.run --offline

redwater:
	python -m redwater --port 8765

replay:
	python -m redwater.replay --help

diagram:
	python scripts/render_diagram.py

clean:
	rm -rf .pytest_cache .ruff_cache **/__pycache__ __pycache__
