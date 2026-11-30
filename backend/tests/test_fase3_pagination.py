# -*- coding: utf-8 -*-
"""Fase 3 (revisão): GET /api/orders SEMPRE devolve envelope paginado."""
import unittest
import uuid

from _fase3_common import cliente, criar_oficina, criar_os, garantir_base


class PaginacaoFase3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        cls.ph = garantir_base(cls.c)
        cls.a = criar_oficina(cls.c, cls.ph, 'pag-a')
        cls.b = criar_oficina(cls.c, cls.ph, 'pag-b')
        cls.marca = uuid.uuid4().hex[:10]
        cls.criadas = []
        for indice in range(7):
            cls.criadas.append(criar_os(
                cls.c, cls.a, 'Pag A %s-%d' % (cls.marca, indice),
                status='APROVADO' if indice % 2 == 0 else 'ORÇAMENTO'))
        cls.especial = criar_os(cls.c, cls.a, 'Unico %s' % cls.marca,
                                status='PRONTO')
        cls.b_marca = uuid.uuid4().hex[:10]
        criar_os(cls.c, cls.b, 'Pag B %s' % cls.b_marca)

    def _todos(self, oficina):
        return self.c.get('/api/orders', headers=oficina['headers']).json()

    def test_limit_offset_total_e_isolamento(self):
        c = self.c
        resposta = c.get('/api/orders?limit=5&offset=0', headers=self.a['headers'])
        self.assertEqual(resposta.status_code, 200, resposta.text)
        corpo = resposta.json()
        self.assertEqual(set(corpo), {'items', 'total', 'limit', 'offset'})
        self.assertEqual(corpo['limit'], 5)
        self.assertEqual(corpo['offset'], 0)
        self.assertLessEqual(len(corpo['items']), 5)
        total_esperado = len(self._todos(self.a)['items'])
        self.assertEqual(corpo['total'], total_esperado)
        nomes_a = {os_['cliente_nome'] for os_ in self._todos(self.a)['items']}
        self.assertTrue(all(os_['cliente_nome'] in nomes_a for os_ in corpo['items']))
        self.assertFalse(any('Pag B' in os_['cliente_nome'] for os_ in corpo['items']))

        segunda = c.get('/api/orders?limit=5&offset=5', headers=self.a['headers']).json()
        self.assertEqual(len(segunda['items']), total_esperado - 5)
        self.assertEqual(segunda['total'], total_esperado)

        b = c.get('/api/orders?limit=50&offset=0', headers=self.b['headers']).json()
        self.assertFalse(any(self.marca in (os_['cliente_nome'] or '')
                             for os_ in b['items']))
        self.assertTrue(all(os_['cliente_nome'].startswith('Pag B')
                            for os_ in b['items']))

    def test_filtros_por_texto_e_status(self):
        c = self.c
        por_q = c.get('/api/orders?q=Unico%%20%s&limit=50&offset=0' % self.marca,
                      headers=self.a['headers']).json()
        self.assertEqual(por_q['total'], 1)
        self.assertEqual(por_q['items'][0]['numero'], self.especial['numero'])

        por_status = c.get('/api/orders?status=PRONTO&limit=200&offset=0',
                           headers=self.a['headers']).json()
        self.assertEqual(por_status['total'], 1)
        self.assertEqual(por_status['items'][0]['numero'], self.especial['numero'])

        combinado = c.get('/api/orders?status=APROVADO&q=Pag%20A&limit=3&offset=0',
                          headers=self.a['headers']).json()
        self.assertEqual(combinado['total'], 4)
        self.assertEqual(len(combinado['items']), 3)

    def test_parametros_vazios_sao_nao_informados(self):
        resposta = self.c.get('/api/orders?limit=&offset=&q=&status=',
                              headers=self.a['headers'])
        self.assertEqual(resposta.status_code, 200, resposta.text)
        corpo = resposta.json()
        self.assertEqual(set(corpo), {'items', 'total', 'limit', 'offset'})
        self.assertEqual(corpo['limit'], 50)
        self.assertEqual(corpo['offset'], 0)
        self.assertEqual(corpo['total'], len(self._todos(self.a)['items']))
        self.assertEqual(len(self._todos(self.a)['items']), len(corpo['items']))

    def test_limit_offset_e_status_invalidos(self):
        c = self.c
        for consulta in ('?limit=0', '?limit=201', '?offset=-1',
                         '?limit=abc', '?status=INEXISTENTE', '?q=' + 'x' * 201):
            with self.subTest(consulta=consulta[:40]):
                self.assertEqual(
                    c.get('/api/orders' + consulta, headers=self.a['headers']).status_code,
                    422)

    def test_q_malicioso_e_literal(self):
        c = self.c
        for termo in ("%27%3B+DROP+TABLE+ordens_servico", "' OR 1=1 --", '%_'):
            with self.subTest(termo=termo):
                resposta = c.get('/api/orders?q=' + termo, headers=self.a['headers'])
                self.assertEqual(resposta.status_code, 200, resposta.text)
                self.assertEqual(resposta.json()['items'], [])

    def test_rota_legada_explicita(self):
        legado = self.c.get('/api/orders/legacy/list', headers=self.a['headers'])
        self.assertEqual(legado.status_code, 200, legado.text)
        self.assertIsInstance(legado.json(), list)
        self.assertEqual(len(legado.json()), len(self._todos(self.a)['items']))


if __name__ == '__main__':
    unittest.main()
