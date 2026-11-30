"""Migração 001 em banco legado copiado para tempdir (nunca toca dados reais).

Run: python -m unittest discover -s backend/tests -v (da raiz).
"""
import json
import os
import sqlite3
import sys
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / 'legacy'))

# main pode ser importado por outros módulos: nunca aponte para legacy/dados.
if 'BG_DATA_DIR' not in os.environ:
    os.environ['BG_DATA_DIR'] = tempfile.mkdtemp(prefix='bg-t4-migration-')

import fotos_store  # noqa: E402
from migrations import fotos as migracao_fotos  # noqa: E402
from migrations.inicial import migrate  # noqa: E402
from migrations.fotos import migrate_fotos  # noqa: E402
from security.store import Store  # noqa: E402

AUTH_TABLES = ('users', 'sessions', 'audit', 'password_recovery')
SHOP_TABLES = ('ordens_servico', 'livro_caixa', 'bg_recebimentos', 'bg_eventos',
               'bg_sequencias', 'nfse_prestador_config', 'nfse_documento_os',
               'agenda_contas')


def _contagens(caminho, tabelas):
    with closing(sqlite3.connect(caminho)) as db:
        return {t: db.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0]
                for t in tabelas if db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()}


def _criar_legado(auth, shop, img_dir=None):
    img_dir = Path(img_dir or Path(shop).parent / 'imagens')
    img_dir.mkdir(parents=True, exist_ok=True)
    (img_dir / 'antiga.jpg').write_bytes(b'foto-legada-1')
    (img_dir / 'repr.jpg').write_bytes(b'foto-legada-2')
    with closing(sqlite3.connect(auth)) as db:
        db.executescript('''
        CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1, must_change INTEGER NOT NULL DEFAULT 0,
            failures INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0,
            email TEXT NOT NULL DEFAULT '');
        CREATE TABLE sessions (token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id), created REAL NOT NULL, touched REAL NOT NULL);
        CREATE TABLE audit (id INTEGER PRIMARY KEY, at REAL NOT NULL, actor INTEGER,
            action TEXT NOT NULL, target INTEGER, detail TEXT NOT NULL);
        CREATE TABLE password_recovery (user_id INTEGER PRIMARY KEY REFERENCES users(id),
            code_hash TEXT NOT NULL, expires REAL NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
            last_sent REAL NOT NULL);
        ''')
        db.execute("INSERT INTO users(id,username,name,password,role) VALUES (1,'admin','Admin','x','administrador')")
        db.execute("INSERT INTO sessions VALUES ('tok',1,0,0)")
        db.execute("INSERT INTO audit VALUES (1,0,1,'login',1,'{}')")
        db.execute("INSERT INTO password_recovery VALUES (1,'abc',9999999999,0,0)")
        db.commit()
    with closing(sqlite3.connect(shop)) as db:
        db.executescript('''
        CREATE TABLE ordens_servico (id INTEGER PRIMARY KEY, numero TEXT UNIQUE NOT NULL,
            cliente_nome TEXT NOT NULL, excluida INTEGER NOT NULL DEFAULT 0,
            fotos_json TEXT NOT NULL DEFAULT '[]');
        CREATE TABLE livro_caixa (id INTEGER PRIMARY KEY, data TEXT, tipo TEXT,
            categoria TEXT, descricao TEXT, valor REAL);
        CREATE TABLE bg_recebimentos (id INTEGER PRIMARY KEY, numero_os TEXT NOT NULL,
            valor_centavos INTEGER NOT NULL, data TEXT NOT NULL, metodo TEXT NOT NULL,
            chave TEXT UNIQUE NOT NULL);
        CREATE TABLE bg_eventos (id INTEGER PRIMARY KEY, data TEXT, usuario_id INTEGER NOT NULL,
            acao TEXT NOT NULL, alvo TEXT);
        CREATE TABLE bg_sequencias (nome TEXT PRIMARY KEY, valor INTEGER NOT NULL);
        CREATE TABLE nfse_prestador_config (id INTEGER PRIMARY KEY CHECK(id=1),
            cnpj TEXT NOT NULL DEFAULT '', inscricao_municipal TEXT NOT NULL DEFAULT '',
            codigo_servico TEXT NOT NULL DEFAULT '140101');
        CREATE TABLE nfse_documento_os (numero_os TEXT PRIMARY KEY,
            documento TEXT NOT NULL DEFAULT '');
        CREATE TABLE agenda_contas (id INTEGER PRIMARY KEY AUTOINCREMENT,
            descricao TEXT NOT NULL, valor_centavos INTEGER NOT NULL, vencimento TEXT NOT NULL);
        ''')
        # JSON simples, JSON de JSON e repr de lista (aspas simples).
        legados = {
            '0001': json.dumps([str(img_dir / 'antiga.jpg')]),
            '0005': json.dumps(json.dumps(['imagens/antiga.jpg'])),
            '0003': str(['imagens/repr.jpg']),
        }
        for numero in ('0001', '0005', '0003'):
            db.execute('INSERT INTO ordens_servico(numero,cliente_nome,fotos_json) VALUES (?,?,?)',
                       (numero, 'Cliente ' + numero, legados[numero]))
        db.execute("INSERT INTO livro_caixa(data,tipo,categoria,descricao,valor) VALUES ('01/01/2026','ENTRADA','Serviço Avulso','x',10)")
        db.execute("INSERT INTO bg_recebimentos(numero_os,valor_centavos,data,metodo,chave) VALUES ('0001',1000,'01/01/2026','PIX','k1')")
        db.execute("INSERT INTO bg_eventos(data,usuario_id,acao,alvo) VALUES ('2026-01-01',1,'os_criada','0001')")
        db.execute("INSERT INTO bg_sequencias(nome,valor) VALUES ('os',2)")
        db.execute("INSERT INTO nfse_prestador_config(id,cnpj) VALUES (1,'12345678000195')")
        db.execute("INSERT INTO nfse_documento_os(numero_os,documento) VALUES ('0001','12345678901')")
        db.execute("INSERT INTO agenda_contas(descricao,valor_centavos,vencimento) VALUES ('conta',100,'2026-01-10')")
        db.commit()


class MigrationSingleTenantTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.auth = str(Path(self.tmp.name) / 'usuarios.db')
        self.shop = str(Path(self.tmp.name) / 'oficina.db')
        _criar_legado(self.auth, self.shop)
        self.auth_antes = _contagens(self.auth, AUTH_TABLES)
        self.shop_antes = _contagens(self.shop, SHOP_TABLES)

    def test_migracao_com_backup_contagens_e_integridade(self):
        resultado = migrate(self.auth, self.shop)
        self.assertTrue(resultado['aplicado'])
        self.assertEqual(len(resultado['backups']), 2)
        for caminho in resultado['backups']:
            self.assertTrue(Path(caminho).is_file(), caminho)

        with closing(sqlite3.connect(self.auth)) as db:
            tenant = db.execute('SELECT id,slug,nome FROM tenants ORDER BY id').fetchone()
            self.assertEqual((tenant[1], tenant[2]), ('revix', 'Revix'))
            self.assertEqual(db.execute('SELECT tenant_id FROM users WHERE id=1').fetchone()[0], tenant[0])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM users WHERE username='admin'").fetchone()[0], 1)
            indices = {r[1] for r in db.execute('PRAGMA index_list(users)')}
            self.assertFalse(any('username' in nome and 'tenant' not in nome for nome in indices))
            self.assertEqual(list(db.execute('PRAGMA foreign_key_check')), [])
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')

        with closing(sqlite3.connect(self.shop)) as db:
            self.assertEqual(db.execute('SELECT valor FROM bg_sequencias WHERE nome=?', ('os',)).fetchone()[0], 5)
            self.assertEqual(list(db.execute('PRAGMA foreign_key_check')), [])
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            indices = {r[1] for r in db.execute("PRAGMA index_list('bg_sequencias')")}
            self.assertTrue(indices)

        self.assertEqual(_contagens(self.auth, AUTH_TABLES), self.auth_antes)
        self.assertEqual(_contagens(self.shop, SHOP_TABLES), self.shop_antes)
        for caminho, tabelas in ((self.auth, AUTH_TABLES), (self.shop, SHOP_TABLES)):
            with closing(sqlite3.connect(caminho)) as db:
                for tabela in tabelas:
                    colunas = {r[1] for r in db.execute('PRAGMA table_info(%s)' % tabela)}
                    if 'tenant_id' in colunas:
                        self.assertEqual(db.execute(
                            'SELECT COUNT(*) FROM %s WHERE tenant_id IS NULL' % tabela).fetchone()[0], 0)

        # Idempotente: segunda execução não cria novos backups nem altera dados.
        segunda = migrate(self.auth, self.shop)
        self.assertFalse(segunda['aplicado'])
        self.assertEqual(segunda['backups'], [])
        self.assertEqual(_contagens(self.shop, SHOP_TABLES), self.shop_antes)

    def test_instalacao_nova_nao_gera_backup_extra_na_segunda_init(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            auth = str(Path(tmp) / 'usuarios.db')
            shop = str(Path(tmp) / 'oficina.db')
            self.assertEqual(migrate(auth, shop)['backups'], [])
            self.assertEqual(migrate(auth, shop)['backups'], [])
            self.assertEqual(migrate(auth, shop)['aplicado'], False)

    def test_migracao_002_cria_fotos_com_backfill_e_backup(self):
        img_dir = Path(self.tmp.name) / 'imagens'
        with mock.patch.object(migracao_fotos, 'IMG_DIR', img_dir), \
                mock.patch.object(fotos_store, 'IMG_DIR', img_dir):
            migrate(self.auth, self.shop)
            resultado = migrate_fotos(self.auth, self.shop)
        self.assertTrue(resultado['aplicado'])
        self.assertEqual(len(resultado['backups']), 2)
        self.assertEqual(resultado['fotos_migradas'], 3)
        with closing(sqlite3.connect(self.shop)) as db:
            fotos = db.execute('SELECT tenant_id,os_numero,path,publico_no_portal FROM fotos').fetchall()
            self.assertEqual(len(fotos), 3)
            dono = fotos[0][0]
            self.assertGreater(dono, 0)
            for _tid, numero, path, publico in fotos:
                caminho = Path(path)
                self.assertTrue(caminho.is_absolute(), path)
                self.assertTrue(caminho.is_relative_to(img_dir / str(dono)), path)
                self.assertTrue(caminho.is_file(), path)
                self.assertEqual(publico, 0)
                self.assertIn(numero, ('0001', '0005', '0003'))
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            marcadores = {r[0] for r in db.execute('SELECT id FROM bg_migrations')}
            self.assertIn('002_fotos_por_tenant', marcadores)
            caminhos = [f[2] for f in fotos]
        with mock.patch.object(fotos_store, 'IMG_DIR', img_dir):
            for caminho in caminhos:
                self.assertTrue(fotos_store.permite_path(dono, caminho), caminho)
        # Idempotente e sem novo backup.
        self.assertEqual(migrate_fotos(self.auth, self.shop)['aplicado'], False)

    def test_caminho_legado_compartilhado_e_copiado_por_tenant(self):
        img_dir = Path(self.tmp.name) / 'imagens-compartilhada'
        img_dir.mkdir(parents=True, exist_ok=True)
        original = img_dir / 'compartilhada.jpg'
        original.write_bytes(b'mesmo-arquivo')
        with mock.patch.object(migracao_fotos, 'IMG_DIR', img_dir), \
                mock.patch.object(fotos_store, 'IMG_DIR', img_dir):
            cache = {}
            caminho_a = migracao_fotos._canonical_path(11, str(original), cache)
            caminho_b = migracao_fotos._canonical_path(22, str(original), cache)
            self.assertNotEqual(caminho_a, caminho_b)
            self.assertTrue(caminho_a.is_relative_to(img_dir / '11'))
            self.assertTrue(caminho_b.is_relative_to(img_dir / '22'))
            self.assertTrue(caminho_a.is_file() and caminho_b.is_file())
            self.assertEqual(caminho_a.read_bytes(), original.read_bytes())
            self.assertEqual(caminho_b.read_bytes(), original.read_bytes())
            self.assertTrue(fotos_store.permite_path(11, str(caminho_a)))
            self.assertFalse(fotos_store.permite_path(11, str(caminho_b)))
            self.assertTrue(fotos_store.permite_path(22, str(caminho_b)))

    def test_reexecucao_apos_falha_nao_duplica_copias(self):
        # Mesmo IMG_DIR usado em _criar_legado: os três caminhos legados existem.
        img_dir = Path(self.tmp.name) / 'imagens'
        img_dir.mkdir(parents=True, exist_ok=True)
        migrate(self.auth, self.shop)
        with mock.patch.object(migracao_fotos, 'IMG_DIR', img_dir), \
                mock.patch.object(fotos_store, 'IMG_DIR', img_dir):
            with mock.patch.object(migracao_fotos.shutil, 'copy2',
                                   side_effect=OSError('falha simulada')):
                with self.assertRaises(OSError):
                    migrate_fotos(self.auth, self.shop)
            resultado = migrate_fotos(self.auth, self.shop)
        self.assertTrue(resultado['aplicado'])
        self.assertEqual(resultado['fotos_migradas'], 3)
        with closing(sqlite3.connect(self.shop)) as db:
            caminhos = [r[0] for r in db.execute('SELECT path FROM fotos')]
        self.assertEqual(len(caminhos), 3)
        self.assertEqual(len(set(caminhos)), 3)
        arquivos = list((Path(caminhos[0]).parent).glob('*'))
        self.assertEqual(len(arquivos), 3)
        # Mesmo destino para o mesmo par (tenant, path), mesmo após sucesso.
        original = img_dir / 'antiga.jpg'
        with mock.patch.object(migracao_fotos, 'IMG_DIR', img_dir), \
                mock.patch.object(fotos_store, 'IMG_DIR', img_dir):
            primeiro = migracao_fotos._canonical_path(99, str(original), {})
            segundo = migracao_fotos._canonical_path(99, str(original), {})
        self.assertEqual(primeiro, segundo)
        self.assertTrue(primeiro.is_file())

    def test_setup_continua_409_em_banco_inicializado(self):
        migrate(self.auth, self.shop)
        self.assertTrue(Store(self.auth).initialized())
        sys.path.insert(0, str(BACKEND))
        import main
        from fastapi.testclient import TestClient
        with mock.patch.object(main, 'store', Store(self.auth)):
            resposta = TestClient(main.app).post('/api/setup', json={
                'tenant': {'slug': 'revix', 'nome': 'Revix'},
                'admin': {'username': 'admin', 'name': 'Admin', 'password': 'Senha12345!'}})
        self.assertEqual(resposta.status_code, 409, resposta.text)


if __name__ == '__main__':
    unittest.main()
