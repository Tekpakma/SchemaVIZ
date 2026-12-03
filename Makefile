.PHONY: help dev-stack dev-bootstrap dev-backend dev-frontend dev-reset run-backend

# Local stack: the frontend against a fake backend, for example to simulate Prod.
# See docs/local-stack.md. Needs uv and bun.
#
#   make dev-stack
#   make dev-stack READ_ONLY=1 LABEL="Prod simulated"
#   make dev-stack PROFILE=pagination

BACKEND_PORT ?= 8000
FRONTEND_PORT ?= 3000
LABEL ?= Local backend
PROFILE ?= smoke
READ_ONLY ?=
# Further sources next to the local one: JSON objects separated by commas
EXTRA_SOURCES ?=

COMMA := ,
BACKEND_URL = http://localhost:$(BACKEND_PORT)
FRONTEND_URL = http://localhost:$(FRONTEND_PORT)
LOCAL_SOURCE = {"id":"local","label":"$(LABEL)","description":"Fake data from the local test backend","readOnly":$(if $(READ_ONLY),true,false),"serverBaseUrl":"$(BACKEND_URL)/schema-viz","oidc":{"issuer":"$(BACKEND_URL)/django/oauth","clientId":"draw","providerLabel":"$(LABEL)"}}

help:
	@echo "Local stack (frontend + fake backend):"
	@echo "  make dev-stack       - Prepare the backend, then run backend and frontend"
	@echo "  make dev-bootstrap   - Install, migrate, create user, OAuth client and fake data"
	@echo "  make dev-backend     - Bootstrap, then run only the backend"
	@echo "  make dev-frontend    - Run only the frontend, against the local backend"
	@echo "  make dev-reset       - Delete the local database"
	@echo ""
	@echo "Options (VAR=value):"
	@echo "  READ_ONLY=1          - Mark the local source read-only, like Prod"
	@echo "  LABEL=...            - Name of the source in the picker (default: $(LABEL))"
	@echo "  PROFILE=...          - Dataset size, see generate_fake_infra --help (default: $(PROFILE))"
	@echo "  EXTRA_SOURCES=...    - More sources as comma separated JSON objects"
	@echo "  BACKEND_PORT=$(BACKEND_PORT) FRONTEND_PORT=$(FRONTEND_PORT)"
	@echo ""
	@echo "Frontend $(FRONTEND_URL), backend $(BACKEND_URL), Django login: dev / dev"

dev-bootstrap:
	cd backend && uv sync
	cd backend && uv run python manage.py migrate --noinput
	cd backend && OIDC_ISS_ENDPOINT=$(BACKEND_URL)/django/oauth uv run python manage.py bootstrap_dev_backend \
		--profile $(PROFILE) \
		--redirect-uri $(FRONTEND_URL)/_schema-viz/auth/callback \
		--redirect-uri http://127.0.0.1:$(FRONTEND_PORT)/_schema-viz/auth/callback

run-backend:
	cd backend && OIDC_ISS_ENDPOINT=$(BACKEND_URL)/django/oauth uv run python manage.py runserver --noreload $(BACKEND_PORT)

dev-backend: dev-bootstrap
	@$(MAKE) --no-print-directory run-backend

dev-frontend: export SCHEMA_VIZ_AUTH_MODE = oidc
dev-frontend: export SCHEMA_VIZ_AUTH_SECRET = local-dev-secret-with-at-least-32-characters
dev-frontend: export SCHEMA_VIZ_DEFAULT_SOURCE = local
dev-frontend: export SCHEMA_VIZ_SOURCES = [$(LOCAL_SOURCE)$(if $(EXTRA_SOURCES),$(COMMA)$(EXTRA_SOURCES),)]
dev-frontend:
	cd frontend && bunx --bun vite dev --port $(FRONTEND_PORT)

dev-stack: dev-bootstrap
	@echo "Backend $(BACKEND_URL), frontend $(FRONTEND_URL), Django login: dev / dev"
	@$(MAKE) --no-print-directory -j2 run-backend dev-frontend

dev-reset:
	rm -f backend/db.sqlite3
