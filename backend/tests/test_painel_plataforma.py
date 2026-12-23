# -*- coding: utf-8 -*-
"""Painel da plataforma: oficinas, admins, assinaturas e suporte."""
import unittest
import uuid
from datetime import date, timedelta

from _fase3_common import cliente, garantir_base, criar_oficina, criar_usuario, SENHA_ADMIN


class PainelPlataforma(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        cls.ph = garantir_base(cls.c)
        cls.a = criar_oficina(cls.c, cls.ph, 'pnl-a')
        cls.b = criar_oficina(cls.c, cls.ph, 'pnl-b')
        cls.mec = criar_usuario(cls.c, cls.a, 'mecanico', 'mec')['headers']

    def P(self, m, url, **kw):
        return getattr(self.c, m)('/api/platform' + url, headers=self.ph, **kw)

    def login(self, oficina, senha=SENHA_ADMIN):
        return self.c.post('/api/auth/login', json={'tenant': oficina['slug'], 'username': oficina['usuario'], 'password': senha})

    def plano(self, preco=199.9):
        r = self.P('post', '/planos', json={'nome': 'Plano ' + uuid.uuid4().hex[:6], 'preco': preco})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()['id']

    # -- oficina ---------------------------------------------------------
    def test_detalhe_mostra_usuarios_e_ultimo_acesso_sem_dados_de_dominio(self):
        d = self.P('get', '/tenants/%d/detalhe' % self.a['id']).json()
        self.assertEqual(d['slug'], self.a['slug'])
        self.assertGreaterEqual(d['usuarios_total'], 2)
        self.assertIsNotNone(d['ultimo_acesso'])
        self.assertEqual([x['username'] for x in d['admins']], [self.a['usuario']])
        self.assertNotIn('ordens', d)

    def test_suspender_bloqueia_login_com_mensagem_e_reativar_libera(self):
        of = criar_oficina(self.c, self.ph, 'pnl-susp')
        self.assertEqual(self.P('post', '/tenants/%d/suspender' % of['id'], json={'motivo': 'Fatura em aberto'}).status_code, 200)
        r = self.login(of)
        self.assertEqual(r.status_code, 403)
        self.assertIn('suspensa', r.json()['detail'])
        self.assertIn('Fatura em aberto', r.json()['detail'])
        self.assertEqual(self.c.get('/api/orders', headers=of['headers']).status_code, 401)  # sessão caiu
        self.P('post', '/tenants/%d/reativar' % of['id'])
        self.assertEqual(self.login(of).status_code, 200)

    def test_redefinir_senha_do_admin_da_oficina(self):
        of = criar_oficina(self.c, self.ph, 'pnl-pw')
        uid = self.P('get', '/tenants/%d/detalhe' % of['id']).json()['admins'][0]['id']
        r = self.P('post', '/tenants/%d/admins/%d/senha' % (of['id'], uid), json={'senha': 'Provisoria#99', 'trocar_senha': True})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertNotEqual(self.login(of).status_code, 200)
        novo = self.login(of, 'Provisoria#99')
        self.assertEqual(novo.status_code, 200)
        self.assertTrue(novo.json()['user']['must_change'])
        # admin de outra oficina não é alcançável por esta rota
        r = self.P('post', '/tenants/%d/admins/%d/senha' % (self.b['id'], uid), json={'senha': 'Provisoria#99'})
        self.assertEqual(r.status_code, 422)

    def test_so_a_plataforma_acessa(self):
        for url in ('/admins', '/planos', '/assinaturas', '/suporte', '/tenants/%d/detalhe' % self.a['id']):
            self.assertEqual(self.c.get('/api/platform' + url, headers=self.a['headers']).status_code, 403, url)
            self.assertIn(self.c.get('/api/platform' + url).status_code, (401, 403), url)

    # -- admins da plataforma ----------------------------------------------
    def test_admins_criar_desativar_e_proteger_o_ultimo(self):
        u = 'adm.' + uuid.uuid4().hex[:8]
        r = self.P('post', '/admins', json={'username': u, 'nome': 'Novo Admin', 'senha': 'SenhaNova#123', 'trocar_senha': False})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.P('post', '/admins', json={'username': u, 'nome': 'X', 'senha': 'SenhaNova#123'}).status_code, 409)
        lista = self.P('get', '/admins').json()
        novo = next(x for x in lista if x['username'] == u)
        self.assertEqual(self.c.post('/api/platform/login', json={'username': u, 'password': 'SenhaNova#123'}).status_code, 200)
        self.assertEqual(self.P('post', '/admins/%d/ativo' % novo['id'], json={'ativo': False}).status_code, 200)
        self.assertNotEqual(self.c.post('/api/platform/login', json={'username': u, 'password': 'SenhaNova#123'}).status_code, 200)
        # redefinir a senha não reativa
        self.P('post', '/admins/%d/senha' % novo['id'], json={'senha': 'OutraSenha#456', 'trocar_senha': False})
        self.assertNotEqual(self.c.post('/api/platform/login', json={'username': u, 'password': 'OutraSenha#456'}).status_code, 200)
        eu = next(x for x in lista if x['username'] == 'plataforma')
        self.assertEqual(self.P('post', '/admins/%d/ativo' % eu['id'], json={'ativo': False}).status_code, 422)

    # -- assinaturas ---------------------------------------------------------
    def test_assinatura_pagamento_avanca_um_mes_e_situacao(self):
        of = criar_oficina(self.c, self.ph, 'pnl-ass')
        pid = self.plano(150)
        hoje = date.today()
        r = self.P('put', '/tenants/%d/assinatura' % of['id'], json={'plano_id': pid, 'proximo_vencimento': (hoje + timedelta(days=3)).isoformat()})
        self.assertEqual(r.status_code, 200, r.text)
        s = self.c.get('/api/assinatura', headers=of['headers']).json()
        self.assertEqual(s['situacao'], 'VENCE_EM_BREVE')
        r = self.P('post', '/tenants/%d/pagamentos' % of['id'], json={'referencia': 'Pix 01'})
        self.assertEqual(r.status_code, 200, r.text)
        s = self.c.get('/api/assinatura', headers=of['headers']).json()
        self.assertGreater(s['dias_para_vencer'], 25)
        self.assertEqual(s['situacao'], 'EM_DIA')
        pag = self.P('get', '/tenants/%d/pagamentos' % of['id']).json()
        self.assertEqual(pag[0]['valor'], 150)
        self.assertEqual(self.P('post', '/tenants/%d/pagamentos' % self.b['id'], json={}).status_code, 422)  # sem assinatura

    def test_atraso_so_bloqueia_quando_ligado_e_depois_da_tolerancia(self):
        of = criar_oficina(self.c, self.ph, 'pnl-atr')
        pid = self.plano()
        atrasada = (date.today() - timedelta(days=10)).isoformat()
        self.P('put', '/tenants/%d/assinatura' % of['id'], json={'plano_id': pid, 'proximo_vencimento': atrasada, 'bloquear_atraso': False})
        self.assertEqual(self.login(of).status_code, 200)
        self.assertEqual(self.c.get('/api/assinatura', headers=of['headers']).json()['situacao'], 'ATRASADA')
        self.P('put', '/tenants/%d/assinatura' % of['id'], json={'plano_id': pid, 'proximo_vencimento': atrasada, 'bloquear_atraso': True, 'dias_tolerancia': 15})
        self.assertEqual(self.login(of).status_code, 200)
        self.P('put', '/tenants/%d/assinatura' % of['id'], json={'plano_id': pid, 'proximo_vencimento': atrasada, 'bloquear_atraso': True, 'dias_tolerancia': 5})
        r = self.login(of)
        self.assertEqual(r.status_code, 403)
        self.assertIn('assinatura em atraso', r.json()['detail'])
        self.P('post', '/tenants/%d/pagamentos' % of['id'], json={})
        self.P('post', '/tenants/%d/pagamentos' % of['id'], json={})
        self.assertEqual(self.login(of).status_code, 200)

    def test_plano_nome_unico_valor_invalido_e_lista(self):
        nome = 'Unico ' + uuid.uuid4().hex[:6]
        self.assertEqual(self.P('post', '/planos', json={'nome': nome, 'preco': 99}).status_code, 200)
        self.assertEqual(self.P('post', '/planos', json={'nome': nome, 'preco': 99}).status_code, 422)
        self.assertEqual(self.P('post', '/planos', json={'nome': 'Zero', 'preco': 0}).status_code, 422)
        self.assertTrue(any(p['nome'] == nome for p in self.P('get', '/planos').json()))
        self.assertTrue(any(x['tenant_id'] == self.a['id'] for x in self.P('get', '/assinaturas').json()))

    # -- suporte ---------------------------------------------------------------
    def test_conversa_de_suporte_ida_e_volta_com_nao_lidas_e_aviso(self):
        r = self.c.post('/api/suporte/conversas', headers=self.a['headers'], json={'assunto': 'Erro no estoque', 'categoria': 'reclamacao', 'texto': 'Não consigo lançar nota.'})
        self.assertEqual(r.status_code, 200, r.text)
        cid = r.json()['id']
        self.assertGreaterEqual(self.P('get', '/suporte/resumo').json()['nao_lidas'], 1)
        self.assertIn(cid, [x['id'] for x in self.P('get', '/suporte', params={'status': 'aberto'}).json()])
        det = self.P('get', '/suporte/%d' % cid).json()
        self.assertEqual(det['mensagens'][0]['texto'], 'Não consigo lançar nota.')
        self.assertFalse(self.P('get', '/suporte/%d' % cid).json()['nao_lida_plataforma'])
        r = self.P('post', '/suporte/%d/mensagens' % cid, json={'texto': 'Vamos verificar agora.'})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertGreaterEqual(self.c.get('/api/suporte/resumo', headers=self.a['headers']).json()['nao_lidas'], 1)
        lida = self.c.get('/api/suporte/conversas/%d' % cid, headers=self.a['headers']).json()
        self.assertEqual([m['autor_tipo'] for m in lida['mensagens']], ['oficina', 'plataforma'])
        avisos = self.c.get('/api/notificacoes', headers=self.a['headers']).json()['itens']
        self.assertTrue(any(i['tipo'] == 'suporte' for i in avisos))
        self.P('post', '/suporte/%d/status' % cid, json={'status': 'resolvido'})
        self.assertEqual(self.c.post('/api/suporte/conversas/%d/mensagens' % cid, headers=self.a['headers'], json={'texto': 'ok'}).status_code, 422)

    def test_suporte_isolado_por_oficina_e_papel(self):
        r = self.c.post('/api/suporte/conversas', headers=self.a['headers'], json={'assunto': 'Só da A', 'categoria': 'duvida', 'texto': 'Oi'})
        cid = r.json()['id']
        self.assertEqual(self.c.get('/api/suporte/conversas/%d' % cid, headers=self.b['headers']).status_code, 404)
        self.assertEqual(self.c.post('/api/suporte/conversas/%d/mensagens' % cid, headers=self.b['headers'], json={'texto': 'intruso'}).status_code, 404)
        self.assertNotIn(cid, [x['id'] for x in self.c.get('/api/suporte/conversas', headers=self.b['headers']).json()])
        self.assertEqual(self.c.get('/api/suporte/conversas', headers=self.mec).status_code, 403)
        self.assertEqual(self.c.post('/api/suporte/conversas', headers=self.a['headers'], json={'assunto': 'x', 'categoria': 'outra', 'texto': 'y'}).status_code, 422)
        self.assertEqual(self.c.post('/api/suporte/conversas', headers=self.a['headers'], json={'assunto': 'x', 'categoria': 'duvida', 'texto': 'a' * 2001}).status_code, 422)


if __name__ == '__main__':
    unittest.main()


class DiagnosticoLogin(unittest.TestCase):
    def test_detalhe_mostra_bloqueio_apos_tentativas_erradas(self):
        c = cliente(); ph = garantir_base(c); of = criar_oficina(c, ph, 'pnl-blq')
        for _ in range(5):
            c.post('/api/auth/login', json={'tenant': of['slug'], 'username': of['usuario'], 'password': 'errada'})
        a = c.get('/api/platform/tenants/%d/detalhe' % of['id'], headers=ph).json()['admins'][0]
        self.assertTrue(a['bloqueado'])
        self.assertEqual(a['recusas'], 5)
        uid = a['id']
        c.post('/api/platform/tenants/%d/admins/%d/senha' % (of['id'], uid), headers=ph, json={'senha': 'NovaSenha#1', 'trocar_senha': False})
        a = c.get('/api/platform/tenants/%d/detalhe' % of['id'], headers=ph).json()['admins'][0]
        self.assertFalse(a['bloqueado'])
        self.assertEqual(c.post('/api/auth/login', json={'tenant': of['slug'], 'username': of['usuario'], 'password': 'NovaSenha#1'}).status_code, 200)
