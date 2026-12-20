# -*- coding: utf-8 -*-
"""Correções de usabilidade/segurança do backend (B1-B10 + extras)."""
import io
import sqlite3
import unittest
import uuid
from unittest import mock
from contextlib import closing
from pathlib import Path

from PIL import Image

from _fase3_common import (cliente, criar_oficina, criar_os, criar_usuario,
                           garantir_base)
import config  # noqa: E402

CPF = '52998224725'
CNPJ = '11444777000161'


def _png():
    b = io.BytesIO()
    Image.new('RGB', (6, 6), (10, 90, 200)).save(b, format='PNG')
    return b.getvalue()


def _serv(valor):
    return [{'descricao': 'Servico', 'qtd': 1, 'valor_unitario': valor}]


class CorrecoesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        cls.ph = garantir_base(cls.c)
        cls.a = criar_oficina(cls.c, cls.ph, 'corr')
        cls.h = cls.a['headers']
        cls.mec = criar_usuario(cls.c, cls.a, 'mecanico', 'mec')

    # B1
    def test_b1_mecanico_nao_recebe_documento(self):
        c = self.c
        os_ = criar_os(c, self.a, 'Doc Mec', status='EM EXECUÇÃO',
                       cliente_documento=CPF)
        mecs = c.get('/api/mechanics', headers=self.h).json()
        mid = next(m['id'] for m in mecs if m['name'].startswith('Usuario'))
        self.assertEqual(c.put('/api/orders/%s/assign' % os_['numero'], headers=self.h,
                               json={'responsavel_id': mid, 'versao': os_['versao']}
                               ).status_code, 200)
        for url in ('/api/orders', '/api/orders/legacy/list'):
            r = c.get(url, headers=self.mec['headers'])
            self.assertEqual(r.status_code, 200, r.text)
            itens = r.json()['items'] if isinstance(r.json(), dict) else r.json()
            self.assertTrue(itens)
            self.assertNotIn(CPF, r.text)
            for i in itens:
                self.assertNotIn('cliente_documento', i)
        # administrador continua vendo
        adm = c.get('/api/orders/' + os_['numero'], headers=self.h).json()
        self.assertEqual(adm['cliente_documento'], CPF)

    # B2
    def test_b2_faturamento_e_iss_usam_total_liquido(self):
        c = self.c
        antes = c.get('/api/finance/summary', headers=self.h).json()['summary']
        criar_os(c, self.a, 'Desc', status='FINALIZADA', servicos_lista=_serv(200),
                 desconto_tipo='valor', desconto_valor=20)
        dep = c.get('/api/finance/summary', headers=self.h).json()['summary']
        self.assertAlmostEqual(dep['faturamento_os'] - antes['faturamento_os'], 180)
        self.assertAlmostEqual(dep['faturamento_servicos'] - antes['faturamento_servicos'], 180)
        self.assertAlmostEqual(dep['iss_automatico'] - antes['iss_automatico'],
                               180 * config.ISS_ALIQUOTA, places=2)

    # B3
    def test_b3_fotos_nao_expoe_caminho_fisico(self):
        c = self.c
        os_ = criar_os(c, self.a, 'Foto', status='APROVADO')
        r = c.post('/api/orders/%s/photos' % os_['numero'], headers=self.h,
                   files={'files': ('f.png', _png(), 'image/png')})
        self.assertEqual(r.status_code, 200, r.text)
        ident = r.json()['fotos'][0]
        self.assertFalse(Path(ident).is_absolute())
        self.assertNotIn(str(config.IMG_DIR), r.text)
        lido = c.get('/api/orders/' + os_['numero'], headers=self.h).json()
        self.assertEqual(lido['fotos'], [ident])
        # round-trip: cliente devolve o identificador em PUT
        lido['fotos'] = [ident]
        put = c.put('/api/orders/' + os_['numero'], headers=self.h, json=lido)
        self.assertEqual(put.status_code, 200, put.text)
        self.assertEqual(put.json()['fotos'], [ident])

    # B4
    def test_b4_limites_de_tamanho(self):
        c, h = self.c, self.h
        self.assertEqual(c.post('/api/orders', headers=h, json={
            'cliente_nome': 'x' * 201}).status_code, 422)
        self.assertEqual(c.post('/api/orders', headers=h, json={
            'cliente_nome': 'ok', 'observacoes': 'x' * 5001}).status_code, 422)
        self.assertEqual(c.post('/api/orders', headers=h, json={
            'cliente_nome': 'ok', 'servicos_lista': _serv(1) * 201}).status_code, 422)
        self.assertEqual(c.post('/api/orders', headers=h, json={
            'cliente_nome': 'ok', 'pecas_lista': _serv(1) * 201}).status_code, 422)
        self.assertEqual(c.post('/api/orders', headers=h, json={
            'cliente_nome': 'x' * 200, 'observacoes': 'y' * 5000,
            'servicos_lista': _serv(1) * 200}).status_code, 200)

    # B5
    def test_b5_put_parcial_preserva_campos(self):
        c, h = self.c, self.h
        os_ = criar_os(c, self.a, 'Parcial', status='APROVADO', cliente_documento=CPF,
                       veic_marca='Fiat', servicos_lista=_serv(100),
                       desconto_tipo='valor', desconto_valor=10)
        r = c.put('/api/orders/' + os_['numero'], headers=h,
                  json={'cliente_nome': 'Parcial 2', 'versao': os_['versao']})
        self.assertEqual(r.status_code, 200, r.text)
        corpo = c.get('/api/orders/' + os_['numero'], headers=h).json()
        self.assertEqual(corpo['cliente_documento'], CPF)
        self.assertEqual(corpo['status'], 'APROVADO')
        self.assertEqual(corpo['veic_marca'], 'Fiat')
        self.assertEqual(corpo['cliente_nome'], 'Parcial 2')
        self.assertEqual(corpo['total'], 90)
        # sem cliente_nome também funciona
        r = c.put('/api/orders/' + os_['numero'], headers=h,
                  json={'defeito': 'barulho', 'versao': corpo['versao']})
        self.assertEqual(r.status_code, 200, r.text)
        corpo = c.get('/api/orders/' + os_['numero'], headers=h).json()
        self.assertEqual(corpo['cliente_nome'], 'Parcial 2')
        self.assertEqual(corpo['defeito'], 'barulho')

    # B6
    def test_b6_recebimento_sem_chave_e_idempotente(self):
        c, h = self.c, self.h
        os_ = criar_os(c, self.a, 'Idem Auto', status='APROVADO', servicos_lista=_serv(100))
        corpo = {'numero_os': os_['numero'], 'valor': 10, 'data': '2026-11-20', 'metodo': 'PIX'}
        r1 = c.post('/api/finance/payments', headers=h, json=corpo)
        r2 = c.post('/api/finance/payments', headers=h, json=corpo)
        self.assertEqual(r1.status_code, 200, r1.text)
        self.assertEqual(r1.json(), r2.json())
        pags = [p for p in c.get('/api/finance/payments', headers=h).json()
                if p['numero_os'] == os_['numero']]
        self.assertEqual(len(pags), 1)

    # B7/B9
    def test_b7_b9_inexistentes_sao_404(self):
        c, h = self.c, self.h
        self.assertEqual(c.get('/api/orders/99999', headers=h).status_code, 404)
        self.assertEqual(c.put('/api/orders/99999', headers=h, json={
            'cliente_nome': 'x', 'versao': 1}).status_code, 404)
        self.assertEqual(c.delete('/api/orders/99999', headers=h).status_code, 404)
        self.assertEqual(c.put('/api/orders/99999/assign', headers=h, json={
            'responsavel_id': None, 'versao': 1}).status_code, 404)
        self.assertEqual(c.post('/api/finance/payments', headers=h, json={
            'numero_os': '99999', 'valor': 1, 'data': '2026-11-20', 'metodo': 'PIX'
        }).status_code, 404)
        self.assertEqual(c.put('/api/finance/agenda/999999', headers=h, json={
            'descricao': 'x', 'valor': 1, 'vencimento': '2026-12-01'}).status_code, 404)
        self.assertEqual(c.post('/api/finance/agenda/999999/pay', headers=h, json={
            'data_pagamento': '2026-12-01'}).status_code, 404)
        self.assertEqual(c.delete('/api/finance/agenda/999999', headers=h).status_code, 404)
        self.assertEqual(c.put('/api/users/999999', headers=h, json={
            'name': 'x', 'role': 'mecanico', 'active': True}).status_code, 404)
        self.assertEqual(c.post('/api/users/999999/reset-password', headers=h, json={
            'password': 'Abcd1234!x'}).status_code, 404)
        self.assertEqual(c.post('/api/users/999999/recovery-key', headers=h).status_code, 404)

    # B8
    def test_b8_placa_e_agenda_validadas(self):
        c, h = self.c, self.h
        r = c.post('/api/orders', headers=h, json={'cliente_nome': 'P', 'veic_placa': 'abc-1234'})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()['veic_placa'], 'ABC1234')
        r = c.post('/api/orders', headers=h, json={'cliente_nome': 'P', 'veic_placa': 'abc1d23'})
        self.assertEqual(r.json()['veic_placa'], 'ABC1D23')
        for ruim in ('123ABCD', 'ABCDEFG', 'AB1234', 'ABC12345'):
            self.assertEqual(c.post('/api/orders', headers=h, json={
                'cliente_nome': 'P', 'veic_placa': ruim}).status_code, 422, ruim)
        self.assertEqual(c.post('/api/orders', headers=h, json={
            'cliente_nome': 'P', 'veic_placa': ''}).status_code, 200)
        base = {'descricao': 'Luz', 'valor': 10, 'vencimento': '2026-12-01'}
        self.assertEqual(c.post('/api/finance/agenda', headers=h, json={
            **base, 'categoria': 'Categoria Inventada'}).status_code, 422)
        self.assertEqual(c.post('/api/finance/agenda', headers=h, json={
            **base, 'codigo_barras': 'abc'}).status_code, 422)
        self.assertEqual(c.post('/api/finance/agenda', headers=h, json={
            **base, 'categoria': 'Outros', 'codigo_barras': '1' * 47}).status_code, 200)

    # B10
    def test_b10_auditoria_de_agenda_nfse_portal_fotos(self):
        c, h = self.c, self.h
        r = c.post('/api/finance/agenda', headers=h, json={
            'descricao': 'Aud', 'valor': 10, 'vencimento': '2026-12-01'})
        cid = r.json()['id']
        c.post('/api/finance/agenda/%s/pay' % cid, headers=h, json={'data_pagamento': '2026-12-01'})
        r2 = c.post('/api/finance/agenda', headers=h, json={
            'descricao': 'Aud2', 'valor': 10, 'vencimento': '2026-12-01'})
        c.delete('/api/finance/agenda/%s' % r2.json()['id'], headers=h)
        c.put('/api/admin/nfse/settings', headers=h, json={
            'cnpj': CNPJ, 'inscricao_municipal': '1', 'codigo_servico': '140101'})
        os_ = criar_os(c, self.a, 'AudFoto', status='APROVADO')
        c.post('/api/orders/%s/photos' % os_['numero'], headers=h,
               files={'files': ('f.png', _png(), 'image/png')})
        acoes = {e['acao'] for e in c.get('/api/audit/events', headers=h).json()}
        for esperado in ('agenda_criada', 'agenda_paga', 'agenda_excluida',
                         'nfse_config_salva', 'foto_anexada'):
            self.assertIn(esperado, acoes)

    def test_b10_portal_link_auditado(self):
        c, h = self.c, self.h
        with mock.patch.dict('os.environ', {'BG_PORTAL_PUBLIC_URL': 'https://portal.example.com'}):
            r = c.post('/api/portal/links', headers=h, json={'tipo': 'VEICULO', 'placa': 'ABC1234'})
        self.assertEqual(r.status_code, 200, r.text)
        c.post('/api/portal/links/%s/revoke' % r.json()['id'], headers=h)
        acoes = {e['acao'] for e in c.get('/api/audit/events', headers=h).json()}
        self.assertIn('portal_link_criado', acoes)
        self.assertIn('portal_link_revogado', acoes)

    def test_b10_audit_access_paginado(self):
        c, h = self.c, self.h
        r = c.get('/api/audit/access?limit=2', headers=h)
        self.assertEqual(r.status_code, 200)
        self.assertLessEqual(len(r.json()), 2)
        self.assertIn('x-total-count', r.headers)
        self.assertGreaterEqual(int(r.headers['x-total-count']), len(r.json()))
        p2 = c.get('/api/audit/access?limit=2&offset=2', headers=h).json()
        self.assertNotEqual(r.json(), p2) if p2 else None
        self.assertEqual(c.get('/api/audit/access?limit=0', headers=h).status_code, 422)
        self.assertEqual(c.get('/api/audit/access?limit=5000', headers=h).status_code, 422)

    def test_b10_admin_reset_propria_senha_exige_senha_atual(self):
        c, h = self.c, self.h
        me = c.get('/api/auth/me', headers=h).json()
        r = c.post('/api/users/%s/reset-password' % me['id'], headers=h,
                   json={'password': 'NovaSenhaForte123!'})
        self.assertEqual(r.status_code, 422, r.text)
        r = c.post('/api/users/%s/reset-password' % me['id'], headers=h,
                   json={'password': 'NovaSenhaForte123!', 'old_password': 'errada'})
        self.assertEqual(r.status_code, 422, r.text)
        # senha de terceiros continua sem exigir
        novo = criar_usuario(c, self.a, 'atendimento', 'rst')
        outro = c.get('/api/users', headers=h).json()
        alvo = next(u for u in outro if u['username'] == novo['username'])
        r = c.post('/api/users/%s/reset-password' % alvo['id'], headers=h,
                   json={'password': 'OutraSenha123!'})
        self.assertEqual(r.status_code, 200, r.text)

    # Extra 1
    def test_x1_nfse_preview_valida_os_e_cnpj(self):
        c, h = self.c, self.h
        c.put('/api/admin/nfse/settings', headers=h, json={
            'cnpj': CNPJ, 'inscricao_municipal': '1', 'codigo_servico': '140101'})
        os_ = criar_os(c, self.a, 'Nfse', status='APROVADO')
        rasc = {'numero_os': os_['numero'], 'cnpj_prestador': CNPJ,
                'documento_tomador': CPF, 'codigo_servico': '140101',
                'descricao_servico': 'x', 'valor_servico': 10}
        self.assertEqual(c.post('/api/finance/nfse/preview', headers=h, json=rasc).status_code, 200)
        self.assertEqual(c.post('/api/finance/nfse/preview', headers=h,
                                json={**rasc, 'numero_os': '99999'}).status_code, 404)
        self.assertEqual(c.post('/api/finance/nfse/preview', headers=h,
                                json={**rasc, 'cnpj_prestador': '123'}).status_code, 422)
        self.assertEqual(c.post('/api/finance/nfse/preview', headers=h,
                                json={**rasc, 'cnpj_prestador': '12345678000100'}).status_code, 422)
        self.assertEqual(c.post('/api/admin/nfse/readiness', headers=h,
                                json={**rasc, 'numero_os': '99999'}).status_code, 404)

    # Extra 2
    def test_x2_auditoria_usuarios_e_legibilidade(self):
        c, h = self.c, self.h
        novo = criar_usuario(c, self.a, 'atendimento', 'aud')
        uid = next(u['id'] for u in c.get('/api/users', headers=h).json()
                   if u['username'] == novo['username'])
        c.post('/api/auth/logout', headers=novo['headers'])
        c.put('/api/users/%s' % uid, headers=h, json={
            'name': 'Aud', 'role': 'atendimento', 'active': False})
        log = c.get('/api/audit/access?limit=200', headers=h).json()
        acoes = {e['action'] for e in log}
        for a in ('usuario_criado', 'usuario_desativado', 'login'):
            self.assertIn(a, acoes)
        log = c.get('/api/audit/access?limit=200', headers=h).json()
        self.assertIn('logout', {e['action'] for e in log})
        e = log[0]
        self.assertIn('responsavel_nome', e)
        self.assertRegex(e['data'], r'\d{4}-\d\d-\d\dT.*(\+00:00|Z|[+-]\d\d:\d\d)$')
        ev = c.get('/api/audit/events', headers=h).json()[0]
        self.assertIn('usuario_nome', ev)
        self.assertRegex(ev['data_utc'], r'(\+00:00|Z)$')

    # Extra 3
    def test_x3_a_receber_cai_pelo_valor_pago(self):
        c, h = self.c, self.h
        def a_receber():
            return c.get('/api/finance/summary', headers=h).json()['summary']['a_receber']
        base = a_receber()
        os_ = criar_os(c, self.a, 'Receber', status='APROVADO',
                       servicos_lista=_serv(930))
        self.assertAlmostEqual(a_receber() - base, 930)
        r = c.post('/api/finance/payments', headers=h, json={
            'numero_os': os_['numero'], 'valor': 200, 'data': '2026-11-20', 'metodo': 'PIX'})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertAlmostEqual(a_receber() - base, 730)


if __name__ == '__main__':
    unittest.main()
