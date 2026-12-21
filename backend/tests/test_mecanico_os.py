# -*- coding: utf-8 -*-
"""Mecânico vê e trabalha em toda OS não finalizada, sem atribuição e sem valores."""
import unittest

from _fase3_common import cliente, garantir_base, criar_oficina, criar_usuario, criar_os


class MecanicoVeOsAbertas(unittest.TestCase):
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

    def test_lista_so_abertas_sem_valores_nem_contato(self):
        itens = self.c.get('/api/orders', headers=self.mec).json()['items']
        self.assertEqual([i['numero'] for i in itens], [self.aberta['numero']])
        self.assertEqual(itens[0]['cliente_nome'], 'Aberta Sem Mecanico')
        self.assertEqual(itens[0]['fotos'], [])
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

    def test_finalizada_fica_fora_do_alcance(self):
        self.assertIn(self._get(self.fechada, 'technical').status_code, (403, 404))
        self.assertEqual(self._get(self.fechada, 'checklist').status_code, 403)


if __name__ == '__main__':
    unittest.main()
