# -*- coding: utf-8 -*-
"""Fase 3: proxy de CEP e branding autenticado, com contratos estáveis."""
import json
import unittest
from unittest import mock

import cep as cep_service
from _fase3_common import cliente, criar_oficina, garantir_base


class _Resposta:
    def __init__(self, payload):
        self._conteudo = json.dumps(payload).encode('utf-8')

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _tamanho):
        return self._conteudo


class CepBrandingFase3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        cls.ph = garantir_base(cls.c)
        cls.a = criar_oficina(cls.c, cls.ph, 'cep')

    def setUp(self):
        cep_service._buscar.cache_clear()
        cep_service._FALHAS.clear()

    def test_cep_valido_devolve_contrato_estavel_e_usa_cache(self):
        payload = {'cep': '01310-100', 'logradouro': 'Avenida Paulista',
                   'bairro': 'Bela Vista', 'localidade': 'São Paulo', 'uf': 'SP',
                   'ibge': '3550308', 'segredo': 'nao-deve-vazar',
                   'url': 'https://exemplo/segredo'}
        with mock.patch.object(cep_service.urllib.request, 'urlopen',
                               return_value=_Resposta(payload)) as urlopen:
            primeira = self.c.get('/api/cep/01310-100', headers=self.a['headers'])
            segunda = self.c.get('/api/cep/01310-100', headers=self.a['headers'])
        self.assertEqual(primeira.status_code, 200, primeira.text)
        self.assertEqual(primeira.json(), segunda.json())
        self.assertEqual(set(primeira.json()),
                         {'cep', 'logradouro', 'complemento', 'bairro',
                          'localidade', 'uf', 'ibge'})
        self.assertEqual(primeira.json()['cep'], '01310100')
        self.assertEqual(primeira.json()['uf'], 'SP')
        self.assertNotIn('segredo', primeira.text)
        self.assertNotIn('https://', primeira.text)
        self.assertEqual(urlopen.call_count, 1)

    def test_cep_invalido_inexistente_e_falha(self):
        for cep in ('abc', '123', '123456789'):
            with self.subTest(cep=cep):
                self.assertEqual(self.c.get('/api/cep/' + cep,
                                            headers=self.a['headers']).status_code, 422)
        with mock.patch.object(cep_service, '_consultar_fontes',
                               return_value=('nenhum', None)):
            self.assertEqual(self.c.get('/api/cep/00000000',
                                        headers=self.a['headers']).status_code, 404)
        cep_service._FALHAS.clear()
        with mock.patch.object(cep_service, '_consultar_fontes',
                               return_value=('erro', None)):
            falha = self.c.get('/api/cep/00000000', headers=self.a['headers'])
            self.assertEqual(falha.status_code, 503, falha.text)
            self.assertNotIn('http', falha.text)
        # BAIXO 8: falha em cache com TTL curto; após expirar, nova consulta.
        cep_service._buscar.cache_clear()
        cep_service._FALHAS['00000000'] = (cep_service.time.monotonic() - 1000, 'erro')
        with mock.patch.object(cep_service, '_consultar_fontes',
                               return_value=('ok', {'cep': '00000000', 'uf': 'SP'})):
            self.assertEqual(self.c.get('/api/cep/00000000',
                                        headers=self.a['headers']).status_code, 200)

    def test_cep_sem_token(self):
        self.assertEqual(self.c.get('/api/cep/01310100').status_code, 401)

    def test_branding_sem_dados_fiscais_e_sem_token_de_plataforma(self):
        self.assertEqual(self.c.put('/api/admin/nfse/settings', headers=self.a['headers'],
                                    json={'cnpj': '12345678000195',
                                          'inscricao_municipal': 'SEGREDO-123',
                                          'codigo_servico': '140101'}).status_code, 200)
        resposta = self.c.get('/api/tenant/branding', headers=self.a['headers'])
        self.assertEqual(resposta.status_code, 200, resposta.text)
        corpo = resposta.json()
        self.assertEqual(set(corpo), {'nome', 'telefone', 'endereco', 'logo', 'slug'})
        self.assertEqual(corpo['slug'], self.a['slug'])
        self.assertTrue(corpo['nome'])
        for segredo in ('12345678000195', 'SEGREDO-123', 'cnpj', 'inscricao'):
            self.assertNotIn(segredo, resposta.text)
        self.assertEqual(self.c.get('/api/tenant/branding').status_code, 401)
        self.assertEqual(self.c.get('/api/tenant/branding', headers=self.ph).status_code, 403)


if __name__ == '__main__':
    unittest.main()
