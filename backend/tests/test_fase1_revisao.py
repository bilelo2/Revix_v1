"""Regressões da revisão da Fase 1 (must_change, bootstrap, fail-closed, agenda)."""
import importlib
import os
import sqlite3
import subprocess
import sys
import sysconfig
import tempfile
import unittest
import uuid
from contextlib import closing
from pathlib import Path
from unittest import mock

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / 'legacy'))
if 'BG_DATA_DIR' not in os.environ:
    os.environ['BG_DATA_DIR'] = tempfile.mkdtemp(prefix='bg-t4-revisao-')

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

import config  # noqa: E402
import main  # noqa: E402
from database.models import OrdemServicoModel, engine  # noqa: E402
from security.store import Store  # noqa: E402
from tenancy import new_tenant_row, platform_session  # noqa: E402


class RevisaoFase1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app)
        if not cls.client.get('/api/health').json()['initialized']:
            resposta = cls.client.post('/api/setup', json={
                'tenant': {'slug': 'revix', 'nome': 'Revix'},
                'admin': {'username': 'admin', 'name': 'Admin',
                          'password': 'AdminSenhaComplexa123!'}})
            assert resposta.status_code == 200, resposta.text
        if not main.store.plataforma_configurada():
            main.store.criar_admin_plataforma('plataforma', 'Plataforma',
                                              'plataforma@example.com', 'PlatSenha123!')
        token = main.store.platform_login('plataforma', 'PlatSenha123!')
        cls.ph = {'Authorization': 'Bearer ' + token}
        token_a = cls.client.post('/api/auth/login', json={
            'tenant': 'revix', 'username': 'admin',
            'password': 'AdminSenhaComplexa123!'}).json()['token']
        cls.ha = {'Authorization': 'Bearer ' + token_a}

    # -- bloqueante -------------------------------------------------------
    def test_must_change_bloqueia_dominio_mas_nao_me_nem_troca_de_senha(self):
        marca = uuid.uuid4().hex[:10]
        slug = 'temporaria-' + marca
        criado = self.client.post('/api/platform/tenants', headers=self.ph, json={
            'nome': 'Temporaria ' + marca, 'slug': slug,
            'admin': {'username': 'dono.' + marca, 'nome': 'Dono',
                      'email': '%s@example.com' % marca, 'password': 'SenhaDono123!'}})
        self.assertEqual(criado.status_code, 200, criado.text)
        admin = self.client.post('/api/auth/login', json={
            'tenant': slug, 'username': 'dono.' + marca,
            'password': 'SenhaDono123!'}).json()['token']
        ha = {'Authorization': 'Bearer ' + admin}
        usuario = 'provisorio.' + marca
        self.assertEqual(self.client.post('/api/users', headers=ha, json={
            'username': usuario, 'name': 'Provisorio', 'role': 'administrador',
            'password': 'Temporaria123!', 'email': '%s@example.com' % marca}).status_code, 200)

        provisoria = self.client.post('/api/auth/login', json={
            'tenant': slug, 'username': usuario, 'password': 'Temporaria123!'})
        self.assertEqual(provisoria.status_code, 200, provisoria.text)
        self.assertTrue(provisoria.json()['user']['must_change'])
        h = {'Authorization': 'Bearer ' + provisoria.json()['token']}

        self.assertEqual(self.client.get('/api/auth/me', headers=h).status_code, 200)
        for caminho in ('/api/orders', '/api/finance/summary', '/api/finance/agenda',
                        '/api/finance/agenda/alerts', '/api/admin/nfse/settings',
                        '/api/admin/backups', '/api/mechanics', '/api/vehicles/status'):
            with self.subTest(caminho=caminho):
                self.assertIn(self.client.get(caminho, headers=h).status_code, (401, 403))

        troca = self.client.post('/api/auth/password', headers=h, json={
            'old_password': 'Temporaria123!', 'new_password': 'Definitiva123!'})
        self.assertEqual(troca.status_code, 200, troca.text)
        novo = self.client.post('/api/auth/login', json={
            'tenant': slug, 'username': usuario, 'password': 'Definitiva123!'})
        self.assertEqual(novo.status_code, 200, novo.text)
        self.assertEqual(self.client.get('/api/orders',
                                         headers={'Authorization': 'Bearer ' + novo.json()['token']}).status_code, 200)

    # -- alto 1 ----------------------------------------------------------
    def test_constantes_de_branding_e_imports_legacy(self):
        for nome in ('OFICINA_NOME', 'OFICINA_ENDERECO', 'OFICINA_TELEFONE', 'LOGO_PATH'):
            self.assertTrue(hasattr(config, nome), nome)
        with mock.patch.dict(sys.modules, {'streamlit': mock.MagicMock()}):
            ui = importlib.import_module('security.ui')
        pdf = importlib.import_module('utils.pdf_generator')
        self.assertEqual(ui.OFICINA_NOME, config.OFICINA_NOME)
        self.assertEqual(pdf.OFICINA_NOME, config.OFICINA_NOME)
        self.assertEqual(str(ui.LOGO_PATH), str(config.LOGO_PATH))

    # -- alto 2 ----------------------------------------------------------
    def test_bootstrap_plataforma_one_shot(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            store_teste = Store(str(Path(tmp) / 'usuarios.db'))
            corpo = {'token': 'segredo-instalacao', 'username': 'root.plataforma',
                     'nome': 'Root', 'email': 'root@example.com',
                     'password': 'RootSenha123!'}
            with mock.patch.object(main, 'store', store_teste):
                with mock.patch.dict(os.environ, {}, clear=True):
                    self.assertEqual(self.client.post('/api/platform/bootstrap', json=corpo).status_code, 403)
                with mock.patch.dict(os.environ, {'BG_PLATFORM_BOOTSTRAP_TOKEN': 'segredo-instalacao'}):
                    self.assertEqual(self.client.post('/api/platform/bootstrap',
                                                      json={**corpo, 'token': 'errado'}).status_code, 403)
                    self.assertEqual(self.client.post('/api/platform/bootstrap', json=corpo).status_code, 200)
                    self.assertEqual(self.client.post('/api/platform/bootstrap', json=corpo).status_code, 409)
            self.assertTrue(store_teste.plataforma_configurada())
            with closing(sqlite3.connect(store_teste.path)) as db:
                self.assertEqual(db.execute(
                    "SELECT COUNT(*) FROM audit WHERE action='admin_plataforma_criado'").fetchone()[0], 1)

    # -- médio 4 ---------------------------------------------------------
    def test_modulo_platform_e_o_da_stdlib_em_subprocesso_limpo(self):
        self.assertFalse((BACKEND / 'platform.py').exists())
        codigo = ('import os, sysconfig, platform; '
                  'print(os.path.abspath(platform.__file__)); '
                  'print(os.path.abspath(os.path.join(sysconfig.get_path("stdlib"), "platform.py")))')
        resultado = subprocess.run([sys.executable, '-c', codigo], cwd=str(BACKEND),
                                   capture_output=True, text=True, timeout=30)
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        obtido, esperado = resultado.stdout.strip().splitlines()[:2]
        self.assertEqual(obtido, esperado)

    # -- médio 5 e 8 -----------------------------------------------------
    def test_fail_closed_new_tenant_row_e_queries(self):
        with self.assertRaises(PermissionError):
            new_tenant_row(OrdemServicoModel, numero='00099', cliente_nome='Sem tenant')
        sessao = Session(bind=engine)
        try:
            with self.assertRaises(PermissionError):
                sessao.query(OrdemServicoModel).all()
        finally:
            sessao.close()
        for sql in ('SELECT * FROM ordens_servico',
                    'SELECT 1 FROM users',
                    'SELECT * FROM sessions WHERE user_id=1',
                    'SELECT * FROM audit',
                    'SELECT * FROM password_recovery'):
            with self.subTest(sql=sql), self.assertRaises(PermissionError):
                with platform_session() as db:
                    db.execute(text(sql)).all()
        with platform_session() as db:
            self.assertEqual(db.execute(text('SELECT COUNT(*) FROM tenants')).scalar() >= 1, True)
            self.assertEqual(db.execute(text('SELECT 1')).scalar(), 1)

    # -- médio 7 ---------------------------------------------------------
    def test_rota_agenda_alerts_nao_quebra(self):
        criado = self.client.post('/api/finance/agenda', headers=self.ha, json={
            'descricao': 'Conta teste revisão', 'favorecido': 'Fornecedor',
            'categoria': 'Outros', 'valor': 10, 'vencimento': '2026-12-05',
            'codigo_barras': '', 'observacoes': ''})
        self.assertEqual(criado.status_code, 200, criado.text)
        resposta = self.client.get('/api/finance/agenda/alerts', headers=self.ha)
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertIn('dias_para_vencer', resposta.json()['contas'][0])


if __name__ == '__main__':
    unittest.main()
