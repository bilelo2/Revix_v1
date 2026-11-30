"""Provisionamento F1.5: tenant B isolado de A e admin da plataforma sem domínio."""
import os
import sqlite3
import sys
from contextlib import closing
import tempfile
import unittest
import uuid
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
if 'BG_DATA_DIR' not in os.environ:
    os.environ['BG_DATA_DIR'] = tempfile.mkdtemp(prefix='bg-t4-platform-')

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
import config  # noqa: E402


CNPJ_A = '12345678000195'
SENHA = 'SenhaProv123!'


class PlatformProvisioningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app)
        if not cls.client.get('/api/health').json()['initialized']:
            resposta = cls.client.post('/api/setup', json={
                'tenant': {'slug': 'revix', 'nome': 'Revix'},
                'admin': {'username': 'admin', 'name': 'Admin', 'password': 'AdminSenhaComplexa123!'}})
            assert resposta.status_code == 200, resposta.text
        if not main.store.plataforma_configurada():
            main.store.criar_admin_plataforma('plataforma', 'Plataforma',
                                              'plataforma@example.com', 'PlatSenha123!')
        token = main.store.platform_login('plataforma', 'PlatSenha123!')
        cls.ph = {'Authorization': 'Bearer ' + token}
        cls.token_a = cls.client.post('/api/auth/login', json={
            'tenant': 'revix', 'username': 'admin',
            'password': 'AdminSenhaComplexa123!'}).json()['token']
        cls.ha = {'Authorization': 'Bearer ' + cls.token_a}

    def _criar(self, nome=None, slug=None, usuario=None):
        marca = uuid.uuid4().hex[:10]
        usuario = usuario or 'admin.' + marca
        resposta = self.client.post('/api/platform/tenants', headers=self.ph, json={
            'nome': nome or ('Oficina ' + marca),
            **({'slug': slug} if slug is not None else {}),
            'admin': {'username': usuario, 'nome': 'Admin ' + marca,
                      'email': '%s@example.com' % marca, 'password': SENHA}})
        return resposta

    def _login(self, slug, usuario, senha=SENHA):
        resposta = self.client.post('/api/auth/login', json={
            'tenant': slug, 'username': usuario, 'password': senha})
        self.assertEqual(resposta.status_code, 200, resposta.text)
        return {'Authorization': 'Bearer ' + resposta.json()['token']}

    def test_novo_tenant_nao_altera_a_e_começa_vazio(self):
        # A tem configuração fiscal e ao menos uma OS.
        self.assertEqual(self.client.put('/api/admin/nfse/settings', headers=self.ha, json={
            'cnpj': CNPJ_A, 'inscricao_municipal': '123', 'codigo_servico': '140101'}).status_code, 200)
        os_a = self.client.post('/api/orders', headers=self.ha, json={
            'cliente_nome': 'Cliente A', 'status': 'ORÇAMENTO'})
        self.assertEqual(os_a.status_code, 200, os_a.text)
        numero_a = os_a.json()['numero']
        numeros_antes = [r['numero'] for r in self.client.get('/api/orders', headers=self.ha).json()['items']]

        resposta = self._criar()
        self.assertEqual(resposta.status_code, 200, resposta.text)
        b = resposta.json()
        # O username gerado em _criar é recuperado do banco apenas para o login.
        with closing(sqlite3.connect(config.AUTH_DB_PATH)) as db:
            usuario_b = db.execute('SELECT username FROM users WHERE tenant_id=?',
                                   (b['id'],)).fetchone()[0]
        hb = self._login(b['slug'], usuario_b)

        self.assertEqual(self.client.get('/api/orders', headers=hb).json()['items'], [])
        self.assertEqual(self.client.get('/api/orders/next-number', headers=hb).json()['numero'], '00001')
        criada = self.client.post('/api/orders', headers=hb, json={
            'cliente_nome': 'Cliente B', 'status': 'ORÇAMENTO'})
        self.assertEqual(criada.status_code, 200, criada.text)
        self.assertEqual(criada.json()['numero'], '00001')
        self.assertEqual(self.client.get('/api/finance/entries', headers=hb).json(), [])
        self.assertEqual(self.client.get('/api/finance/agenda', headers=hb).json(), [])
        self.assertEqual(self.client.get('/api/admin/nfse/settings', headers=hb).json()['cnpj'], '')
        self.assertEqual(self.client.get('/api/admin/nfse/settings', headers=self.ha).json()['cnpj'],
                         '12345678000195')
        numeros_a = [r['numero'] for r in self.client.get('/api/orders', headers=self.ha).json()['items']]
        self.assertEqual(numeros_a, numeros_antes)
        self.assertIn(numero_a, numeros_a)
        self.assertEqual(self.client.get('/api/auth/me', headers=self.ha).json()['tenant_slug'], 'revix')

    def test_colisao_de_slug_e_slugs_invalidos(self):
        primeira = self._criar(nome='Colisao Slug ' + uuid.uuid4().hex[:8])
        self.assertEqual(primeira.status_code, 200, primeira.text)
        base = primeira.json()['slug']
        segunda = self._criar(nome=primeira.json()['nome'])
        self.assertEqual(segunda.status_code, 200, segunda.text)
        self.assertEqual(segunda.json()['slug'], base + '-2')
        terceira = self._criar(nome=primeira.json()['nome'])
        self.assertEqual(terceira.status_code, 200, terceira.text)
        self.assertEqual(terceira.json()['slug'], base + '-3')

        for invalido in ('api', 'admin', 'www', 'v', 'health', 'AB', 'a', '../oficina',
                         'oficina/../x', 'oficina\\x', 'oficina_x', 'inválido'):
            with self.subTest(slug=invalido):
                resposta = self._criar(slug=invalido)
                self.assertEqual(resposta.status_code, 422, resposta.text)

    def test_admin_plataforma_sem_acesso_a_dominio(self):
        for caminho in ('/api/orders', '/api/finance/summary', '/api/finance/entries',
                        '/api/finance/payments', '/api/finance/agenda', '/api/mechanics',
                        '/api/users', '/api/audit/events'):
            with self.subTest(caminho=caminho):
                self.assertEqual(self.client.get(caminho, headers=self.ph).status_code, 403)

    def test_get_platform_tenants_so_metadados(self):
        lista = self.client.get('/api/platform/tenants', headers=self.ph)
        self.assertEqual(lista.status_code, 200, lista.text)
        permitido = {'id', 'slug', 'nome', 'ativo', 'criado_em'}
        for tenant in lista.json():
            self.assertTrue(set(tenant).issubset(permitido), tenant)

    def test_desativar_tenant_invalida_sessoes_sem_afetar_a(self):
        criado = self._criar()
        self.assertEqual(criado.status_code, 200, criado.text)
        b = criado.json()
        with closing(sqlite3.connect(config.AUTH_DB_PATH)) as db:
            usuario_b = db.execute('SELECT username FROM users WHERE tenant_id=?',
                                   (b['id'],)).fetchone()[0]
        hb = self._login(b['slug'], usuario_b)
        self.assertEqual(self.client.get('/api/orders', headers=hb).status_code, 200)

        patch = self.client.patch('/api/platform/tenants/%d' % b['id'],
                                  headers=self.ph, json={'ativo': False})
        self.assertEqual(patch.status_code, 200, patch.text)
        self.assertFalse(patch.json()['ativo'])
        # Sessões apagadas: token de B deixa de autenticar (401), A segue ativo.
        self.assertIn(self.client.get('/api/orders', headers=hb).status_code, (401, 403))
        self.assertEqual(self.client.get('/api/orders', headers=self.ha).status_code, 200)
        self.assertEqual(self.client.patch('/api/platform/tenants/%d' % b['id'],
                                           headers=self.ph, json={'slug': 'outro'}).status_code, 422)
        self.assertEqual(self.client.patch('/api/platform/tenants/%d' % b['id'],
                                           headers=self.ph, json={'slug': None}).status_code, 422)

    def test_evento_tenant_criado_sem_dados_de_dominio(self):
        criado = self._criar()
        self.assertEqual(criado.status_code, 200, criado.text)
        tid = criado.json()['id']
        with closing(sqlite3.connect(config.AUTH_DB_PATH)) as db:
            linha = db.execute("SELECT action,target,detail FROM audit WHERE action='tenant_criado' "
                               'AND target=? ORDER BY id DESC LIMIT 1', (tid,)).fetchone()
        self.assertIsNotNone(linha)
        self.assertEqual(linha[0], 'tenant_criado')
        self.assertEqual(linha[1], tid)
        self.assertNotIn('cliente', linha[2].lower())
        self.assertNotIn('numero_os', linha[2])


if __name__ == '__main__':
    unittest.main()
