# -*- coding: utf-8 -*-
"""Acesso de emergência da plataforma (BG_PLATFORM_RECOVERY_TOKEN)."""
import os
import unittest
import uuid
from unittest import mock

from _fase3_common import cliente, garantir_base

SEGREDO = 'segredo-de-recuperacao-com-mais-de-24-chars'


class RecuperacaoPlataforma(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        garantir_base(cls.c)

    def corpo(self, usuario, senha, token=SEGREDO):
        return {'token': token, 'username': usuario, 'nome': 'Equipe Revix', 'email': '', 'password': senha}

    def login(self, usuario, senha):
        return self.c.post('/api/platform/login', json={'username': usuario, 'password': senha})

    def test_cria_outro_admin_e_depois_redefine_a_senha(self):
        u = 'plat.' + uuid.uuid4().hex[:8]
        with mock.patch.dict(os.environ, {'BG_PLATFORM_RECOVERY_TOKEN': SEGREDO}):
            r = self.c.post('/api/platform/recover', json=self.corpo(u, 'SenhaNova#1234'))
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(self.login(u, 'SenhaNova#1234').status_code, 200)
            r = self.c.post('/api/platform/recover', json=self.corpo(u, 'OutraSenha#5678'))
            self.assertEqual(r.status_code, 200, r.text)
        self.assertNotEqual(self.login(u, 'SenhaNova#1234').status_code, 200)
        self.assertEqual(self.login(u, 'OutraSenha#5678').status_code, 200)

    def test_conta_da_plataforma_nao_acessa_dados_de_oficina(self):
        u = 'plat.' + uuid.uuid4().hex[:8]
        with mock.patch.dict(os.environ, {'BG_PLATFORM_RECOVERY_TOKEN': SEGREDO}):
            self.c.post('/api/platform/recover', json=self.corpo(u, 'SenhaNova#1234'))
        tok = self.login(u, 'SenhaNova#1234').json()['token']
        h = {'Authorization': 'Bearer ' + tok}
        self.assertEqual(self.c.get('/api/platform/tenants', headers=h).status_code, 200)
        self.assertEqual(self.c.get('/api/orders', headers=h).status_code, 403)

    def test_token_errado_ausente_ou_curto_e_recusado(self):
        u = 'plat.' + uuid.uuid4().hex[:8]
        with mock.patch.dict(os.environ, {'BG_PLATFORM_RECOVERY_TOKEN': SEGREDO}):
            r = self.c.post('/api/platform/recover', json=self.corpo(u, 'SenhaNova#1234', token='errado'))
            self.assertEqual(r.status_code, 403)
        env = {k: v for k, v in os.environ.items() if k != 'BG_PLATFORM_RECOVERY_TOKEN'}
        with mock.patch.dict(os.environ, env, clear=True):
            r = self.c.post('/api/platform/recover', json=self.corpo(u, 'SenhaNova#1234', token=''))
            self.assertEqual(r.status_code, 403)
        with mock.patch.dict(os.environ, {'BG_PLATFORM_RECOVERY_TOKEN': 'curto'}):
            r = self.c.post('/api/platform/recover', json=self.corpo(u, 'SenhaNova#1234', token='curto'))
            self.assertEqual(r.status_code, 403)
        self.assertNotEqual(self.login(u, 'SenhaNova#1234').status_code, 200)

    def test_senha_fraca_ou_login_invalido_e_422(self):
        with mock.patch.dict(os.environ, {'BG_PLATFORM_RECOVERY_TOKEN': SEGREDO}):
            r = self.c.post('/api/platform/recover', json=self.corpo('ok.' + uuid.uuid4().hex[:6], 'ab'))
            self.assertEqual(r.status_code, 422)
            r = self.c.post('/api/platform/recover', json=self.corpo('x y', 'SenhaNova#1234'))
            self.assertEqual(r.status_code, 422)


if __name__ == '__main__':
    unittest.main()
