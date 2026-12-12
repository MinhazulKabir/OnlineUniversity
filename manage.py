#!/usr/bin/env python
import os
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
PROJECT_VENV = PROJECT_DIR / ".venv"
PROJECT_PYTHON = PROJECT_VENV / "bin" / "python"

# `python manage.py ...` should use this project's installed dependencies,
# even when the shell's global Python is selected by mistake.
LOCAL_FRAMEWORKS = Path.home() / ".local" / "frameworks"
HAS_LOCAL_FRAMEWORK = sys.platform == "darwin" and (LOCAL_FRAMEWORKS / "Python.framework").is_dir()
NEEDS_PROJECT_VENV = PROJECT_PYTHON.is_file() and sys.prefix == sys.base_prefix
NEEDS_FRAMEWORK_PATH = HAS_LOCAL_FRAMEWORK and str(LOCAL_FRAMEWORKS) not in os.environ.get("DYLD_FRAMEWORK_PATH", "").split(os.pathsep)

if NEEDS_PROJECT_VENV or (NEEDS_FRAMEWORK_PATH and sys.prefix != sys.base_prefix):
    child_env = os.environ.copy()
    if HAS_LOCAL_FRAMEWORK:
        child_env["DYLD_FRAMEWORK_PATH"] = os.pathsep.join(filter(None, [
            str(LOCAL_FRAMEWORKS), child_env.get("DYLD_FRAMEWORK_PATH", "")]))
    if NEEDS_PROJECT_VENV:
        child_env["VIRTUAL_ENV"] = str(PROJECT_VENV)
        child_env["PATH"] = f"{PROJECT_VENV / 'bin'}{os.pathsep}{child_env.get('PATH', '')}"
        interpreter = PROJECT_PYTHON
    else:
        interpreter = Path(sys.executable)
    os.execve(str(interpreter), [str(interpreter), *sys.argv], child_env)

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "university.settings")
    # DEBUG stays disabled in every environment, so let Django's local
    # development server serve static files when the usual command is used.
    if len(sys.argv) > 1 and sys.argv[1] == "runserver" and "--insecure" not in sys.argv:
        sys.argv.append("--insecure")
    from django.core.management import execute_from_command_line
    execute_from_command_line(sys.argv)
