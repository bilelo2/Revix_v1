# -*- coding: utf-8 -*-
"""Financeiro: exclusão de movimentação de caixa."""
import unittest

from _fase3_common import cliente, garantir_base, criar_oficina, criar_usuario


class ExcluirMovimentacao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        cls.ph = garantir_base(cls.c)
        cls.a = criar_oficina(cls.c, cls.ph, 'fin-a')
        cls.b = criar_oficina(cls.c, cls.ph, 'fin-b')

    def _lancar(self, tipo='SAÍDA', cat='Outros Custos', valor=100):
        r = self.c.post('/api/finance/entries', headers=self.a['headers'], json={
            'tipo': tipo, 'categoria': cat, 'descricao': 'teste', 'valor': valor, 'data': '2026-12-01'})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()['id']

    def _saldo(self):
        return self.c.get('/api/finance/summary', headers=self.a['headers']).json()['summary']['saldo_caixa']

    def test_exclui_some_das_listas_e_das_somas(self):
        antes = self._saldo()
        eid = self._lancar(valor=250.5)
        self.assertAlmostEqual(self._saldo(), antes - 250.5)
        r = self.c.delete('/api/finance/entries/%s' % eid, headers=self.a['headers'])
        self.assertEqual(r.status_code, 200, r.text)
        ids = [e['id'] for e in self.c.get('/api/finance/entries', headers=self.a['headers']).json()]
        self.assertNotIn(eid, ids)
        self.assertAlmostEqual(self._saldo(), antes)
        eventos = self.c.get('/api/audit/events', headers=self.a['headers'])
        self.assertEqual(eventos.status_code, 200, eventos.text)
        self.assertIn('caixa_excluido', eventos.text)

    def test_repetir_e_inexistente_dao_404(self):
        eid = self._lancar()
        self.assertEqual(self.c.delete('/api/finance/entries/%s' % eid, headers=self.a['headers']).status_code, 200)
        self.assertEqual(self.c.delete('/api/finance/entries/%s' % eid, headers=self.a['headers']).status_code, 404)
        self.assertEqual(self.c.delete('/api/finance/entries/999999', headers=self.a['headers']).status_code, 404)

    def test_papeis_e_oficinas(self):
        eid = self._lancar()
        for papel in ('atendimento', 'mecanico'):
            h = criar_usuario(self.c, self.a, papel, papel[:3])['headers']
            self.assertEqual(self.c.delete('/api/finance/entries/%s' % eid, headers=h).status_code, 403)
        self.assertEqual(self.c.delete('/api/finance/entries/%s' % eid, headers=self.b['headers']).status_code, 404)
        fin = criar_usuario(self.c, self.a, 'financeiro', 'fin')['headers']
        self.assertEqual(self.c.delete('/api/finance/entries/%s' % eid, headers=fin).status_code, 200)


if __name__ == '__main__':
    unittest.main()
