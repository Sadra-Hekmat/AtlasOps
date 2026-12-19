SHELL := /bin/bash

.PHONY: up down logs test smoke reset ps

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f api parcelflow-gateway orders-api payments-api notification-worker

ps:
	docker compose ps

test:
	./scripts/validate.sh

smoke:
	./scripts/smoke_test.sh

reset:
	docker compose down --volumes --remove-orphans
