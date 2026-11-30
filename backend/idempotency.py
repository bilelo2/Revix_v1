# -*- coding: utf-8 -*-
"""Idempotência de escritas HTTP (Fase 3/T4, revisão ALTO 2).

A chave ``Idempotency-Key`` é escopada ao tenant, ao endpoint (incluindo a
query string) e ao usuário. Estados da reserva:

* ``in_progress`` — primeira requisição está executando a operação;
* ``done`` — snapshot da resposta original gravado (replay exato).

Uma segunda requisição com a mesma chave/payload **nunca apaga a reserva da
primeira**: ela aguarda (com timeout de lease) e faz replay do snapshot.
Somente uma reserva expirada é retomada. `registrar()` e `descartar()` são
condicionais ao selo (`criado_em`) da reserva obtida por `verificar()`.
"""
import hashlib
import hmac
import json
import os
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

from fastapi import HTTPException

from config import AUTH_DB_PATH

CHAVE_RE = re.compile(r'^[A-Za-z0-9._:-]{1,200}$')
# Lease da reserva: tempo máximo que uma execução normal deve levar. Ajustável
# por ambiente para testes/carga.
LEASE_SECONDS = float(os.getenv('BG_IDEMPOTENCY_LEASE_SECONDS', '10'))
_POLL_SECONDS = 0.05
# Ordem importa: /orders/{numero}/work precisa ser testado antes do PUT genérico.
_ENDPOINTES = (
    ('POST', re.compile(r'^/api/orders/?$')),
    ('PUT', re.compile(r'^/api/orders/[^/]+/work/?$')),
    ('PUT', re.compile(r'^/api/orders/[^/]+/?$')),
    ('POST', re.compile(r'^/api/finance/payments/?$')),
)


def eh_idempotente(metodo, caminho):
    """True apenas para os quatro endpoints de escrita do contrato Fase 3."""
    return any(metodo == m and padrao.fullmatch(caminho) for m, padrao in _ENDPOINTES)


def validar_chave(valor):
    if not isinstance(valor, str) or not CHAVE_RE.fullmatch(valor):
        raise ValueError('Idempotency-Key inválida: use de 1 a 200 caracteres '
                         '(letras, números, ., _, :, -).')
    return valor


def hash_payload(corpo, contexto=b''):
    """Hash do corpo bruto + alvo (path/query), ambos recebidos pelo servidor."""
    return hashlib.sha256((corpo or b'') + b'\n' + (contexto or b'')).hexdigest()


@contextmanager
def _connect():
    Path(AUTH_DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(AUTH_DB_PATH, timeout=20)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA busy_timeout=20000')
        db.execute('''CREATE TABLE IF NOT EXISTS idempotency_keys (
            tenant_id INTEGER NOT NULL,
            chave TEXT NOT NULL,
            user_id INTEGER NOT NULL,
            endpoint TEXT NOT NULL,
            request_hash TEXT NOT NULL,
            response_snapshot TEXT,
            criado_em REAL NOT NULL,
            estado TEXT NOT NULL DEFAULT 'in_progress',
            PRIMARY KEY (tenant_id, chave))''')
        colunas = {r[1] for r in db.execute('PRAGMA table_info(idempotency_keys)')}
        if 'estado' not in colunas:
            # Banco criado antes da revisão: linhas antigas já têm snapshot.
            db.execute('ALTER TABLE idempotency_keys '
                       "ADD COLUMN estado TEXT NOT NULL DEFAULT 'done'")
        with db:
            yield db


def verificar(tenant_id, chave, user_id, endpoint, request_hash):
    """Reserva a chave. Devolve ``(snapshot, selo)``; snapshot None => executar.

    ``selo`` é o ``criado_em`` da reserva e deve ser passado a
    ``registrar()``/``descartar()`` para tornar a escrita condicional.
    """
    if not isinstance(tenant_id, int) or isinstance(tenant_id, bool) or tenant_id <= 0:
        raise PermissionError('Tenant inválido para idempotência.')
    deadline = time.monotonic() + LEASE_SECONDS
    while True:
        aguardar = False
        with _connect() as db:
            db.execute('BEGIN IMMEDIATE')
            atual = db.execute(
                'SELECT user_id,endpoint,request_hash,response_snapshot,criado_em,estado '
                'FROM idempotency_keys WHERE tenant_id=? AND chave=?',
                (tenant_id, chave)).fetchone()
            if atual is None:
                selo = time.time()
                db.execute('''INSERT INTO idempotency_keys
                    (tenant_id,chave,user_id,endpoint,request_hash,response_snapshot,
                     criado_em,estado) VALUES (?,?,?,?,?,NULL,?,'in_progress')''',
                           (tenant_id, chave, int(user_id), endpoint, request_hash, selo))
                return None, selo
            if atual['endpoint'] != endpoint or atual['user_id'] != user_id \
                    or not hmac.compare_digest(atual['request_hash'], request_hash):
                raise HTTPException(status_code=409,
                                    detail='Idempotency-Key já utilizada com outro payload ou operação.')
            if atual['response_snapshot']:
                return json.loads(atual['response_snapshot']), atual['criado_em']
            idade = time.time() - float(atual['criado_em'] or 0)
            if idade < LEASE_SECONDS and time.monotonic() < deadline:
                aguardar = True  # primeira requisição ainda está executando
            else:
                # BAIXO 5: nunca retomar uma reserva expirada — pode haver uma
                # execução órfã em outro worker. 425 orienta novo retry/chave.
                raise HTTPException(
                    status_code=425,
                    detail='Operação com esta chave ainda em andamento ou reserva '
                           'expirada sem resposta. Tente novamente mais tarde.')
        if aguardar:
            time.sleep(_POLL_SECONDS)


def registrar(tenant_id, chave, status_code, corpo, selo):
    """Grava o snapshot original apenas se a reserva ainda for a nossa."""
    snapshot = json.dumps({'status': int(status_code), 'body': corpo}, ensure_ascii=False)
    with _connect() as db:
        db.execute('''UPDATE idempotency_keys
            SET response_snapshot=?,estado='done'
            WHERE tenant_id=? AND chave=? AND response_snapshot IS NULL AND criado_em=?''',
                   (snapshot, tenant_id, chave, selo))


def descartar(tenant_id, chave, selo):
    """Libera a chave após erro, somente se a reserva ainda for a nossa."""
    with _connect() as db:
        db.execute('DELETE FROM idempotency_keys '
                   'WHERE tenant_id=? AND chave=? AND response_snapshot IS NULL AND criado_em=?',
                   (tenant_id, chave, selo))
