# -*- coding: utf-8 -*-
"""Resumo por status e atualização parcial: autorização, escopo e versão."""
import unittest
from _fase3_common import cliente, garantir_base, criar_oficina, criar_os, criar_usuario


class OperacionalV2Tests(unittest.TestCase):
    def setUp(self):
        self.c = cliente()
        ph = garantir_base(self.c)
        self.a = criar_oficina(self.c, ph, 'ops-a')
        self.b = criar_oficina(self.c, ph, 'ops-b')
        self.mec = criar_usuario(self.c, self.a, 'mecanico')
        self.os = criar_os(self.c, self.a, 'Cliente A', status='APROVADO',
                           diagnostico='Preservar diagnóstico',
                           pecas_lista=[{'descricao': 'Filtro', 'qtd': 1, 'valor_unitario': 45}])
        criar_os(self.c, self.a, 'Não atribuída', status='ORÇAMENTO')
        criar_os(self.c, self.b, 'Outra oficina', status='PRONTO')
        mec_id = self.c.get('/api/auth/me', headers=self.mec['headers']).json()['id']
        r = self.c.put('/api/orders/%s/assign' % self.os['numero'],
                       headers=self.a['headers'],
                       json={'responsavel_id': mec_id, 'versao': self.os['versao']})
        self.assertEqual(r.status_code, 200, r.text)

    def test_summary_integral_e_escopo(self):
        for u, total in ((self.a, 2), (self.b, 1), (self.mec, 1)):
            r = self.c.get('/api/orders/summary', headers=u['headers'])
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json()['total'], total)
            self.assertEqual(sum(r.json()['counts'].values()), total)
        r = self.c.get('/api/orders/summary', headers=self.mec['headers']).json()
        self.assertEqual(r['counts']['APROVADO'], 1)
        self.assertEqual(r['counts']['ORÇAMENTO'], 0)

    def test_status_preserva_campos_e_rejeita_versao_antiga(self):
        numero = self.os['numero']
        path = '/api/orders/' + numero
        before = self.c.get(path, headers=self.a['headers']).json()
        body = {'status': 'EM EXECUÇÃO', 'versao': before['versao']}
        r = self.c.patch(path + '/status', headers=self.mec['headers'], json=body)
        self.assertEqual(r.status_code, 403, r.text)
        r = self.c.patch(path + '/status', headers=self.a['headers'], json=body)
        self.assertEqual(r.status_code, 200, r.text)
        after = self.c.get(path, headers=self.a['headers']).json()
        self.assertEqual(after['status'], 'EM EXECUÇÃO')
        self.assertEqual(after['versao'], before['versao'] + 1)
        for field in ('diagnostico', 'pecas_lista', 'total', 'cliente_nome', 'responsavel_id', 'fotos'):
            self.assertEqual(after[field], before[field])
        r = self.c.patch(path + '/status', headers=self.a['headers'], json=body)
        self.assertIn(r.status_code, (409, 422), r.text)
        r = self.c.patch('/api/orders/999999/status', headers=self.b['headers'], json=body)
        self.assertIn(r.status_code, (403, 404), r.text)
        r = self.c.patch(path + '/status', headers=self.a['headers'],
                         json={'status': 'INEXISTENTE', 'versao': after['versao']})
        self.assertEqual(r.status_code, 422, r.text)
