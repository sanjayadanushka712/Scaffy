<p align="center">
  <img src="https://raw.githubusercontent.com/sanjayadanushka712/Scaffy/main/scaffy.png" alt="Scaffy logo" width="180">
</p>

<h1 align="center">Scaffy</h1>

A pip-installable CLI that generates a **complete** FastAPI backend:

- source files (app, config, database, models, schemas, services, API routes)
- a project-local `.venv` (never touches the system Python — safe on Arch/Fedora/Debian, which block `pip install` via PEP 668)
- installed dependencies
- optional Alembic migrations, already pointed at `Base.metadata`
- optional Docker (`Dockerfile` + `compose.yaml`) and GitHub Actions CI
- `Makefile`, `.gitignore`, `pyproject.toml` (ruff + mypy + pytest), `.env` and a README
- a complete example resource end-to-end (model → schema → service → route → test)

## Install

### PyPI (recommended)

```bash
pipx install fastapi-scaffy
# or:
pip install fastapi-scaffy
```

The command is `scaffy`:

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

## Use

Interactive — asks for a preset and which extras you need:

```bash
.venv/bin/scaffy my-api
```

Non-interactive with a preset:

```bash
.venv/bin/scaffy my-api --preset standard   # default when not interactive
```

| Preset | What you get |
|---|---|
| `minimal` | flat layout, FastAPI + health route only |
| `standard` | layered layout, pydantic-settings config, DB, example resource, tests, Docker |
| `full` | `standard` + repository layer + GitHub Actions CI |

Fully explicit:

```bash
.venv/bin/scaffy my-api \
  --preset standard \
  --alembic --tests --docker \
  --output "$HOME/Desktop/New Folder"
```

| Option | Meaning |
|---|---|
| `--preset minimal\|standard\|full` | feature bundle (default: ask, or `standard`) |
| `--layout flat\|layered` | override the preset layout |
| `--db` / `--no-db` | SQLAlchemy + psycopg |
| `--alembic` / `--no-alembic` | install Alembic and create `migrations/` |
| `--tests` / `--no-tests` | pytest + httpx |
| `--docker` / `--no-docker` | `Dockerfile`, `.dockerignore`, `compose.yaml` |
| `--ci` / `--no-ci` | GitHub Actions workflow + ruff + mypy |
| `--repositories` / `--no-repositories` | extra data-access layer |
| `--venv` / `--no-venv` | create a project-local `.venv` |
| `--install` / `--no-install` | install requirements into it |
| `-y`, `--yes`, `--no-input` | skip questions, use defaults |
| `--force` | write into a non-empty directory |

## Add resources later

Scaffy writes a `.scaffy.json` manifest so it can extend a project after creation:

```bash
cd my-api
scaffy add resource supplier
```

That generates `model + schema + service` (and repository/test when enabled),
wires the router into `app/api/router.py`, and prints the Alembic commands to run.

## Generated layout (`standard` / `full`)

```
my-api/
├── app/
│   ├── main.py
│   ├── core/
│   │   ├── config.py        # pydantic-settings
│   │   └── database.py      # engine, SessionLocal, Base, get_db
│   ├── models/item.py
│   ├── schemas/item.py
│   ├── services/item.py
│   ├── repositories/item.py # full preset only
│   └── api/
│       ├── router.py
│       └── routes/{health,items}.py
├── tests/{conftest,test_health,test_items}.py
├── migrations/              # with --alembic
├── alembic.ini              # with --alembic
├── Dockerfile               # with --docker
├── compose.yaml             # with --docker
├── .github/workflows/ci.yml # with --ci
├── .env / env.example       # with --db
├── pyproject.toml
├── Makefile
└── .scaffy.json
```

## Layout of this repository

```
src/scaffy/
├── cli.py              # presets, prompts, venv/install, Alembic, add-resource
├── __main__.py         # python -m scaffy
└── templates/
    ├── common/         # shared files (tests, Makefile, Docker, CI, …)
    ├── flat/           # minimal flat layout
    └── layered/        # standard/full layered layout
```

The `.j2` suffix is stripped on output, and the output **path** is rendered too.

## Publish to PyPI

```bash
pip install build twine
python -m build
python -m twine upload --repository testpypi dist/*   # test first
python -m twine upload dist/*                        # real PyPI
```

Then anyone can `pip install scaffy`.
