# -*- coding: utf-8 -*-
"""002_fotos_por_tenant: tabela ``fotos`` como fonte de autoridade dos anexos.

Executada uma vez por banco (marcador em ``bg_migrations`` de oficina.db). Faz
backup prévio dos dois bancos em ``<DATA_DIR>/backups``, cria a tabela com
``tenant_id`` e índice por (tenant, OS), e migra os caminhos antigos de
``ordens_servico.fotos_json`` como **somente leitura** (publico_no_portal=0).

Caminhos legados são canonicalizados com IMG_DIR como base e copiados para
``IMG_DIR/<tenant_id>/``. Se duas oficinas apontam para o mesmo arquivo
compartilhado, cada uma recebe uma cópia própria: nenhuma herda o caminho da
outra. Nenhum arquivo é movido ou apagado.
"""
import ast
import hashlib
import json
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from config import IMG_DIR
from fotos_store import resolver_path
from migrations.inicial import _columns, _exists, backup_antes, default_tenant_id

MIGRATION_ID = '002_fotos_por_tenant'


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
    return bool(db.execute('SELECT 1 FROM bg_migrations WHERE id=?', (MIGRATION_ID,)).fetchone())


def _mark(db):
    db.execute('CREATE TABLE IF NOT EXISTS bg_migrations ('
               'id TEXT PRIMARY KEY, aplicado_em TEXT NOT NULL)')
    db.execute('INSERT OR IGNORE INTO bg_migrations(id,aplicado_em) VALUES (?,?)',
               (MIGRATION_ID, datetime.now(timezone.utc).isoformat()))


def _decode_paths(value):
    """fotos_json legado pode conter JSON, JSON de JSON ou repr de lista."""
    for _ in range(3):
        if not isinstance(value, str):
            break
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            try:
                value = ast.literal_eval(value)
            except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                break
    if not isinstance(value, (list, tuple)):
        return []
    return [str(item) for item in value if isinstance(item, (str, int, float)) and str(item).strip()]


def _criar_tabela(db):
    db.execute('''CREATE TABLE IF NOT EXISTS fotos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tenant_id INTEGER NOT NULL,
        os_numero TEXT NOT NULL DEFAULT '',
        path TEXT NOT NULL,
        publico_no_portal INTEGER NOT NULL DEFAULT 0,
        criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE (tenant_id, os_numero, path))''')
    db.execute('CREATE INDEX IF NOT EXISTS ix_fotos_tenant_os ON fotos(tenant_id, os_numero)')


def _canonical_path(dono, original, cache):
    """Devolve caminho absoluto exclusivo do tenant, copiando o arquivo."""
    chave = (dono, str(original))
    if chave in cache:
        return cache[chave]
    try:
        origem = resolver_path(original)
    except (OSError, ValueError):
        origem = (Path(IMG_DIR).resolve() / str(original)).resolve()
    pasta = Path(IMG_DIR).resolve() / str(dono)
    pasta.mkdir(parents=True, exist_ok=True)
    if origem.is_relative_to(pasta) and origem.is_file():
        destino = origem
    else:
        # Nunca reaproveita um arquivo já atribuído a outra oficina. O nome é
        # determinístico por (tenant, path original), então uma reexecução após
        # falha parcial reaproveita a cópia em vez de duplicá-la.
        extensao = origem.suffix if origem.suffix.lower() in {'.png', '.jpg', '.jpeg'} else ''
        selo = hashlib.sha256(('%s|%s' % (dono, original)).encode('utf-8')).hexdigest()[:24]
        destino = (pasta / (selo + extensao)).resolve()
        if not destino.is_file() and origem.is_file():
            shutil.copy2(origem, destino)
    destino = destino.resolve()
    cache[chave] = destino
    return destino


def _backfill(db, tid):
    if not _exists(db, 'ordens_servico') or 'fotos_json' not in _columns(db, 'ordens_servico'):
        return 0
    inseridas = 0
    cache = {}
    for os_row in db.execute('SELECT tenant_id,numero,fotos_json FROM ordens_servico').fetchall():
        paths = _decode_paths(os_row['fotos_json'])
        if not paths:
            continue
        dono = int(os_row['tenant_id'] or tid)
        numero = str(os_row['numero'] or '')
        for path in paths:
            destino = str(_canonical_path(dono, path, cache))
            antes = db.total_changes
            db.execute('INSERT OR IGNORE INTO fotos(tenant_id,os_numero,path,publico_no_portal) '
                       'VALUES (?,?,?,0)', (dono, numero, destino))
            inseridas += db.total_changes - antes
    return inseridas


def migrate_fotos(auth_path, db_path):
    """Cria/valida a tabela de fotos. Retorna resumo com backups e backfill."""
    if not Path(db_path).is_file():
        return {'aplicado': False, 'backups': [], 'fotos_migradas': 0}
    with _connect(db_path) as db:
        if _migrated(db):
            return {'aplicado': False, 'backups': [], 'fotos_migradas': 0}
    backups = backup_antes(auth_path, db_path, MIGRATION_ID)
    tid = default_tenant_id(auth_path)
    with _connect(db_path) as db:
        _criar_tabela(db)
        migradas = _backfill(db, tid)
        nulos = db.execute('SELECT COUNT(*) FROM fotos WHERE tenant_id IS NULL OR tenant_id<=0').fetchone()[0]
        if nulos:
            raise RuntimeError('fotos com tenant_id inválido após a migração 002.')
        if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise RuntimeError('integrity_check falhou após a migração 002.')
        _mark(db)
    return {'aplicado': True, 'backups': backups, 'fotos_migradas': migradas}
