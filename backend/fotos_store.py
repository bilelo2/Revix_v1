# -*- coding: utf-8 -*-
"""Fonte de autoridade dos anexos de OS (Fase 2/T4).

A tabela ``fotos`` guarda ``tenant_id``, ``os_numero``, ``path`` e
``publico_no_portal``. ``ordens_servico.fotos_json`` permanece **somente para
leitura** de dados legados; nenhuma gravação passa a usá-lo.

Caminhos relativos são sempre resolvidos com ``IMG_DIR`` como base (nunca com
o diretório de trabalho). A migração 002 canonicaliza anexos legados para
``IMG_DIR/<tenant_id>/``; um mesmo arquivo compartilhado por duas oficinas é
copiado separadamente para cada uma.

Servir: ``GET /api/photos/{tenant_id}/{arquivo}`` (Bearer) usa
``localizar_para_servir``; só entrega foto registrada para uma OS do tenant
logado, sem confiar no path recebido.
"""
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from config import DB_PATH, IMG_DIR


def validar_tenant(tenant_id):
    if not isinstance(tenant_id, int) or isinstance(tenant_id, bool) or tenant_id <= 0:
        raise PermissionError('Tenant inválido para anexos.')
    return tenant_id


def tenant_dir(tenant_id):
    """Pasta exclusiva da oficina: IMG_DIR/<tenant_id>/."""
    tid = validar_tenant(tenant_id)
    return Path(IMG_DIR).resolve() / str(tid)


def resolver_path(path):
    """Canonicaliza um caminho; relativos usam IMG_DIR como base, nunca o CWD."""
    if not isinstance(path, str) or not path.strip():
        raise ValueError('Caminho de foto inválido.')
    entrada = Path(path)
    raiz = Path(IMG_DIR).resolve()
    candidatos = ([entrada] if entrada.is_absolute() else
                  [raiz / entrada, raiz / entrada.name, entrada])
    for candidato in candidatos:
        try:
            resolvido = candidato.resolve()
        except (OSError, ValueError):
            continue
        if resolvido.is_file():
            return resolvido
    try:
        return candidatos[0].resolve()
    except (OSError, ValueError):
        raise ValueError('Caminho de foto inválido.')


@contextmanager
def _connect():
    with closing(sqlite3.connect(DB_PATH, timeout=20)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA busy_timeout=20000')
        db.execute('''CREATE TABLE IF NOT EXISTS fotos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tenant_id INTEGER NOT NULL,
            os_numero TEXT NOT NULL DEFAULT '',
            path TEXT NOT NULL,
            publico_no_portal INTEGER NOT NULL DEFAULT 0,
            criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (tenant_id, os_numero, path))''')
        db.execute('CREATE INDEX IF NOT EXISTS ix_fotos_tenant_os '
                   'ON fotos(tenant_id, os_numero)')
        with db:
            yield db


def registrar_foto(tenant_id, path, os_numero=''):
    """Registra um arquivo recém-gravado na pasta do tenant."""
    tid = validar_tenant(tenant_id)
    destino = resolver_path(path)
    if not destino.is_relative_to(tenant_dir(tid)) or not destino.is_file():
        raise PermissionError('Foto fora da pasta autorizada desta oficina.')
    with _connect() as db:
        db.execute('INSERT INTO fotos(tenant_id,os_numero,path,publico_no_portal) '
                   'VALUES (?,?,?,0) ON CONFLICT(tenant_id,os_numero,path) DO NOTHING',
                   (tid, str(os_numero or ''), str(destino)))
    return str(destino)


def listar_paths(tenant_id, os_numero):
    tid = validar_tenant(tenant_id)
    with _connect() as db:
        return [r['path'] for r in db.execute(
            'SELECT path FROM fotos WHERE tenant_id=? AND os_numero=? ORDER BY id',
            (tid, str(os_numero or ''))).fetchall()]


def sincronizar_os(tenant_id, os_numero, paths):
    """Faz da tabela ``fotos`` a autoridade da lista de anexos da OS.

    Preserva ``publico_no_portal`` das fotos que permanecem na OS; só exclui
    registros removidos e só insere anexos novos (com flag 0). Nunca apaga
    arquivos de disco.
    """
    tid = validar_tenant(tenant_id)
    numero = str(os_numero or '')
    lista = [str(p) for p in (paths or [])]
    # Fail-closed também aqui: quem chama não pode vincular à oficina um
    # arquivo que não pertença a ela (nem legado registrado em outra oficina).
    for caminho in lista:
        if not permite_path(tid, caminho):
            raise PermissionError('Foto fora da pasta autorizada desta oficina.')
    # Clientes enviam o identificador relativo (<tenant>/<arquivo>); a tabela
    # sempre guarda o caminho canônico.
    lista = [str(resolver_path(c)) for c in lista]
    with _connect() as db:
        atuais = {r['path']: r['publico_no_portal'] for r in db.execute(
            'SELECT path,publico_no_portal FROM fotos WHERE tenant_id=? AND os_numero=?',
            (tid, numero)).fetchall()}
        for caminho in set(atuais) - set(lista):
            db.execute('DELETE FROM fotos WHERE tenant_id=? AND os_numero=? AND path=?',
                       (tid, numero, caminho))
        for caminho in lista:
            # Um mesmo arquivo só pode pertencer a uma OS do tenant: desvincula
            # das demais preservando publico_no_portal (só muda os_numero).
            db.execute('UPDATE fotos SET os_numero=? WHERE tenant_id=? '
                       'AND path=? AND os_numero<>?', ('', tid, caminho, numero))
            if caminho in atuais:
                continue  # mantém registro e flag publico_no_portal existentes
            pendente = db.execute(
                'SELECT id FROM fotos WHERE tenant_id=? AND os_numero=? AND path=? LIMIT 1',
                (tid, '', caminho)).fetchone()
            if pendente:
                # Foto enviada antes da OS: promove o registro sem perder o flag.
                db.execute('UPDATE fotos SET os_numero=? WHERE tenant_id=? AND id=?',
                           (numero, tid, pendente['id']))
            else:
                db.execute('INSERT INTO fotos(tenant_id,os_numero,path,publico_no_portal) '
                           'VALUES (?,?,?,0) ON CONFLICT(tenant_id,os_numero,path) DO NOTHING',
                           (tid, numero, caminho))


def permite_path(tenant_id, path):
    """True apenas para arquivo da pasta do tenant ou legado registrado nele."""
    tid = validar_tenant(tenant_id)
    if not isinstance(path, str) or not path or len(path) > 2000:
        return False
    try:
        resolvido = resolver_path(path)
    except (OSError, ValueError):
        return False
    if resolvido.is_relative_to(tenant_dir(tid)):
        return True
    # Caminho legado (fora da pasta do tenant): precisa estar registrado para
    # ESTE tenant, tanto na forma canônica quanto na string original.
    if not resolvido.is_relative_to(Path(IMG_DIR).resolve()):
        return False
    with _connect() as db:
        return bool(db.execute(
            'SELECT 1 FROM fotos WHERE tenant_id=? AND path IN (?,?) LIMIT 1',
            (tid, str(path), str(resolvido))).fetchone())


def localizar_para_servir(tenant_id, arquivo):
    """Caminho do arquivo a servir, ou None.

    Só aceita um nome simples (sem separadores, ``..`` ou caminho absoluto),
    resolvido dentro de IMG_DIR/<tenant_id>/ e registrado em ``fotos`` para
    uma OS deste tenant. Nunca confia no path recebido.
    """
    try:
        tid = validar_tenant(tenant_id)
    except PermissionError:
        return None
    if (not isinstance(arquivo, str) or not arquivo or len(arquivo) > 255
            or arquivo in ('.', '..') or '\x00' in arquivo
            or any(ch in arquivo for ch in '/\\:')):
        return None
    base = tenant_dir(tid)
    try:
        destino = (base / arquivo).resolve()
    except (OSError, ValueError):
        return None
    if destino.parent != base or not destino.is_relative_to(base) or not destino.is_file():
        return None
    with _connect() as db:
        achou = db.execute(
            "SELECT 1 FROM fotos WHERE tenant_id=? AND os_numero<>'' AND path=? LIMIT 1",
            (tid, str(destino))).fetchone()
    return destino if achou else None
