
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

# Fase 1/T4: tenant criado quando existe uma única oficina. A migração 001
# usa estes valores (sobrescrevíveis por ambiente) para preencher as linhas
# legadas e criar o tenant padrão.
DEFAULT_TENANT_SLUG = os.getenv("BG_DEFAULT_TENANT_SLUG", "revix")
DEFAULT_TENANT_NOME = os.getenv("BG_DEFAULT_TENANT_NOME", "Revix")

# Identidade visual usada por legacy/security/ui.py e legacy/utils/pdf_generator.py.
# Os valores padrão podem ser sobrescritos por ambiente/branding do tenant.
OFICINA_NOME = os.getenv("BG_OFICINA_NOME", DEFAULT_TENANT_NOME)
OFICINA_ENDERECO = os.getenv("BG_OFICINA_ENDERECO", "")
OFICINA_TELEFONE = os.getenv("BG_OFICINA_TELEFONE", "")
LOGO_PATH = Path(os.getenv("BG_LOGO_PATH", str(BASE_DIR / "legacy" / "logo.png")))

# Slugs reservados não podem ser atribuídos a oficinas (rotas/health check).
RESERVED_TENANT_SLUGS = frozenset({'api', 'admin', 'www', 'v', 'health'})
TENANT_SLUG_PATTERN = r'^[a-z0-9][a-z0-9-]{2,30}$'
