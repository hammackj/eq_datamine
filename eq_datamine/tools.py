"""Running the vendored client tools.

`eq_datamine/tools/` holds eqldb's patch-day scripts unchanged (each has the
long docstring that says what it does and what went wrong once). They are
scripts, not modules, so they run as subprocesses with every path passed in.
"""
import importlib.util
import subprocess
import sys

from .config import TOOLS


def run(tool, *args, check=True, capture=False, cwd=None):
    cmd = [sys.executable, str(TOOLS / tool), *map(str, args)]
    print(f"  $ {tool} {' '.join(map(str, args))}", file=sys.stderr)
    return subprocess.run(cmd, check=check, cwd=cwd, text=True,
                          stdout=subprocess.PIPE if capture else None)


_MODULES = {}


def module(tool):
    """Import a tool's functions without running its main()."""
    if tool not in _MODULES:
        sys.path.insert(0, str(TOOLS))
        spec = importlib.util.spec_from_file_location(tool.replace("-", "_").removesuffix(".py"),
                                                      TOOLS / tool)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _MODULES[tool] = m
    return _MODULES[tool]
