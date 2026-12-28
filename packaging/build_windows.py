"""Build the x64 Windows distribution on a clean GitHub-hosted runner."""

import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

if sys.platform != "win32" or sys.version_info[:2] != (3, 12):
    raise SystemExit("Use Windows and Python 3.12")

root = Path("dist/Lume")
root.mkdir(parents=True)
runtime = root / "runtime"
runtime.mkdir()
base = Path(sys.base_prefix)
for name in ("python.exe", "python312.dll", "python3.dll", "LICENSE.txt"):
    shutil.copyfile(base / name, runtime / name)
for file in base.glob("vcruntime*.dll"):
    shutil.copyfile(file, runtime / file.name)
ignore = shutil.ignore_patterns(
    "site-packages",
    "__pycache__",
    "*.pyc",
    "*.pdb",
    "test",
    "tests",
    "idlelib",
    "tkinter",
    "tcl*",
    "tk8*",
    "_tkinter*",
    "ensurepip",
)
for name in ("Lib", "DLLs"):
    shutil.copytree(base / name, runtime / name, ignore=ignore)
# Keep pip local to the portable interpreter.
import pip

site = Path(pip.__file__).parent.parent
for folder in (site / "pip", site / f"pip-{pip.__version__}.dist-info"):
    shutil.copytree(
        folder,
        runtime / "packages" / folder.name,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
(runtime / "python312._pth").write_text(
    ".\nLib\nDLLs\npackages\n../vendor\n..\nimport site\n", encoding="ascii"
)
for name in (
    "server.py",
    "bridge.py",
    "local_address.py",
    "launcher.py",
    "preview.py",
    "diagnostico.py",
    "studio.html",
    "pro.html",
    "preview.html",
    "LICENSE",
    "PRIVACIDADE.md",
    "lume-obs.lua",
):
    shutil.copyfile(name, root / name)
for name in ("start.py", "LEIA-ME.txt"):
    shutil.copyfile(Path("packaging") / name, root / name)
for label, mode in (
    ("Lume USB", "usb"),
    ("Lume Wi-Fi", "wifi"),
    ("Diagnostico", "monitor"),
):
    (root / (label + ".cmd")).write_text(
        '@echo off\ncd /d "%~dp0"\n"runtime\\python.exe" -B start.py '
        + mode
        + "\n"
        + ("pause" if mode == "monitor" else "if errorlevel 1 pause")
        + "\n",
        encoding="ascii",
        newline="\r\n",
    )
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "download",
            "--only-binary=:all:",
            "--dest",
            tmp,
            "-r",
            "requirements.txt",
        ],
        check=True,
    )
    lines = []
    for wheel in sorted(Path(tmp).glob("*.whl")):
        name, version, *_ = wheel.name.split("-")
        digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
        lines.append(f"{name}=={version} --hash=sha256:{digest}")
    assert len(lines) >= 4
    (root / "requirements.lock").write_text("\n".join(lines) + "\n", encoding="ascii")
shutil.make_archive("Lume-Windows", "zip", "dist", "Lume")
