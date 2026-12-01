"""Motor de animação 2D do channel 1 (skia). ensure() instala o que falta numa máquina nova da nuvem."""
import subprocess
import sys


def ensure() -> bool:
    try:
        import skia  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        pass
    subprocess.run("(apt-get install -y -q libegl1 >/dev/null 2>&1 || (apt-get update -q >/dev/null 2>&1; "
                   "apt-get install -y -q libegl1 >/dev/null 2>&1)); "
                   f"{sys.executable} -m pip install -q skia-python >/dev/null 2>&1", shell=True)
    try:
        import skia  # noqa: F401,F811
        return True
    except Exception:  # noqa: BLE001
        return False
