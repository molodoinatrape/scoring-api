.PHONY: check format lint test demo

SOURCES = api.py scoring.py store.py seed_interests.py demo.py tests

format:
	uv run isort $(SOURCES)
	uv run black $(SOURCES)

lint:
	uv run isort --check-only $(SOURCES)
	uv run black --check $(SOURCES)
	uv run flake8 $(SOURCES)

test:
	uv run pytest -q

check: lint test

demo:
	uv run python demo.py
