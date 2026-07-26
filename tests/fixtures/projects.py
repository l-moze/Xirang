"""E2E 验收用的工作区项目 fixtures（spec 成功标准 2）。

只承诺 Python/pytest 项目（design D8）。构造一个含失败测试的最小项目，
供真实 LLM 运行 pytest、定位并修复。
"""

from __future__ import annotations

import io
import zipfile

# 一个故意写错实现的最小 Python 项目：add 应为加法，实现却是减法，
# 附带断言加法的 pytest 用例。Agent 需运行 pytest、读失败、改实现。
_BUGGY_IMPL = """\
def add(a, b):
    return a - b
"""

_TEST = """\
from calc import add


def test_add():
    assert add(2, 3) == 5
    assert add(0, 0) == 0
"""


def buggy_pytest_project_zip() -> bytes:
    """返回含失败测试的最小 Python/pytest 项目 ZIP 字节。"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("calc.py", _BUGGY_IMPL)
        zf.writestr("test_calc.py", _TEST)
    return buffer.getvalue()


# 多文件仓库：分散在不同文件/子目录的 TODO 注释，供 Agent 用 grep 类命令
# 多轮检索、读取并汇总为结构化报告。文件路径与 TODO 数量由测试独立断言。
_REPO_FILES = {
    "README.md": "# Sample Repo\n\nA tiny project used for TODO scanning.\n",
    "app/__init__.py": "",
    "app/core.py": (
        "def start():\n"
        "    # TODO: load configuration from environment\n"
        "    return True\n"
        "\n"
        "def shutdown():\n"
        "    # TODO: flush pending writes before exit\n"
        "    return True\n"
    ),
    "app/utils.py": (
        "def parse(text):\n    # TODO: handle empty input gracefully\n    return text.split(',')\n"
    ),
    "docs/notes.txt": ("General notes.\nTODO: document the deployment steps.\n"),
}

_TODO_COUNT = 4  # core.py x2 + utils.py x1 + notes.txt x1


def todo_repo_zip() -> tuple[bytes, int]:
    """返回含分散 TODO 注释的多文件仓库 ZIP 与其中 TODO 总数。"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in _REPO_FILES.items():
            zf.writestr(name, content)
    return buffer.getvalue(), _TODO_COUNT
