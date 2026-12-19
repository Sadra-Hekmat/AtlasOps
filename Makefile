SHELL := /bin/bash

.PHONY: up down logs ps setup lock test smoke reset demo demo-drift demo-incident demo-recover

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f api parcelflow-gateway orders-api payments-api notification-worker

ps:
	docker compose ps

setup:
	uv venv --python 3.12 --allow-existing .venv
	uv pip install -r services/requirements.lock -r services/requirements-dev.lock
	uv pip install --no-deps -e packages/python/atlasops_observability

lock:
	uv pip compile -q --universal --python-version 3.12 --generate-hashes services/requirements.in packages/python/atlasops_observability/pyproject.toml -o services/requirements.lock
	uv pip compile -q --universal --python-version 3.12 --generate-hashes services/requirements-dev.in -o services/requirements-dev.lock

test:
	./scripts/validate.sh
	./scripts/test.sh

smoke:
	./scripts/smoke_test.sh

demo:
	./scripts/demo.sh traffic

demo-drift demo-incident demo-recover:
	./scripts/demo.sh $(@:demo-%=%)

reset:
	docker compose down --volumes --remove-orphans
