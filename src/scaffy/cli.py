from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date
from importlib import resources
from pathlib import Path
from typing import Any, Iterator

from jinja2 import Environment, StrictUndefined

from scaffy import __version__

TEMPLATE_PACKAGE = "scaffy"
TEMPLATE_SUFFIX = ".j2"
MANIFEST_NAME = ".scaffy.json"

# Preset -> feature flags
PRESETS: dict[str, dict[str, Any]] = {
    "minimal": {
        "layout": "flat",
        "with_db": False,
        "with_alembic": False,
        "with_tests": False,
        "with_docker": False,
        "with_ci": False,
        "with_repositories": False,
    },
    "standard": {
        "layout": "layered",
        "with_db": True,
        "with_alembic": True,
        "with_tests": True,
        "with_docker": True,
        "with_ci": False,
        "with_repositories": False,
    },
    "full": {
        "layout": "layered",
        "with_db": True,
        "with_alembic": True,
        "with_tests": True,
        "with_docker": True,
        "with_ci": True,
        "with_repositories": True,
    },
}

FEATURE_KEYS = (
    "with_db",
    "with_alembic",
    "with_tests",
    "with_docker",
    "with_ci",
    "with_repositories",
)

# Template relative path -> predicate deciding whether to render it.
FILE_CONDITIONS: dict[str, Any] = {
    # common
    "requirements-dev.txt.j2": lambda c: c["with_tests"] or c["with_ci"],
    "env.example.j2": lambda c: c["with_db"],
    "Dockerfile.j2": lambda c: c["with_docker"],
    "dockerignore": lambda c: c["with_docker"],
    "compose.yaml.j2": lambda c: c["with_docker"],
    "github/workflows/ci.yml.j2": lambda c: c["with_ci"],
    "tests/__init__.py.j2": lambda c: c["with_tests"],
    "tests/test_health.py.j2": lambda c: c["with_tests"],
    "tests/conftest.py.j2": lambda c: c["with_tests"],
    # flat
    "app/database.py.j2": lambda c: c["with_db"],
    # layered
    "app/core/config.py.j2": lambda c: c["with_db"],
    "app/core/database.py.j2": lambda c: c["with_db"],
    "app/models/__init__.py.j2": lambda c: c["with_db"],
    "app/models/item.py.j2": lambda c: c["with_db"],
    "app/schemas/__init__.py.j2": lambda c: c["with_db"],
    "app/schemas/item.py.j2": lambda c: c["with_db"],
    "app/services/__init__.py.j2": lambda c: c["with_db"],
    "app/services/item.py.j2": lambda c: c["with_db"],
    "app/repositories/__init__.py.j2": lambda c: c["with_repositories"],
    "app/repositories/item.py.j2": lambda c: c["with_repositories"],
    "app/api/routes/items.py.j2": lambda c: c["with_db"],
    "tests/test_items.py.j2": lambda c: c["with_db"] and c["with_tests"],
}

# Directory / file renames applied to the rendered relative path.
RENAMES = {
    "gitignore": ".gitignore",
    "dockerignore": ".dockerignore",
    "github": ".github",
}


def slugify(name: str) -> str:
    """Turn a human project / resource name into a valid Python module name."""
    slug = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    if not slug:
        raise ValueError(f"invalid name: {name!r}")
    if slug[0].isdigit():
        slug = f"app_{slug}"
    return slug


def class_name(name: str) -> str:
    return "".join(part[:1].upper() + part[1:] for part in re.split(r"[^a-zA-Z0-9]+", name) if part)


def pluralize(name: str) -> str:
    if re.search(r"(s|x|z|ch|sh)$", name):
        return name + "es"
    if re.search(r"[^aeiou]y$", name):
        return name[:-1] + "ies"
    return name + "s"


def resource_context(name: str) -> dict[str, str]:
    slug = slugify(name)
    return {
        "resource_name": slug,
        "resource_class": class_name(slug),
        "resource_plural": pluralize(slug),
    }


def _walk(node, prefix: Path = Path()) -> Iterator[tuple[Path, object]]:
    for child in node.iterdir():
        rel = prefix / child.name
        if child.is_dir():
            yield from _walk(child, rel)
        else:
            yield rel, child


def _rename(rel_name: str) -> str:
    if rel_name in RENAMES:
        return RENAMES[rel_name]
    parts = rel_name.split("/")
    if parts[0] in RENAMES:
        parts[0] = RENAMES[parts[0]]
    return "/".join(parts)


def _env() -> Environment:
    return Environment(
        keep_trailing_newline=True,
        undefined=StrictUndefined,
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
    )


def _finish(text: str, dest_name: str) -> str:
    """Normalise rendered output: no leading blank lines, tidy Python spacing."""
    text = text.lstrip("\n")
    if dest_name.endswith(".py"):
        # Jinja conditionals can leave stray blank lines; allow at most two.
        text = re.sub(r"\n{4,}", "\n\n\n", text)
        text = "\n".join(line.rstrip() for line in text.splitlines()).rstrip() + "\n"
    return text


def _render_dir(root_name: str, target: Path, env: Environment, context: dict[str, Any]) -> list[str]:
    root = resources.files(TEMPLATE_PACKAGE).joinpath("templates").joinpath(root_name)
    written: list[str] = []

    for rel, source in _walk(root):
        rel_name = str(rel)

        condition = FILE_CONDITIONS.get(rel_name)
        if condition and not condition(context):
            continue

        if rel_name.endswith(TEMPLATE_SUFFIX):
            rel_name = rel_name[: -len(TEMPLATE_SUFFIX)]

        rel_name = _rename(rel_name)
        dest_rel = env.from_string(rel_name).render(**context)
        dest = target / dest_rel
        dest.parent.mkdir(parents=True, exist_ok=True)

        content = source.read_text(encoding="utf-8")
        rendered = _finish(env.from_string(content).render(**context), dest_rel)
        dest.write_text(rendered, encoding="utf-8")
        written.append(dest_rel)

    return written


def render_tree(target: Path, context: dict[str, Any]) -> list[str]:
    env = _env()
    written = _render_dir("common", target, env, context)
    written += _render_dir(context["layout"], target, env, context)
    return written


def choose_preset(preset: str | None, no_input: bool) -> str:
    if preset:
        return preset
    if no_input or not sys.stdin.isatty():
        return "standard"

    print("\nChoose a preset:\n")
    print("  minimal   flat layout, FastAPI only")
    print("  standard  layered layout, config, DB, example resource, tests, Docker")
    print("  full      standard + repositories + CI\n")
    answer = input("Preset [standard]: ").strip().lower() or "standard"
    return answer if answer in PRESETS else "standard"


def resolve_flags(args: argparse.Namespace) -> dict[str, Any]:
    flags = dict(PRESETS[choose_preset(args.preset, args.no_input)])
    for key in FEATURE_KEYS:
        value = getattr(args, key)
        if value is not None:
            flags[key] = value
    if args.layout:
        flags["layout"] = args.layout

    if flags["with_alembic"]:
        flags["with_db"] = True
    if flags["with_ci"]:
        flags["with_tests"] = True
    if not flags["with_db"]:
        flags["with_alembic"] = False
        flags["with_repositories"] = False
    if flags["layout"] == "flat":
        flags["with_repositories"] = False
    return flags


def create_venv(target: Path, install: bool) -> bool:
    """Create a project-local .venv and install deps. Never uses system pip."""
    venv_dir = target / ".venv"
    print(f"\ncreating virtual environment: {venv_dir}")
    try:
        subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True)
    except subprocess.CalledProcessError:
        print("  ! could not create the virtual environment", file=sys.stderr)
        return False

    if not install:
        print("  venv created; skipped installing dependencies (--no-install)")
        return True

    pip = venv_dir / ("Scripts/pip.exe" if os.name == "nt" else "bin/pip")
    requirements = [target / "requirements.txt"]
    dev = target / "requirements-dev.txt"
    if dev.exists():
        requirements.append(dev)

    command = [str(pip), "install"]
    for requirement in requirements:
        command += ["-r", str(requirement)]

    print("installing dependencies (this may take a minute)...")
    try:
        subprocess.run(command, check=True)
    except subprocess.CalledProcessError:
        print(
            "  ! dependency install failed. Retry with:\n"
            f"    {' '.join(command)}",
            file=sys.stderr,
        )
        return False
    return True


def _write_initial_migration(target: Path) -> None:
    versions = target / "migrations" / "versions"
    versions.mkdir(parents=True, exist_ok=True)
    (versions / "0001_initial.py").write_text(
        f'''"""initial schema

Revision ID: 0001
Revises:
Create Date: {date.today().isoformat()}
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
    )
    op.create_index("ix_items_name", "items", ["name"])


def downgrade() -> None:
    op.drop_index("ix_items_name", table_name="items")
    op.drop_table("items")
''',
        encoding="utf-8",
    )


def setup_alembic(target: Path, package_name: str, layout: str) -> None:
    alembic = target / ".venv" / ("Scripts/alembic.exe" if os.name == "nt" else "bin/alembic")
    if not alembic.exists():
        print("  ! alembic is not installed; skipping migrations setup", file=sys.stderr)
        return

    print("initialising alembic migrations...")
    subprocess.run([str(alembic), "init", "migrations"], cwd=target, check=True)

    ini = target / "alembic.ini"
    url = f"postgresql+psycopg://postgres:postgres@localhost:5432/{package_name}"
    ini.write_text(
        re.sub(r"(?m)^sqlalchemy\.url\s*=.*$", f"sqlalchemy.url = {url}", ini.read_text()),
        encoding="utf-8",
    )

    env_py = target / "migrations" / "env.py"
    env = env_py.read_text(encoding="utf-8")

    base_import = (
        "from app.core.database import Base"
        if layout == "layered"
        else "from app.database import Base"
    )
    if "target_metadata = None" in env:
        env = env.replace(
            "target_metadata = None",
            f"{base_import}\n"
            "import app.models  # noqa: F401  (register models)\n\n"
            "target_metadata = Base.metadata",
        )

    if 'config.set_main_option("sqlalchemy.url"' not in env:
        marker = "config = context.config"
        override = (
            marker + "\n\n"
            "import os\n\n"
            "from dotenv import load_dotenv\n\n"
            "load_dotenv()\n"
            'if os.getenv("DATABASE_URL"):\n'
            '    config.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])\n'
        )
        env = env.replace(marker, override, 1)

    env_py.write_text(env, encoding="utf-8")

    if layout == "layered":
        _write_initial_migration(target)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scaffy",
        description=(
            "Generate a FastAPI backend: files, project-local virtualenv, "
            "dependencies and optional Alembic/Docker/CI setup."
        ),
    )
    parser.add_argument("name", help="project name, e.g. stockflow or my-api")
    parser.add_argument("-o", "--output", default=".", help="parent directory (default: .)")
    parser.add_argument("--force", action="store_true", help="write into a non-empty dir")
    parser.add_argument(
        "--preset",
        choices=sorted(PRESETS),
        help="minimal | standard | full (default: ask, or standard)",
    )
    parser.add_argument("--layout", choices=["flat", "layered"], help="override the preset layout")

    feats = parser.add_argument_group("feature overrides")
    feats.add_argument("--db", dest="with_db", action="store_true", default=None, help="database layer")
    feats.add_argument("--no-db", dest="with_db", action="store_false", help="no database")
    feats.add_argument("--alembic", dest="with_alembic", action="store_true", default=None)
    feats.add_argument("--no-alembic", dest="with_alembic", action="store_false")
    feats.add_argument("--tests", dest="with_tests", action="store_true", default=None)
    feats.add_argument("--no-tests", dest="with_tests", action="store_false")
    feats.add_argument("--docker", dest="with_docker", action="store_true", default=None)
    feats.add_argument("--no-docker", dest="with_docker", action="store_false")
    feats.add_argument("--ci", dest="with_ci", action="store_true", default=None)
    feats.add_argument("--no-ci", dest="with_ci", action="store_false")
    feats.add_argument(
        "--repositories", dest="with_repositories", action="store_true", default=None
    )
    feats.add_argument("--no-repositories", dest="with_repositories", action="store_false")

    parser.add_argument("-y", "--yes", "--no-input", dest="no_input", action="store_true")

    env = parser.add_argument_group("environment")
    env.add_argument("--venv", action=argparse.BooleanOptionalAction, default=True)
    env.add_argument("--install", action=argparse.BooleanOptionalAction, default=True)
    return parser


def create_project(argv: list[str]) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        package_name = slugify(args.name)
    except ValueError as exc:
        parser.error(str(exc))

    flags = resolve_flags(args)
    target = (Path(args.output).expanduser().resolve() / args.name).resolve()
    if target.exists() and any(target.iterdir()) and not args.force:
        parser.error(f"{target} is not empty; pass --force to overwrite")

    target.mkdir(parents=True, exist_ok=True)

    context: dict[str, Any] = {
        "project_name": args.name,
        "package_name": package_name,
        **resource_context("item"),
        **flags,
    }
    written = render_tree(target, context)

    manifest = {
        "name": args.name,
        "package_name": package_name,
        "scaffy_version": __version__,
        **flags,
    }
    (target / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    if flags["with_db"]:
        env_example = target / "env.example"
        if env_example.exists() and not (target / ".env").exists():
            (target / ".env").write_text(env_example.read_text(encoding="utf-8"), encoding="utf-8")

    print(f"created {len(written)} files in {target}")

    ready = False
    if args.venv:
        ready = create_venv(target, install=args.install)
        if ready and flags["with_alembic"] and args.install:
            setup_alembic(target, package_name, flags["layout"])
    else:
        print("\nskipped virtualenv creation (--no-venv)")

    print("\nnext steps:")
    print(f"  cd {target}")
    if args.venv:
        print("  source .venv/bin/activate")
    else:
        print("  python -m venv .venv && source .venv/bin/activate")
        print("  pip install -r requirements.txt")
    if flags["with_alembic"]:
        print("  alembic upgrade head")
    print("  uvicorn app.main:app --reload")
    print("\nnote: never 'pip install' into the system Python (Arch/Fedora/Debian")
    print("      block it via PEP 668). Always work inside .venv or pipx.")
    return 0


def _read_manifest(start: Path) -> tuple[Path, dict[str, Any]]:
    current = start.resolve()
    for directory in (current, *current.parents):
        manifest = directory / MANIFEST_NAME
        if manifest.is_file():
            return directory, json.loads(manifest.read_text(encoding="utf-8"))
    raise SystemExit(f"no {MANIFEST_NAME} found in {start} or parents; not a Scaffy project")


def _insert_before_marker(path: Path, marker: str, lines: list[str]) -> None:
    text = path.read_text(encoding="utf-8")
    additions = [line for line in lines if line not in text]
    if not additions:
        return
    if marker in text:
        text = text.replace(marker, "\n".join(additions) + "\n" + marker, 1)
    else:
        text = text.rstrip() + "\n" + "\n".join(additions) + "\n"
    path.write_text(text, encoding="utf-8")


def add_resource(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="scaffy add")
    sub = parser.add_subparsers(dest="kind", required=True)

    resource = sub.add_parser("resource", help="generate a CRUD resource")
    resource.add_argument("name", help="resource name, e.g. supplier")
    resource.add_argument("-d", "--dir", default=".", help="project root (default: .)")
    args = parser.parse_args(argv)

    root, manifest = _read_manifest(Path(args.dir))
    if manifest.get("layout") != "layered":
        parser.error("'add resource' requires a layered project")
    if not manifest.get("with_db"):
        parser.error("'add resource' requires a project with a database")

    ctx: dict[str, Any] = {**manifest, **resource_context(args.name)}
    name = ctx["resource_name"]
    plural = ctx["resource_plural"]

    files = {
        "app/models/item.py.j2": root / "app" / "models" / f"{name}.py",
        "app/schemas/item.py.j2": root / "app" / "schemas" / f"{name}.py",
        "app/services/item.py.j2": root / "app" / "services" / f"{name}.py",
        "app/api/routes/items.py.j2": root / "app" / "api" / "routes" / f"{plural}.py",
    }
    if manifest.get("with_repositories"):
        files["app/repositories/item.py.j2"] = root / "app" / "repositories" / f"{name}.py"
    if manifest.get("with_tests"):
        files["tests/test_items.py.j2"] = root / "tests" / f"test_{plural}.py"

    env = _env()
    for template, dest in files.items():
        source = resources.files(TEMPLATE_PACKAGE) / "templates" / "layered" / template
        content = source.read_text(encoding="utf-8")
        dest.parent.mkdir(parents=True, exist_ok=True)
        rendered = _finish(env.from_string(content).render(**ctx), dest.name)
        dest.write_text(rendered, encoding="utf-8")
        print(f"created {dest.relative_to(root)}")

    _insert_before_marker(
        root / "app" / "models" / "__init__.py",
        "# scaffy:models",
        [f"from app.models.{name} import {ctx['resource_class']}"],
    )
    _insert_before_marker(
        root / "app" / "api" / "router.py",
        "# scaffy:router-imports",
        [f"from app.api.routes import {plural}"],
    )
    _insert_before_marker(
        root / "app" / "api" / "router.py",
        "# scaffy:routers",
        [f"api_router.include_router({plural}.router)"],
    )

    print("\nnext steps:")
    if manifest.get("with_alembic"):
        print(f'  alembic revision --autogenerate -m "add {plural}"')
        print("  alembic upgrade head")
    print(f"  # /{plural} is now mounted; run the app and check /docs")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "add":
        return add_resource(args[1:])
    return create_project(args)


if __name__ == "__main__":
    sys.exit(main())
