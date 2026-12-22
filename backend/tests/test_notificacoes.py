# -*- coding: utf-8 -*-
"""Avisos: O.S. nova, mudança de status e contas a vencer."""
import unittest
from datetime import date, timedelta

from _fase3_common import cliente, garantir_base, criar_oficina, criar_usuario, criar_os


class Notificacoes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        ph = garantir_base(cls.c)
        cls.a = criar_oficina(cls.c, ph, 'ntf-a')
        cls.b = criar_oficina(cls.c, ph, 'ntf-b')
        cls.mec = criar_usuario(cls.c, cls.a, 'mecanico', 'ntf')['headers']
        cls.fin = criar_usuario(cls.c, cls.a, 'financeiro', 'ntf')['headers']
        cls.atd = criar_usuario(cls.c, cls.a, 'atendimento', 'ntf')['headers']

    def lista(self, h):
        r = self.c.get('/api/notificacoes', headers=h)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def titulos(self, h):
        return [i['titulo'] for i in self.lista(h)['itens']]

    def test_os_nova_avisa_os_outros_e_nao_o_autor(self):
        os_ = criar_os(self.c, self.a, 'Cliente Aviso')
        n = os_['numero']
        self.assertIn('Nova O.S. %s' % n, self.titulos(self.mec))
        self.assertIn('Nova O.S. %s' % n, self.titulos(self.atd))
        self.assertNotIn('Nova O.S. %s' % n, self.titulos(self.a['headers']))

    def test_mudanca_de_status_pelo_mecanico_avisa_a_gestao(self):
        os_ = criar_os(self.c, self.a, 'Cliente Status', status='EM EXECUÇÃO')
        r = self.c.put('/api/orders/%s/work' % os_['numero'], headers=self.mec, json={
            'diagnostico': 'ok', 'status': 'PRONTO', 'versao': os_['versao']})
        self.assertEqual(r.status_code, 200, r.text)
        esperado = 'O.S. %s: Em execução → Pronto' % os_['numero']
        self.assertIn(esperado, self.titulos(self.a['headers']))
        self.assertNotIn(esperado, self.titulos(self.mec))

    def test_edicao_sem_trocar_status_nao_avisa(self):
        os_ = criar_os(self.c, self.a, 'Cliente Igual', status='APROVADO')
        corpo = dict(os_, defeito='outro defeito')
        r = self.c.post('/api/orders', headers=self.a['headers'], json=corpo)
        self.assertIn(r.status_code, (200, 201), r.text)
        self.assertFalse([t for t in self.titulos(self.atd) if t.startswith('O.S. %s:' % os_['numero'])])

    def test_marcar_lida_e_todas(self):
        criar_os(self.c, self.a, 'Cliente Lida')
        antes = self.lista(self.mec)
        self.assertGreater(antes['nao_lidas'], 0)
        primeiro = antes['itens'][0]['id']
        self.assertEqual(self.c.post('/api/notificacoes/%d/lida' % primeiro, headers=self.mec).status_code, 200)
        self.assertEqual(self.lista(self.mec)['nao_lidas'], antes['nao_lidas'] - 1)
        self.assertEqual(self.c.post('/api/notificacoes/lidas', headers=self.mec).status_code, 200)
        self.assertEqual(self.lista(self.mec)['nao_lidas'], 0)
        # a leitura é por usuário
        self.assertGreater(self.lista(self.atd)['nao_lidas'], 0)

    def test_vencimentos_so_para_financeiro_sem_repetir(self):
        venc = (date.today() + timedelta(days=2)).isoformat()
        r = self.c.post('/api/finance/agenda', headers=self.a['headers'], json={
            'descricao': 'Aluguel Aviso', 'favorecido': 'X', 'categoria': 'Aluguel', 'valor': 1500.5, 'vencimento': venc})
        self.assertEqual(r.status_code, 200, r.text)
        for _ in range(2):
            self.lista(self.fin)
        tit = [t for t in self.titulos(self.fin) if 'Aluguel Aviso' in t]
        self.assertEqual(tit, ['Conta vence em 2 dias: Aluguel Aviso'])
        self.assertEqual([t for t in self.titulos(self.mec) if 'Aluguel Aviso' in t], [])
        item = next(i for i in self.lista(self.fin)['itens'] if 'Aluguel Aviso' in i['titulo'])
        self.assertIn('R$ 1.500,50', item['texto'])

    def test_conta_paga_ou_distante_nao_avisa_e_oficinas_se_isolam(self):
        longe = (date.today() + timedelta(days=40)).isoformat()
        self.c.post('/api/finance/agenda', headers=self.a['headers'], json={
            'descricao': 'Conta Longe', 'favorecido': 'X', 'categoria': 'Outros', 'valor': 10, 'vencimento': longe})
        self.assertEqual([t for t in self.titulos(self.fin) if 'Conta Longe' in t], [])
        self.assertEqual([t for t in self.titulos(self.b['headers']) if 'Aviso' in t], [])

    def test_exige_login(self):
        self.assertEqual(self.c.get('/api/notificacoes').status_code, 401)


if __name__ == '__main__':
    unittest.main()
