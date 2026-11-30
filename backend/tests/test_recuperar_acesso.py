"""Testes isolados da recuperação local de acesso (tempdir, argv/input/getpass mockados)."""
import importlib
import io
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BACKEND = Path(__file__).resolve().parents[1]

SENHA_ANTIGA = 'SenhaAntiga123!'
SENHA_NOVA = 'SenhaNova123!'


class RecuperarAcessoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.old_data_dir = os.environ.get('BG_DATA_DIR')
        os.environ['BG_DATA_DIR'] = cls.tmp.name
        sys.path.insert(0, str(BACKEND))
        import config
        import recuperar_acesso
        # Recarrega para que AUTH_DB_PATH use o BG_DATA_DIR temporário deste teste.
        importlib.reload(config)
        importlib.reload(recuperar_acesso)
        cls.config = config
        cls.module = recuperar_acesso
        from security.store import Store, password_matches
        cls.Store = Store
        cls.password_matches = staticmethod(password_matches)

    @classmethod
    def tearDownClass(cls):
        if cls.old_data_dir is None:
            os.environ.pop('BG_DATA_DIR', None)
        else:
            os.environ['BG_DATA_DIR'] = cls.old_data_dir
        importlib.reload(cls.config)
        cls.tmp.cleanup()

    def _criar_banco(self, nome):
        path = Path(self.tmp.name) / nome
        self.Store(path).bootstrap('admin', 'Admin', SENHA_ANTIGA)
        return path

    def _run(self, argv, respostas, senhas):
        out = io.StringIO()
        with mock.patch.object(sys, 'argv', argv), \
                mock.patch('builtins.input', side_effect=respostas), \
                mock.patch('getpass.getpass', side_effect=senhas), \
                mock.patch('sys.stdout', out):
            rc = self.module.main()
        return rc, out.getvalue()

    def _senha_atual(self, path):
        db = sqlite3.connect(path)
        try:
            encoded = db.execute('SELECT password FROM users WHERE id=1').fetchone()[0]
            audits = db.execute("SELECT COUNT(*) FROM audit WHERE action='recuperacao_local_senha'").fetchone()[0]
        finally:
            db.close()
        return encoded, audits

    def test_caminho_padrao_vem_do_auth_db_path(self):
        esperado = str(Path(self.tmp.name) / 'usuarios.db')
        self.assertEqual(self.config.AUTH_DB_PATH, esperado)
        self.assertEqual(str(self.module.database_path()), esperado)

    def test_recuperacao_padrao_usa_usuarios_db_e_cria_backup(self):
        path = self._criar_banco('usuarios.db')
        rc, out = self._run(['recuperar_acesso.py'], ['1', 'SIM'], [SENHA_NOVA, SENHA_NOVA])
        self.assertEqual(rc, 0, out)
        backups = list(Path(self.tmp.name).glob('usuarios.backup-*.db'))
        self.assertEqual(len(backups), 1, out)
        encoded, audits = self._senha_atual(path)
        self.assertTrue(self.password_matches(SENHA_NOVA, encoded))
        self.assertFalse(self.password_matches(SENHA_ANTIGA, encoded))
        self.assertEqual(audits, 1)

    def test_db_legado_bg_acessos_e_aceito(self):
        path = self._criar_banco('bg_acessos.db')
        rc, out = self._run(['recuperar_acesso.py', '--db', str(path)], ['1', 'SIM'], [SENHA_NOVA, SENHA_NOVA])
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(list(Path(self.tmp.name).glob('bg_acessos.backup-*.db'))), 1, out)
        encoded, audits = self._senha_atual(path)
        self.assertTrue(self.password_matches(SENHA_NOVA, encoded))
        self.assertEqual(audits, 1)

    def test_db_fora_da_allowlist_falha_sem_alterar_nada(self):
        path = self._criar_banco('oficina.db')
        rc, out = self._run(['recuperar_acesso.py', '--db', str(path)], ['1', 'SIM'], [SENHA_NOVA, SENHA_NOVA])
        self.assertEqual(rc, 1, out)
        self.assertIn('usuarios.db', out)
        self.assertIn('bg_acessos.db', out)
        self.assertEqual(list(Path(self.tmp.name).glob('oficina.backup-*.db')), [])
        encoded, audits = self._senha_atual(path)
        self.assertTrue(self.password_matches(SENHA_ANTIGA, encoded))
        self.assertFalse(self.password_matches(SENHA_NOVA, encoded))
        self.assertEqual(audits, 0)

    def test_banco_sem_tabelas_falha_sem_criar_backup(self):
        pasta = Path(self.tmp.name) / 'sem_tabelas'
        pasta.mkdir()
        database = pasta / 'usuarios.db'
        sqlite3.connect(database).close()  # arquivo SQLite válido, porém sem tabelas
        with mock.patch.object(self.module, 'AUTH_DB_PATH', str(database)):
            antes = set(pasta.glob('usuarios.backup-*.db'))
            rc, out = self._run(['recuperar_acesso.py'], [], [])
            depois = set(pasta.glob('usuarios.backup-*.db'))
        self.assertEqual(rc, 1, out)
        self.assertIn('tabelas necessárias', out)
        self.assertEqual(antes, depois)


if __name__ == '__main__':
    unittest.main()
