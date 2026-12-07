from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from importlib import resources
from pathlib import Path
from typing import Iterator

from jinja2 import Environment, StrictUndefined

TEMPLATE_PACKAGE = "scaffy"
TEMPLATE_DIR = "templates"
TEMPLATE_SUFFIX = ".j2"

# Feature flags: key -> (question, default)
FEATURES: dict[str, tuple[str, bool]] = {
    "with_db": ("Database (SQLAlchemy + psycopg)", True),
    "with_alembic": ("Migrations (Alembic)", False),
    "with_tests": ("Tests (pytest + httpx)", True),
}

# Template -> feature flag that must be enabled for the file to be rendered.
FILE_FEATURES: dict[str, str] = {
    "app/database.py.j2": "with_db",
    "app/models/__init__.py.j2": "with_db",
    "env.example.j2": "with_db",
    "tests/test_health.py.j2": "with_tests",
    "tests/__init__.py.j2": "with_tests",
}

# Templates whose output filename should differ from the template name.
RENAMES = {"gitignore": ".gitignore"}


def slugify(name: str) -> str:
    """Turn a human project name into a valid Python module / file name."""
    slug = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    if not slug:
        raise ValueError(f"invalid project name: {name!r}")
    if slug[0].isdigit():
        slug = f"app_{slug}"
    return slug


def _walk(node, prefix: Path = Path()) -> Iterator[tuple[Path, object]]:
    """Yield (relative path, traversable file) pairs using importlib.resources.

    Works for normal installs and zip archives (no resources.as_file needed).
    """
    for child in node.iterdir():
        rel = prefix / child.name
        if child.is_dir():
            yield from _walk(child, rel)
        else:
            yield rel, child


def ask_features(no_input: bool) -> dict[str, bool]:
    """Ask which dependencies to include. Non-interactive runs use defaults."""
    defaults = {key: default for key, (_, default) in FEATURES.items()}
    if no_input or not sys.stdin.isatty():
        return defaults

    print("\nWhich libraries do you need?\n")
    result: dict[str, bool] = {}
    for key, (label, default) in FEATURES.items():
        if key == "with_alembic" and not result.get("with_db", True):
            result[key] = False
            continue
        suffix = "Y/n" if default else "y/N"
        answer = input(f"  {label}? [{suffix}] ").strip().lower()
        value = default if not answer else answer in {"y", "yes"}
        result[key] = value
        if key == "with_db" and not value:
            result["with_alembic"] = False
    print()
    return result


def render_tree(target: Path, context: dict[str, object]) -> list[str]:
    """Render the bundled templates into ``target`` and return written paths."""
    env = Environment(
        keep_trailing_newline=True,
        undefined=StrictUndefined,
        autoescape=False,
    )
    root = resources.files(TEMPLATE_PACKAGE).joinpath(TEMPLATE_DIR)
    written: list[str] = []

    for rel, source in _walk(root):
        rel_name = str(rel)

        required = FILE_FEATURES.get(rel_name)
        if required and not context.get(required):
            continue

        if rel_name.endswith(TEMPLATE_SUFFIX):
            rel_name = rel_name[: -len(TEMPLATE_SUFFIX)]

        rel_name = RENAMES.get(rel_name, rel_name)

        # The output path itself can contain Jinja expressions.
        dest_rel = env.from_string(rel_name).render(**context)
        dest = target / dest_rel
        dest.parent.mkdir(parents=True, exist_ok=True)

        content = source.read_text(encoding="utf-8")
        dest.write_text(env.from_string(content).render(**context), encoding="utf-8")
        written.append(dest_rel)

    return written


def create_venv(target: Path, install: bool) -> bool:
    """Create ``.venv`` inside the project and optionally install deps.

    Always uses a venv, never the system Python: Arch/Fedora/Debian block
    ``pip install`` into the system interpreter (PEP 668) and we must not
    touch it.
    """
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
    requirements = target / "requirements.txt"
    print("installing dependencies (this may take a minute)...")
    try:
        subprocess.run(
            [str(pip), "install", "-r", str(requirements)],
            check=True,
        )
    except subprocess.CalledProcessError:
        print(
            "  ! dependency install failed. Retry with:\n"
            f"    {pip} install -r {requirements}",
            file=sys.stderr,
        )
        return False
    return True


def setup_alembic(target: Path, package_name: str) -> None:
    """Create the Alembic environment and point it at app.database.Base."""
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

    if "target_metadata = None" in env:
        env = env.replace(
            "target_metadata = None",
            "from app.database import Base\n"
            "import app.models  # noqa: F401  (register models)\n\n"
            "target_metadata = Base.metadata",
        )

    # Let DATABASE_URL from .env win over the value in alembic.ini.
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scaffy",
        description=(
            "Create a complete FastAPI backend: files, project-local virtualenv, "
            "dependencies and an optional Alembic setup."
        ),
    )
    parser.add_argument("name", help="project name, e.g. stockflow or my-api")
    parser.add_argument(
        "-o",
        "--output",
        default=".",
        help="directory in which to create the project (default: current dir)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="generate even if the target directory already contains files",
    )

    feats = parser.add_argument_group("dependencies")
    feats.add_argument("--db", dest="with_db", action="store_true", default=None,
                       help="include SQLAlchemy + psycopg")
    feats.add_argument("--no-db", dest="with_db", action="store_false",
                       help="skip the database layer")
    feats.add_argument("--alembic", dest="with_alembic", action="store_true", default=None,
                       help="include Alembic and create migrations/")
    feats.add_argument("--no-alembic", dest="with_alembic", action="store_false",
                       help="skip Alembic")
    feats.add_argument("--tests", dest="with_tests", action="store_true", default=None,
                       help="include pytest + httpx")
    feats.add_argument("--no-tests", dest="with_tests", action="store_false",
                       help="skip tests")
    feats.add_argument("-y", "--yes", "--no-input", dest="no_input", action="store_true",
                       help="use defaults, do not ask questions")

    venv = parser.add_argument_group("environment")
    venv.add_argument("--venv", action=argparse.BooleanOptionalAction, default=True,
                      help="create a .venv inside the project (default: yes)")
    venv.add_argument("--install", action=argparse.BooleanOptionalAction, default=True,
                      help="install requirements into .venv (default: yes)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        package_name = slugify(args.name)
    except ValueError as exc:
        parser.error(str(exc))

    flags = ask_features(args.no_input)
    for key in FEATURES:
        value = getattr(args, key)
        if value is not None:
            flags[key] = value

    # Consistency: alembic needs the database, and the db needs no alembic.
    if flags["with_alembic"]:
        flags["with_db"] = True
    if not flags["with_db"]:
        flags["with_alembic"] = False

    target = (Path(args.output).expanduser().resolve() / args.name).resolve()
    if target.exists() and any(target.iterdir()) and not args.force:
        parser.error(f"{target} is not empty; pass --force to overwrite")

    target.mkdir(parents=True, exist_ok=True)

    context: dict[str, object] = {
        "project_name": args.name,
        "package_name": package_name,
        **flags,
    }
    written = render_tree(target, context)

    if flags["with_db"]:
        env_example = target / "env.example"
        if env_example.exists() and not (target / ".env").exists():
            (target / ".env").write_text(env_example.read_text(encoding="utf-8"), encoding="utf-8")

    print(f"created {len(written)} files in {target}")

    ready = False
    if args.venv:
        ready = create_venv(target, install=args.install)
        if ready and flags["with_alembic"] and args.install:
            setup_alembic(target, package_name)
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


if __name__ == "__main__":
    sys.exit(main())
