.PHONY: demo test trap

demo:
	uv run ci-medic replay fixtures/failing_unit_test

test:
	uv run pytest -q
	uv run python -m ci_medic.score

trap:
	uv run pytest tests/trap/ -q || true
