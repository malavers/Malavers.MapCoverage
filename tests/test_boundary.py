"""The identity boundary (brief 2a): only allow-listed files import core.identity or mention the identity file.

The allow-list is read from pyproject.toml (per-file-ignores for TID251), the same list ruff uses.
"""

from __future__ import annotations

import ast
import subprocess
import sys
import tomllib
from pathlib import Path

from core.config import PROJECT_ROOT

SKIP_DIRS = {".venv", ".git", "__pycache__", ".pytest_cache", ".ruff_cache", "build", "dist", ".local", ".temp"}
IDENTITY_FILE_NAME = "identity" + ".db"  # split so this file's own text does not trip the check


def allow_list() -> list[str]:
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as fh:
        ignores = tomllib.load(fh)["tool"]["ruff"]["lint"]["per-file-ignores"]
    return [pattern for pattern, rules in ignores.items() if "TID251" in rules]


def is_allowed(rel: Path, patterns: list[str]) -> bool:
    return any(rel.full_match(pattern) for pattern in patterns)


def python_files() -> list[Path]:
    files = []
    for path in PROJECT_ROOT.rglob("*.py"):
        rel = path.relative_to(PROJECT_ROOT)
        if not SKIP_DIRS.intersection(rel.parts):
            files.append(rel)
    return files


def imports_identity(tree: ast.AST, rel: Path) -> bool:
    package = list(rel.parent.parts)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(a.name == "core.identity" or a.name.startswith("core.identity.") for a in node.names):
                return True
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # resolve a relative import against this file's package
                base = package[: len(package) - (node.level - 1)] if node.level > 1 else package
                module = ".".join(base + ([node.module] if node.module else []))
            else:
                module = node.module or ""
            names = [f"{module}.{a.name}" for a in node.names]
            if any(m == "core.identity" or m.startswith("core.identity.") for m in [module, *names]):
                return True
    return False


def docstring_nodes(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                ids.add(id(first.value))
    return ids


def mentions_identity_file(tree: ast.AST) -> bool:
    docs = docstring_nodes(tree)
    return any(
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docs
        and IDENTITY_FILE_NAME in node.value
        for node in ast.walk(tree)
    )


def test_allow_list_is_small_and_has_the_package():
    patterns = allow_list()
    assert "core/identity/**" in patterns
    assert len(patterns) <= 10, "the identity allow-list is growing: check each entry against brief 2a"


def test_only_allow_listed_files_import_core_identity():
    patterns = allow_list()
    offenders = []
    for rel in python_files():
        tree = ast.parse((PROJECT_ROOT / rel).read_text(encoding="utf-8"))
        if imports_identity(tree, rel) and not is_allowed(rel, patterns):
            offenders.append(rel.as_posix())
    assert offenders == []


def test_only_allow_listed_files_name_the_identity_file():
    patterns = allow_list()
    offenders = []
    for rel in python_files():
        if is_allowed(rel, patterns):
            continue
        tree = ast.parse((PROJECT_ROOT / rel).read_text(encoding="utf-8"))
        if mentions_identity_file(tree):
            offenders.append(rel.as_posix())
    assert offenders == []


def test_detector_catches_each_import_form():
    rel = Path("core/report/pdf.py")
    for src in [
        "import core.identity",
        "import core.identity.store",
        "from core.identity import open_identity",
        "from core import identity",
        "from .. import identity",
        "from ..identity import open_identity",
    ]:
        assert imports_identity(ast.parse(src), rel), src
    assert not imports_identity(ast.parse("from core.db import connect"), rel)


def test_ruff_bans_the_import_outside_the_allow_list():
    result = subprocess.run(
        [sys.executable, "-m", "ruff", "check", "--select", "TID251", "--stdin-filename", "core/report/pdf.py", "-"],
        input="from core.identity import open_identity\n",
        capture_output=True,
        text=True,
        cwd=PROJECT_ROOT,
    )
    assert result.returncode == 1
    assert "TID251" in result.stdout
