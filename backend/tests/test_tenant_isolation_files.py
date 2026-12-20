# -*- coding: utf-8 -*-
"""Fase 2/T4: anexos por tenant; token A nunca grava/aceita IMG_DIR/<tenant_b>."""
import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
import uuid
from contextlib import closing
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / 'legacy'))
if 'BG_DATA_DIR' not in os.environ:
    os.environ['BG_DATA_DIR'] = tempfile.mkdtemp(prefix='bg-t4-files-')

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

import backup_manager  # noqa: E402
import config  # noqa: E402
import main  # noqa: E402
import fotos_store  # noqa: E402
from database import services as svc  # noqa: E402
from security.access import authorize  # noqa: E402
from utils import photos  # noqa: E402


class _Upload:
    def __init__(self, blob):
        self._blob = blob

    def getvalue(self):
        return self._blob


def _png():
    buffer = io.BytesIO()
    Image.new('RGB', (4, 4), (200, 10, 20)).save(buffer, format='PNG')
    return buffer.getvalue()


class TenantIsolationFilesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app)
        if not cls.client.get('/api/health').json()['initialized']:
            resposta = cls.client.post('/api/setup', json={
                'tenant': {'slug': 'revix', 'nome': 'Revix'},
                'admin': {'username': 'admin', 'name': 'Admin',
                          'password': 'AdminSenhaComplexa123!'}})
            assert resposta.status_code == 200, resposta.text
        if not main.store.plataforma_configurada():
            main.store.criar_admin_plataforma('plataforma', 'Plataforma',
                                              'plataforma@example.com', 'PlatSenha123!')
        token = main.store.platform_login('plataforma', 'PlatSenha123!')
        cls.ph = {'Authorization': 'Bearer ' + token}
        cls.a = cls._criar_oficina()
        cls.b = cls._criar_oficina()

    @classmethod
    def _criar_oficina(cls):
        marca = uuid.uuid4().hex[:10]
        resposta = cls.client.post('/api/platform/tenants', headers=cls.ph, json={
            'nome': 'Arquivos ' + marca, 'slug': 'arquivos-' + marca,
            'admin': {'username': 'admin.' + marca, 'nome': 'Admin ' + marca,
                      'email': '%s@example.com' % marca, 'password': 'SenhaArquivos123!'}})
        assert resposta.status_code == 200, resposta.text
        dados = resposta.json()
        login = cls.client.post('/api/auth/login', json={
            'tenant': dados['slug'], 'username': 'admin.' + marca,
            'password': 'SenhaArquivos123!'})
        assert login.status_code == 200, login.text
        return {'id': int(dados['id']), 'slug': dados['slug'],
                'token': login.json()['token'],
                'headers': {'Authorization': 'Bearer ' + login.json()['token']}}

    def _salvar_foto(self, oficina, token=None, sem_token=False):
        cache = {}
        usado = None if sem_token else (token if token is not None else oficina['token'])
        caminhos = photos.save_photos(oficina['id'], [_Upload(_png())], cache, usado)
        return caminhos[0]

    def test_fotos_ficam_na_pasta_do_tenant_e_registradas(self):
        caminho_a = self._salvar_foto(self.a)
        caminho_b = self._salvar_foto(self.b)
        self.assertEqual(Path(caminho_a).parent, (Path(config.IMG_DIR).resolve() / str(self.a['id'])))
        self.assertEqual(Path(caminho_b).parent, (Path(config.IMG_DIR).resolve() / str(self.b['id'])))
        self.assertTrue(Path(caminho_a).is_file())
        self.assertTrue(Path(caminho_b).is_file())
        self.assertTrue(fotos_store.permite_path(self.a['id'], caminho_a))
        self.assertTrue(fotos_store.permite_path(self.b['id'], caminho_b))
        # Mesmo arquivo físico do tenant B não é aceito como anexo do tenant A.
        self.assertFalse(fotos_store.permite_path(self.a['id'], caminho_b))
        self.assertFalse(fotos_store.permite_path(self.b['id'], caminho_a))

        os_a = self.client.post('/api/orders', headers=self.a['headers'], json={
            'cliente_nome': 'Cliente Fotos A', 'status': 'APROVADO', 'fotos': [caminho_a]})
        self.assertEqual(os_a.status_code, 200, os_a.text)
        numero_a = os_a.json()['numero']
        self.assertEqual(os_a.json()['fotos'], [main.svc.publico_foto(caminho_a)])
        self.assertEqual(fotos_store.listar_paths(self.a['id'], numero_a), [caminho_a])
        self.assertEqual(fotos_store.listar_paths(self.b['id'], numero_a), [])
        self.assertEqual(self.client.get('/api/orders/' + numero_a,
                                         headers=self.a['headers']).json()['fotos'], [main.svc.publico_foto(caminho_a)])

        invalida = self.client.post('/api/orders', headers=self.a['headers'], json={
            'cliente_nome': 'Cliente Fotos Invalida', 'status': 'APROVADO', 'fotos': [caminho_b]})
        self.assertEqual(invalida.status_code, 422, invalida.text)
        with self.assertRaises(ValueError):
            svc.salvar_ou_atualizar_os(self.a['id'], {
                'cliente_nome': 'Cliente B', 'status': 'APROVADO', 'fotos': [caminho_b]},
                self.a['token'])

    def _registrar_anexo_legado(self, oficina):
        """Simula caminho legado na raiz de IMG_DIR, já registrado e público."""
        caminho = Path(config.IMG_DIR).resolve() / ('legado-%s.jpg' % uuid.uuid4().hex)
        caminho.write_bytes(b'conteudo-legado')
        with closing(sqlite3.connect(config.DB_PATH)) as db:
            db.execute('INSERT INTO fotos(tenant_id,os_numero,path,publico_no_portal) '
                       'VALUES (?,?,?,1)', (oficina['id'], '', str(caminho)))
            db.commit()
        return str(caminho)

    def test_anexo_legado_pode_ser_editado_e_mantem_flag_publico(self):
        caminho = self._registrar_anexo_legado(self.a)
        self.assertTrue(fotos_store.permite_path(self.a['id'], caminho))
        self.assertFalse(fotos_store.permite_path(self.b['id'], caminho))
        criada = self.client.post('/api/orders', headers=self.a['headers'], json={
            'cliente_nome': 'Cliente Legado A', 'status': 'APROVADO', 'fotos': [caminho]})
        self.assertEqual(criada.status_code, 200, criada.text)
        numero = criada.json()['numero']
        self.assertEqual(self.client.get('/api/orders/' + numero,
                                         headers=self.a['headers']).json()['fotos'], [main.svc.publico_foto(caminho)])
        atual = self.client.get('/api/orders/' + numero, headers=self.a['headers']).json()
        atualizada = self.client.put('/api/orders/' + numero, headers=self.a['headers'], json=atual)
        self.assertEqual(atualizada.status_code, 200, atualizada.text)
        with closing(sqlite3.connect(config.DB_PATH)) as db:
            flag = db.execute('SELECT publico_no_portal FROM fotos WHERE tenant_id=? '
                              'AND os_numero=? AND path=?',
                              (self.a['id'], numero, caminho)).fetchone()
        self.assertIsNotNone(flag)
        self.assertEqual(flag[0], 1)

    def test_mesmo_path_nao_fica_em_duas_os_do_mesmo_tenant(self):
        oficina = self.a
        caminho = self._salvar_foto(oficina)
        primeira = self.client.post('/api/orders', headers=oficina['headers'], json={
            'cliente_nome': 'OS X', 'status': 'APROVADO', 'fotos': [caminho]})
        self.assertEqual(primeira.status_code, 200, primeira.text)
        numero_x = primeira.json()['numero']
        with closing(sqlite3.connect(config.DB_PATH)) as db:
            db.execute('UPDATE fotos SET publico_no_portal=1 WHERE tenant_id=? '
                       'AND os_numero=? AND path=?', (oficina['id'], numero_x, caminho))
            db.commit()
        segunda = self.client.post('/api/orders', headers=oficina['headers'], json={
            'cliente_nome': 'OS Y', 'status': 'APROVADO', 'fotos': [caminho]})
        self.assertEqual(segunda.status_code, 200, segunda.text)
        numero_y = segunda.json()['numero']
        self.assertNotEqual(numero_x, numero_y)
        with closing(sqlite3.connect(config.DB_PATH)) as db:
            linhas = db.execute('SELECT os_numero,publico_no_portal FROM fotos '
                                'WHERE tenant_id=? AND path=?',
                                (oficina['id'], caminho)).fetchall()
        self.assertEqual(linhas, [(numero_y, 1)])
        self.assertEqual(self.client.get('/api/orders/' + numero_x,
                                         headers=oficina['headers']).json()['fotos'], [])
        self.assertEqual(self.client.get('/api/orders/' + numero_y,
                                         headers=oficina['headers']).json()['fotos'], [main.svc.publico_foto(caminho)])

    def test_backup_por_oficina_nao_contem_dados_da_outra(self):
        cliente_b = 'Cliente Backup B ' + uuid.uuid4().hex[:6]
        chave_b = 'pix-backup-b-' + uuid.uuid4().hex[:6]
        criada_b = self.client.post('/api/orders', headers=self.b['headers'], json={
            'cliente_nome': cliente_b, 'status': 'APROVADO',
            'servicos_lista': [{'descricao': 'Serviço B', 'qtd': 1, 'valor_unitario': 100}]})
        self.assertEqual(criada_b.status_code, 200, criada_b.text)
        self.assertEqual(self.client.post('/api/finance/payments', headers=self.b['headers'], json={
            'numero_os': criada_b.json()['numero'], 'valor': 7, 'data': '20/11/2026',
            'metodo': 'PIX', 'chave': chave_b}).status_code, 200)
        foto_b = self._salvar_foto(self.b)
        foto_a = self._salvar_foto(self.a)

        payload = backup_manager.backup_tenant(self.a['id'])
        self.assertEqual(payload['tenant_id'], self.a['id'])
        for tabela, linhas in payload['oficina'].items():
            for linha in linhas:
                with self.subTest(tabela=tabela):
                    self.assertEqual(linha['tenant_id'], self.a['id'])
        for tabela, linhas in payload['acessos'].items():
            for linha in linhas:
                with self.subTest(tabela=tabela):
                    self.assertEqual(linha['tenant_id'], self.a['id'])
        texto = json.dumps(payload, ensure_ascii=False)
        self.assertNotIn(cliente_b, texto)
        self.assertNotIn(chave_b, texto)
        self.assertNotIn(Path(foto_b).name, texto)
        self.assertIn(Path(foto_a).name, texto)
        self.assertTrue(all(not nome.startswith('%s/' % self.b['id'])
                            for nome in payload['fotos_arquivos']))

    def token_de_outra_oficina_nao_grava(self):
        with self.assertRaises(PermissionError):
            self._salvar_foto(self.a, token=self.b['token'])
        with self.assertRaises(PermissionError):
            self._salvar_foto(self.a, sem_token=True)

    def test_token_sem_tenant_e_token_de_outra_oficina_nao_gravam(self):
        self.token_de_outra_oficina_nao_grava()
        # Sem streamlit instalado/importado: não existe sessão implícita.
        with self.assertRaises(PermissionError):
            authorize('os.write', None, self.a['id'])
