# -*- coding: utf-8 -*-
import os

# Dados da Oficina
OFICINA_NOME = "BG PERFORMANCE"
OFICINA_ENDERECO = "Rua Gabriel Ferreira N°1965"
OFICINA_TELEFONE = "(86) 99469-3898"
ISS_ALIQUOTA = 0.05  # Valor legado: validar enquadramento antes da integração fiscal.

# Direitórios e Arquivos
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.abspath(os.path.expanduser(os.environ.get("BG_DATA_DIR", os.path.join(BASE_DIR, "dados"))))
IMG_DIR = os.path.join(DATA_DIR, "imagens_os")
DB_PATH = os.path.join(DATA_DIR, "bg_performance.db")
LOGO_PATH = os.path.join(BASE_DIR, "logo.png")
AUTH_DB_PATH = os.path.join(DATA_DIR, "bg_acessos.db")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(IMG_DIR, exist_ok=True)

# Paleta de Cores
BG_PAGE = "#273442"        # Fundo principal
BG_CARD = "#FFFFFF"        # Cartões brancos para contraste legível
BG_SIDEBAR = "#1E2A38"     # Sidebar escura para destaque
BORDER = "#D1D5DB"

TEXT_MAIN = "#111827"
TEXT_LIGHT = "#FFFFFF"
TEXT_MUTED = "#6B7280"

AMBER = "#EF4444"
AMBER_DARK = "#991B1B"

GREEN = "#166534"
GREEN_BG = "#D1FAE5"       # Mantido apenas um valor (verde claro)

YELLOW_BG = "#FFFBEB"      # Amarelo claro para status/fundo

RED = "#EF4444"
RED_BG = "#FEE2E2"

STEEL = "#0A1420"
