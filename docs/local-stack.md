# Local stack: SchemaViz against a fake backend

Run SchemaViz with a backend on your own machine, for example to simulate Prod
when the real COSMOS backends are not reachable (network separation) or when a
new feature should not touch real data.

The stack is the Django test backend (`backend/test_project`, the `infrastructure`
demo models and `django-schema-viz`) plus the frontend. The frontend signs in
against it with OIDC, exactly like it does against a COSMOS backend.

## Start

Needs `uv` and `bun`.

```powershell
./scripts/dev-stack.ps1
```

| | |
| --- | --- |
| Frontend | http://localhost:3000 |
| Backend | http://localhost:8000 |
| Django login | `dev` / `dev` |

Options:

```powershell
# Simulate Prod: the source is read-only, like on the test instance
./scripts/dev-stack.ps1 -ReadOnly -Label "Prod simulated"

# More data (see `generate_fake_infra --help` for profiles)
./scripts/dev-stack.ps1 -Profile pagination

# Offer a real backend next to the local one (SCHEMA_VIZ_SOURCES format)
./scripts/dev-stack.ps1 -Extra '[{"id":"stagedev","label":"Stage Dev","serverBaseUrl":"https://stagedev-cosmos.sap.t-systems.com/django/schema-viz","oidc":{"issuer":"https://stagedev-cosmos.sap.t-systems.com/django/oauth","clientId":"draw"}}]'
```

The first start installs the backend dependencies and creates `backend/db.sqlite3`.
Delete that file (or run `make reset-db` in `backend/`) to start from scratch.

## What the script prepares

`manage.py bootstrap_dev_backend` is safe to run repeatedly. It creates

- the admin user `dev` (`--username`, `--password`),
- the OAuth client `draw` (public, authorization code with PKCE) with the redirect
  URIs of the local frontend (`--redirect-uri`),
- enabled QLab models (QLab registers new models as "submitted" only),
- a fake infrastructure dataset (`--profile`, `--skip-data`).

Then it starts `manage.py runserver` and the frontend with
`SCHEMA_VIZ_SOURCES` pointing at the local backend (see the "Multiple Backend
Sources" section in `frontend/README.md`).

## Notes

- Use `localhost`, not `127.0.0.1`: the OIDC issuer of the test backend is
  `http://localhost:8000/django/oauth` and has to match.
- The backend is a development setup (`DEBUG`, SQLite, a signing key generated at
  start, so tokens do not survive a restart). Do not expose it.
- The data is the `infrastructure` demo schema, not the COSMOS schema. It
  reproduces the behaviour of a read-only source, not Prod's model landscape.
