"""Armazenamento fiscal separado das colunas da OS, no SQLite existente.
Não emite NFS-e, não guarda certificado ou senhas.
"""
import re
import sqlite3
from contextlib import contextmanager
from config import DB_PATH
from legacy.pg_compat import db_connection, is_postgres

@contextmanager
def database():
    with db_connection(DB_PATH) as db:
        if not is_postgres():
            db.execute("""CREATE TABLE IF NOT EXISTS nfse_prestador_config (
                id INTEGER PRIMARY KEY CHECK(id=1), cnpj TEXT NOT NULL DEFAULT '',
                inscricao_municipal TEXT NOT NULL DEFAULT '', codigo_servico TEXT NOT NULL DEFAULT '140101')""")
            db.execute("""CREATE TABLE IF NOT EXISTS nfse_documento_os (
                numero_os TEXT PRIMARY KEY, documento TEXT NOT NULL DEFAULT '')""")
        yield db


def digits(value):
    return re.sub(r'\D','', str(value or ''))

def valid_cpf(v):
    if len(v)!=11 or len(set(v))==1:return False
    for length in (9,10):
        check=(sum(int(v[i])*(length+1-i) for i in range(length))*10)%11
        if check==10:check=0
        if check!=int(v[length]):return False
    return True

def valid_cnpj(v):
    if len(v)!=14 or len(set(v))==1:return False
    for length,weights in [(12,[5,4,3,2,9,8,7,6,5,4,3,2]),(13,[6,5,4,3,2,9,8,7,6,5,4,3,2])]:
        rem=sum(int(x)*w for x,w in zip(v[:length],weights))%11
        check=0 if rem<2 else 11-rem
        if check!=int(v[length]):return False
    return True

def validate_document(value,optional=True):
    v=digits(value)
    if optional and not v:return ''
    if not (valid_cpf(v) or valid_cnpj(v)):
        raise ValueError('Informe um CPF ou CNPJ válido, incluindo os dígitos verificadores.')
    return v

def get_document(numero):
    with database() as db:
        row=db.execute('SELECT documento FROM nfse_documento_os WHERE numero_os=?',(str(numero),)).fetchone()
        return row['documento'] if row else ''

def set_document(numero, value):
    doc=validate_document(value)
    with database() as db:
        db.execute('INSERT INTO nfse_documento_os(numero_os,documento) VALUES (?,?) ON CONFLICT(numero_os) DO UPDATE SET documento=excluded.documento',(str(numero),doc))
    return doc

def get_config():
    with database() as db:
        r=db.execute('SELECT cnpj,inscricao_municipal,codigo_servico FROM nfse_prestador_config WHERE id=1').fetchone()
        return dict(r) if r else {'cnpj':'','inscricao_municipal':'','codigo_servico':'140101'}

def save_config(cnpj, inscricao_municipal, codigo_servico):
    cnpj=digits(cnpj)
    if not valid_cnpj(cnpj):raise ValueError('O CNPJ do prestador é inválido.')
    inscricao_municipal=str(inscricao_municipal or '').strip()
    codigo_servico=digits(codigo_servico)
    if len(inscricao_municipal)>30 or len(codigo_servico)!=6:
        raise ValueError('Verifique a inscrição municipal e o código nacional de serviço (6 dígitos).')
    with database() as db:
        db.execute('INSERT INTO nfse_prestador_config(id,cnpj,inscricao_municipal,codigo_servico) VALUES (1,?,?,?) ON CONFLICT(id) DO UPDATE SET cnpj=excluded.cnpj, inscricao_municipal=excluded.inscricao_municipal,codigo_servico=excluded.codigo_servico',(cnpj,inscricao_municipal,codigo_servico))
    return get_config()
