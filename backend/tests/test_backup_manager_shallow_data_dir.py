# -*- coding: utf-8 -*-
"""BG_DATA_DIR em caminho raso: backup_manager importa e mantém backups no DATA_DIR.

Reproduz o cenário de produção (``/data/oficina.db``, com apenas dois parents)
em um subprocesso limpo, sem alterar os módulos já carregados pela suíte.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

_SCRIPT = (
    'import json\n'
    'import backup_manager\n'
    'print(json.dumps({"default": str(backup_manager.DEFAULT_DIR),'
    ' "backup": str(backup_manager.BACKUP_DIR),'
    ' "db": str(backup_manager.DB_PATH)}))\n'
)


def _dentro(caminho, raiz):
    try:
        Path(caminho).resolve().relative_to(raiz.resolve())
        return True
    except ValueError:
        return False


class TestBackupDirComDataDirRaso(unittest.TestCase):
    def test_import_e_diretorio_de_backups_com_data_dir_raso(self):
        raiz = os.path.abspath(os.sep)
        try:
            temporario = tempfile.TemporaryDirectory(prefix='bg-t4-raso-', dir=raiz)
        except OSError as exc:
            self.skipTest('não foi possível criar diretório na raiz: %s' % exc)
        with temporario:
            data_dir = Path(temporario.name).resolve()
            # Garante o caso exato que estourava: /data/oficina.db -> parents == [/data, /].
            self.assertEqual(len((data_dir / 'oficina.db').parents), 2)
            env = os.environ.copy()
            env['BG_DATA_DIR'] = str(data_dir)
            env.pop('BG_BACKUP_DIR', None)
            env['PYTHONPATH'] = str(BACKEND) + os.pathsep + env.get('PYTHONPATH', '')
            resultado = subprocess.run(
                [sys.executable, '-c', _SCRIPT], cwd=str(BACKEND), env=env,
                capture_output=True, text=True, timeout=60)
            self.assertEqual(resultado.returncode, 0, resultado.stderr)
            info = json.loads(resultado.stdout.strip().splitlines()[-1])
            self.assertEqual(Path(info['db']).parent, data_dir)
            self.assertTrue(_dentro(info['default'], data_dir), info['default'])
            self.assertTrue(_dentro(info['backup'], data_dir), info['backup'])
            self.assertEqual(Path(info['backup']), Path(info['default']))


if __name__ == '__main__':
    unittest.main()
