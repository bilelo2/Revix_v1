import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import fiscal_certificado as fc

class TestConfig(unittest.TestCase):
    def test_missing(self):
        with TemporaryDirectory() as d:
            original=fc.CONFIG_FILE
            fc.CONFIG_FILE=Path(d)/'missing.json'
            try:
                self.assertFalse(fc.verificar_certificado()['valido'])
            finally:fc.CONFIG_FILE=original
    def test_config_loaded(self):
        with TemporaryDirectory() as d:
            original=fc.CONFIG_FILE
            fc.CONFIG_FILE=Path(d)/'nfse_local.json'
            fc.CONFIG_FILE.write_text(json.dumps({'cert_path':'C:/cert.pfx','cert_password':'example'}))
            try:
                self.assertEqual(fc.configuracao()['path'],'C:/cert.pfx')
            finally:fc.CONFIG_FILE=original

if __name__=='__main__':unittest.main()
