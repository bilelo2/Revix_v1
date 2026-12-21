# -*- coding: utf-8 -*-
"""Gravação de anexos por tenant. Sem fallback de sessão do Streamlit.

Os arquivos vão para ``IMG_DIR/<tenant_id>/`` e são registrados na tabela
``fotos`` (fonte de autoridade). Não há rota que sirva estes arquivos: acesso
futuro deve exigir token da requisição ou link assinado.

As validações (40 fotos, 8 MB, 25 Mpx, PNG/JPEG) são compartilhadas entre a
interface legada e o endpoint HTTP multipart da Fase 3.
"""
import hashlib
import io
import uuid

from PIL import Image

from config import IMG_DIR
from security.access import authorize
from fotos_store import registrar_foto, tenant_dir, validar_tenant

MAX_FOTOS = 40
MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 25_000_000
FORMATOS = {'PNG': '.png', 'JPEG': '.jpg'}


def validar_blob(blob):
    """Devolve (sha256, bytes, extensão) ou ValueError para conteúdo inválido."""
    if not isinstance(blob, (bytes, bytearray)):
        raise ValueError('Envie uma foto PNG ou JPG válida.')
    blob = bytes(blob)
    if not blob or len(blob) > MAX_BYTES:
        raise ValueError('Cada foto pode ter até 8 MB.')
    try:
        with Image.open(io.BytesIO(blob)) as im:
            formato = im.format
            if formato not in FORMATOS or im.width * im.height > MAX_PIXELS:
                raise ValueError('Imagem fora dos limites aceitos.')
            extensao = FORMATOS[formato]
            im.verify()
    except Exception:
        raise ValueError('Envie uma foto PNG ou JPG válida, de até 25 milhões de pixels.') from None
    return hashlib.sha256(blob).hexdigest(), blob, extensao


def validar_uploads(uploads, leitor=None):
    """Valida a lista usando ``leitor(upload) -> bytes`` (padrão: .getvalue())."""
    if not isinstance(uploads, (list, tuple)):
        raise ValueError('Lista de fotos inválida.')
    if len(uploads) > MAX_FOTOS:
        raise ValueError('Envie no máximo 40 fotos por vez.')
    if leitor is None:
        leitor = lambda upload: upload.getvalue()
    return [validar_blob(leitor(upload)) for upload in uploads]


def save_photos(tenant_id, uploads, cache, token, os_numero='', permission='os.write'):
    tid = validar_tenant(tenant_id)
    authorize(permission, token, tid)
    validated = validar_uploads(uploads)
    destino = tenant_dir(tid)
    destino.mkdir(parents=True, exist_ok=True)
    paths = []
    for digest, blob, extension in validated:
        chave = (tid, digest)  # cache nunca compartilha entradas entre oficinas
        if chave not in cache:
            path = destino / (uuid.uuid4().hex + extension)
            path.write_bytes(blob)
            cache[chave] = registrar_foto(tid, str(path), os_numero)
        paths.append(cache[chave])
    return paths
