"""Install the hashed wheels once, then run without an update check."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent
os.chdir(root)
mode = sys.argv[1]
if not Path("vendor").is_dir():
    print(
        "Primeiro uso. Baixando bibliotecas do PyPI para a pasta do Lume...", flush=True
    )
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        target = Path(tmp) / "vendor"
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "pip",
                "--isolated",
                "--disable-pip-version-check",
                "install",
                "--no-cache-dir",
                "--only-binary=:all:",
                "--no-compile",
                "--require-hashes",
                "--target",
                str(target),
                "-r",
                "requirements.lock",
            ],
            env=dict(os.environ, PIP_CONFIG_FILE=os.devnull),
        )
        if result.returncode:
            raise SystemExit(
                "Confira a internet e a permissao de escrita. Abra o Lume novamente."
            )
        target.rename(root / "vendor")
if mode == "install":
    raise SystemExit(0)
if mode == "wifi":
    from local_address import local_address

    try:
        ip = local_address(input("IPv4 privado deste PC (veja ipconfig): ").strip())
    except ValueError:
        raise SystemExit("Use o IPv4 privado da interface do PC.")
    args = ["server.py", "--wifi", ip, "--obs"]
elif mode == "usb":
    args = ["server.py", "--usb", "--obs"]
elif mode == "monitor":
    args = ["diagnostico.py"]
else:
    raise SystemExit("Modo desconhecido")
raise SystemExit(subprocess.call([sys.executable, "-B", *args]))
