# -*- coding: utf-8 -*-
"""4ª correção da Fase 3: par rotacionado cifrado + ALTER de schema com trava."""
import os
import sqlite3
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / 'legacy'))
if 'BG_DATA_DIR' not in os.environ:
    os.environ['BG_DATA_DIR'] = tempfile.mkdtemp(prefix='bg-t4-correcao4-')

import config  # noqa: E402
from _fase3_common import cliente, criar_oficina, garantir_base
from migrations.inicial import _alter_coluna_se_faltar, ensure_auth_schema


class Correcao4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        cls.ph = garantir_base(cls.c)
        cls.oficina = criar_oficina(cls.c, cls.ph, 'cifrado')

    def _login(self):
        return self.c.post('/api/auth/login', json={
            'tenant': self.oficina['slug'], 'username': self.oficina['usuario'],
            'password': 'SenhaFase3_123!'}).json()

    def test_nenhum_token_em_claro_em_nenhuma_coluna_apos_rotacao(self):
        antigo = self._login()
        atual = self.c.post('/api/auth/refresh', json={
            'refresh_token': antigo['refresh_token']})
        self.assertEqual(atual.status_code, 200, atual.text)
        novo = atual.json()
        tokens = [antigo['token'], antigo['refresh_token'],
                  novo['token'], novo['refresh_token']]
        with sqlite3.connect(config.AUTH_DB_PATH) as db:
            tabelas = [r[0] for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")]
            for tabela in tabelas:
                colunas = [r[1] for r in db.execute('PRAGMA table_info(%s)' % tabela)]
                for linha in db.execute('SELECT * FROM %s' % tabela):
                    for coluna, valor in zip(colunas, linha):
                        if isinstance(valor, str):
                            for token in tokens:
                                self.assertNotIn(
                                    token, valor,
                                    'token em claro em %s.%s' % (tabela, coluna))
        # A chave não está no banco nem nos backups; replay continua funcionando.
        segredo = Path(config.AUTH_DB_PATH).with_name('.bg_refresh_secret')
        self.assertTrue(segredo.is_file())
        self.assertFalse(segredo.is_relative_to(
            Path(config.AUTH_DB_PATH).parent / 'backups'))
        replay = self.c.post('/api/auth/refresh', json={
            'refresh_token': antigo['refresh_token']})
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(replay.json()['refresh_token'], novo['refresh_token'])

    def test_ensure_fase3_columns_e_idempotente_e_a_prova_de_concorrencia(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            auth = str(Path(tmp) / 'usuarios.db')
            # Banco "legado": tabelas existem sem as colunas da Fase 3.
            with sqlite3.connect(auth) as db:
                db.executescript('''
                CREATE TABLE refresh_tokens (id INTEGER PRIMARY KEY, token_hash TEXT NOT NULL,
                    user_id INTEGER NOT NULL, tenant_id INTEGER NOT NULL, expires_at REAL NOT NULL,
                    familia TEXT NOT NULL, revoked_at REAL, criado_em REAL NOT NULL);
                CREATE TABLE sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER,
                    tenant_id INTEGER, created REAL, touched REAL);
                ''')
            erros = []

            def worker(_):
                try:
                    ensure_auth_schema(auth)
                except Exception as exc:  # pragma: no cover - registrado abaixo
                    erros.append(exc)

            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(worker, range(2)))
            self.assertEqual(erros, [], [str(e) for e in erros])
            with sqlite3.connect(auth) as db:
                colunas = {r[1] for r in db.execute('PRAGMA table_info(refresh_tokens)')}
                self.assertTrue({'rotacionado_em', 'substituido_por'} <= colunas)
                self.assertIn('familia', {r[1] for r in db.execute('PRAGMA table_info(sessions)')})
                # ALTER duplicado explícito não derruba o segundo worker.
                _alter_coluna_se_faltar(
                    db, 'ALTER TABLE refresh_tokens ADD COLUMN rotacionado_em REAL')
                _alter_coluna_se_faltar(
                    db, 'ALTER TABLE sessions ADD COLUMN familia TEXT')
                ensure_auth_schema(auth)


if __name__ == '__main__':
    unittest.main()
