"""Login por slug de tenant: erros genéricos e usuários repetidos isolados."""
import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
if 'BG_DATA_DIR' not in os.environ:
    os.environ['BG_DATA_DIR'] = tempfile.mkdtemp(prefix='bg-t4-login-')

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
from security.store import GENERIC_LOGIN_ERROR  # noqa: E402


class TenantLoginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(main.app)
        if not cls.client.get('/api/health').json()['initialized']:
            resposta = cls.client.post('/api/setup', json={
                'tenant': {'slug': 'revix', 'nome': 'Revix'},
                'admin': {'username': 'admin', 'name': 'Admin', 'password': 'AdminSenhaComplexa123!'}})
            assert resposta.status_code == 200, resposta.text
        if not main.store.plataforma_configurada():
            main.store.criar_admin_plataforma('plataforma', 'Plataforma',
                                              'plataforma@example.com', 'PlatSenha123!')
        token = main.store.platform_login('plataforma', 'PlatSenha123!')
        cls.platform_headers = {'Authorization': 'Bearer ' + token}

    def _criar_tenant(self, usuario, senha='SenhaComum123!'):
        sufixo = uuid.uuid4().hex[:10]
        slug = 'oficina-' + sufixo
        resposta = self.client.post('/api/platform/tenants', headers=self.platform_headers, json={
            'nome': 'Oficina ' + sufixo,
            'slug': slug,
            'admin': {'username': usuario, 'nome': 'Admin ' + sufixo,
                      'email': '%s@example.com' % sufixo, 'password': senha}})
        self.assertEqual(resposta.status_code, 200, resposta.text)
        return resposta.json()['slug']

    def _login(self, slug, usuario, senha):
        return self.client.post('/api/auth/login', json={
            'tenant': slug, 'username': usuario, 'password': senha})

    def test_slug_correto_e_erros_genericos(self):
        slug = self._criar_tenant('login.unico')
        self.assertEqual(self._login(slug, 'login.unico', 'SenhaComum123!').status_code, 200)

        slug_errado = self._login('slug-inexistente-xyz', 'login.unico', 'SenhaComum123!')
        usuario_inexistente = self._login(slug, 'usuario.inexistente', 'SenhaComum123!')
        slug_de_outra = self._login(self._criar_tenant('outra.oficina'),
                                    'login.unico', 'SenhaComum123!')
        for resposta in (slug_errado, usuario_inexistente, slug_de_outra):
            self.assertEqual(resposta.status_code, 401, resposta.text)
            self.assertEqual(resposta.json()['detail'], GENERIC_LOGIN_ERROR, resposta.text)
        self.assertEqual(slug_errado.json()['detail'], usuario_inexistente.json()['detail'])
        self.assertEqual(slug_errado.json()['detail'], slug_de_outra.json()['detail'])

    def test_mesmo_username_em_dois_tenants_e_independente(self):
        a = self._criar_tenant('mesmo.usuario')
        b = self._criar_tenant('mesmo.usuario')
        self.assertNotEqual(a, b)
        ta = self._login(a, 'mesmo.usuario', 'SenhaComum123!')
        tb = self._login(b, 'mesmo.usuario', 'SenhaComum123!')
        self.assertEqual(ta.status_code, 200, ta.text)
        self.assertEqual(tb.status_code, 200, tb.text)
        self.assertNotEqual(ta.json()['token'], tb.json()['token'])
        ia = self.client.get('/api/auth/me', headers={'Authorization': 'Bearer ' + ta.json()['token']})
        ib = self.client.get('/api/auth/me', headers={'Authorization': 'Bearer ' + tb.json()['token']})
        self.assertEqual(ia.json()['tenant_slug'], a)
        self.assertEqual(ib.json()['tenant_slug'], b)
        self.assertNotEqual(ia.json()['tenant_id'], ib.json()['tenant_id'])

    def test_bloqueio_por_cinco_falhas_continua(self):
        slug = self._criar_tenant('bloqueado.t4')
        for _ in range(5):
            self.assertEqual(self._login(slug, 'bloqueado.t4', 'errada').status_code, 401)
        self.assertEqual(self._login(slug, 'bloqueado.t4', 'SenhaComum123!').status_code, 401)


if __name__ == '__main__':
    unittest.main()
