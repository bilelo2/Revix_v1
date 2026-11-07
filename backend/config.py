
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv(
    "BG_DATA_DIR",
    str(BASE_DIR / "legacy" / "dados")
))

DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = str(DATA_DIR / "oficina.db")
AUTH_DB_PATH = str(DATA_DIR / "usuarios.db")

IMG_DIR = DATA_DIR / "imagens"
IMG_DIR.mkdir(parents=True, exist_ok=True)

ISS_ALIQUOTA = float(os.getenv("ISS_ALIQUOTA", "0.05"))
