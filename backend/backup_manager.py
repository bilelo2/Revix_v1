"""Backups consistentes dos bancos BG Performance; não restaura nem modifica bancos de origem."""
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from config import AUTH_DB_PATH, DB_PATH


def _require_sqlite_backup():
    if os.environ.get('REVIX_DATABASE_BACKEND') == 'postgresql':
        raise RuntimeError('Backup SQLite indisponível no modo PostgreSQL; configure backup e restauração do Supabase.')

DEFAULT_DIR = Path(DB_PATH).resolve().parents[2] / 'bg-backups-seguros'
BACKUP_DIR = Path(os.environ.get('BG_BACKUP_DIR', str(DEFAULT_DIR))).expanduser().resolve()
SOURCES = {'acessos': Path(AUTH_DB_PATH), 'oficina': Path(DB_PATH)}


def backup_now():
    _require_sqlite_backup()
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


def list_backups():
    _require_sqlite_backup()
    if not BACKUP_DIR.exists():
        return []
    return [{'arquivo':p.name,'tamanho':p.stat().st_size,'modificado_utc':datetime.fromtimestamp(p.stat().st_mtime,timezone.utc).isoformat()} for p in sorted(BACKUP_DIR.glob('bg-*.sqlite3'),reverse=True)[:100]]
