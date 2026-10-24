"""Backups locais consistentes de cada SQLite; restaurar com o servidor desligado."""
from pathlib import Path
from datetime import datetime, timezone
import json
import sqlite3
import tempfile
import zipfile
from config import DATA_DIR, DB_PATH, AUTH_DB_PATH, IMG_DIR
from security.access import authorize


def create_backup(token=None):
    authorize('backup', token)
    target_dir=Path(DATA_DIR)/'backups'
    target_dir.mkdir(exist_ok=True)
    now=datetime.now(timezone.utc)
    output=target_dir/f"BG_Backup_{now:%Y%m%dT%H%M%S%f}.zip"
    temporary=output.with_suffix('.tmp')
    with tempfile.TemporaryDirectory() as directory:
        staged=[]
        for source in [Path(DB_PATH),Path(AUTH_DB_PATH)]:
            if source.exists():
                destination=Path(directory)/source.name
                with sqlite3.connect(source) as src, sqlite3.connect(destination) as dst:
                    src.backup(dst)
                    if dst.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
                        raise ValueError('Não foi possível validar o backup do banco.')
                staged.append(destination)
        with zipfile.ZipFile(temporary,'w',zipfile.ZIP_DEFLATED) as archive:
            for file in staged:
                archive.write(file,file.name)
            for file in Path(IMG_DIR).glob('*'):
                if file.is_file() and not file.is_symlink():
                    archive.write(file,'imagens_os/'+file.name)
            archive.writestr('manifest.json',json.dumps({'created_utc':now.isoformat(),'format':1}))
        with zipfile.ZipFile(temporary) as archive:
            if archive.testzip():
                raise ValueError('O arquivo de backup falhou na verificação.')
        temporary.replace(output)
    return output


def ensure_daily_backup(token=None):
    """Creates at most one daily automatic backup when an administrator accesses the app."""
    authorize('backup', token)
    day=datetime.now(timezone.utc).strftime('%Y%m%d')
    existing=list((Path(DATA_DIR)/'backups').glob(f'BG_Backup_{day}T*.zip'))
    if not existing:
        return create_backup(token)
    return None
