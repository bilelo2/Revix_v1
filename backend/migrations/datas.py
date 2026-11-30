# -*- coding: utf-8 -*-
"""003_datas_iso: normaliza colunas ``data`` de dd/mm/aaaa para yyyy-MM-dd.

Aplicada uma única vez por banco (marcador em ``bg_migrations`` de oficina.db).
Faz backup prévio dos dois bancos, converte apenas as três tabelas de domínio
que guardam datas (OS, caixa e recebimentos), compara contagens antes/depois e
valida que **todas** as linhas ficaram em ISO. Agenda já era ISO e não muda.

Revisão BAIXO 10: uma data inválida não derruba mais o startup. As linhas
problemáticas são registradas em ``bg_datas_quarentena`` (tabela separada,
commit isolado), a migração não aplica alterações parciais e o marcador fica
**não aplicado** para nova tentativa após a correção dos dados.
"""
import json
import logging
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from migrations.inicial import _columns, _exists, _counts, backup_antes, SHOP_TABLES

LOG = logging.getLogger(__name__)
MIGRATION_ID = '003_datas_iso'
TABELAS_DATA = ('ordens_servico', 'livro_caixa', 'bg_recebimentos')
ISO_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
BR_RE = re.compile(r'^\d{2}/\d{2}/\d{4}$')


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


def para_iso(valor):
    """Converte dd/mm/aaaa para ISO. ISO válido passa; vazio vira None."""
    if valor is None:
        return None
    texto = str(valor).strip()
    if not texto:
        return None
    if ISO_RE.fullmatch(texto):
        datetime.strptime(texto, '%Y-%m-%d')  # calendaridade
        return texto
    if BR_RE.fullmatch(texto):
        return datetime.strptime(texto, '%d/%m/%Y').strftime('%Y-%m-%d')
    raise ValueError('Data inválida (%r). Ajuste o registro antes de migrar.' % texto)


def _estado_backups(db_path):
    """Backups da primeira tentativa (evita duplicá-los a cada startup)."""
    with _connect(db_path) as db:
        if not _exists(db, 'bg_migrations_estado'):
            return []
        linha = db.execute('SELECT backups FROM bg_migrations_estado WHERE id=?',
                           (MIGRATION_ID,)).fetchone()
    return json.loads(linha['backups']) if linha else []


def _quarentena(db_path, invalidos, backups):
    """Commit isolado: sobrevive ao rollback e reaproveita os backups."""
    with _connect(db_path) as db:
        db.execute('''CREATE TABLE IF NOT EXISTS bg_datas_quarentena (
            tabela TEXT NOT NULL, rowid INTEGER NOT NULL, valor TEXT,
            detectado_em TEXT NOT NULL, PRIMARY KEY (tabela, rowid))''')
        db.execute('''CREATE TABLE IF NOT EXISTS bg_migrations_estado (
            id TEXT PRIMARY KEY, backups TEXT NOT NULL, detectado_em TEXT NOT NULL)''')
        for tabela, rid, valor in invalidos:
            db.execute('INSERT OR REPLACE INTO bg_datas_quarentena'
                       '(tabela,rowid,valor,detectado_em) VALUES (?,?,?,?)',
                       (tabela, rid, str(valor), datetime.now(timezone.utc).isoformat()))
        db.execute('INSERT OR REPLACE INTO bg_migrations_estado'
                   '(id,backups,detectado_em) VALUES (?,?,?)',
                   (MIGRATION_ID, json.dumps(backups), datetime.now(timezone.utc).isoformat()))
    LOG.warning('Migração 003 não aplicada: %d data(s) inválida(s) em %s; '
                'detalhes em bg_datas_quarentena.', len(invalidos), db_path)


def migrate_datas(auth_path, db_path):
    """Normaliza as datas em oficina.db. Seguro para bancos já migrados."""
    vazio = {'aplicado': False, 'backups': [], 'convertidas': {}, 'invalidos': []}
    if not Path(db_path).is_file():
        return vazio
    with _connect(db_path) as db:
        if not _exists(db, 'ordens_servico') or _migrated(db):
            return vazio
    backups = _estado_backups(db_path)
    if not backups:
        backups = backup_antes(auth_path, db_path, MIGRATION_ID)
    with _connect(db_path) as db:
        tabelas = [t for t in TABELAS_DATA
                   if _exists(db, t) and 'data' in _columns(db, t)]
        antes = _counts(db, SHOP_TABLES)
        convertidas = {}
        invalidos = []
        for tabela in tabelas:
            pendentes = []
            for linha in db.execute('SELECT rowid AS rid,data FROM %s' % tabela).fetchall():
                try:
                    novo = para_iso(linha['data'])
                except ValueError as exc:
                    invalidos.append((tabela, linha['rid'], linha['data']))
                    LOG.warning('003: %s.rowid=%s: %s', tabela, linha['rid'], exc)
                    continue
                if novo != linha['data']:
                    pendentes.append((novo, linha['rid']))
            convertidas[tabela] = pendentes
        if invalidos:
            # Nenhuma alteração de domínio é gravada e o marcador não é aplicado.
            # A quarentena é escrita fora desta conexão (ver abaixo).
            resultado = {'aplicado': False, 'backups': backups, 'convertidas': {},
                         'invalidos': invalidos, 'quarentena': len(invalidos)}
        else:
            for tabela, pendentes in convertidas.items():
                for valor, rid in pendentes:
                    db.execute('UPDATE %s SET data=? WHERE rowid=?' % tabela, (valor, rid))
            if _counts(db, SHOP_TABLES) != antes:
                raise RuntimeError('Contagens alteradas pela migração 003.')
            for tabela in tabelas:
                suspeitas = db.execute(
                    'SELECT data FROM %s WHERE data IS NOT NULL AND TRIM(data)<>""'
                    % tabela).fetchall()
                for linha in suspeitas:
                    # Já validadas no planejamento; se algo mudou, aborta (rollback).
                    para_iso(linha['data'])
                    if not ISO_RE.fullmatch(str(linha['data'])):
                        raise RuntimeError('Data não ISO em %s: %r' % (tabela, linha['data']))
            if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise RuntimeError('integrity_check falhou após a migração 003.')
            _mark(db)
            if _exists(db, 'bg_migrations_estado'):
                db.execute('DELETE FROM bg_migrations_estado WHERE id=?', (MIGRATION_ID,))
            resultado = {'aplicado': True, 'backups': backups,
                         'convertidas': {t: len(v) for t, v in convertidas.items()},
                         'invalidos': []}
    if invalidos:
        _quarentena(db_path, invalidos, backups)
    return resultado
