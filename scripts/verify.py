"""跨平台统一验证入口。

用法：
    uv run python scripts/verify.py            # lint、format、mypy、单元与非 Docker 集成测试
    uv run python scripts/verify.py --docker   # 追加 Docker 集成测试（不可用时失败，不跳过）

任一步骤失败即以非零退出。
"""

from __future__ import annotations

import os
import subprocess
import sys

BASE_COMMANDS: list[list[str]] = [
    ["uv", "run", "ruff", "check", "backend", "tests"],
    ["uv", "run", "ruff", "format", "--check", "backend", "tests"],
    ["uv", "run", "mypy", "backend"],
    ["uv", "run", "pytest", "tests/unit", "-q"],
    ["uv", "run", "pytest", "tests/integration", "-q", "-m", "not docker"],
]

DOCKER_COMMAND: list[str] = ["uv", "run", "pytest", "tests/integration", "-q", "-m", "docker"]


def main(argv: list[str]) -> int:
    with_docker = "--docker" in argv
    commands = list(BASE_COMMANDS)
    env = os.environ.copy()
    if with_docker:
        commands.append(DOCKER_COMMAND)
        # Docker 不可用时用例失败而不是跳过，保证"通过"可证伪。
        env["XIRANG_REQUIRE_DOCKER"] = "1"
    for cmd in commands:
        print(f"$ {' '.join(cmd)}", flush=True)
        result = subprocess.run(cmd, env=env)
        if result.returncode != 0:
            print(f"失败：{' '.join(cmd)}（退出码 {result.returncode}）", file=sys.stderr)
            return result.returncode
    if not with_docker:
        print("注意：未运行 Docker 集成测试（加 --docker 运行）。")
    print("全部验证通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
