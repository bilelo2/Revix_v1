# -*- coding: utf-8 -*-
"""Backups consistentes dos bancos BG Performance; não restaura nem modifica bancos de origem.

Fase 2/T4: operações **globais** (cópia integral dos dois bancos, com dados de
todas as oficinas) só podem ser chamadas com ``platform_admin=True`` — o
administrador de uma oficina bloqueia essas chamadas. Para exportação por
oficina existe ``backup_tenant(tenant_id)``, que lê apenas linhas do tenant.
"""
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from config import AUTH_DB_PATH, DATA_DIR, DB_PATH, IMG_DIR

# Usa DATA_DIR diretamente: um BG_DATA_DIR raso (ex.: /data/oficina.db) não tem
# parents[2]. Mantém os backups dentro do diretório de dados, como as migrações.
DEFAULT_DIR = (DATA_DIR / 'bg-backups-seguros').resolve()
BACKUP_DIR = Path(os.environ.get('BG_BACKUP_DIR', str(DEFAULT_DIR))).expanduser().resolve()
SOURCES = {'acessos': Path(AUTH_DB_PATH), 'oficina': Path(DB_PATH)}

# Tabelas de domínio com tenant_id (a tabela fotos passa a existir na 002).
SHOP_TENANT_TABLES = ('ordens_servico', 'livro_caixa', 'bg_recebimentos', 'bg_eventos',
                      'bg_sequencias', 'nfse_prestador_config', 'nfse_documento_os',
                      'agenda_contas', 'fotos', 'checklists', 'estoque_itens',
                      'estoque_notas', 'estoque_movimentos')
AUTH_TENANT_TABLES = ('users', 'sessions', 'audit', 'password_recovery', 'tenant_config')

GLOBAL_BACKUP_DENIED = ('Backup global contém dados de todas as oficinas: acesso restrito '
                        'ao administrador da plataforma. Use a exportação por oficina.')


def _tenant(tenant_id):
    if not isinstance(tenant_id, int) or isinstance(tenant_id, bool) or tenant_id <= 0:
        raise PermissionError('Tenant inválido para exportação.')
    return tenant_id


def _platform(platform_admin):
    if not platform_admin:
        raise PermissionError(GLOBAL_BACKUP_DENIED)


def _rows(db, table, tenant_id):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
        return []
    return [dict(r) for r in db.execute(
        'SELECT * FROM %s WHERE tenant_id=?' % table, (tenant_id,)).fetchall()]


def backup_tenant(tenant_id):
    """Exportação somente deste tenant; nunca lê linhas de outras oficinas."""
    tid = _tenant(tenant_id)
    payload = {'formato': 2, 'tenant_id': tid,
               'criado_utc': datetime.now(timezone.utc).isoformat(), 'oficina': {}, 'acessos': {}}
    with closing(sqlite3.connect(str(SOURCES['oficina']), timeout=30)) as db:
        db.row_factory = sqlite3.Row
        for tabela in SHOP_TENANT_TABLES:
            payload['oficina'][tabela] = _rows(db, tabela, tid)
    with closing(sqlite3.connect(str(SOURCES['acessos']), timeout=30)) as db:
        db.row_factory = sqlite3.Row
        for tabela in AUTH_TENANT_TABLES:
            payload['acessos'][tabela] = _rows(db, tabela, tid)
        payload['tenant'] = [dict(r) for r in db.execute(
            'SELECT * FROM tenants WHERE id=?', (tid,)).fetchall()] if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tenants'").fetchone() else []
    pasta = Path(IMG_DIR).resolve() / str(tid)
    payload['fotos_arquivos'] = sorted(
        str(p.relative_to(Path(IMG_DIR).resolve())) for p in pasta.glob('*')
        if p.is_file() and not p.is_symlink()) if pasta.is_dir() else []
    return payload


def backup_global(*, platform_admin=False):
    """Cópia integral dos dois bancos (TODAS as oficinas), plataforma apenas."""
    _platform(platform_admin)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    saved = []
    try:
        for label, source in SOURCES.items():
            if not source.is_file():
                raise FileNotFoundError(f'Banco {label} não encontrado: {source}')
            target = BACKUP_DIR / f'bg-{label}-{stamp}.sqlite3'
            with sqlite3.connect(f'file:{source.as_posix()}?mode=ro', uri=True, timeout=30) as origin:
                with sqlite3.connect(target, timeout=30) as destination:
                    origin.backup(destination)
                    integrity = destination.execute('PRAGMA integrity_check').fetchone()[0]
                    if integrity != 'ok':
                        raise RuntimeError(f'Backup {label} falhou integridade: {integrity}')
            saved.append(target)
        return [{'arquivo': p.name, 'tamanho': p.stat().st_size} for p in saved]
    except Exception:
        for p in saved:
            p.unlink(missing_ok=True)
        raise


def list_global_backups(*, platform_admin=False):
    _platform(platform_admin)
    if not BACKUP_DIR.exists():
        return []
    return [{'arquivo': p.name, 'tamanho': p.stat().st_size,
             'modificado_utc': datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat()}
            for p in sorted(BACKUP_DIR.glob('bg-*.sqlite3'), reverse=True)[:100]]


def list_backups(tenant_id):
    """Lista apenas exportações da oficina indicada."""
    tid = _tenant(tenant_id)
    if not BACKUP_DIR.exists():
        return []
    return [{'arquivo': p.name, 'tamanho': p.stat().st_size}
            for p in sorted(BACKUP_DIR.glob('oficina-%d-*.json' % tid), reverse=True)[:100]]


def save_tenant_backup(tenant_id, payload):
    """Grava a exportação por oficina (usada por legacy/utils/backup.py)."""
    tid = _tenant(tenant_id)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    target = BACKUP_DIR / ('oficina-%d-%s.json' % (tid, stamp))
    target.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
    return target
