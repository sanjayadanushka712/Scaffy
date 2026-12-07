<p align="center">
  <img src="https://raw.githubusercontent.com/sanjayadanushka712/Scaffy/main/scaffy.png" alt="Scaffy logo" width="180">
</p>

<h1 align="center">Scaffy</h1>

A pip-installable CLI that generates a **complete** FastAPI + SQLAlchemy backend:

- source files (app, routers, optional models/database)
- a project-local `.venv` (never touches the system Python — safe on Arch/Fedora/Debian, which block `pip install` via PEP 668)
- installed dependencies
- optional Alembic migrations, already pointed at `app.database.Base`
- `Makefile`, `.gitignore`, `.env` and a README in the generated project

## Install

```bash
git clone https://github.com/sanjayadanushka712/Scaffy.git
cd Scaffy
python3 -m venv .venv
.venv/bin/pip install -e .
```

## Use

Interactive — it asks which libraries you need:

```bash
.venv/bin/scaffy my-api
```

Non-interactive (defaults: database + tests, no Alembic):

```bash
.venv/bin/scaffy my-api --yes
```

Fully explicit:

```bash
.venv/bin/scaffy my-api \
  --db --alembic --tests \
  --venv --install \
  --output "$HOME/Desktop/New Folder"
```

| Option | Meaning |
|---|---|
| `--db` / `--no-db` | SQLAlchemy + psycopg |
| `--alembic` / `--no-alembic` | install Alembic and create `migrations/` |
| `--tests` / `--no-tests` | pytest + httpx |
| `--venv` / `--no-venv` | create a project-local `.venv` |
| `--install` / `--no-install` | install `requirements.txt` into it |
| `-y`, `--yes`, `--no-input` | skip questions, use defaults |
| `--force` | write into a non-empty directory |

## Layout

```
src/scaffy/
├── cli.py              # argument parsing, prompts, venv/install, templates
├── __main__.py         # python -m scaffy
└── templates/          # files ending in .j2 are rendered with Jinja2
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
