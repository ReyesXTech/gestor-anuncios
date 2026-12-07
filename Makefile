DATA_DIR ?= $(HOME)/.local/share/gestor-anuncios
COMPOSE = GESTOR_DATA_DIR=$(DATA_DIR) docker compose --env-file $(DATA_DIR)/.env

.PHONY: help up down build logs ps migrate shell test check

help:
	@echo "make up       Levanta db + api (requiere detener postgres-gestor si existe)"
	@echo "make migrate  Aplica migraciones Alembic dentro del contenedor"
	@echo "make down     Detiene los contenedores"
	@echo "make logs     Sigue los logs de la API"
	@echo "make test     Ejecuta pytest con el venv local"
	@echo "make check    Verificación completa del entorno"

up:
	@if docker ps --format '{{.Names}}' | grep -qx 'postgres-gestor'; then \
		echo "ERROR: detén el contenedor manual primero: docker stop postgres-gestor"; \
		exit 1; \
	fi
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down

build:
	$(COMPOSE) build

logs:
	$(COMPOSE) logs -f api

ps:
	$(COMPOSE) ps

migrate:
	$(COMPOSE) exec api alembic upgrade head

shell:
	$(COMPOSE) exec api bash

test:
	cd backend && .venv/bin/pytest -q

check:
	bash scripts/check.sh
