from __future__ import annotations

import os
import sys
from pathlib import Path


class StartupError(RuntimeError):
    pass


def startup_supported() -> bool:
    return os.name == "nt"


def startup_script() -> Path:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise StartupError("APPDATA is not set")
    return (
        Path(appdata)
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / "Startup"
        / "AKKI.vbs"
    )


def startup_installed() -> bool:
    try:
        return startup_script().is_file()
    except StartupError:
        return False


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _pythonw() -> Path:
    executable = Path(sys.executable)
    candidate = executable.with_name("pythonw.exe")
    if candidate.is_file():
        return candidate
    return executable


def _vbs_escape(value: str) -> str:
    return value.replace('"', '""')


def install_startup() -> Path:
    if not startup_supported():
        raise StartupError("startup is only supported on Windows")
    script = startup_script()
    script.parent.mkdir(parents=True, exist_ok=True)
    command = f'"{_pythonw()}" -m akki.cli --headless --tray'
    content = (
        'Set shell = CreateObject("WScript.Shell")\n'
        f'shell.CurrentDirectory = "{_vbs_escape(str(_project_root()))}"\n'
        f'shell.Run "{_vbs_escape(command)}", 0, False\n'
    )
    script.write_text(content, encoding="utf-8")
    return script


def uninstall_startup() -> bool:
    script = startup_script()
    if script.is_file():
        script.unlink()
        return True
    return False
