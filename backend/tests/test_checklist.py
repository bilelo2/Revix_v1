# -*- coding: utf-8 -*-
"""Checklist IG-01: catálogo, gravação, isolamento, papéis e validação."""
import io
import unittest

from PIL import Image

from _fase3_common import (cliente, criar_oficina, criar_os, criar_usuario,
                           garantir_base)


def _png():
    b = io.BytesIO()
    Image.new('RGB', (6, 6), (200, 30, 30)).save(b, format='PNG')
    return b.getvalue()


class ChecklistTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        cls.ph = garantir_base(cls.c)
        cls.a = criar_oficina(cls.c, cls.ph, 'chk')
        cls.b = criar_oficina(cls.c, cls.ph, 'chkb')
        cls.h = cls.a['headers']
        cls.mec = criar_usuario(cls.c, cls.a, 'mecanico', 'mecchk')
        cls.fin = criar_usuario(cls.c, cls.a, 'financeiro', 'finchk')

    def _url(self, os_):
        return '/api/orders/%s/checklist' % os_['numero']

    def test_catalogo_tem_134_itens(self):
        r = self.c.get('/api/checklist/catalogo', headers=self.h)
        self.assertEqual(r.status_code, 200)
        total = sum(len(g['itens']) for s in r.json()['secoes'] for g in s['grupos'])
        self.assertEqual(total, 134)

    def test_vazio_salva_le_e_conflito_de_versao(self):
        os_ = criar_os(self.c, self.a, 'Chk Um')
        r = self.c.get(self._url(os_), headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()['versao'], 0)
        self.assertEqual(r.json()['os']['cliente_nome'], 'Chk Um')
        corpo = {'versao': 0, 'dados': {'itens': {'77': {'estado': 'R', 'obs': 'gastas'}},
                                        'conclusao': 'reparo_prioritario'}}
        s = self.c.put(self._url(os_), headers=self.h, json=corpo)
        self.assertEqual(s.status_code, 200, s.text)
        self.assertEqual(s.json()['versao'], 1)
        g = self.c.get(self._url(os_), headers=self.h).json()
        self.assertEqual(g['dados']['itens']['77']['estado'], 'R')
        self.assertEqual(self.c.put(self._url(os_), headers=self.h, json=corpo).status_code, 409)

    def test_validacao(self):
        os_ = criar_os(self.c, self.a, 'Chk Val')
        for dados in ({'itens': {'135': {'estado': 'C'}}}, {'itens': {'1': {'estado': 'X'}}},
                      {'fotos': [{'ident': '999/nada.png', 'tipo': 'entrada'}]},
                      {'campo_inventado': 1}):
            r = self.c.put(self._url(os_), headers=self.h, json={'versao': 0, 'dados': dados})
            self.assertEqual(r.status_code, 422, (dados, r.text))

    def test_foto_da_os_pode_ser_legendada(self):
        os_ = criar_os(self.c, self.a, 'Chk Foto')
        up = self.c.post('/api/orders/%s/photos' % os_['numero'], headers=self.h,
                         files=[('files', ('a.png', _png(), 'image/png'))])
        self.assertEqual(up.status_code, 200, up.text)
        ident = up.json()['fotos'][0]
        r = self.c.put(self._url(os_), headers=self.h, json={'versao': 0, 'dados': {
            'fotos': [{'ident': ident, 'tipo': 'entrada', 'legenda': 'Vista frontal'}]}})
        self.assertEqual(r.status_code, 200, r.text)

    def test_documentos_imprimiveis(self):
        os_ = criar_os(self.c, self.a, '<b>Ana</b>',
                       servicos_lista=[{'descricao': 'Alinhamento', 'qtd': 1, 'valor_unitario': 1234.5}])
        up = self.c.post('/api/orders/%s/photos' % os_['numero'], headers=self.h,
                         files=[('files', ('a.png', _png(), 'image/png'))])
        self.c.put(self._url(os_), headers=self.h, json={'versao': 0, 'dados': {
            'itens': {'77': {'estado': 'R'}},
            'fotos': [{'ident': up.json()['fotos'][0], 'tipo': 'problema', 'legenda': 'Gasta'}]}})
        base = '/api/orders/%s/print/' % os_['numero']
        for tipo in ('os', 'checklist', 'relatorio'):
            r = self.c.get(base + tipo, headers=self.h)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertNotIn('<b>Ana</b>', r.text)
            self.assertIn('&lt;b&gt;Ana', r.text)
        rel = self.c.get(base + 'relatorio', headers=self.h).text
        for trecho in ('R$ 1.234,50', 'Pastilhas dianteiras', 'FOTO 01', 'data:image/jpeg;base64,'):
            self.assertIn(trecho, rel)
        self.assertNotIn('1.234,50', self.c.get(base + 'checklist', headers=self.h).text)
        self.assertEqual(self.c.get(base + 'outro', headers=self.h).status_code, 404)
        self.assertEqual(self.c.get(base + 'os', headers=self.mec['headers']).status_code, 403)
        self.assertEqual(self.c.get(base + 'os', headers=self.b['headers']).status_code, 404)

    def test_isolamento_e_papeis(self):
        os_ = criar_os(self.c, self.a, 'Chk Iso', status='EM EXECUÇÃO')
        self.assertEqual(self.c.get(self._url(os_), headers=self.b['headers']).status_code, 404)
        # mecânico sem atribuição não acessa
        self.assertEqual(self.c.get(self._url(os_), headers=self.mec['headers']).status_code, 403)
        # financeiro lê mas não grava
        self.assertEqual(self.c.get(self._url(os_), headers=self.fin['headers']).status_code, 200)
        self.assertEqual(self.c.put(self._url(os_), headers=self.fin['headers'],
                                    json={'versao': 0, 'dados': {}}).status_code, 403)
        mid = next(m['id'] for m in self.c.get('/api/mechanics', headers=self.h).json()
                   if m['name'].startswith('Usuario'))
        a = self.c.put('/api/orders/%s/assign' % os_['numero'], headers=self.h,
                       json={'responsavel_id': mid, 'versao': os_['versao']})
        self.assertEqual(a.status_code, 200, a.text)
        r = self.c.put(self._url(os_), headers=self.mec['headers'],
                       json={'versao': 0, 'dados': {'itens': {'1': {'estado': 'C'}}}})
        self.assertEqual(r.status_code, 200, r.text)


if __name__ == '__main__':
    unittest.main()
