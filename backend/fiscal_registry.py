"""Armazenamento fiscal separado das colunas da OS, no SQLite existente.
Não emite NFS-e, não guarda certificado ou senhas.

Toda função pública de dado exige ``tenant_id``: as tabelas fiscais têm chave
por tenant (PK de ``nfse_prestador_config`` e PK composta de
``nfse_documento_os``), então um tenant nunca vê configuração/documentos de
outro. SQL cru é sempre acompanhado de ``WHERE tenant_id = ?``.
"""
import re
import sqlite3
from contextlib import closing, contextmanager

from config import DB_PATH


def _tenant(tenant_id):
    """Fail-closed: nenhuma consulta fiscal sem um tenant de oficina válido."""
    if not isinstance(tenant_id, int) or isinstance(tenant_id, bool) or tenant_id <= 0:
        raise PermissionError('Tenant inválido para dados fiscais.')
    return tenant_id


@contextmanager
def _database():
    with closing(sqlite3.connect(DB_PATH, timeout=15)) as db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS nfse_prestador_config (
            tenant_id INTEGER PRIMARY KEY, cnpj TEXT NOT NULL DEFAULT '',
            inscricao_municipal TEXT NOT NULL DEFAULT '', codigo_servico TEXT NOT NULL DEFAULT '140101')""")
        db.execute("""CREATE TABLE IF NOT EXISTS nfse_documento_os (
            tenant_id INTEGER NOT NULL, numero_os TEXT NOT NULL, documento TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (tenant_id, numero_os))""")
        with db:
            yield db


def digits(value):
    return re.sub(r'\D', '', str(value or ''))


def valid_cpf(v):
    if len(v) != 11 or len(set(v)) == 1:
        return False
    for length in (9, 10):
        check = (sum(int(v[i]) * (length + 1 - i) for i in range(length)) * 10) % 11
        if check == 10:
            check = 0
        if check != int(v[length]):
            return False
    return True


def valid_cnpj(v):
    if len(v) != 14 or len(set(v)) == 1:
        return False
    for length, weights in [(12, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]),
                            (13, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])]:
        rem = sum(int(x) * w for x, w in zip(v[:length], weights)) % 11
        check = 0 if rem < 2 else 11 - rem
        if check != int(v[length]):
            return False
    return True


def validate_document(value, optional=True):
    v = digits(value)
    if optional and not v:
        return ''
    if not (valid_cpf(v) or valid_cnpj(v)):
        raise ValueError('Informe um CPF ou CNPJ válido, incluindo os dígitos verificadores.')
    return v


def get_document(tenant_id, numero):
    tid = _tenant(tenant_id)
    with _database() as db:
        row = db.execute('SELECT documento FROM nfse_documento_os '
                         'WHERE tenant_id=? AND numero_os=?',
                         (tid, str(numero))).fetchone()
        return row['documento'] if row else ''


def set_document(tenant_id, numero, value):
    tid = _tenant(tenant_id)
    doc = validate_document(value)
    with _database() as db:
        db.execute('INSERT INTO nfse_documento_os(tenant_id,numero_os,documento) VALUES (?,?,?) '
                   'ON CONFLICT(tenant_id,numero_os) DO UPDATE SET documento=excluded.documento',
                   (tid, str(numero), doc))
    return doc


def get_config(tenant_id):
    tid = _tenant(tenant_id)
    with _database() as db:
        row = db.execute('SELECT cnpj,inscricao_municipal,codigo_servico '
                         'FROM nfse_prestador_config WHERE tenant_id=?',
                         (tid,)).fetchone()
        return dict(row) if row else {'cnpj': '', 'inscricao_municipal': '', 'codigo_servico': '140101'}


def save_config(tenant_id, cnpj, inscricao_municipal, codigo_servico):
    tid = _tenant(tenant_id)
    cnpj = digits(cnpj)
    if not valid_cnpj(cnpj):
        raise ValueError('O CNPJ do prestador é inválido.')
    inscricao_municipal = str(inscricao_municipal or '').strip()
    codigo_servico = digits(codigo_servico)
    if len(inscricao_municipal) > 30 or len(codigo_servico) != 6:
        raise ValueError('Verifique a inscrição municipal e o código nacional de serviço (6 dígitos).')
    with _database() as db:
        db.execute('INSERT INTO nfse_prestador_config(tenant_id,cnpj,inscricao_municipal,codigo_servico) '
                   'VALUES (?,?,?,?) ON CONFLICT(tenant_id) DO UPDATE SET cnpj=excluded.cnpj, '
                   'inscricao_municipal=excluded.inscricao_municipal,codigo_servico=excluded.codigo_servico',
                   (tid, cnpj, inscricao_municipal, codigo_servico))
    return get_config(tid)
