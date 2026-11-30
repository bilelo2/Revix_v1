# -*- coding: utf-8 -*-
"""004_portal_links: tabela de links públicos do portal do cliente.

Executada uma vez por banco (marcador em ``bg_migrations`` de oficina.db), com
backup prévio dos dois bancos. Guarda somente o hash SHA-256 do token: o texto
claro do token aparece apenas na resposta de criação e dentro do QR do adesivo
(que é gravado como PDF, nunca como texto consultável).

Também acrescenta duas colunas inocuas em ``ordens_servico`` (previsão e
observações exibidas no portal). Nenhum registro é apagado ou reescrito.
"""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from migrations.inicial import _columns, _exists, backup_antes

MIGRATION_ID = '004_portal_links'


@contextmanager
def _connect(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path), timeout=30)
    db.row_factory = sqlite3.Row
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _migrated(db):
    if not _exists(db, 'bg_migrations'):
        return False
    return bool(db.execute('SELECT 1 FROM bg_migrations WHERE id=?',
                           (MIGRATION_ID,)).fetchone())


def _mark(db):
    db.execute('CREATE TABLE IF NOT EXISTS bg_migrations ('
               'id TEXT PRIMARY KEY, aplicado_em TEXT NOT NULL)')
    db.execute('INSERT OR IGNORE INTO bg_migrations(id,aplicado_em) VALUES (?,?)',
               (MIGRATION_ID, datetime.now(timezone.utc).isoformat()))


def _criar_tabela(db):
    db.execute('''CREATE TABLE IF NOT EXISTS portal_links (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tenant_id INTEGER NOT NULL,
        tipo TEXT NOT NULL CHECK (tipo IN ('VEICULO','OS')),
        os_id INTEGER,
        placa TEXT NOT NULL DEFAULT '',
        token_hash TEXT NOT NULL,
        criado_por INTEGER,
        criado_em TEXT NOT NULL,
        expira_em TEXT,
        revogado_em TEXT,
        ultimo_acesso_em TEXT,
        sticker_pdf BLOB,
        UNIQUE (tenant_id, token_hash))''')
    # O lookup público é por hash, sem tenant na requisição: índice dedicado.
    db.execute('CREATE INDEX IF NOT EXISTS ix_portal_links_token_hash '
               'ON portal_links(token_hash)')
    db.execute('CREATE INDEX IF NOT EXISTS ix_portal_links_tenant_os '
               'ON portal_links(tenant_id, os_id)')
    db.execute('CREATE INDEX IF NOT EXISTS ix_portal_links_tenant_id '
               'ON portal_links(tenant_id, id)')
    # Rate limit compartilhado por workers/processos (UPDATE atômico por janela).
    db.execute('''CREATE TABLE IF NOT EXISTS portal_rate_limits (
        chave TEXT PRIMARY KEY, janela_inicio REAL NOT NULL, total INTEGER NOT NULL)''')


def _acrescentar_colunas_os(db):
    if not _exists(db, 'ordens_servico'):
        return
    colunas = _columns(db, 'ordens_servico')
    for nome in ('previsao', 'observacoes', 'finalizada_em'):
        if nome not in colunas:
            db.execute('ALTER TABLE ordens_servico '
                       'ADD COLUMN %s TEXT NOT NULL DEFAULT ""' % nome)


def migrate_portal(auth_path, db_path):
    """Cria/valida a tabela de links. Seguro para bancos já migrados."""
    vazio = {'aplicado': False, 'backups': [], 'tabela': 'portal_links'}
    if not Path(db_path).is_file():
        return vazio
    with _connect(db_path) as db:
        if _migrated(db):
            return vazio
    backups = backup_antes(auth_path, db_path, MIGRATION_ID)
    with _connect(db_path) as db:
        _criar_tabela(db)
        _acrescentar_colunas_os(db)
        if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise RuntimeError('integrity_check falhou após a migração 004.')
        nulos = db.execute('SELECT COUNT(*) FROM portal_links '
                           'WHERE tenant_id IS NULL OR tenant_id<=0 '
                           'OR token_hash IS NULL OR token_hash=""').fetchone()[0]
        if nulos:
            raise RuntimeError('Links com tenant_id/token_hash inválido após a migração 004.')
        _mark(db)
    return {'aplicado': True, 'backups': backups, 'tabela': 'portal_links'}
