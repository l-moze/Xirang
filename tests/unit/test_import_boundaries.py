"""静态导入边界测试（design D14/D15）。

用 AST 静态扫描运行时包源码，禁止导入 xirang.api、FastAPI 或 Starlette；
并断言 contracts 只依赖标准库（不依赖其他 xirang 子包或第三方库）。
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2] / "backend" / "xirang"

RUNTIME_PACKAGES = [
    "scheduler",
    "agent",
    "events",
    "workspace",
    "sandbox",
    "tools",
    "llm",
    "store",
    "contracts",
]

FORBIDDEN_FOR_RUNTIME = ("xirang.api", "fastapi", "starlette")


def collect_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(node.module)
    return modules


def test_runtime_packages_do_not_import_api_or_web_framework() -> None:
    violations: list[str] = []
    for pkg in RUNTIME_PACKAGES:
        for py in (BACKEND / pkg).rglob("*.py"):
            for mod in collect_imports(py):
                if mod.partition(".")[0] in {"fastapi", "starlette"} or any(
                    mod == f or mod.startswith(f + ".") for f in FORBIDDEN_FOR_RUNTIME
                ):
                    violations.append(f"{py}: {mod}")
    assert not violations, f"运行时包出现禁止导入：{violations}"


def test_contracts_depends_only_on_stdlib() -> None:
    violations: list[str] = []
    for py in (BACKEND / "contracts").rglob("*.py"):
        for mod in collect_imports(py):
            top = mod.partition(".")[0]
            if top == "xirang":
                if not mod.startswith("xirang.contracts"):
                    violations.append(f"{py}: {mod}")
            elif top not in sys.stdlib_module_names:
                violations.append(f"{py}: {mod}")
    assert not violations, f"contracts 出现非标准库依赖：{violations}"


def test_config_is_web_free() -> None:
    mods = collect_imports(BACKEND / "config.py")
    assert all(m.partition(".")[0] not in {"fastapi", "starlette"} for m in mods)
    assert "xirang.api" not in mods
