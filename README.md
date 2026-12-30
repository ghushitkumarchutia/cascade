# Cascade

Cascade helps a reviewer predict who would lose access to a shared-drive folder, trace surviving permissions and compare a saved prediction with a fresh observation. The local environment uses synthetic data. Day 01 provides locked development tools and a PostgreSQL service.

## Local prerequisites

Run the commands from the repository root in a POSIX shell. Install Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), [nvm](https://github.com/nvm-sh/nvm) or an equivalent Node manager, and Docker Engine with Compose 2.23.1 or newer for [inline initialization](https://docs.docker.com/reference/compose-file/configs/). Start Docker first.

| Tool                     | Version used                               | Source                                                                                                                          |
| ------------------------ | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------- |
| CPython and uv           | 3.14.11 and 0.14.0                         | [Python release](https://www.python.org/downloads/release/python-31411/) · [uv release](https://pypi.org/project/uv/0.14.0/)    |
| Node LTS and bundled npm | 24.24.0 and 11.21.3                        | [Node security release](https://nodejs.org/en/blog/release/v24.24.0) · [distribution index](https://nodejs.org/dist/index.json) |
| Backend                  | Pydantic 2.14.4, pytest 9.2.0, Ruff 0.17.8 | [PyPI](https://pypi.org/) · [resolved versions](backend/uv.lock)                                                                |
| PostgreSQL               | 17.12, Bookworm image pinned by digest     | [Supported versions](https://www.postgresql.org/support/versioning/) · [official image](https://hub.docker.com/_/postgres)      |
| Docker                   | Engine 29.8.2 and Compose 5.6.0            | [Compose service reference](https://docs.docker.com/reference/compose-file/services/)                                           |

## Install from the locks

uv discovers the root `.python-version` from `backend/`. nvm reads `.nvmrc` from the root. Use the npm bundled with that Node release. If uv is installed in `~/.local/bin`, add that directory to your shell's `PATH`.

```sh
uv python install 3.14.11 --no-bin
nvm install
nvm use
node --version
npm --version
(cd backend && uv sync --locked && uv pip check)
(cd frontend && npm ci)
```

Keep both generated locks under version control. Use `uv lock` in `backend/` and `npm install --package-lock-only` in `frontend/` for intentional dependency changes. The private frontend manifest starts with an empty dependency graph.

## Configure the local demo

Run this once in a clean checkout. It fills the blank entries in [.env.example](.env.example) with independent random values, keeps the file private and refuses to overwrite an existing `.env`.

```sh
uv run --no-project --python 3.14.11 python - <<'PY'
from pathlib import Path
from secrets import token_hex
import os

os.umask(0o077)
with Path(".env").open("x") as env:
    for line in Path(".env.example").read_text().splitlines():
        if line in {"SESSION_SECRET=", "POSTGRES_PASSWORD=", "DEV_DB_PASSWORD=", "TEST_DB_PASSWORD="}:
            line += token_hex(32)
        print(line, file=env)
PY
```

Use the root `.env` for local setup. Keep it private. The default origin is `http://localhost:5173`. Compose and uv expand the database URLs from the password and port fields. If port 5432 is in use, change `POSTGRES_PORT` in `.env` before startup. Keep secrets out of browser variables and use `docker compose config --quiet` for validation.

## Start PostgreSQL

```sh
docker compose config --quiet
docker compose up -d --wait db
docker compose ps
```

On the first start with an empty named volume, [compose.yaml](compose.yaml) initializes two databases. Each has its own login and password. The application roles have no cluster administration privileges. PostgreSQL accepts host connections on `127.0.0.1` only.

| SQLAlchemy setting  | Database and owner | Purpose                     |
| ------------------- | ------------------ | --------------------------- |
| `DATABASE_URL`      | `cascade_dev`      | Local development           |
| `TEST_DATABASE_URL` | `cascade_test`     | Disposable integration data |

Check both owners and the access boundary. Each row should show its matching owner and `f` for the other login's connection privilege.

```sh
docker compose exec -T db psql -X -U postgres -d postgres <<'SQL'
SELECT datname, pg_get_userbyid(datdba) AS owner,
       has_database_privilege('cascade_dev', datname, 'CONNECT') AS dev_connect,
       has_database_privilege('cascade_test', datname, 'CONNECT') AS test_connect
FROM pg_database
WHERE datname IN ('cascade_dev', 'cascade_test')
ORDER BY datname;
SQL
```

Use only the dedicated test URL for disposable database work. Keep the generated credentials with the volume. Initialization runs once per empty volume, so editing a password in `.env` alone leaves the stored role password intact. `docker compose stop db` stops the service and preserves both databases.

## License notes

Pydantic, pytest and Ruff use MIT terms. uv offers MIT or Apache-2.0. PostgreSQL uses the [PostgreSQL License](https://www.postgresql.org/about/licence/). Check [Docker Desktop eligibility](https://docs.docker.com/subscription/desktop-license/) for your organization. Before distributing later deliverables, review psycopg's LGPL-3.0 terms, bundled notices and [Terraform licensing](https://www.hashicorp.com/en/license-faq).

[Development plan](docs/Cascade-Phase-1-Development-Plan.md) · [File contracts](docs/Cascade-Phase-1-File-Contracts.md) · [Progress](docs/progress.md) · [Workspace checks](docs/google-checks.md)
