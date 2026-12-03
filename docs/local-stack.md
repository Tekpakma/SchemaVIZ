# Local stack: SchemaViz against a fake backend

Run SchemaViz with a backend on your own machine, for example to simulate Prod
when the real COSMOS backends are not reachable (network separation) or when a
new feature should not touch real data.

The stack is the Django test backend (`backend/test_project`, the `infrastructure`
demo models and `django-schema-viz`) plus the frontend. The frontend signs in
against it with OIDC, exactly like it does against a COSMOS backend.

## Start

Needs `make`, `uv` and `bun`. From the repository root:

```sh
make dev-stack
```

| | |
| --- | --- |
| Frontend | http://localhost:3000 |
| Backend | http://localhost:8000 |
| Django login | `dev` / `dev` |

Options (`VAR=value`):

```sh
# Simulate Prod: the source is read-only, like on the test instance
make dev-stack READ_ONLY=1 LABEL="Prod simulated"

# More data (see `generate_fake_infra --help` for profiles)
make dev-stack PROFILE=pagination

# Offer a real backend next to the local one (JSON objects, comma separated)
make dev-stack EXTRA_SOURCES='{"id":"stagedev","label":"Stage Dev","serverBaseUrl":"https://stagedev-cosmos.sap.t-systems.com/django/schema-viz","oidc":{"issuer":"https://stagedev-cosmos.sap.t-systems.com/django/oauth","clientId":"draw"}}'

# Other ports
make dev-stack BACKEND_PORT=8001 FRONTEND_PORT=3001
```

| Target | |
| --- | --- |
| `make dev-stack` | Prepare the backend, then run backend and frontend |
| `make dev-bootstrap` | Install, migrate, create user, OAuth client and fake data |
| `make dev-backend` | Bootstrap, then run only the backend |
| `make dev-frontend` | Run only the frontend, against the local backend |
| `make dev-reset` | Delete the local database |

The first start installs the backend dependencies and creates `backend/db.sqlite3`.
`make help` lists the options.

## What it prepares

`manage.py bootstrap_dev_backend` is safe to run repeatedly. It creates

- the admin user `dev` (`--username`, `--password`),
- the OAuth client `draw` (public, authorization code with PKCE) with the redirect
  URIs of the local frontend (`--redirect-uri`),
- enabled QLab models (QLab registers new models as "submitted" only),
- a fake infrastructure dataset (`--profile`, `--skip-data`).

The frontend runs with `SCHEMA_VIZ_SOURCES` pointing at the local backend (see
"Multiple Backend Sources" in `frontend/README.md`).

## Notes

- Use `localhost`, not `127.0.0.1`: the OIDC issuer of the test backend is
  `http://localhost:<backend port>/django/oauth` (`OIDC_ISS_ENDPOINT`) and has to match.
- The backend is a development setup (`DEBUG`, SQLite, a signing key generated at
  start, so tokens do not survive a restart). Do not expose it.
- The data is the `infrastructure` demo schema, not the COSMOS schema. It
  reproduces the behaviour of a read-only source, not Prod's model landscape.
- The recipes use POSIX shell syntax. On Windows run `make` from a shell that
  provides `sh` (for example Git Bash).
