# -*- coding: utf-8 -*-
"""Fase 3: leitura técnica do mecânico e upload de fotos por tenant."""
import io
import sqlite3
import struct
import unittest
import zlib
import uuid
from contextlib import closing
from pathlib import Path

from PIL import Image

import config
from _fase3_common import (cliente, criar_oficina, criar_os, criar_usuario,
                           garantir_base)


def _png():
    buffer = io.BytesIO()
    Image.new('RGB', (6, 6), (10, 90, 200)).save(buffer, format='PNG')
    return buffer.getvalue()


def _png_gigante():
    """PNG mínimo com IHDR 5001x5001 (>25 Mpx) sem alocar pixels."""
    assinatura = b'\x89PNG\r\n\x1a\n'
    ihdr = struct.pack('>IIBBBBB', 5001, 5001, 8, 2, 0, 0, 0)

    def bloco(tipo, dados):
        return (struct.pack('>I', len(dados)) + tipo + dados
                + struct.pack('>I', zlib.crc32(tipo + dados) & 0xffffffff))

    return assinatura + bloco(b'IHDR', ihdr) + bloco(b'IEND', b'')


class TechnicalFotosFase3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = cliente()
        cls.ph = garantir_base(cls.c)
        cls.a = criar_oficina(cls.c, cls.ph, 'tec-a')
        cls.b = criar_oficina(cls.c, cls.ph, 'tec-b')
        cls.mecanico = criar_usuario(cls.c, cls.a, 'mecanico', 'mec')
        cls.os_atribuida = criar_os(cls.c, cls.a, 'OS tecnica ' + uuid.uuid4().hex[:8],
                                    status='EM EXECUÇÃO',
                                    servicos_lista=[{'descricao': 'Servico',
                                                     'qtd': 1, 'valor_unitario': 999}])
        cls.os_alheia = criar_os(cls.c, cls.a, 'OS alheia ' + uuid.uuid4().hex[:8],
                                 status='EM EXECUÇÃO')
        mecanicos = cls.c.get('/api/mechanics', headers=cls.a['headers']).json()
        cls.mec_id = next(m['id'] for m in mecanicos if m['name'].startswith('Usuario'))
        atribuida = cls.c.put('/api/orders/%s/assign' % cls.os_atribuida['numero'],
                              headers=cls.a['headers'],
                              json={'responsavel_id': cls.mec_id,
                                    'versao': cls.os_atribuida['versao']})
        assert atribuida.status_code == 200, atribuida.text

    def test_technical_do_mecanico_e_sem_dados_financeiros(self):
        c = self.c
        resposta = c.get('/api/orders/%s/technical' % self.os_atribuida['numero'],
                         headers=self.mecanico['headers'])
        self.assertEqual(resposta.status_code, 200, resposta.text)
        corpo = resposta.json()
        permitido = {'numero', 'versao', 'status', 'data', 'responsavel_id',
                     'cliente_nome', 'veic_marca', 'veic_modelo', 'veic_placa',
                     'veic_cor', 'veic_km', 'defeito', 'diagnostico', 'fotos'}
        self.assertEqual(set(corpo), permitido)
        self.assertEqual(corpo['numero'], self.os_atribuida['numero'])
        self.assertIn('versao', corpo)
        texto = resposta.text.casefold()
        for termo in ('valor', 'total', 'desconto', 'recebimento', 'pagamento',
                      'financeiro', 'pecas_lista', 'servicos_lista', 'documento'):
            self.assertNotIn(termo, texto)

    def test_technical_negado_para_os_nao_atribuida_outros_papeis_e_tenants(self):
        c = self.c
        numero = self.os_alheia['numero']
        self.assertIn(c.get('/api/orders/%s/technical' % numero,
                            headers=self.mecanico['headers']).status_code, (403, 404))
        self.assertEqual(c.get('/api/orders/%s/technical' % numero,
                               headers=self.a['headers']).status_code, 403)
        self.assertIn(c.get('/api/orders/%s/technical' % self.os_atribuida['numero'],
                            headers=self.b['headers']).status_code, (403, 404))

    def test_technical_respeita_must_change(self):
        marca = uuid.uuid4().hex[:10]
        usuario = 'prov.' + marca
        criado = self.c.post('/api/users', headers=self.a['headers'], json={
            'username': usuario, 'name': 'Provisorio ' + marca, 'role': 'mecanico',
            'password': 'Temporaria123!'})
        self.assertEqual(criado.status_code, 200, criado.text)
        login = self.c.post('/api/auth/login', json={
            'tenant': self.a['slug'], 'username': usuario, 'password': 'Temporaria123!'})
        self.assertTrue(login.json()['user']['must_change'])
        self.assertEqual(self.c.get('/api/orders/%s/technical' % self.os_atribuida['numero'],
                                    headers={'Authorization': 'Bearer ' + login.json()['token']}
                                    ).status_code, 403)

    def test_upload_fica_na_pasta_do_tenant_e_flag_publico_zero(self):
        c = self.c
        numero = self.os_atribuida['numero']
        enviado = c.post('/api/orders/%s/photos' % numero,
                         headers=self.a['headers'],
                         files={'files': ('foto.png', _png(), 'image/png')})
        self.assertEqual(enviado.status_code, 200, enviado.text)
        identificador = enviado.json()['fotos'][0]
        # Contrato: identificador relativo (<tenant>/<arquivo>), nunca caminho de disco.
        self.assertFalse(Path(identificador).is_absolute())
        self.assertTrue(identificador.startswith('%s/' % self.a['id']))
        caminho = str(Path(config.IMG_DIR).resolve() / identificador)
        with closing(sqlite3.connect(config.DB_PATH)) as db:
            linha = db.execute('SELECT tenant_id,os_numero,publico_no_portal FROM fotos '
                               'WHERE path=?', (caminho,)).fetchone()
        self.assertEqual(linha, (self.a['id'], numero, 0))

        # Token B não vê a OS de A nem pode usar o caminho como anexo próprio.
        self.assertIn(c.get('/api/orders/' + numero, headers=self.b['headers']).status_code,
                      (403, 404))
        self.assertIn(c.post('/api/orders/%s/photos' % numero, headers=self.b['headers'],
                             files={'files': ('roubo.png', _png(), 'image/png')}).status_code,
                      (403, 404))
        outro = c.post('/api/orders', headers=self.b['headers'], json={
            'cliente_nome': 'B usando foto de A', 'status': 'APROVADO',
            'fotos': [identificador]})
        self.assertEqual(outro.status_code, 422, outro.text)

    def test_mecanico_atribuido_pode_anexar_e_validas_sao_reutilizadas(self):
        c = self.c
        enviado = c.post('/api/orders/%s/photos' % self.os_atribuida['numero'],
                         headers=self.mecanico['headers'],
                         files={'files': ('mecanico.png', _png(), 'image/png')})
        self.assertEqual(enviado.status_code, 200, enviado.text)
        self.assertEqual(enviado.json()['total'], 1)

        invalido = c.post('/api/orders/%s/photos' % self.os_atribuida['numero'],
                          headers=self.a['headers'],
                          files={'files': ('texto.gif', b'GIF89a-invalido', 'image/gif')})
        self.assertEqual(invalido.status_code, 422, invalido.text)
        muitos = [('f%d.png' % i, _png(), 'image/png') for i in range(21)]
        excedeu = c.post('/api/orders/%s/photos' % self.os_atribuida['numero'],
                         headers=self.a['headers'], files=[('files', f) for f in muitos])
        self.assertEqual(excedeu.status_code, 422, excedeu.text)
        # BAIXO 9: >8 MB rejeitado antes de alocar (413); >25 Mpx em PNG
        # pequeno é rejeitado pela validação de imagem (422).
        grande = c.post('/api/orders/%s/photos' % self.os_atribuida['numero'],
                        headers=self.a['headers'],
                        files={'files': ('grande.png', b'x' * (8 * 1024 * 1024 + 1),
                                         'image/png')})
        self.assertEqual(grande.status_code, 413, grande.text)
        pixels = c.post('/api/orders/%s/photos' % self.os_atribuida['numero'],
                        headers=self.a['headers'],
                        files={'files': ('gigante.png', _png_gigante(), 'image/png')})
        self.assertEqual(pixels.status_code, 422, pixels.text)


if __name__ == '__main__':
    unittest.main()
