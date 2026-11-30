# -*- coding: utf-8 -*-
"""Fase 3 (revisão): refresh rotacionado, reuso, logout e concorrência."""
import hashlib
import sqlite3
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from unittest import mock

import config
from security import store as store_mod
from _fase3_common import (SENHA_FINAL, cliente, criar_oficina, criar_usuario,
                           garantir_base)


def _expirar_access(token):
    """Força a expiração da sessão sem senha nem sleep."""
    with closing(sqlite3.connect(config.AUTH_DB_PATH, timeout=20)) as db:
        antigo = time.time() - 10 * 60 * 60
        db.execute('UPDATE sessions SET created=?,touched=? WHERE token_hash=?',
                   (antigo, antigo, hashlib.sha256(token.encode()).hexdigest()))
        db.commit()


class RefreshFase3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        cls.ph = garantir_base(cls.c)
        cls.oficina = criar_oficina(cls.c, cls.ph, 'refresh')
        cls.outro_usuario = criar_usuario(cls.c, cls.oficina, 'gerente', 'outro')

    def _login(self):
        return self.c.post('/api/auth/login', json={
            'tenant': self.oficina['slug'], 'username': self.oficina['usuario'],
            'password': 'SenhaFase3_123!'}).json()

    def test_login_devolve_refresh_sem_guardar_token_bruto(self):
        self.assertTrue(self.oficina['refresh'])
        with closing(sqlite3.connect(config.AUTH_DB_PATH)) as db:
            hashes = [r[0] for r in db.execute('SELECT token_hash FROM refresh_tokens')]
        self.assertNotIn(self.oficina['refresh'], hashes)
        self.assertGreaterEqual(len(hashes), 1)

    def test_access_expirado_renova_sem_senha_e_reuso_mata_familia(self):
        c = self.c
        antigo = self._login()
        _expirar_access(antigo['token'])
        self.assertEqual(c.get('/api/orders',
                               headers={'Authorization': 'Bearer ' + antigo['token']}).status_code,
                         401)
        renovado = c.post('/api/auth/refresh',
                          json={'refresh_token': antigo['refresh_token']})
        self.assertEqual(renovado.status_code, 200, renovado.text)
        novo = renovado.json()
        self.assertEqual(set(novo) & {'token', 'refresh_token', 'user', 'expires_in'},
                         {'token', 'refresh_token', 'user', 'expires_in'})
        self.assertNotEqual(novo['refresh_token'], antigo['refresh_token'])
        self.assertEqual(c.get('/api/orders',
                               headers={'Authorization': 'Bearer ' + novo['token']}).status_code,
                         200)

        # Após a janela de replay, reuso confirmado quebra a família inteira.
        with mock.patch.object(store_mod, 'REFRESH_GRACE_SECONDS', 0.1), \
                mock.patch.object(store_mod, 'REFRESH_REPLAY_SECONDS', 0.1):
            time.sleep(0.2)
            reuso = c.post('/api/auth/refresh',
                           json={'refresh_token': antigo['refresh_token']})
            self.assertEqual(reuso.status_code, 401, reuso.text)
            # Todos os tokens da família foram revogados (inclusive o novo).
            self.assertEqual(c.post('/api/auth/refresh',
                                    json={'refresh_token': novo['refresh_token']}).status_code,
                             401)
        self.assertEqual(c.get('/api/orders',
                               headers={'Authorization': 'Bearer ' + novo['token']}).status_code,
                         401)
        self.assertTrue(self._login()['token'])

    def test_refresh_concorrente_dentro_da_gracao_devolve_mesmo_par(self):
        emitido = self._login()
        def renovar(_):
            return self.c.post('/api/auth/refresh',
                               json={'refresh_token': emitido['refresh_token']})
        with ThreadPoolExecutor(max_workers=2) as pool:
            respostas = list(pool.map(renovar, range(2)))
        self.assertTrue(all(r.status_code == 200 for r in respostas),
                        [r.text for r in respostas])
        self.assertEqual(respostas[0].json()['refresh_token'],
                         respostas[1].json()['refresh_token'])
        self.assertEqual(respostas[0].json()['token'], respostas[1].json()['token'])
        # A família não foi morta: o par devolvido continua válido.
        self.assertEqual(self.c.get('/api/orders', headers={
            'Authorization': 'Bearer ' + respostas[0].json()['token']}).status_code, 200)

    def test_refresh_da_plataforma_funciona_sem_tenant_de_oficina(self):
        c = self.c
        login = c.post('/api/platform/login', json={
            'username': 'plataforma', 'password': 'PlatSenha123!'})
        self.assertEqual(login.status_code, 200, login.text)
        emitido = login.json()
        self.assertTrue(emitido['user']['is_platform'])
        self.assertIsNone(emitido['user']['tenant_id'])
        _expirar_access(emitido['token'])
        renovado = c.post('/api/auth/refresh',
                          json={'refresh_token': emitido['refresh_token']})
        self.assertEqual(renovado.status_code, 200, renovado.text)
        self.assertEqual(c.get('/api/auth/me', headers={
            'Authorization': 'Bearer ' + renovado.json()['token']}).status_code, 200)
        self.assertEqual(c.get('/api/orders', headers={
            'Authorization': 'Bearer ' + renovado.json()['token']}).status_code, 403)

    def test_logout_sem_refresh_token_revoga_todos_os_refresh(self):
        c = self.c
        emitido = self._login()
        resposta = c.post('/api/auth/logout', headers={
            'Authorization': 'Bearer ' + emitido['token']}, json={})
        self.assertEqual(resposta.status_code, 200, resposta.text)
        with mock.patch.object(store_mod, 'REFRESH_GRACE_SECONDS', 0.1):
            time.sleep(0.2)
            self.assertEqual(c.post('/api/auth/refresh', json={
                'refresh_token': emitido['refresh_token']}).status_code, 401)

    def test_logout_com_refresh_de_outro_usuario_nao_revoga_o_alheio(self):
        c = self.c
        dono = self._login()
        alheio = self.outro_usuario
        resposta = c.post('/api/auth/logout', headers={
            'Authorization': 'Bearer ' + dono['token']},
            json={'refresh_token': alheio['refresh']})
        self.assertEqual(resposta.status_code, 200, resposta.text)
        with closing(sqlite3.connect(config.AUTH_DB_PATH)) as db:
            auditado = db.execute("SELECT COUNT(*) FROM audit WHERE action='refresh_alheio_ignorado'").fetchone()[0]
        self.assertGreaterEqual(auditado, 1)
        with mock.patch.object(store_mod, 'REFRESH_GRACE_SECONDS', 0.1):
            time.sleep(0.2)
            # Refresh do outro usuário continua válido; o do dono não.
            self.assertEqual(c.post('/api/auth/refresh', json={
                'refresh_token': alheio['refresh']}).status_code, 200)
            self.assertEqual(c.post('/api/auth/refresh', json={
                'refresh_token': dono['refresh_token']}).status_code, 401)

    def test_logout_com_refresh_proprio_revoga_familia(self):
        c = self.c
        emitido = self._login()
        resposta = c.post('/api/auth/logout', headers={
            'Authorization': 'Bearer ' + emitido['token']},
            json={'refresh_token': emitido['refresh_token']})
        self.assertEqual(resposta.status_code, 200, resposta.text)
        with mock.patch.object(store_mod, 'REFRESH_GRACE_SECONDS', 0.1):
            time.sleep(0.2)
            self.assertEqual(c.post('/api/auth/refresh', json={
                'refresh_token': emitido['refresh_token']}).status_code, 401)

    def test_replay_nao_ressuscita_apos_revogacao_definitiva(self):
        c = self.c
        tokens = []
        # Logout sem token
        emitido = self._login()
        c.post('/api/auth/logout', headers={
            'Authorization': 'Bearer ' + emitido['token']}, json={})
        tokens.append(emitido['refresh_token'])
        # Troca de senha (revoga família do outro usuário)
        troca = c.post('/api/auth/password', headers=self.outro_usuario['headers'], json={
            'old_password': SENHA_FINAL, 'new_password': 'OutraSenha123!'})
        self.assertEqual(troca.status_code, 200, troca.text)
        tokens.append(self.outro_usuario['refresh'])
        # Desativação de tenant
        oficina = criar_oficina(c, self.ph, 'desativada')
        patch = c.patch('/api/platform/tenants/%d' % oficina['id'],
                        headers=self.ph, json={'ativo': False})
        self.assertEqual(patch.status_code, 200, patch.text)
        tokens.append(oficina['refresh'])

        for token in tokens:
            with self.subTest(token=token[:8]), \
                    mock.patch.object(store_mod, 'REFRESH_GRACE_SECONDS', 5), \
                    mock.patch.object(store_mod, 'REFRESH_REPLAY_SECONDS', 300):
                resposta = c.post('/api/auth/refresh', json={'refresh_token': token})
                self.assertEqual(resposta.status_code, 401, resposta.text)

    def test_logout_sem_token_apaga_outras_sessoes(self):
        c = self.c
        primeira = self._login()
        segunda = self._login()
        self.assertEqual(c.get('/api/orders', headers={
            'Authorization': 'Bearer ' + segunda['token']}).status_code, 200)
        self.assertEqual(c.post('/api/auth/logout', headers={
            'Authorization': 'Bearer ' + primeira['token']}, json={}).status_code, 200)
        self.assertEqual(c.get('/api/orders', headers={
            'Authorization': 'Bearer ' + segunda['token']}).status_code, 401)

    def test_replay_persistido_funciona_sem_cache_local(self):
        c = self.c
        antigo = self._login()
        renovado = c.post('/api/auth/refresh', json={
            'refresh_token': antigo['refresh_token']})
        self.assertEqual(renovado.status_code, 200, renovado.text)
        store_mod._ROTATIONS.clear()  # simula outro worker
        with mock.patch.object(store_mod, 'REFRESH_GRACE_SECONDS', 0):
            replay = c.post('/api/auth/refresh', json={
                'refresh_token': antigo['refresh_token']})
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(replay.json()['refresh_token'], renovado.json()['refresh_token'])
        self.assertEqual(replay.json()['token'], renovado.json()['token'])

    def test_replay_exige_conta_utilizavel(self):
        c = self.c
        antigo = self._login()
        self.assertEqual(c.post('/api/auth/refresh', json={
            'refresh_token': antigo['refresh_token']}).status_code, 200)
        store_mod._ROTATIONS.clear()
        with closing(sqlite3.connect(config.AUTH_DB_PATH, timeout=20)) as db:
            db.execute('UPDATE users SET locked_until=? WHERE username=?',
                       (time.time() + 900, self.oficina['usuario']))
            db.commit()
        try:
            with mock.patch.object(store_mod, 'REFRESH_GRACE_SECONDS', 0):
                self.assertEqual(c.post('/api/auth/refresh', json={
                    'refresh_token': antigo['refresh_token']}).status_code, 401)
        finally:
            with closing(sqlite3.connect(config.AUTH_DB_PATH, timeout=20)) as db:
                db.execute('UPDATE users SET locked_until=0 WHERE username=?',
                           (self.oficina['usuario'],))
                db.commit()

    def test_refresh_malformado_e_desconhecido(self):
        for valor in ('curto', '', 'x' * 600):
            with self.subTest(valor=valor[:10]):
                self.assertEqual(self.c.post('/api/auth/refresh',
                                             json={'refresh_token': valor}).status_code, 422)
        resposta = self.c.post('/api/auth/refresh',
                               json={'refresh_token': 'a' * 80})
        self.assertEqual(resposta.status_code, 401, resposta.text)


if __name__ == '__main__':
    unittest.main()
