# -*- coding: utf-8 -*-
"""Mecânico vê todas as OS (finalizada só para consulta), sem valores; fotos removíveis."""
import unittest

from _fase3_common import cliente, garantir_base, criar_oficina, criar_usuario, criar_os
from test_fase3_technical_photos import _png


class MecanicoVeTodasAsOs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        cls.a = criar_oficina(cls.c, garantir_base(cls.c), 'mecos')
        cls.mec = criar_usuario(cls.c, cls.a, 'mecanico', 'mecos')['headers']
        cls.aberta = criar_os(cls.c, cls.a, 'Aberta Sem Mecanico', status='EM EXECUÇÃO',
                              cliente_fone='11999990000')
        cls.fechada = criar_os(cls.c, cls.a, 'Ja Finalizada', status='FINALIZADA')

    def _get(self, os_, fim):
        return self.c.get('/api/orders/%s/%s' % (os_['numero'], fim), headers=self.mec)

    def test_lista_todas_sem_valores_nem_contato(self):
        itens = self.c.get('/api/orders', headers=self.mec).json()['items']
        numeros = [i['numero'] for i in itens]
        self.assertIn(self.aberta['numero'], numeros)
        self.assertIn(self.fechada['numero'], numeros)
        for campo in ('total', 'valor_total', 'cliente_fone', 'cliente_documento',
                      'pecas_lista', 'servicos_lista'):
            self.assertNotIn(campo, itens[0])

    def test_consulta_checklist_e_trabalho_na_aberta(self):
        self.assertEqual(self._get(self.aberta, 'technical').status_code, 200)
        self.assertEqual(self._get(self.aberta, 'checklist').status_code, 200)
        r = self.c.put('/api/orders/%s/work' % self.aberta['numero'], headers=self.mec, json={
            'diagnostico': 'ok', 'status': 'PRONTO', 'versao': self.aberta['versao']})
        self.assertEqual(r.status_code, 200, r.text)

    def test_em_orcamento_grava_diagnostico_e_mantem_status(self):
        os_ = criar_os(self.c, self.a, 'Em Orcamento', status='ORÇAMENTO')
        for status in ('EM EXECUÇÃO', 'ORÇAMENTO'):
            versao = self._get(os_, 'technical').json()['versao']
            r = self.c.put('/api/orders/%s/work' % os_['numero'], headers=self.mec, json={
                'diagnostico': 'pastilhas gastas', 'status': status, 'versao': versao})
            self.assertEqual(r.status_code, 200, r.text)
            atual = self._get(os_, 'technical').json()
            self.assertEqual((atual['status'], atual['diagnostico']), ('ORÇAMENTO', 'pastilhas gastas'))
        self.c.put('/api/orders/%s' % os_['numero'], headers=self.a['headers'],
                   json={'status': 'FINALIZADA', 'versao': atual['versao']})

    def test_finalizada_so_consulta(self):
        self.assertEqual(self._get(self.fechada, 'technical').status_code, 200)
        lido = self._get(self.fechada, 'checklist')
        self.assertEqual(lido.status_code, 200)
        base = '/api/orders/%s' % self.fechada['numero']
        r = self.c.put(base + '/work', headers=self.mec, json={
            'diagnostico': 'x', 'status': 'PRONTO', 'versao': self.fechada['versao']})
        self.assertNotEqual(r.status_code, 200)
        r = self.c.put(base + '/checklist', headers=self.mec, json={'dados': {}, 'versao': 0})
        self.assertEqual(r.status_code, 403, r.text)
        r = self.c.post(base + '/photos', headers=self.mec,
                        files={'files': ('f.png', _png(), 'image/png')})
        self.assertEqual(r.status_code, 403, r.text)

    def _anexar(self, os_, headers):
        r = self.c.post('/api/orders/%s/photos' % os_['numero'], headers=headers,
                        files={'files': ('f.png', _png(), 'image/png')})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()['fotos'][0]

    def _apagar(self, os_, ident, headers):
        return self.c.delete('/api/orders/%s/photos/%s' % (os_['numero'], ident.split('/')[-1]),
                             headers=headers)

    def test_remove_foto_da_os_e_do_checklist(self):
        os_ = criar_os(self.c, self.a, 'Com Fotos', status='EM EXECUÇÃO')
        fica, sai = self._anexar(os_, self.mec), self._anexar(os_, self.mec)
        base = '/api/orders/%s' % os_['numero']
        r = self.c.put(base + '/checklist', headers=self.mec, json={'versao': 0, 'dados': {
            'fotos': [{'ident': sai, 'tipo': 'entrada'}]}})
        self.assertEqual(r.status_code, 200, r.text)
        r = self._apagar(os_, sai, self.mec)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()['fotos'], [fica])
        self.assertEqual(self._get(os_, 'technical').json()['fotos'], [fica])
        self.assertEqual(self._get(os_, 'checklist').json()['dados']['fotos'], [])
        self.assertEqual(self.c.get('/api/photos/' + sai, headers=self.mec).status_code, 404)
        self.assertEqual(self._apagar(os_, sai, self.mec).status_code, 404)

    def test_remover_respeita_finalizada_papel_e_oficina(self):
        os_ = criar_os(self.c, self.a, 'Protegida', status='EM EXECUÇÃO')
        foto = self._anexar(os_, self.a['headers'])
        outra = criar_oficina(self.c, garantir_base(self.c), 'mecos2')
        self.assertEqual(self._apagar(os_, foto, outra['headers']).status_code, 404)
        financeiro = criar_usuario(self.c, self.a, 'financeiro', 'fin')['headers']
        self.assertEqual(self._apagar(os_, foto, financeiro).status_code, 403)
        atual = self._get(os_, 'technical').json()
        r = self.c.put('/api/orders/%s' % os_['numero'], headers=self.a['headers'],
                       json={'status': 'FINALIZADA', 'versao': atual['versao']})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self._apagar(os_, foto, self.mec).status_code, 403)
        self.assertEqual(self._apagar(os_, foto, self.a['headers']).status_code, 200)


if __name__ == '__main__':
    unittest.main()
