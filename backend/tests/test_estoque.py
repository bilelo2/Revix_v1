# -*- coding: utf-8 -*-
"""Estoque: itens, notas fiscais, movimentos e relatórios."""
import unittest
import uuid

from _fase3_common import cliente, garantir_base, criar_oficina, criar_usuario


class Estoque(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        cls.ph = garantir_base(cls.c)
        cls.a = criar_oficina(cls.c, cls.ph, 'est-a')
        cls.b = criar_oficina(cls.c, cls.ph, 'est-b')
        cls.mec = criar_usuario(cls.c, cls.a, 'mecanico', 'mec')['headers']
        cls.atd = criar_usuario(cls.c, cls.a, 'atendimento', 'atd')['headers']

    def item(self, h=None, **extra):
        corpo = {'codigo': 'P' + uuid.uuid4().hex[:8], 'nome': 'Filtro de óleo', 'unidade': 'un',
                 'preco_compra': 10.21, 'preco_venda': 25.9, 'minimo': 2}
        corpo.update(extra)
        r = self.c.post('/api/estoque/itens', headers=h or self.a['headers'], json=corpo)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def nota(self, item, qtd=5, preco=10.21, numero=None, h=None, total=None, **extra):
        corpo = {'fornecedor': 'Auto Peças Silva', 'numero': numero or uuid.uuid4().hex[:6], 'serie': '1',
                 'data_emissao': '2026-12-20', 'data_entrada': '2026-12-21',
                 'valor_total': total if total is not None else round(qtd * preco, 2),
                 'itens': [{'item_id': item['id'], 'quantidade': qtd, 'preco_unitario': preco}]}
        corpo.update(extra)
        return self.c.post('/api/estoque/notas', headers=h or self.a['headers'], json=corpo)

    def saldo(self, item, h=None):
        lista = self.c.get('/api/estoque/itens', headers=h or self.a['headers']).json()
        return next(i for i in lista if i['id'] == item['id'])['saldo']

    def mov(self, item, tipo, qtd, h=None, **extra):
        corpo = {'item_id': item['id'], 'tipo': tipo, 'quantidade': qtd, 'motivo': 'Uso na OS'}
        corpo.update(extra)
        return self.c.post('/api/estoque/movimentos', headers=h or self.a['headers'], json=corpo)

    def test_item_codigo_unico_e_saldo_inicial_zero(self):
        it = self.item()
        self.assertEqual(self.saldo(it), 0)
        r = self.c.post('/api/estoque/itens', headers=self.a['headers'], json={
            'codigo': it['codigo'], 'nome': 'Outro', 'unidade': 'un', 'preco_compra': 1, 'preco_venda': 2, 'minimo': 0})
        self.assertEqual(r.status_code, 422)

    def test_nota_entra_saldo_e_atualiza_preco_de_compra(self):
        it = self.item(preco_compra=5)
        r = self.nota(it, qtd=3, preco=12.34)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.saldo(it), 3)
        lista = self.c.get('/api/estoque/itens', headers=self.a['headers']).json()
        atual = next(i for i in lista if i['id'] == it['id'])
        self.assertEqual(atual['preco_compra'], 12.34)
        self.assertEqual(atual['preco_venda'], 25.9)

    def test_nota_duplicada_e_total_que_nao_fecha(self):
        it = self.item()
        self.assertEqual(self.nota(it, numero='N1').status_code, 200)
        self.assertEqual(self.nota(it, numero='N1').status_code, 422)
        self.assertEqual(self.nota(it, numero='N2', total=1.0).status_code, 422)
        self.assertEqual(self.saldo(it), 5)

    def test_saida_nao_passa_do_saldo_e_decimais_exatos(self):
        it = self.item(unidade='L')
        self.assertEqual(self.nota(it, qtd=0.3, preco=10, total=3).status_code, 200)
        self.assertEqual(self.mov(it, 'SAIDA', 0.1).status_code, 200)
        self.assertEqual(self.mov(it, 'SAIDA', 0.2).status_code, 200)
        self.assertEqual(self.saldo(it), 0)
        self.assertEqual(self.mov(it, 'SAIDA', 0.001).status_code, 422)
        self.assertEqual(self.mov(it, 'SAIDA', 0).status_code, 422)
        self.assertEqual(self.mov(it, 'SAIDA', 1, motivo='').status_code, 422)

    def test_ajuste_define_contagem(self):
        it = self.item()
        self.nota(it, qtd=4, preco=10)
        self.assertEqual(self.mov(it, 'AJUSTE', 7, motivo='Contagem').status_code, 200)
        self.assertEqual(self.saldo(it), 7)
        self.assertEqual(self.mov(it, 'AJUSTE', 7, motivo='Contagem').status_code, 422)
        self.assertEqual(self.mov(it, 'AJUSTE', 1, motivo='Contagem').status_code, 200)
        self.assertEqual(self.saldo(it), 1)

    def test_excluir_nota_so_sem_saida_que_dependa_dela(self):
        it = self.item()
        nota = self.nota(it, qtd=5, preco=10).json()
        self.mov(it, 'SAIDA', 3)
        self.assertEqual(self.c.delete('/api/estoque/notas/%s' % nota['id'], headers=self.a['headers']).status_code, 422)
        self.mov(it, 'AJUSTE', 5, motivo='Reposição')
        self.assertEqual(self.saldo(it), 5)
        livre = self.item()
        n2 = self.nota(livre, qtd=2, preco=10).json()
        self.assertEqual(self.c.delete('/api/estoque/notas/%s' % n2['id'], headers=self.a['headers']).status_code, 200)
        self.assertEqual(self.saldo(livre), 0)
        notas = self.c.get('/api/estoque/notas', headers=self.a['headers']).json()
        self.assertNotIn(n2['id'], [n['id'] for n in notas])
        self.assertEqual(self.nota(livre, qtd=2, preco=10, numero=n2['numero']).status_code, 200)

    def test_mecanico_ve_itens_sem_precos_e_movimenta(self):
        it = self.item()
        self.nota(it, qtd=3, preco=10)
        lista = self.c.get('/api/estoque/itens', headers=self.mec)
        self.assertEqual(lista.status_code, 200)
        linha = next(i for i in lista.json() if i['id'] == it['id'])
        self.assertEqual(linha['saldo'], 3)
        for campo in ('preco_compra', 'preco_venda'):
            self.assertNotIn(campo, linha)
        self.assertEqual(self.mov(it, 'SAIDA', 1, h=self.mec).status_code, 200)
        self.assertEqual(self.c.post('/api/estoque/itens', headers=self.mec, json={
            'codigo': 'X', 'nome': 'X', 'unidade': 'un', 'preco_compra': 1, 'preco_venda': 2, 'minimo': 0}).status_code, 403)
        self.assertEqual(self.nota(it, h=self.mec).status_code, 403)
        for rota in ('posicao', 'movimentos', 'abaixo-minimo', 'notas'):
            self.assertEqual(self.c.get('/api/estoque/relatorios/' + rota, headers=self.mec).status_code, 403)

    def test_atendimento_tem_precos(self):
        it = self.item(h=self.atd)
        self.assertIn('preco_venda', it)

    def test_relatorios(self):
        it = self.item(minimo=10)
        self.nota(it, qtd=4, preco=10, numero='REL1', fornecedor='Fornecedor Rel')
        self.mov(it, 'SAIDA', 1)
        h = self.a['headers']
        pos = self.c.get('/api/estoque/relatorios/posicao', headers=h).json()
        linha = next(i for i in pos['itens'] if i['id'] == it['id'])
        self.assertEqual((linha['saldo'], linha['valor_compra'], linha['valor_venda']), (3, 30.0, 77.7))
        self.assertIn('total_compra', pos)
        baixo = self.c.get('/api/estoque/relatorios/abaixo-minimo', headers=h).json()
        self.assertIn(it['id'], [i['id'] for i in baixo])
        mv = self.c.get('/api/estoque/relatorios/movimentos?de=2026-12-01&ate=2099-01-01&item_id=%s' % it['id'], headers=h).json()
        self.assertEqual(sorted(m['tipo'] for m in mv), ['ENTRADA', 'SAIDA'])
        notas = self.c.get('/api/estoque/relatorios/notas?de=2026-12-01&ate=2026-12-31&fornecedor=Rel', headers=h).json()
        self.assertEqual([n['numero'] for n in notas['notas']], ['REL1'])
        self.assertEqual(notas['total'], 40.0)

    def test_isolamento_entre_oficinas(self):
        it = self.item()
        self.assertNotIn(it['id'], [i['id'] for i in self.c.get('/api/estoque/itens', headers=self.b['headers']).json()])
        self.assertEqual(self.mov(it, 'SAIDA', 1, h=self.b['headers']).status_code, 404)
        corpo = {'fornecedor': 'F', 'numero': '9', 'serie': '', 'data_emissao': '2026-12-20', 'data_entrada': '2026-12-21',
                 'valor_total': 10, 'itens': [{'item_id': it['id'], 'quantidade': 1, 'preco_unitario': 10}]}
        self.assertEqual(self.c.post('/api/estoque/notas', headers=self.b['headers'], json=corpo).status_code, 404)


if __name__ == '__main__':
    unittest.main()
