# -*- coding: utf-8 -*-
"""GET /api/photos/{tenant_id}/{arquivo}: serve foto só ao dono (tenant + OS)."""
import io
import unittest
import uuid
from pathlib import Path

from PIL import Image

import config
from _fase3_common import cliente, criar_oficina, criar_os, garantir_base


def _png():
    b = io.BytesIO()
    Image.new('RGB', (6, 6), (10, 90, 200)).save(b, format='PNG')
    return b.getvalue()


class ServirFotosTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        ph = garantir_base(cls.c)
        cls.a = criar_oficina(cls.c, ph, 'fs-a')
        cls.b = criar_oficina(cls.c, ph, 'fs-b')
        cls.os = criar_os(cls.c, cls.a, 'OS foto ' + uuid.uuid4().hex[:8])
        cls.bytes_png = _png()
        r = cls.c.post('/api/orders/%s/photos' % cls.os['numero'],
                       headers=cls.a['headers'],
                       files={'files': ('f.png', cls.bytes_png, 'image/png')})
        assert r.status_code == 200, r.text
        cls.ident = r.json()['fotos'][0]
        cls.tid, cls.arq = cls.ident.split('/', 1)

    def url(self, tid=None, arq=None):
        return '/api/photos/%s/%s' % (tid or self.tid, arq or self.arq)

    def test_foto_propria_200_com_cabecalhos(self):
        r = self.c.get(self.url(), headers=self.a['headers'])
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.content, Path(config.IMG_DIR, self.ident).read_bytes())
        self.assertTrue(r.headers['content-type'].startswith('image/'))
        self.assertEqual(r.headers['cache-control'], 'private, max-age=3600')
        self.assertEqual(r.headers['x-content-type-options'], 'nosniff')

    def test_outra_oficina_404(self):
        self.assertEqual(self.c.get(self.url(), headers=self.b['headers']).status_code, 404)
        # B pedindo com o próprio tenant_id e o nome do arquivo de A
        self.assertEqual(self.c.get(self.url(str(self.b['id'])),
                                    headers=self.b['headers']).status_code, 404)

    def test_sem_token_401(self):
        self.assertEqual(self.c.get(self.url()).status_code, 401)

    def test_path_traversal_404(self):
        for arq in ('..%2F..%2Fx.png', '%2e%2e/%2e%2e/x.png', '..%5Cx.png',
                    'a%2Fb.png', '%2Fetc%2Fpasswd', 'C%3A%5Cwindows%5Cwin.ini'):
            r = self.c.get('/api/photos/%s/%s' % (self.tid, arq), headers=self.a['headers'])
            self.assertEqual(r.status_code, 404, arq)

    def test_inexistente_404(self):
        self.assertEqual(self.c.get(self.url(arq='nao-existe.png'),
                                    headers=self.a['headers']).status_code, 404)

    def test_arquivo_no_disco_sem_registro_404(self):
        pasta = Path(config.IMG_DIR) / self.tid
        solto = pasta / ('solto-%s.png' % uuid.uuid4().hex[:6])
        solto.write_bytes(self.bytes_png)
        self.assertEqual(self.c.get(self.url(arq=solto.name),
                                    headers=self.a['headers']).status_code, 404)

    def test_upload_continua_funcionando(self):
        r = self.c.post('/api/orders/%s/photos' % self.os['numero'],
                        headers=self.a['headers'],
                        files={'files': ('g.png', self.bytes_png, 'image/png')})
        self.assertEqual(r.status_code, 200, r.text)


if __name__ == '__main__':
    unittest.main()
