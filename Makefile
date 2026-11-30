.PHONY: demo test trap

demo:
	uv run ci-medic replay fixtures/failing_unit_test

test:
	uv run pytest -q
	uv run python -m ci_medic.score

trap:
	uv run pytest tests/trap/ -q || true

dashboard-build:
	cd dashboard && npm ci && npm run build

serve:
	@echo "Dashboard: http://localhost:8000/app"
	uv run uvicorn ci_medic.server:app --port 8000
