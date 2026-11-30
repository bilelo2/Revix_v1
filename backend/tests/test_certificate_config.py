"""Testes isolados da configuração do A1 (tempdir, sem tocar nfse_local.json real).

Run: python -m unittest discover -s backend/tests -v (da raiz do repositório).
Nenhum segredo é impresso: comparações usam assertTrue sem exibir valores.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

import fiscal_certificado  # noqa: E402
import configurar_certificado  # noqa: E402

# Valores fictícios usados apenas para conferir precedência; nunca impressos.
SEGREDO_KEYRING = 'segredo-ficticio-keyring-xyz'
SEGREDO_ENV = 'segredo-ficticio-env-xyz'
SEGREDO_ANTIGO = 'segredo-ficticio-legado-xyz'


def _restore_bg_data_dir(valor):
    if valor is None:
        os.environ.pop('BG_DATA_DIR', None)
    else:
        os.environ['BG_DATA_DIR'] = valor


class CertificateConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        old_bg_data_dir = os.environ.get('BG_DATA_DIR')
        self.addCleanup(_restore_bg_data_dir, old_bg_data_dir)
        if 'main' not in sys.modules:
            # Execução isolada: mantenha o main fora de backend/legacy/dados.
            os.environ['BG_DATA_DIR'] = self.tmp.name
        self.config_file = Path(self.tmp.name) / 'nfse_local.json'
        patcher = mock.patch.object(fiscal_certificado, 'CONFIG_FILE', self.config_file)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_configurar_gravapenas_caminho_e_guarda_senha_no_keyring(self):
        pfx = Path(self.tmp.name) / 'a1.pfx'
        pfx.write_bytes(b'placeholder')
        with mock.patch.object(configurar_certificado, 'CONFIG_FILE', self.config_file), \
                mock.patch('builtins.input', return_value=str(pfx)), \
                mock.patch.object(configurar_certificado, 'getpass', return_value=SEGREDO_KEYRING), \
                mock.patch.object(configurar_certificado, 'guardar_senha_keyring') as guardar, \
                mock.patch.object(configurar_certificado, 'verificar_certificado',
                                  return_value={'valido': True, 'mensagem': 'ok'}):
            configurar_certificado.main()
        texto = self.config_file.read_text(encoding='utf-8')
        data = json.loads(texto)
        self.assertEqual(list(data.keys()), ['cert_path'])
        self.assertEqual(data['cert_path'], str(pfx.resolve()))
        self.assertTrue('cert_password' not in data)
        self.assertTrue(SEGREDO_KEYRING not in texto)
        guardar.assert_called_once_with(SEGREDO_KEYRING)

    def test_precedencia_env_sobre_keyring_e_json(self):
        json_path = Path(self.tmp.name) / 'do_json.pfx'
        env_path = Path(self.tmp.name) / 'do_env.pfx'
        self.config_file.write_text(json.dumps({'cert_path': str(json_path)}), encoding='utf-8')
        with mock.patch.object(fiscal_certificado, 'senha_keyring',
                               return_value=(SEGREDO_KEYRING, True)) as keyring, \
                mock.patch.dict(os.environ, {'BG_NFSE_CERT_PATH': str(env_path),
                                             'BG_NFSE_CERT_PASSWORD': SEGREDO_ENV}):
            cfg = fiscal_certificado.configuracao()
            self.assertEqual(cfg['path'], str(env_path))
            self.assertTrue(cfg['password'] == SEGREDO_ENV)
            keyring.assert_not_called()
        with mock.patch.object(fiscal_certificado, 'senha_keyring',
                               return_value=(SEGREDO_KEYRING, True)), \
                mock.patch.dict(os.environ, {}, clear=True):
            cfg = fiscal_certificado.configuracao()
            self.assertEqual(cfg['path'], str(json_path))
            self.assertTrue(cfg['password'] == SEGREDO_KEYRING)
            self.assertTrue(cfg['keyring_disponivel'])

    def test_json_legado_com_cert_password_falha_e_nao_usa_segredo(self):
        self.config_file.write_text(json.dumps({'cert_path': str(Path(self.tmp.name) / 'a1.pfx'),
                                                'cert_password': SEGREDO_ANTIGO}), encoding='utf-8')
        with mock.patch.object(fiscal_certificado, 'senha_keyring') as keyring, \
                mock.patch.dict(os.environ, {'BG_NFSE_CERT_PASSWORD': SEGREDO_ENV}):
            with self.assertRaises(ValueError) as raised:
                fiscal_certificado.configuracao()
            keyring.assert_not_called()
            mensagem = str(raised.exception)
            status = fiscal_certificado.verificar_certificado()
        self.assertIn('cert_password', mensagem)
        self.assertIn('rotacion', mensagem.lower())
        self.assertTrue(SEGREDO_ANTIGO not in mensagem)
        self.assertTrue(SEGREDO_ENV not in mensagem)
        self.assertFalse(status['valido'])
        self.assertNotIn('password', status)
        self.assertTrue(SEGREDO_ANTIGO not in repr(status))
        self.assertTrue(SEGREDO_ENV not in repr(status))

    def test_keyring_indisponivel_e_sinalizado_sem_expor_senha(self):
        pfx = Path(self.tmp.name) / 'a1.pfx'
        pfx.write_bytes(b'placeholder')
        self.config_file.write_text(json.dumps({'cert_path': str(pfx)}), encoding='utf-8')
        with mock.patch.object(fiscal_certificado, 'senha_keyring', return_value=('', False)), \
                mock.patch.dict(os.environ, {}, clear=True):
            cfg = fiscal_certificado.configuracao()
            status = fiscal_certificado.verificar_certificado()
        self.assertTrue(cfg['password'] == '')
        self.assertFalse(cfg['keyring_disponivel'])
        self.assertIn('Backend de keyring indisponível', status['mensagem'])
        self.assertNotIn('password', status)
        self.assertFalse(status['valido'])

    def test_certificate_status_nunca_devolve_a_senha(self):
        self.config_file.write_text(json.dumps({'cert_path': str(Path(self.tmp.name) / 'a1.pfx'),
                                                'cert_password': SEGREDO_ANTIGO}), encoding='utf-8')
        import main
        from fastapi.testclient import TestClient
        client = TestClient(main.app)
        if not client.get('/api/health').json()['initialized']:
            client.post('/api/setup', json={'username': 'admin', 'name': 'Admin',
                                            'password': 'AdminSenhaComplexa123!'})
        token = client.post('/api/auth/login', json={'username': 'admin',
                                                     'password': 'AdminSenhaComplexa123!'}).json()['token']
        r = client.get('/api/admin/nfse/certificate-status',
                       headers={'Authorization': 'Bearer ' + token})
        self.assertEqual(r.status_code, 200, r.text)
        corpo = r.json()
        self.assertNotIn('password', corpo)
        self.assertFalse(corpo['valido'])
        self.assertTrue(SEGREDO_ANTIGO not in r.text)

    def test_titular_do_certificado_nunca_devolve_cnpj_completo(self):
        cnpj = '12345678000195'
        titular = 'EMPRESA LTDA:' + cnpj
        mascarado = fiscal_certificado.mascara_documento_no_titular(titular)
        self.assertNotIn(cnpj, mascarado)
        self.assertIn('EMPRESA LTDA', mascarado)
        formatado = '12.345.678/0001-95'
        mascarado_formatado = fiscal_certificado.mascara_documento_no_titular(
            'EMPRESA LTDA:' + formatado)
        self.assertNotIn(formatado, mascarado_formatado)
        self.assertNotIn(cnpj, mascarado_formatado)
        self.assertIn('EMPRESA LTDA', mascarado_formatado)
        import main
        from fastapi.testclient import TestClient
        client = TestClient(main.app)
        if not client.get('/api/health').json()['initialized']:
            client.post('/api/setup', json={'username': 'admin', 'name': 'Admin',
                                            'password': 'AdminSenhaComplexa123!'})
        token = client.post('/api/auth/login', json={
            'username': 'admin', 'password': 'AdminSenhaComplexa123!'}).json()['token']
        with mock.patch.object(main, 'verificar_certificado', return_value={
                'configurado': True, 'valido': True,
                'titular': fiscal_certificado.mascara_documento_no_titular(
                    'EMPRESA LTDA:' + formatado)}):
            resposta = client.get('/api/admin/nfse/certificate-status',
                                  headers={'Authorization': 'Bearer ' + token})
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertNotIn(cnpj, resposta.text)

    def test_modelo_e_exemplo_nao_tem_cert_password(self):
        texto = (BACKEND / 'nfse_local.EXEMPLO.json').read_text(encoding='utf-8')
        modelo = json.loads(texto)
        self.assertNotIn('cert_password', modelo)
        self.assertIn('cert_path', modelo)
        self.assertIn('BG_NFSE_CERT_PASSWORD', texto)


if __name__ == '__main__':
    unittest.main()
