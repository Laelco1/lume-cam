import os
import subprocess
from pathlib import Path


def open_obs():
    configured = os.getenv("LUME_OBS")
    if configured:
        path = Path(configured)
    else:
        path = (
            Path(os.environ.get("ProgramFiles", "")) / "obs-studio/bin/64bit/obs64.exe"
        )
    if not path.is_absolute() or path.name.lower() != "obs64.exe" or not path.is_file():
        print(
            "Abra o OBS manualmente ou defina LUME_OBS com o caminho absoluto do obs64.exe."
        )
        return
    subprocess.Popen([str(path)], cwd=path.parent)
