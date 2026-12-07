<p align="center">
  <img src="https://raw.githubusercontent.com/sanjayadanushka712/Scaffy/main/scaffy.png" alt="Scaffy logo" width="160">
</p>

<h1 align="center">Scaffy</h1>

<p align="center">
  <strong>Generate a complete, runnable FastAPI backend in seconds.</strong><br>
  Files, a project-local virtualenv, installed dependencies, and optional Alembic, Docker and CI.
</p>

<p align="center">
  <a href="https://pypi.org/project/fastapi-scaffy/"><img src="https://img.shields.io/pypi/v/fastapi-scaffy?label=PyPI" alt="PyPI"></a>
  <a href="https://pypi.org/project/fastapi-scaffy/"><img src="https://img.shields.io/pypi/pyversions/fastapi-scaffy" alt="Python versions"></a>
  <a href="https://aur.archlinux.org/packages/scaffy"><img src="https://img.shields.io/aur/version/scaffy?label=AUR" alt="AUR version"></a>
  <a href="https://github.com/sanjayadanushka712/Scaffy/blob/main/LICENSE"><img src="https://img.shields.io/github/license/sanjayadanushka712/Scaffy" alt="License"></a>
  <a href="https://github.com/sanjayadanushka712/Scaffy/actions/workflows/publish.yml"><img src="https://img.shields.io/github/actions/workflow/status/sanjayadanushka712/Scaffy/publish.yml?label=publish" alt="Publish"></a>
</p>

---

## Why Scaffy?

Most "starter" templates only drop files and leave you to wire up the environment.
Scaffy is **complete end-to-end**:

- 🧱 **Real project structure** — config, database, models, schemas, services, routes
- 🐍 **Project-local `.venv`** — dependencies installed for you, never the system Python
- 🔒 **PEP 668 safe** — works on Arch, Fedora and Debian where system `pip` is blocked
- 🧩 **Presets** — `minimal`, `standard`, `full`
- 🗃️ **Optional Alembic** — migrations pre-wired to `Base.metadata` and your `.env`
- 🐳 **Optional Docker** — `Dockerfile` + `compose.yaml` with Postgres and a healthcheck
- ✅ **Quality built in** — `ruff`, `mypy`, `pytest`, `Makefile`, MIT license
- ➕ **`scaffy add resource`** — scaffold a new CRUD resource after creation

---

## Install

### PyPI (recommended)

```bash
pipx install fastapi-scaffy      # best for CLI tools
# or:
pip install fastapi-scaffy
```

The command is **`scaffy`**, regardless of the distribution name:

```bash
scaffy --help
```

### AUR (Arch Linux)

```bash
yay -S scaffy
# or: paru -S scaffy
```

### From source

```bash
git clone https://github.com/sanjayadanushka712/Scaffy.git
cd Scaffy
python3 -m venv .venv
.venv/bin/pip install -e .
```

---

## Quick start

```bash
scaffy my-api --preset standard
```

Scaffy then:

1. writes the project files,
2. creates `my-api/.venv`,
3. installs the selected dependencies into it,
4. sets up Alembic when requested.

Run it:

```bash
cd my-api
source .venv/bin/activate

# edit .env with your database URL (if you used the database)
alembic upgrade head          # only when generated with --alembic
uvicorn app.main:app --reload
```

- API → http://127.0.0.1:8000
- Docs → http://127.0.0.1:8000/docs
- Health → http://127.0.0.1:8000/health

---

## Presets

| Preset | Layout | Includes |
|---|---|---|
| `minimal` | flat | FastAPI app + health route |
| `standard` | layered | `core/` config + database, example resource, tests, Docker |
| `full` | layered | `standard` + repository layer + GitHub Actions CI |

```bash
scaffy my-api --preset minimal
scaffy my-api --preset standard
scaffy my-api --preset full
```

---

## What gets generated (`standard` / `full`)

```text
my-api/
├── app/
│   ├── main.py
│   ├── core/
│   │   ├── config.py            # pydantic-settings
│   │   └── database.py          # engine, SessionLocal, Base, get_db
│   ├── models/item.py
│   ├── schemas/item.py
│   ├── services/item.py
│   ├── repositories/item.py     # full only
│   └── api/
│       ├── router.py
│       └── routes/
│           ├── health.py
│           └── items.py
├── tests/
│   ├── conftest.py              # SQLite test DB + dependency override
│   ├── test_health.py
│   └── test_items.py
├── migrations/                  # with --alembic
├── alembic.ini                  # with --alembic
├── Dockerfile                   # with --docker
├── compose.yaml                 # with --docker
├── .github/workflows/ci.yml     # with --ci
├── .env / env.example           # with --db
├── pyproject.toml               # ruff + mypy + pytest config
├── Makefile
├── .gitignore
├── README.md
└── .scaffy.json                 # manifest used by `scaffy add`
```

### Example resource

Every layered project ships with one complete resource (`items`) so the
pattern is clear:

```text
models/item.py → schemas/item.py → services/item.py
                                  → api/routes/items.py
                                  → tests/test_items.py
```

---

## Add resources later

Scaffy writes a `.scaffy.json` manifest so it can extend a project:

```bash
cd my-api
scaffy add resource supplier
```

This generates the model, schema, service (plus repository/test when enabled),
wires the router into `app/api/router.py`, registers the model, and prints the
Alembic commands to run.

Requires a **layered** project generated with a database.

---

## CLI reference

```text
scaffy <name> [options]
scaffy add resource <name> [-d DIR]
```

| Option | Description |
|---|---|
| `--preset {minimal,standard,full}` | Feature bundle (default: ask, or `standard`) |
| `--layout {flat,layered}` | Override the preset layout |
| `--db` / `--no-db` | SQLAlchemy + psycopg |
| `--alembic` / `--no-alembic` | Install Alembic and create `migrations/` |
| `--tests` / `--no-tests` | pytest + httpx |
| `--docker` / `--no-docker` | `Dockerfile`, `.dockerignore`, `compose.yaml` |
| `--ci` / `--no-ci` | GitHub Actions workflow + ruff + mypy |
| `--repositories` / `--no-repositories` | Extra data-access layer |
| `-o`, `--output DIR` | Parent directory (default: `.`) |
| `--venv` / `--no-venv` | Create a project-local `.venv` (default: on) |
| `--install` / `--no-install` | Install requirements into it (default: on) |
| `-y`, `--yes`, `--no-input` | Skip prompts, use defaults |
| `--force` | Write into a non-empty directory |

### Examples

```bash
# Fully explicit
scaffy my-api \
  --preset standard \
  --alembic --tests --docker \
  --output "$HOME/Desktop"

# Files only (no venv, no install)
scaffy my-api --preset minimal --no-venv --no-install

# CI + repository layer
scaffy my-api --preset full
```

---

## Database

Generated projects read configuration from `.env` via `pydantic-settings`:

```dotenv
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/my_api
DEBUG=false
```

Edit that to match your local Postgres before running migrations.

---

## Development

```bash
git clone https://github.com/sanjayadanushka712/Scaffy.git
cd Scaffy
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

scaffy my-api --preset standard --no-venv --no-install   # quick smoke test
python -m build
```

Repository layout:

```text
src/scaffy/
├── cli.py              # presets, prompts, venv/install, Alembic, add-resource
├── __main__.py         # python -m scaffy
└── templates/
    ├── common/         # shared files (tests, Makefile, Docker, CI, …)
    ├── flat/           # minimal flat layout
    └── layered/        # standard / full layered layout
```

Templates end in `.j2`; the suffix is stripped on output and the output **path**
is rendered too.

---

## Publishing (maintainers)

PyPI releases use **Trusted Publishing** (OIDC, no tokens):

1. Bump the version in `pyproject.toml` and `src/scaffy/__init__.py`
2. Commit, tag `vX.Y.Z`, and push
3. Create a GitHub **Release** for the tag

The `Publish to PyPI` workflow builds and uploads `fastapi-scaffy` automatically.

AUR package: `scaffy` → https://aur.archlinux.org/packages/scaffy

---

## License

[MIT](https://github.com/sanjayadanushka712/Scaffy/blob/main/LICENSE) © Dev Whale
