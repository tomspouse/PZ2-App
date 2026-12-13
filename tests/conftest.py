"""Run each test_*.py script as one pytest item, in its own process.

The suites are plain scripts that set PZ2_DB before importing the app, so
two of them must never share a Python process. pytest.ini turns off
pytest's own module collection for them; this hook collects each file as
a single item that runs `python <file>` and fails on a non-zero exit.
"""

import os
import subprocess
import sys

import pytest


class ScriptItem(pytest.Item):
    def runtest(self):
        repo = self.path.parent.parent
        env = dict(os.environ, PYTHONPATH=str(repo))
        proc = subprocess.run([sys.executable, "-B", str(self.path)],
                              cwd=str(repo), env=env,
                              capture_output=True, text=True, timeout=600)
        self.output = proc.stdout + proc.stderr
        if proc.returncode != 0:
            raise ScriptFailed(self.output)

    def repr_failure(self, excinfo):
        if isinstance(excinfo.value, ScriptFailed):
            return excinfo.value.args[0][-4000:]
        return super().repr_failure(excinfo)

    def reportinfo(self):
        return self.path, 0, f"script: {self.path.name}"


class ScriptFailed(Exception):
    pass


class ScriptFile(pytest.File):
    def collect(self):
        yield ScriptItem.from_parent(self, name=self.path.stem)


def _is_script(file_path) -> bool:
    return file_path.name.startswith("test_") and file_path.suffix == ".py"


def pytest_collect_file(parent, file_path):
    """Directory runs: pytest.ini keeps pytest's own module collector away,
    so collect each script here. A file named on the command line is left to
    pytest_pycollect_makemodule, so it is never collected twice."""
    if _is_script(file_path) and not parent.session.isinitpath(file_path):
        return ScriptFile.from_parent(parent, path=file_path)
    return None


def pytest_pycollect_makemodule(module_path, parent):
    """A script named on the command line bypasses python_files, so pytest
    would import it in-process; run it as a script in its own process."""
    if _is_script(module_path):
        return ScriptFile.from_parent(parent, path=module_path)
    return None
