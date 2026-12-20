# -*- coding: utf-8 -*-
"""Fase 4/T4: portal do cliente via QR.

Todos os bancos/fotos ficam em tempdir (via _fase3_common). A fixture inclui
CPF/CNPJ, config fiscal, usuário interno, auditoria, caixa, recebimento e dados
da oficina B; nenhum desses valores pode aparecer na resposta pública.
"""
import base64
import io
import json
import logging
import os
import sqlite3
import sys
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from PIL import Image

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / 'legacy'))
sys.path.insert(0, str(BACKEND / 'tests'))
# Nunca apontar para legacy/dados: todos os testes usam tempdir.
if 'BG_DATA_DIR' not in os.environ:
    os.environ['BG_DATA_DIR'] = tempfile.mkdtemp(prefix='bg-t4-portal-')
# A origem do QR nunca vem do Host; os testes fixam a URL pública.
os.environ.setdefault('BG_PORTAL_PUBLIC_URL', 'http://testserver')

import config  # noqa: E402
import main  # noqa: E402
import portal  # noqa: E402
from _fase3_common import cliente, criar_oficina, criar_os, garantir_base  # noqa: E402


def _png(cor=(20, 120, 200)):
    buffer = io.BytesIO()
    Image.new('RGB', (12, 12), cor).save(buffer, format='PNG')
    return buffer.getvalue()


class PortalClienteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        cls.ph = garantir_base(cls.c)
        cls.a = criar_oficina(cls.c, cls.ph, 'portal-a')
        cls.b = criar_oficina(cls.c, cls.ph, 'portal-b')
        cls.marcas = {
            'cpf': '529.982.247-25',
            'cpf_digits': '52998224725',
            'cnpj': '11.222.333/0001-81',
            'cnpj_digits': '11222333000181',
            'inscricao': 'ISS_SECRETO_A',
            'usuario': 'mecanico.interno.' + uuid.uuid4().hex[:8],
            'auditoria': 'AUDITORIA_SECRETA_A',
            'caixa': 'SALDO_CAIXA_SECRETO_A',
            'recebimento': 'RECEBIMENTO_SECRETO_A',
            'cliente_b': 'CLIENTE_B_SECRETO',
            'placa_b': 'BBB2B22',
            'defeito_b': 'DEFEITO_DE_B',
            'peca_b': 'PECA_DE_B',
            'branding_b': 'Oficina B Secreta',
        }
        cls._preparar_branding()
        cls._preparar_fiscal()
        cls.os_a = criar_os(
            cls.c, cls.a, 'Cliente A', status='ORÇAMENTO',
            cliente_documento=cls.marcas['cpf'], cliente_tel='11999998888',
            veic_marca='Ford', veic_modelo='Ka', veic_placa='AAA1A11',
            veic_cor='Azul', veic_km='12345',
            defeito='Barulho no motor. CPF 529.982.247-25',
            diagnostico='Trocar vela', previsao='Previsão A',
            observacoes='Observação A',
            pecas_lista=[{'descricao': 'Peça A', 'qtd': 2, 'valor_unitario': 125.5}],
            servicos_lista=[{'descricao': 'Serviço A', 'qtd': 1, 'valor_unitario': 300}])
        cls.os_b = criar_os(
            cls.c, cls.b, cls.marcas['cliente_b'], status='APROVADO',
            veic_placa=cls.marcas['placa_b'], defeito=cls.marcas['defeito_b'],
            pecas_lista=[{'descricao': cls.marcas['peca_b'], 'qtd': 1,
                          'valor_unitario': 77}])
        cls._preparar_dados_internos()
        cls._preparar_fotos()
        cls.link_os_a = cls._criar_link(cls.a, {'tipo': 'OS', 'os_id': cls.os_a['id']})
        cls.link_os_b = cls._criar_link(cls.b, {'tipo': 'OS', 'os_id': cls.os_b['id']})
        cls.link_veic_a = cls._criar_link(cls.a, {'tipo': 'VEICULO', 'placa': 'AAA1A11'})

    @classmethod
    def _criar_link(cls, oficina, corpo):
        resposta = cls.c.post('/api/portal/links', headers=oficina['headers'], json=corpo)
        assert resposta.status_code == 200, resposta.text
        return resposta.json()

    @classmethod
    def _preparar_branding(cls):
        with closing(sqlite3.connect(config.AUTH_DB_PATH, timeout=20)) as db:
            db.executemany(
                'INSERT INTO tenant_config(tenant_id,chave,valor) VALUES (?,?,?) '
                'ON CONFLICT(tenant_id,chave) DO UPDATE SET valor=excluded.valor',
                [(cls.a['id'], 'branding_nome_exibicao', 'Oficina A Portal'),
                 (cls.a['id'], 'branding_telefone', '11988887777'),
                 (cls.a['id'], 'branding_logo', '/logo.png'),
                 (cls.b['id'], 'branding_nome_exibicao', cls.marcas['branding_b'])])
            db.commit()

    @classmethod
    def _preparar_fiscal(cls):
        resposta = cls.c.put('/api/admin/nfse/settings', headers=cls.a['headers'], json={
            'cnpj': cls.marcas['cnpj_digits'],
            'inscricao_municipal': cls.marcas['inscricao'],
            'codigo_servico': '123456'})
        assert resposta.status_code == 200, resposta.text
        cls.c.put('/api/admin/nfse/settings', headers=cls.b['headers'], json={
            'cnpj': cls.marcas['cnpj_digits'],
            'inscricao_municipal': cls.marcas['inscricao'] + '_B',
            'codigo_servico': '123456'})

    @classmethod
    def _preparar_dados_internos(cls):
        criado = cls.c.post('/api/users', headers=cls.a['headers'], json={
            'username': cls.marcas['usuario'], 'name': 'Mecanico Interno',
            'role': 'mecanico', 'password': 'SenhaTemporaria123!'})
        assert criado.status_code == 200, criado.text
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            db.execute('INSERT INTO bg_eventos(tenant_id,usuario_id,acao,alvo) VALUES (?,?,?,?)',
                       (cls.a['id'], 1, 'segredo_interno', cls.marcas['auditoria']))
            db.execute('INSERT INTO livro_caixa(tenant_id,data,tipo,categoria,descricao,valor) '
                       'VALUES (?,?,?,?,?,?)',
                       (cls.a['id'], '2026-01-01', 'ENTRADA', 'Outras Entradas',
                        cls.marcas['caixa'], 999999))
            db.execute('INSERT INTO bg_recebimentos(tenant_id,numero_os,valor_centavos,data,'
                       'metodo,chave) VALUES (?,?,?,?,?,?)',
                       (cls.a['id'], cls.os_a['numero'], 10000, '2026-01-01',
                        'PIX', cls.marcas['recebimento']))
            db.commit()

    @classmethod
    def _preparar_fotos(cls):
        enviadas = cls.c.post('/api/orders/%s/photos' % cls.os_a['numero'],
                              headers=cls.a['headers'],
                              files=[('files', ('publica.png', _png(), 'image/png')),
                                     ('files', ('privada.png', _png((250, 30, 40)), 'image/png'))])
        assert enviadas.status_code == 200, enviadas.text
        # A API devolve identificadores relativos; o banco guarda o caminho canônico.
        cls.foto_publica, cls.foto_privada = [
            str(Path(config.IMG_DIR).resolve() / f) for f in enviadas.json()['fotos']]
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            db.execute('UPDATE fotos SET publico_no_portal=1 WHERE tenant_id=? AND path=?',
                       (cls.a['id'], cls.foto_publica))
            db.commit()

    def setUp(self):
        portal.resetar_limites()

    def _json(self, token, query=''):
        return self.c.get('/v/%s%s' % (token, query),
                          headers={'Accept': 'application/json'})

    def test_token_da_oficina_a_resolve_so_dados_de_a(self):
        resposta = self._json(self.link_os_a['token'])
        self.assertEqual(resposta.status_code, 200, resposta.text)
        corpo = resposta.json()
        self.assertEqual(corpo['numero_os'], self.os_a['numero'])
        self.assertEqual(corpo['placa'], 'AAA1A11')
        self.assertEqual(corpo['oficina']['nome'], 'Oficina A Portal')
        self.assertEqual(corpo['total'], 551.0)
        self.assertEqual(corpo['desconto_aplicado'], 0.0)
        self.assertEqual(corpo['pecas'][0]['valor_unitario'], 125.5)
        self.assertEqual(corpo['servicos'][0]['valor_unitario'], 300.0)
        # Parâmetros da oficina B não mudam absolutamente nada no resultado.
        alterada = self._json(self.link_os_a['token'],
                              '?tenant_id=%s&os_id=%s&numero=%s&placa=%s&token=%s' % (
                                  self.b['id'], self.os_b['id'], self.os_b['numero'],
                                  self.marcas['placa_b'], self.link_os_b['token']))
        self.assertEqual(alterada.status_code, 200, alterada.text)
        self.assertEqual(alterada.json(), corpo)
        texto = alterada.text
        for chave in ('cliente_b', 'placa_b', 'defeito_b', 'peca_b', 'branding_b'):
            self.assertNotIn(self.marcas[chave], texto)

    def test_revogado_expirado_e_inexistente_tem_corpo_identico(self):
        ausente = self.c.get('/v/' + 'x' * 40)
        self.assertEqual(ausente.status_code, 404)
        revogada = self.c.post('/api/portal/links/%s/revoke' % self.link_veic_a['id'],
                               headers=self.a['headers'])
        self.assertEqual(revogada.status_code, 200, revogada.text)
        gone = self.c.get('/v/' + self.link_veic_a['token'])
        self.assertEqual(gone.status_code, 410)
        self.assertEqual(gone.content, ausente.content)
        # JSON também é idêntico, sem oficina/placa/OS.
        ausente_json = self._json('x' * 40)
        gone_json = self._json(self.link_veic_a['token'])
        self.assertEqual(ausente_json.status_code, 404)
        self.assertEqual(gone_json.status_code, 410)
        self.assertEqual(gone_json.content, ausente_json.content)
        self.assertEqual(gone_json.json(), {'detail': 'Link indisponível.'})
        for chave in ('cpf', 'cnpj', 'inscricao', 'placa_b', 'auditoria'):
            self.assertNotIn(self.marcas[chave], gone_json.text)
        # Expiração manual também devolve 410 com o mesmo corpo.
        link = self._criar_link(self.a, {'tipo': 'VEICULO', 'placa': 'EXP1A11'})
        passado = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            db.execute('UPDATE portal_links SET expira_em=? WHERE id=?',
                       (passado, link['id']))
            db.commit()
        expirada = self._json(link['token'])
        self.assertEqual(expirada.status_code, 410)
        self.assertEqual(expirada.content, ausente_json.content)

    def test_html_e_json_nao_tem_campos_proibidos_e_tem_valores(self):
        html = self.c.get('/v/' + self.link_os_a['token'])
        self.assertEqual(html.status_code, 200, html.text)
        dados = self._json(self.link_os_a['token']).json()
        texto = html.text + json.dumps(dados, ensure_ascii=False)
        for chave, valor in self.marcas.items():
            self.assertNotIn(valor, texto, 'campo proibido vazou: ' + chave)
        for obrigatorio in ('total', 'desconto_aplicado', 'valor_unitario',
                            'ORÇAMENTO', 'Orçamento sujeito a alteração',
                            'não substitui documento fiscal', 'Previsão A',
                            'Observação A', 'Peça A', 'Serviço A', 'AAA1A11',
                            'Ford', 'Ka', 'Azul', '12345', '00001'):
            self.assertIn(obrigatorio, texto, 'campo obrigatório ausente: ' + obrigatorio)
        # Diagnóstico só é liberado depois da aprovação do orçamento.
        self.assertNotIn('Trocar vela', texto)
        self.assertTrue(dados['orcamento_sujeito_a_alteracao'])
        self.assertEqual(len(dados['fotos']), 1)
        self.assertTrue(dados['fotos'][0].startswith('data:image/jpeg;base64,'))
        imagem = base64.b64decode(dados['fotos'][0].split(',', 1)[1])
        with Image.open(io.BytesIO(imagem)) as foto:
            self.assertLessEqual(max(foto.size), 900)
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            sinal = dict(db.execute('SELECT path,publico_no_portal FROM fotos '
                                    'WHERE tenant_id=?', (self.a['id'],)).fetchall())
        self.assertEqual(sinal.get(self.foto_publica), 1)
        self.assertEqual(sinal.get(self.foto_privada), 0)
        self.assertNotIn(self.link_os_a['token'], texto)
        self.assertNotIn(portal.hash_token(self.link_os_a['token']), texto)

    def test_headers_de_nao_cache_e_nao_indexacao_e_rate_limit(self):
        for resposta in (self.c.get('/v/' + self.link_os_b['token']),
                         self._json(self.link_os_b['token'])):
            self.assertEqual(resposta.status_code, 200, resposta.text)
            self.assertIn('no-store', resposta.headers['Cache-Control'])
            self.assertEqual(resposta.headers['Referrer-Policy'], 'no-referrer')
            self.assertEqual(resposta.headers['X-Robots-Tag'], 'noindex,nofollow')
            self.assertIn("default-src 'none'", resposta.headers['Content-Security-Policy'])
        link = self._criar_link(self.a, {'tipo': 'VEICULO', 'placa': 'RATE1A11'})
        portal.resetar_limites()
        for _ in range(portal.LIMITE_TOKEN):
            self.assertEqual(self._json(link['token']).status_code, 200)
        excedeu = self._json(link['token'])
        self.assertEqual(excedeu.status_code, 429)
        self.assertEqual(excedeu.headers['Retry-After'], '60')
        portal.resetar_limites()
        # Limite por IP: um token diferente por requisição, mesmo IP de origem.
        tokens = [self._criar_link(self.a, {'tipo': 'VEICULO',
                                           'placa': 'IP%03d11' % i})['token']
                  for i in range(portal.LIMITE_IP)]
        for token in tokens:
            self.assertEqual(self._json(token).status_code, 200)
        self.assertEqual(self._json(tokens[0]).status_code, 429)

    def test_regenerar_qr_invalida_antigo_na_mesma_transacao(self):
        antigo = self._criar_link(self.a, {'tipo': 'VEICULO', 'placa': 'ANT1A11'})
        novo = self._criar_link(self.a, {'tipo': 'VEICULO', 'placa': 'NOV1A11',
                                         'substituir_id': antigo['id']})
        self.assertNotEqual(antigo['token'], novo['token'])
        self.assertEqual(self._json(antigo['token']).status_code, 410)
        self.assertEqual(self._json(novo['token']).status_code, 200)
        # Falha na regeneração: nada é revogado (rollback da transação).
        falha = self.c.post('/api/portal/links', headers=self.a['headers'], json={
            'tipo': 'OS', 'os_id': self.os_b['id'], 'substituir_id': novo['id']})
        self.assertIn(falha.status_code, (403, 404, 422), falha.text)
        self.assertEqual(self._json(novo['token']).status_code, 200)
        itens = self.c.get('/api/portal/links', headers=self.a['headers']).json()['items']
        estados = {i['id']: i['situacao'] for i in itens}
        self.assertEqual(estados[antigo['id']], 'revogado')
        self.assertEqual(estados[novo['id']], 'ativo')

    def test_exclusao_de_os_revoga_link_imediatamente(self):
        os_temp = criar_os(self.c, self.a, 'OS temporaria ' + uuid.uuid4().hex[:6],
                           status='APROVADO')
        link = self._criar_link(self.a, {'tipo': 'OS', 'os_id': os_temp['id']})
        self.assertEqual(self._json(link['token']).status_code, 200)
        apagada = self.c.delete('/api/orders/' + os_temp['numero'], headers=self.a['headers'])
        self.assertEqual(apagada.status_code, 200, apagada.text)
        self.assertEqual(self._json(link['token']).status_code, 410)

    def test_os_finalizada_com_data_antiga_expira_link(self):
        os_temp = criar_os(self.c, self.a, 'OS finalizada ' + uuid.uuid4().hex[:6],
                           status='APROVADO')
        link = self._criar_link(self.a, {'tipo': 'OS', 'os_id': os_temp['id']})
        self.assertIsNone(link['expira_em'])
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            db.execute("UPDATE ordens_servico SET status='FINALIZADA',data='2020-01-01',"
                       "finalizada_em='2020-01-01T12:00:00+00:00' "
                       "WHERE tenant_id=? AND id=?", (self.a['id'], os_temp['id']))
            db.commit()
        expirada = self._json(link['token'])
        self.assertEqual(expirada.status_code, 410)
        self.assertEqual(expirada.content,
                         self._json('x' * 40).content)

    def test_pdf_tem_qr_apontando_para_v_token_e_nao_tem_token_em_texto(self):
        link = self._criar_link(self.a, {'tipo': 'VEICULO', 'placa': 'PDF1A11'})
        resposta = self.c.get(link['sticker_url'], headers=self.a['headers'])
        self.assertEqual(resposta.status_code, 200, resposta.text[:200])
        self.assertTrue(resposta.content.startswith(b'%PDF'))
        self.assertNotIn(link['token'].encode('ascii'), resposta.content)
        self.assertEqual(portal.qr_conteudo(link['token'], 'http://testserver'),
                         'http://testserver/v/' + link['token'])
        outro = self._criar_link(self.a, {'tipo': 'VEICULO', 'placa': 'PDF2A11'})
        outro_pdf = self.c.get(outro['sticker_url'], headers=self.a['headers']).content
        self.assertNotEqual(resposta.content, outro_pdf)
        self.assertEqual(self.c.get(link['sticker_url'], headers=self.b['headers']).status_code,
                         404)
        self.assertEqual(self.c.get(link['sticker_url']).status_code, 401)

    def test_token_claro_nao_vaza_em_listagem_auditoria_nem_banco(self):
        token = self.link_os_a['token']
        lista = self.c.get('/api/portal/links', headers=self.a['headers'])
        self.assertEqual(lista.status_code, 200, lista.text)
        self.assertNotIn(token, lista.text)
        self.assertNotIn(portal.hash_token(token), lista.text)
        for item in lista.json()['items']:
            self.assertNotIn('token', item)
            self.assertNotIn('token_hash', item)
            self.assertNotIn('sticker_pdf', item)
        auditoria = self.c.get('/api/audit/access', headers=self.a['headers'])
        self.assertNotIn(token, auditoria.text)
        with closing(sqlite3.connect(config.AUTH_DB_PATH, timeout=20)) as db:
            linhas = db.execute('SELECT detail FROM audit WHERE tenant_id=?',
                                (self.a['id'],)).fetchall()
        self.assertFalse(any(token in str(l[0]) for l in linhas))
        self.assertNotIn(token, self.c.get('/v/' + token).text)


    def test_os_legada_sem_finalizada_em_nao_renova_expiracao(self):
        os_legada = criar_os(self.c, self.a, 'OS legada ' + uuid.uuid4().hex[:6],
                             status='APROVADO')
        link = self._criar_link(self.a, {'tipo': 'OS', 'os_id': os_legada['id']})
        token = link['token']
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            db.execute("UPDATE ordens_servico SET status='FINALIZADA',finalizada_em='' "
                       "WHERE tenant_id=? AND id=?", (self.a['id'], os_legada['id']))
            db.execute('UPDATE portal_links SET expira_em=NULL WHERE id=?', (link['id'],))
            db.commit()
        # Primeiro acesso: fallback gravado uma única vez.
        self.assertEqual(self._json(token).status_code, 200)
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            primeiro = db.execute('SELECT expira_em FROM portal_links WHERE id=?',
                                  (link['id'],)).fetchone()[0]
        self.assertTrue(primeiro)
        # Prazo já vencido: acessos repetidos NÃO podem renová-lo.
        passado = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            db.execute('UPDATE portal_links SET expira_em=? WHERE id=?',
                       (passado, link['id']))
            db.commit()
        for _ in range(3):
            self.assertEqual(self._json(token).status_code, 410)
            with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
                atual = db.execute('SELECT expira_em FROM portal_links WHERE id=?',
                                   (link['id'],)).fetchone()[0]
            self.assertEqual(atual, passado)

    def test_reabrir_limpa_expiracao_sem_precisar_de_acesso_publico(self):
        os_temp = criar_os(self.c, self.a, 'OS reap ' + uuid.uuid4().hex[:6],
                           status='APROVADO')
        link = self._criar_link(self.a, {'tipo': 'OS', 'os_id': os_temp['id']})
        atual = self.c.get('/api/orders/' + os_temp['numero'],
                           headers=self.a['headers']).json()
        atual['status'] = 'FINALIZADA'
        finalizada = self.c.put('/api/orders/' + os_temp['numero'],
                                headers=self.a['headers'], json=atual)
        self.assertEqual(finalizada.status_code, 200, finalizada.text)
        passado = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            db.execute('UPDATE portal_links SET expira_em=? WHERE id=?',
                       (passado, link['id']))
            db.commit()

        def situacao():
            itens = self.c.get('/api/portal/links', headers=self.a['headers']).json()['items']
            return next(i for i in itens if i['id'] == link['id'])

        self.assertEqual(situacao()['situacao'], 'expirado')
        atual = self.c.get('/api/orders/' + os_temp['numero'],
                           headers=self.a['headers']).json()
        atual['status'] = 'APROVADO'
        reaberta = self.c.put('/api/orders/' + os_temp['numero'],
                              headers=self.a['headers'], json=atual)
        self.assertEqual(reaberta.status_code, 200, reaberta.text)
        # Nenhuma chamada a /v/ entre a reabertura e a listagem.
        self.assertIsNone(situacao()['expira_em'])
        self.assertEqual(situacao()['situacao'], 'ativo')

    def test_reabertura_e_refinalizacao_renovam_validade(self):
        os_temp = criar_os(self.c, self.a, 'OS ciclo ' + uuid.uuid4().hex[:6],
                           status='APROVADO')
        link = self._criar_link(self.a, {'tipo': 'OS', 'os_id': os_temp['id']})
        token = link['token']

        def mudar_status(status):
            atual = self.c.get('/api/orders/' + os_temp['numero'],
                               headers=self.a['headers']).json()
            atual['status'] = status
            resposta = self.c.put('/api/orders/' + os_temp['numero'],
                                  headers=self.a['headers'], json=atual)
            self.assertEqual(resposta.status_code, 200, resposta.text)

        mudar_status('FINALIZADA')
        self.assertEqual(self._json(token).status_code, 200)
        antigo = datetime.now(timezone.utc) - timedelta(days=40)
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            db.execute('UPDATE ordens_servico SET finalizada_em=? '
                       'WHERE tenant_id=? AND id=?',
                       (antigo.isoformat(), self.a['id'], os_temp['id']))
            db.execute('UPDATE portal_links SET expira_em=? WHERE id=?',
                       ((datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
                        link['id']))
            db.commit()
        self.assertEqual(self._json(token).status_code, 410)
        # Reabre e finaliza de novo pela API: o prazo é reiniciado.
        mudar_status('APROVADO')
        mudar_status('FINALIZADA')
        self.assertEqual(self._json(token).status_code, 200)
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            expira = db.execute('SELECT expira_em FROM portal_links WHERE id=?',
                                (link['id'],)).fetchone()[0]
        renovada = datetime.fromisoformat(expira)
        agora = datetime.now(timezone.utc)
        self.assertGreater(renovada, agora + timedelta(days=29))
        self.assertLessEqual(renovada, agora + timedelta(days=31))
        self.assertEqual((renovada.hour, renovada.minute, renovada.second),
                         (23, 59, 59))

    def test_origem_sem_config_e_503_sem_linha_orfa(self):
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            antes = db.execute('SELECT COUNT(*) FROM portal_links WHERE tenant_id=?',
                               (self.a['id'],)).fetchone()[0]
        with mock.patch.dict(os.environ, {'BG_PORTAL_PUBLIC_URL': '',
                                          'BG_PORTAL_DEV_ALLOW_HOST': ''}):
            resposta = self.c.post('/api/portal/links', headers=self.a['headers'],
                                   json={'tipo': 'VEICULO', 'placa': 'SEM1A11'})
        self.assertEqual(resposta.status_code, 503, resposta.text)
        self.assertIn('BG_PORTAL_PUBLIC_URL', resposta.json()['detail'])
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            depois = db.execute('SELECT COUNT(*) FROM portal_links WHERE tenant_id=?',
                                (self.a['id'],)).fetchone()[0]
        self.assertEqual(depois, antes)

    def test_finalizacao_de_os_antiga_usa_instante_da_finalizacao(self):
        # OS aberta em 2020, finalizada hoje: o link NÃO pode expirar na hora.
        antiga = criar_os(self.c, self.a, 'OS antiga ' + uuid.uuid4().hex[:6],
                          status='APROVADO', data='2020-01-01')
        link = self._criar_link(self.a, {'tipo': 'OS', 'os_id': antiga['id']})
        self.assertIsNone(link['expira_em'])
        atual = self.c.get('/api/orders/' + antiga['numero'],
                           headers=self.a['headers']).json()
        atual['status'] = 'FINALIZADA'
        resposta = self.c.put('/api/orders/' + antiga['numero'],
                              headers=self.a['headers'], json=atual)
        self.assertEqual(resposta.status_code, 200, resposta.text)
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            finalizada = db.execute('SELECT finalizada_em FROM ordens_servico '
                                    'WHERE tenant_id=? AND id=?',
                                    (self.a['id'], antiga['id'])).fetchone()[0]
        self.assertTrue(finalizada)
        itens = self.c.get('/api/portal/links', headers=self.a['headers']).json()['items']
        expira = datetime.fromisoformat(next(i['expira_em'] for i in itens
                                             if i['id'] == link['id']))
        agora = datetime.now(timezone.utc)
        self.assertGreater(expira, agora + timedelta(days=29))
        self.assertLessEqual(expira, agora + timedelta(days=31))
        self.assertEqual((expira.hour, expira.minute, expira.second), (23, 59, 59))
        self.assertEqual(self._json(link['token']).status_code, 200)

    def test_fronteiras_de_30_e_180_dias(self):
        veiculo = self._criar_link(self.a, {'tipo': 'VEICULO', 'placa': '180D111'})
        expira = datetime.fromisoformat(veiculo['expira_em'])
        agora = datetime.now(timezone.utc)
        self.assertGreater(expira, agora + timedelta(days=179))
        self.assertLessEqual(expira, agora + timedelta(days=180))
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            db.execute('UPDATE portal_links SET expira_em=? WHERE id=?',
                       ((agora + timedelta(seconds=2)).isoformat(), veiculo['id']))
            db.commit()
        self.assertEqual(self._json(veiculo['token']).status_code, 200)
        with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
            db.execute('UPDATE portal_links SET expira_em=? WHERE id=?',
                       ((agora - timedelta(seconds=2)).isoformat(), veiculo['id']))
            db.commit()
        self.assertEqual(self._json(veiculo['token']).status_code, 410)

        os_temp = criar_os(self.c, self.a, 'OS fronteira ' + uuid.uuid4().hex[:6],
                           status='APROVADO')
        link = self._criar_link(self.a, {'tipo': 'OS', 'os_id': os_temp['id']})
        agora = datetime.now(timezone.utc)
        for dias, esperado in ((29, 200), (31, 410)):
            finalizada = (agora - timedelta(days=dias)).isoformat()
            with closing(sqlite3.connect(config.DB_PATH, timeout=20)) as db:
                db.execute("UPDATE ordens_servico SET status='FINALIZADA',finalizada_em=? "
                           "WHERE tenant_id=? AND id=?",
                           (finalizada, self.a['id'], os_temp['id']))
                db.execute('UPDATE portal_links SET expira_em=NULL,revogado_em=NULL WHERE id=?',
                           (link['id'],))
                db.commit()
            self.assertEqual(self._json(link['token']).status_code, esperado)

    def test_token_nunca_aparece_em_logs_de_acesso(self):
        token = self.link_os_b['token']
        with self.assertLogs('revix.access', level='INFO') as capturado:
            self.assertEqual(self.c.get('/v/' + token).status_code, 200)
        texto = '\n'.join(capturado.output)
        self.assertNotIn(token, texto)
        self.assertIn('/v/hash:', texto)
        registro = logging.LogRecord('uvicorn.access', logging.INFO, __file__, 1,
                                     'GET %s HTTP/1.1', ('/v/' + token,), None)
        portal.RedacaoTokenFilter().filter(registro)
        self.assertNotIn(token, registro.getMessage())
        self.assertIn('hash:', registro.getMessage())
        self.assertNotIn(token, portal.redactar_caminho('/v/x?token=' + token))

    def test_rate_limit_e_compartilhado_entre_threads(self):
        link = self._criar_link(self.a, {'tipo': 'VEICULO', 'placa': 'THR1A11'})
        portal.resetar_limites()

        def consultar(_):
            return self._json(link['token']).status_code

        with ThreadPoolExecutor(max_workers=4) as pool:
            resultados = list(pool.map(consultar, range(portal.LIMITE_TOKEN + 10)))
        self.assertEqual(resultados.count(200), portal.LIMITE_TOKEN)
        self.assertEqual(resultados.count(429), 10)

    def test_origem_do_qr_ignora_host_da_requisicao(self):
        resposta = self.c.post('/api/portal/links',
                               headers={**self.a['headers'], 'Host': 'evil.example'},
                               json={'tipo': 'VEICULO', 'placa': 'HST1A11'})
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertTrue(resposta.json()['url'].startswith('http://testserver/v/'))
        self.assertNotIn('evil.example', resposta.text)
        with mock.patch.dict(os.environ, {'BG_PORTAL_PUBLIC_URL': '',
                                          'BG_PORTAL_DEV_ALLOW_HOST': ''}):
            with self.assertRaises(RuntimeError):
                main._portal_base_url(None, obrigatoria=True)
            self.assertEqual(main._portal_base_url(None, obrigatoria=False), '')

    def test_redacao_de_documentos_em_texto_livre(self):
        amostras = ('529.982.247-25', '529 982 247 25', '52998224725',
                    '11.222.333/0001-81', '11 222 333 0001 81', '11222333000181')
        for amostra in amostras:
            with self.subTest(amostra=amostra):
                limpo = portal._limpar_texto('texto ' + amostra + ' fim')
                self.assertNotIn('52998224725', limpo)
                self.assertNotIn('11222333000181', limpo)
                self.assertIn('texto', limpo)


class PortalMigracaoTests(unittest.TestCase):
    def test_migracao_004_com_backup_e_idempotente(self):
        from migrations.portal import MIGRATION_ID, migrate_portal
        with tempfile.TemporaryDirectory(prefix='bg-portal-mig-') as pasta:
            auth = str(Path(pasta) / 'usuarios.db')
            shop = str(Path(pasta) / 'oficina.db')
            with closing(sqlite3.connect(auth)) as db:
                db.execute('CREATE TABLE bg_migrations (id TEXT PRIMARY KEY, '
                           'aplicado_em TEXT NOT NULL)')
            with closing(sqlite3.connect(shop)) as db:
                db.execute('CREATE TABLE bg_migrations (id TEXT PRIMARY KEY, '
                           'aplicado_em TEXT NOT NULL)')
                db.execute('CREATE TABLE ordens_servico (id INTEGER PRIMARY KEY, '
                           'numero TEXT, tenant_id INTEGER)')
            resultado = migrate_portal(auth, shop)
            self.assertTrue(resultado['aplicado'])
            self.assertTrue(resultado['backups'])
            with closing(sqlite3.connect(shop)) as db:
                colunas = {r[1] for r in db.execute('PRAGMA table_info(portal_links)')}
                os_colunas = {r[1] for r in db.execute('PRAGMA table_info(ordens_servico)')}
                marcadores = {r[0] for r in db.execute('SELECT id FROM bg_migrations')}
                tabelas = {r[0] for r in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({'tenant_id', 'tipo', 'os_id', 'placa', 'token_hash',
                             'criado_por', 'criado_em', 'expira_em', 'revogado_em',
                             'ultimo_acesso_em'} <= colunas)
            self.assertTrue({'previsao', 'observacoes', 'finalizada_em'} <= os_colunas)
            self.assertIn('portal_rate_limits', tabelas)
            self.assertIn(MIGRATION_ID, marcadores)
            self.assertFalse(migrate_portal(auth, shop)['aplicado'])


if __name__ == '__main__':
    unittest.main()
