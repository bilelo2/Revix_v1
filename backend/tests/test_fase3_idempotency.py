# -*- coding: utf-8 -*-
"""Fase 3 (revisão): idempotência, concorrência e escopo por tenant."""
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from fastapi import HTTPException

import idempotency
from _fase3_common import (cliente, criar_oficina, criar_os, criar_usuario,
                           garantir_base)


class IdempotenciaFase3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        cls.ph = garantir_base(cls.c)
        cls.a = criar_oficina(cls.c, cls.ph, 'idem')
        cls.mecanico = criar_usuario(cls.c, cls.a, 'mecanico', 'mec')

    def _chave(self, rotulo):
        return '%s-%s' % (rotulo, uuid.uuid4().hex[:16])

    def test_post_orders_com_mesma_chave_nao_cria_segunda_os(self):
        c, h = self.c, self.a['headers']
        chave = self._chave('os')
        corpo = {'cliente_nome': 'Idem OS ' + chave, 'status': 'ORÇAMENTO',
                 'servicos_lista': [{'descricao': 'Serviço', 'qtd': 1,
                                     'valor_unitario': 50}]}
        antes = len(c.get('/api/orders', headers=h).json()['items'])
        primeira = c.post('/api/orders', headers={**h, 'Idempotency-Key': chave},
                          json=corpo)
        self.assertEqual(primeira.status_code, 200, primeira.text)
        repetida = c.post('/api/orders', headers={**h, 'Idempotency-Key': chave},
                          json=corpo)
        self.assertEqual(repetida.status_code, 200, repetida.text)
        self.assertEqual(repetida.json(), primeira.json())
        self.assertEqual(len(c.get('/api/orders', headers=h).json()['items']), antes + 1)

        conflito = c.post('/api/orders', headers={**h, 'Idempotency-Key': chave},
                          json={**corpo, 'cliente_nome': 'Outro cliente'})
        self.assertEqual(conflito.status_code, 409, conflito.text)
        self.assertEqual(len(c.get('/api/orders', headers=h).json()['items']), antes + 1)

    def test_post_payment_com_mesma_chave_nao_cria_segundo_recebimento(self):
        c, h = self.c, self.a['headers']
        os_ = criar_os(c, self.a, 'Idem Pagamento', status='APROVADO',
                       servicos_lista=[{'descricao': 'Serviço', 'qtd': 1,
                                        'valor_unitario': 100}])
        chave = self._chave('pag')
        corpo = {'numero_os': os_['numero'], 'valor': 10, 'data': '2026-11-20',
                 'metodo': 'PIX', 'chave': 'idem-pix-' + chave}
        antes = len(c.get('/api/finance/payments', headers=h).json())
        primeira = c.post('/api/finance/payments',
                          headers={**h, 'Idempotency-Key': chave}, json=corpo)
        self.assertEqual(primeira.status_code, 200, primeira.text)
        repetida = c.post('/api/finance/payments',
                          headers={**h, 'Idempotency-Key': chave}, json=corpo)
        self.assertEqual(repetida.json(), primeira.json())
        self.assertEqual(len(c.get('/api/finance/payments', headers=h).json()), antes + 1)
        conflito = c.post('/api/finance/payments',
                          headers={**h, 'Idempotency-Key': chave},
                          json={**corpo, 'valor': 20})
        self.assertEqual(conflito.status_code, 409, conflito.text)
        self.assertEqual(len(c.get('/api/finance/payments', headers=h).json()), antes + 1)

    def test_put_order_e_work_com_mesma_chave(self):
        c, h = self.c, self.a['headers']
        os_ = criar_os(c, self.a, 'Idem Work', status='APROVADO')
        numero = os_['numero']
        atual = c.get('/api/orders/' + numero, headers=h).json()
        atual['status'] = 'EM EXECUÇÃO'
        chave_put = self._chave('put')
        primeira = c.put('/api/orders/' + numero,
                         headers={**h, 'Idempotency-Key': chave_put}, json=atual)
        self.assertEqual(primeira.status_code, 200, primeira.text)
        repetida = c.put('/api/orders/' + numero,
                         headers={**h, 'Idempotency-Key': chave_put}, json=atual)
        self.assertEqual(repetida.json(), primeira.json())
        versao = c.get('/api/orders/' + numero, headers=h).json()['versao']
        self.assertEqual(versao, atual['versao'] + 1)

        mecanicos = c.get('/api/mechanics', headers=h).json()
        mecanico_id = next(m['id'] for m in mecanicos
                           if m['name'] == self.mecanico['username'] or
                           m['name'].startswith('Usuario'))
        atribuida = c.put('/api/orders/%s/assign' % numero, headers=h, json={
            'responsavel_id': mecanico_id, 'versao': versao})
        self.assertEqual(atribuida.status_code, 200, atribuida.text)
        versao += 1

        chave_work = self._chave('work')
        corpo = {'diagnostico': 'Idempotente', 'status': 'PRONTO', 'versao': versao}
        hm = self.mecanico['headers']
        primeira = c.put('/api/orders/%s/work' % numero,
                         headers={**hm, 'Idempotency-Key': chave_work}, json=corpo)
        self.assertEqual(primeira.status_code, 200, primeira.text)
        repetida = c.put('/api/orders/%s/work' % numero,
                         headers={**hm, 'Idempotency-Key': chave_work}, json=corpo)
        self.assertEqual(repetida.json(), primeira.json())
        tecnico = c.get('/api/orders/%s/technical' % numero, headers=hm).json()
        self.assertEqual(tecnico['versao'], versao + 1)

    def test_concorrencia_com_mesma_chave_nao_duplica_operacao(self):
        c, h = self.c, self.a['headers']
        chave = self._chave('concorrencia')
        corpo = {'cliente_nome': 'Concorrencia ' + chave, 'status': 'ORÇAMENTO'}
        antes = len(c.get('/api/orders', headers=h).json()['items'])

        def enviar(_):
            return c.post('/api/orders', headers={**h, 'Idempotency-Key': chave},
                          json=corpo)

        with ThreadPoolExecutor(max_workers=2) as pool:
            respostas = list(pool.map(enviar, range(2)))
        self.assertTrue(all(r.status_code == 200 for r in respostas),
                        [r.text for r in respostas])
        self.assertEqual(respostas[0].json(), respostas[1].json())
        self.assertEqual(len(c.get('/api/orders', headers=h).json()['items']), antes + 1)

    def test_reserva_expirada_devolve_425_sem_retomar(self):
        chave = self._chave('expirada')
        endpoint = 'POST /api/orders'
        with mock.patch.object(idempotency, 'LEASE_SECONDS', 0.1):
            idempotency.verificar(self.a['id'], chave, 1, endpoint, 'a' * 64)
            time.sleep(0.2)
            with self.assertRaises(HTTPException) as erro:
                idempotency.verificar(self.a['id'], chave, 1, endpoint, 'a' * 64)
        self.assertEqual(erro.exception.status_code, 425)
        idempotency.descartar(self.a['id'], chave, time.time())

    def test_query_string_entra_no_hash_da_chave(self):
        c, h = self.c, self.a['headers']
        chave = self._chave('query')
        corpo = {'cliente_nome': 'Query ' + chave, 'status': 'ORÇAMENTO'}
        primeira = c.post('/api/orders?origem=portal',
                          headers={**h, 'Idempotency-Key': chave}, json=corpo)
        self.assertEqual(primeira.status_code, 200, primeira.text)
        conflito = c.post('/api/orders?origem=android',
                          headers={**h, 'Idempotency-Key': chave}, json=corpo)
        self.assertEqual(conflito.status_code, 409, conflito.text)
        repetida = c.post('/api/orders?origem=portal',
                          headers={**h, 'Idempotency-Key': chave}, json=corpo)
        self.assertEqual(repetida.json(), primeira.json())

    def test_chave_invalida_e_chave_de_outra_oficina(self):
        c = self.c
        chave = self._chave('isolada')
        self.assertEqual(c.post('/api/orders',
                                headers={**self.a['headers'], 'Idempotency-Key': 'chave com espacos'},
                                json={'cliente_nome': 'Invalida'}).status_code, 422)
        criar_os(c, self.a, 'Dono da chave ' + chave)
        self.assertTrue(chave)
        # A chave reservada por A não pode ser usada por B com o mesmo valor.
        b = criar_oficina(c, self.ph, 'idem-b')
        resposta = c.post('/api/orders', headers={**b['headers'], 'Idempotency-Key': chave},
                          json={'cliente_nome': 'Invasor'})
        self.assertEqual(resposta.status_code, 200, resposta.text)


if __name__ == '__main__':
    unittest.main()
