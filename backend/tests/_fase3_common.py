# -*- coding: utf-8 -*-
"""Auxiliares dos testes da Fase 3 (não é descoberto como teste pelo unittest)."""
import os
import sys
import tempfile
import uuid
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / 'legacy'))
# Nunca apontar para legacy/dados: todos os testes usam tempdir.
if 'BG_DATA_DIR' not in os.environ:
    os.environ['BG_DATA_DIR'] = tempfile.mkdtemp(prefix='bg-t4-fase3-')

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402

SENHA_ADMIN = 'SenhaFase3_123!'
SENHA_TEMP = 'Temporaria123!'
SENHA_FINAL = 'Definitiva123!'


def cliente():
    return TestClient(main.app)


def garantir_base(c):
    """Setup one-shot + admin da plataforma; devolve headers da plataforma."""
    if not c.get('/api/health').json()['initialized']:
        resposta = c.post('/api/setup', json={
            'tenant': {'slug': 'revix', 'nome': 'Revix'},
            'admin': {'username': 'admin', 'name': 'Admin',
                      'password': 'AdminSenhaComplexa123!'}})
        assert resposta.status_code == 200, resposta.text
    if not main.store.plataforma_configurada():
        main.store.criar_admin_plataforma('plataforma', 'Plataforma',
                                          'plataforma@example.com', 'PlatSenha123!')
    token = main.store.platform_login('plataforma', 'PlatSenha123!')
    return {'Authorization': 'Bearer ' + token}


def criar_oficina(c, ph, rotulo='of'):
    marca = uuid.uuid4().hex[:10]
    slug = 'f3-%s-%s' % (rotulo, marca)
    usuario = 'admin.' + marca
    resposta = c.post('/api/platform/tenants', headers=ph, json={
        'nome': 'Fase 3 ' + marca, 'slug': slug,
        'admin': {'username': usuario, 'nome': 'Admin ' + marca,
                  'email': '%s@example.com' % marca, 'password': SENHA_ADMIN}})
    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    return finalizar_login(c, slug, usuario, SENHA_ADMIN, {
        'id': int(dados['id']), 'slug': slug, 'usuario': usuario})


def finalizar_login(c, slug, usuario, senha, dados):
    resposta = c.post('/api/auth/login', json={
        'tenant': slug, 'username': usuario, 'password': senha})
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    dados.update({'token': corpo['token'], 'refresh': corpo['refresh_token'],
                  'headers': {'Authorization': 'Bearer ' + corpo['token']}})
    return dados


def criar_usuario(c, oficina, role, rotulo='user'):
    """Cria usuário ativo (sem must_change) e devolve credenciais completas."""
    marca = uuid.uuid4().hex[:10]
    usuario = '%s.%s' % (rotulo, marca)
    criado = c.post('/api/users', headers=oficina['headers'], json={
        'username': usuario, 'name': 'Usuario ' + marca, 'role': role,
        'password': SENHA_TEMP, 'email': '%s@example.com' % marca})
    assert criado.status_code == 200, criado.text
    provisoria = finalizar_login(c, oficina['slug'], usuario, SENHA_TEMP, {})
    troca = c.post('/api/auth/password', headers=provisoria['headers'], json={
        'old_password': SENHA_TEMP, 'new_password': SENHA_FINAL})
    assert troca.status_code == 200, troca.text
    return finalizar_login(c, oficina['slug'], usuario, SENHA_FINAL,
                           {'id': usuario, 'username': usuario, 'role': role})


def criar_os(c, oficina, cliente_nome=None, status='APROVADO', **extras):
    corpo = {'cliente_nome': cliente_nome or ('Cliente ' + uuid.uuid4().hex[:8]),
             'status': status}
    corpo.update(extras)
    resposta = c.post('/api/orders', headers=oficina['headers'], json=corpo)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()
