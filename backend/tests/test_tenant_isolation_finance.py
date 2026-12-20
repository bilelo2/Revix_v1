# -*- coding: utf-8 -*-
"""Fase 2/T4: caixa, recebimentos, resumo, agenda, fiscal e auditoria isolados.

Duas oficinas (A e B) no mesmo banco de teste, sempre via token da sessão.
Nenhum dado real é tocado: usa o BG_DATA_DIR de tempdir já fixado pelos testes.
"""
import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
if 'BG_DATA_DIR' not in os.environ:
    os.environ['BG_DATA_DIR'] = tempfile.mkdtemp(prefix='bg-t4-finance-')

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402

CNPJ_A = '12345678000195'
CNPJ_B = '11444777000161'
SENHA = 'SenhaIsolamento123!'
CHAVE_PIX = 'pix-igual-nas-duas-oficinas'


class TenantIsolationFinanceTests(unittest.TestCase):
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
        r = cls.client.post('/api/platform/login', json={
            'username': 'plataforma', 'password': 'PlatSenha123!'})
        assert r.status_code == 200, r.text
        cls.ph = {'Authorization': 'Bearer ' + r.json()['token']}
        cls.ha = cls._criar_oficina('Oficina Isolation A')
        cls.hb = cls._criar_oficina('Oficina Isolation B')

    @classmethod
    def _criar_oficina(cls, nome):
        marca = uuid.uuid4().hex[:10]
        resposta = cls.client.post('/api/platform/tenants', headers=cls.ph, json={
            'nome': nome + ' ' + marca, 'slug': 'iso-' + marca,
            'admin': {'username': 'admin.' + marca, 'nome': 'Admin ' + marca,
                      'email': '%s@example.com' % marca, 'password': SENHA}})
        assert resposta.status_code == 200, resposta.text
        dados = resposta.json()
        login = cls.client.post('/api/auth/login', json={
            'tenant': dados['slug'], 'username': 'admin.' + marca, 'password': SENHA})
        assert login.status_code == 200, login.text
        return {'Authorization': 'Bearer ' + login.json()['token']}

    def _os_aprovada(self, headers, cliente, valor=100):
        criada = self.client.post('/api/orders', headers=headers, json={
            'cliente_nome': cliente, 'status': 'APROVADO',
            'servicos_lista': [{'descricao': 'Serviço', 'qtd': 1, 'valor_unitario': valor}]})
        self.assertEqual(criada.status_code, 200, criada.text)
        return criada.json()['numero']

    def test_caixa_recebimentos_resumo_e_agenda_isolados(self):
        c = self.client
        self.assertEqual(c.post('/api/finance/entries', headers=self.ha, json={
            'tipo': 'ENTRADA', 'categoria': 'Serviço Avulso', 'descricao': 'Receita A',
            'valor': 50, 'data': '20/11/2026'}).status_code, 200)
        self.assertEqual(c.get('/api/finance/entries', headers=self.hb).json(), [])
        self.assertIn('Receita A', [e['descricao'] for e in c.get(
            '/api/finance/entries', headers=self.ha).json()])

        # Números iguais podem ocorrer entre oficinas: a identidade é (tenant, número).
        numero_a = self._os_aprovada(self.ha, 'Cliente A', valor=500)
        numero_b = self._os_aprovada(self.hb, 'Cliente B', valor=100)
        pagamento_a = {'numero_os': numero_a, 'valor': 10, 'data': '20/11/2026',
                       'metodo': 'PIX', 'chave': CHAVE_PIX}
        pagamento_b = {**pagamento_a, 'numero_os': numero_b}
        # Chave idêntica é aceita nas duas oficinas (UNIQUE é por tenant).
        self.assertEqual(c.post('/api/finance/payments', headers=self.ha, json=pagamento_a).status_code, 200)
        self.assertEqual(c.post('/api/finance/payments', headers=self.hb, json=pagamento_b).status_code, 200)
        self.assertEqual([p['numero_os'] for p in c.get(
            '/api/finance/payments', headers=self.ha).json()], [numero_a])
        self.assertEqual([p['numero_os'] for p in c.get(
            '/api/finance/payments', headers=self.hb).json()], [numero_b])

        resumo_a = c.get('/api/finance/summary', headers=self.ha).json()['summary']
        resumo_b = c.get('/api/finance/summary', headers=self.hb).json()['summary']
        self.assertEqual(resumo_a['recebido_os'], 10)
        # B recebeu 10 na própria OS, mas nada da OS/entrada de A.
        self.assertEqual(resumo_b['recebido_os'], 10)
        self.assertEqual(resumo_b['outras_entradas'], 0)
        # A tem OS de 500 e B de 100 (além das OS criadas por outros testes):
        # o saldo a receber de A nunca é copiado para B.
        self.assertGreater(resumo_a['a_receber'], resumo_b['a_receber'])
        pedidos_b = c.get('/api/orders', headers=self.hb).json()['items']
        self.assertTrue(all(p['cliente_nome'] != 'Cliente A' for p in pedidos_b))
        self.assertTrue(any(p['cliente_nome'] == 'Cliente B' for p in pedidos_b))

        conta = {'descricao': 'Conta A', 'favorecido': 'Fornecedor', 'categoria': 'Outros',
                 'valor': 10, 'vencimento': '2026-12-01', 'codigo_barras': '', 'observacoes': ''}
        self.assertEqual(c.post('/api/finance/agenda', headers=self.ha, json=conta).status_code, 200)
        self.assertEqual(c.get('/api/finance/agenda', headers=self.hb).json(), [])
        self.assertEqual(c.get('/api/finance/agenda/alerts', headers=self.hb).json()['contas'], [])
        agendadas = c.get('/api/finance/agenda', headers=self.ha).json()
        self.assertEqual(agendadas[0]['descricao'], 'Conta A')
        self.assertIn('dias_para_vencer', agendadas[0])

    def test_config_fiscal_e_simuladores_nao_devolvem_cnpj_de_outra_oficina(self):
        c = self.client
        self.assertEqual(c.put('/api/admin/nfse/settings', headers=self.ha, json={
            'cnpj': CNPJ_A, 'inscricao_municipal': '111', 'codigo_servico': '140101'}).status_code, 200)
        self.assertEqual(c.get('/api/admin/nfse/settings', headers=self.hb).json()['cnpj'], '')
        self.assertEqual(c.get('/api/admin/nfse/settings', headers=self.ha).json()['cnpj'], CNPJ_A)
        # Configura B com o próprio CNPJ; o simulador deve usar este, não o de A.
        self.assertEqual(c.put('/api/admin/nfse/settings', headers=self.hb, json={
            'cnpj': CNPJ_B, 'inscricao_municipal': '222', 'codigo_servico': '140101'}).status_code, 200)

        numero_a = self._os_aprovada(self.ha, 'Cliente Fiscal A')
        # B não tem a OS de A: svc.obter_os recusa com 403 (ou 404 se o número
        # ainda não existir na oficina B). Em nenhum caso há dado de A.
        self.assertIn(c.get('/api/finance/nfse/from-order/' + numero_a,
                            headers=self.hb).status_code, (403, 404))
        rascunho = {'numero_os': numero_a, 'cnpj_prestador': CNPJ_B,
                    'documento_tomador': '12345678901', 'codigo_servico': '140101',
                    'descricao_servico': 'Serviço B', 'valor_servico': 10}
        self.assertIn(c.post('/api/admin/nfse/pre-xml', headers=self.hb,
                             json=rascunho).status_code, (403, 404))
        self.assertIn(c.post('/api/admin/nfse/readiness', headers=self.hb,
                             json=rascunho).status_code, (403, 404))
        respostas = [
            c.post('/api/finance/nfse/preview', headers=self.hb, json=rascunho),
            c.post('/api/finance/tax-estimate', headers=self.hb, json={
                'base_servicos': 100, 'base_pecas': 0,
                'aliquota_servicos': 5, 'aliquota_pecas': 0}),
            c.get('/api/finance/nfse/from-order/' + numero_a, headers=self.hb),
            c.get('/api/admin/nfse/settings', headers=self.hb),
        ]
        for resposta in respostas:
            with self.subTest(url=resposta.request.url):
                self.assertNotIn(CNPJ_A, resposta.text)
        # Mesmo enviando o CNPJ de A como parâmetro, o simulador não o devolve.
        # OS inexistente na oficina B: 404 (nunca ecoa dado de A).
        self.assertEqual(c.post('/api/finance/nfse/preview', headers=self.hb,
                                json={**rascunho, 'numero_os': '99999'}).status_code, 404)
        numero_b = self._os_aprovada(self.hb, 'Cliente Fiscal B')
        eco = c.post('/api/finance/nfse/preview', headers=self.hb,
                     json={**rascunho, 'numero_os': numero_b, 'cnpj_prestador': CNPJ_A})
        self.assertEqual(eco.status_code, 200, eco.text)
        self.assertNotIn(CNPJ_A, eco.text)
        self.assertIn(CNPJ_B, eco.text)
        pedidos_b = c.get('/api/orders', headers=self.hb).json()['items']
        self.assertTrue(all(r['cliente_nome'] != 'Cliente Fiscal A' for r in pedidos_b))
        self.assertIn(c.get('/api/orders/' + numero_a, headers=self.hb).status_code, (403, 404))

    def test_auditoria_isolada_e_backup_global_bloqueado_para_oficina(self):
        c = self.client
        # Números de OS se repetem entre oficinas; para diferenciar os eventos,
        # A recebe duas OS e B apenas uma (a última de A é única).
        primeira_a = self._os_aprovada(self.ha, 'Cliente Auditoria A')
        numero_a = self._os_aprovada(self.ha, 'Cliente Auditoria A2')
        numero_b = self._os_aprovada(self.hb, 'Cliente Auditoria B')
        self.assertGreater(int(numero_a), int(numero_b))
        self.assertGreater(int(numero_a), int(primeira_a))
        eventos_b = c.get('/api/audit/events', headers=self.hb).json()
        eventos_a = c.get('/api/audit/events', headers=self.ha).json()
        self.assertNotIn(numero_a, [e['alvo'] for e in eventos_b])
        self.assertIn(numero_b, [e['alvo'] for e in eventos_b])
        self.assertIn(numero_a, [e['alvo'] for e in eventos_a])

        acesso_a = c.get('/api/audit/access', headers=self.ha)
        acesso_b = c.get('/api/audit/access', headers=self.hb)
        self.assertEqual(acesso_a.status_code, 200, acesso_a.text)
        self.assertEqual(acesso_b.status_code, 200, acesso_b.text)
        nome_a = c.get('/api/auth/me', headers=self.ha).json()['username']
        nome_b = c.get('/api/auth/me', headers=self.hb).json()['username']
        responsaveis_a = [x['responsavel'] for x in acesso_a.json()]
        responsaveis_b = [x['responsavel'] for x in acesso_b.json()]
        self.assertIn(nome_a, responsaveis_a)
        self.assertNotIn(nome_b, responsaveis_a)
        self.assertIn(nome_b, responsaveis_b)
        self.assertNotIn(nome_a, responsaveis_b)
        # /api/audit/access exige a permissão 'backup'.
        financeiro = 'fin.' + uuid.uuid4().hex[:8]
        self.assertEqual(c.post('/api/users', headers=self.hb, json={
            'username': financeiro, 'name': 'Financeiro', 'role': 'financeiro',
            'password': SENHA}).status_code, 200)
        login = c.post('/api/auth/login', json={
            'tenant': c.get('/api/auth/me', headers=self.hb).json()['tenant_slug'],
            'username': financeiro, 'password': SENHA})
        self.assertEqual(login.status_code, 200, login.text)
        self.assertEqual(c.get('/api/audit/access', headers={
            'Authorization': 'Bearer ' + login.json()['token']}).status_code, 403)

        for metodo in (c.get, c.post):
            with self.subTest(metodo=metodo.__name__):
                resposta = metodo('/api/admin/backups', headers=self.ha)
                self.assertEqual(resposta.status_code, 403, resposta.text)
                self.assertIn('plataforma', resposta.json()['detail'])
        self.assertEqual(c.get('/api/admin/backups', headers=self.ph).status_code, 200)

    def test_login_plataforma_me_e_cors_patch(self):
        c = self.client
        resposta = c.post('/api/platform/login', json={
            'username': 'plataforma', 'password': 'PlatSenha123!'})
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertTrue(resposta.json()['user']['is_platform'])
        self.assertIsNone(resposta.json()['user']['tenant_id'])
        h = {'Authorization': 'Bearer ' + resposta.json()['token']}
        eu = c.get('/api/auth/me', headers=h)
        self.assertEqual(eu.status_code, 200, eu.text)
        self.assertTrue(eu.json()['is_platform'])
        self.assertIsNone(eu.json()['tenant_id'])
        for caminho in ('/api/orders', '/api/finance/summary', '/api/finance/entries',
                        '/api/finance/agenda', '/api/mechanics', '/api/audit/events',
                        '/api/admin/nfse/settings'):
            with self.subTest(caminho=caminho):
                self.assertEqual(c.get(caminho, headers=h).status_code, 403)
        for metodo, caminho, kwargs in (
            (c.post, '/api/orders', {'json': {'cliente_nome': 'Bloqueado'}}),
            (c.put, '/api/orders/00001', {'json': {'cliente_nome': 'Bloqueado',
                                                  'status': 'APROVADO'}}),
            (c.delete, '/api/orders/00001', {}),
        ):
            with self.subTest(metodo=metodo.__name__, caminho=caminho):
                resposta = metodo(caminho, headers=h, **kwargs)
                self.assertEqual(resposta.status_code, 403, resposta.text)
        # PATCH de plataforma autentica (422: slug imutável) e não altera dados.
        self.assertEqual(c.patch('/api/platform/tenants/1', headers=h,
                                 json={'slug': 'nao-mudo'}).status_code, 422)
        # Mensagem genérica idêntica à do login de oficina.
        invalida = c.post('/api/platform/login', json={
            'username': 'plataforma', 'password': 'senha-errada'})
        self.assertEqual(invalida.status_code, 401)
        comum = c.post('/api/auth/login', json={
            'tenant': 'revix', 'username': 'admin', 'password': 'senha-errada'})
        self.assertEqual(comum.status_code, 401)
        self.assertEqual(invalida.json()['detail'], comum.json()['detail'])
        self.assertEqual(c.get('/api/auth/me', headers=self.ha).status_code, 200)

        preflight = c.options('/api/platform/tenants/1', headers={
            'Origin': 'http://localhost:5173',
            'Access-Control-Request-Method': 'PATCH',
            'Access-Control-Request-Headers': 'Authorization, Content-Type'})
        self.assertEqual(preflight.status_code, 200, preflight.text)
        self.assertIn('PATCH', preflight.headers['access-control-allow-methods'])
        permitidos = preflight.headers['access-control-allow-headers']
        self.assertIn('Authorization', permitidos)
        self.assertIn('Content-Type', permitidos)


if __name__ == '__main__':
    unittest.main()
