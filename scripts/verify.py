"""跨平台统一验证入口。

用法：uv run python scripts/verify.py
依次执行 lint、format 检查、类型检查与单元测试，任一失败即以非零退出。
"""

from __future__ import annotations

import subprocess
import sys

COMMANDS: list[list[str]] = [
    ["uv", "run", "ruff", "check", "backend", "tests"],
    ["uv", "run", "ruff", "format", "--check", "backend", "tests"],
    ["uv", "run", "mypy", "backend"],
    ["uv", "run", "pytest", "tests/unit", "-q"],
]


def main() -> int:
    for cmd in COMMANDS:
        print(f"$ {' '.join(cmd)}", flush=True)
        result = subprocess.run(cmd)
        if result.returncode != 0:
            print(f"失败：{' '.join(cmd)}（退出码 {result.returncode}）", file=sys.stderr)
            return result.returncode
    print("全部验证通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
