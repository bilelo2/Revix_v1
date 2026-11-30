# -*- coding: utf-8 -*-
"""Migração 003 em bancos de tempdir: contagens, ISO, backup e idempotência."""
import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from migrations.datas import MIGRATION_ID, migrate_datas, para_iso


def _banco(tmp, datas_os=('19/10/2026', '20/11/2026'),
           datas_caixa=('01/01/2026',), datas_rec=('31/12/2026',)):
    auth = str(Path(tmp) / 'usuarios.db')
    shop = str(Path(tmp) / 'oficina.db')
    with closing(sqlite3.connect(auth)) as db:
        db.executescript('CREATE TABLE users (id INTEGER PRIMARY KEY);')
    with closing(sqlite3.connect(shop)) as db:
        db.executescript('''
        CREATE TABLE ordens_servico (id INTEGER PRIMARY KEY, numero TEXT, data TEXT);
        CREATE TABLE livro_caixa (id INTEGER PRIMARY KEY, data TEXT);
        CREATE TABLE bg_recebimentos (id INTEGER PRIMARY KEY, data TEXT);
        CREATE TABLE bg_eventos (id INTEGER PRIMARY KEY, data TEXT);
        CREATE TABLE bg_migrations (id TEXT PRIMARY KEY, aplicado_em TEXT);
        ''')
        for indice, valor in enumerate(datas_os, 1):
            db.execute('INSERT INTO ordens_servico VALUES (?,?,?)',
                       (indice, '%05d' % indice, valor))
        for indice, valor in enumerate(datas_caixa, 1):
            db.execute('INSERT INTO livro_caixa VALUES (?,?)', (indice, valor))
        for indice, valor in enumerate(datas_rec, 1):
            db.execute('INSERT INTO bg_recebimentos VALUES (?,?)', (indice, valor))
        db.execute("INSERT INTO bg_eventos VALUES (1,'2026-10-19')")
        db.commit()
    return auth, shop


class MigracaoDatasFase3Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.auth, self.shop = _banco(self.tmp.name)

    def _datas(self, tabela):
        with closing(sqlite3.connect(self.shop)) as db:
            return [r[0] for r in db.execute('SELECT data FROM %s ORDER BY id' % tabela)]

    def _contagens(self):
        with closing(sqlite3.connect(self.shop)) as db:
            return {t: db.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0]
                    for t in ('ordens_servico', 'livro_caixa', 'bg_recebimentos',
                              'bg_eventos')}

    def test_conversao_com_backup_contagens_e_idempotencia(self):
        antes = self._contagens()
        resultado = migrate_datas(self.auth, self.shop)
        self.assertTrue(resultado['aplicado'])
        self.assertEqual(len(resultado['backups']), 2)
        self.assertTrue(all(Path(p).is_file() for p in resultado['backups']))
        self.assertEqual(resultado['convertidas']['ordens_servico'], 2)
        self.assertEqual(self._contagens(), antes)
        for tabela in ('ordens_servico', 'livro_caixa', 'bg_recebimentos'):
            for valor in self._datas(tabela):
                self.assertRegex(valor, r'^\d{4}-\d{2}-\d{2}$')
        self.assertEqual(self._datas('ordens_servico'),
                         ['2026-10-19', '2026-11-20'])
        self.assertEqual(self._datas('livro_caixa'), ['2026-01-01'])
        self.assertEqual(self._datas('bg_recebimentos'), ['2026-12-31'])
        # Agenda/evento já estavam em ISO e não foram alterados.
        self.assertEqual(self._datas('bg_eventos'), ['2026-10-19'])
        with closing(sqlite3.connect(self.shop)) as db:
            marcadores = {r[0] for r in db.execute('SELECT id FROM bg_migrations')}
            self.assertIn(MIGRATION_ID, marcadores)
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')

        segunda = migrate_datas(self.auth, self.shop)
        self.assertFalse(segunda['aplicado'])
        self.assertEqual(segunda['backups'], [])
        self.assertEqual(self._contagens(), antes)
        with closing(sqlite3.connect(self.shop)) as db:
            total = db.execute('SELECT COUNT(*) FROM bg_migrations WHERE id=?',
                               (MIGRATION_ID,)).fetchone()[0]
            self.assertEqual(total, 1)

    def test_datas_ja_iso_nao_geram_conversao(self):
        with closing(sqlite3.connect(self.shop)) as db:
            db.execute("UPDATE ordens_servico SET data='2026-05-02'")
            db.commit()
        resultado = migrate_datas(self.auth, self.shop)
        self.assertTrue(resultado['aplicado'])
        self.assertEqual(resultado['convertidas']['ordens_servico'], 0)
        self.assertEqual(set(self._datas('ordens_servico')), {'2026-05-02'})

    def test_data_invalida_nao_derruba_startup_e_fica_em_quarentena(self):
        with closing(sqlite3.connect(self.shop)) as db:
            db.execute("UPDATE ordens_servico SET data='data-quebrada' WHERE id=1")
            db.commit()
        resultado = migrate_datas(self.auth, self.shop)
        self.assertFalse(resultado['aplicado'])
        self.assertEqual(resultado['quarentena'], 1)
        self.assertEqual(resultado['invalidos'][0][:2], ('ordens_servico', 1))
        self.assertEqual(self._datas('ordens_servico')[1], '20/11/2026')
        with closing(sqlite3.connect(self.shop)) as db:
            marcadores = db.execute('SELECT COUNT(*) FROM bg_migrations WHERE id=?',
                                    (MIGRATION_ID,)).fetchone()[0]
            self.assertEqual(marcadores, 0)
            quarentena = db.execute('SELECT tabela,rowid,valor FROM bg_datas_quarentena').fetchall()
            self.assertEqual(quarentena, [('ordens_servico', 1, 'data-quebrada')])
        # BAIXO 6: retry com quarentena reaproveita os backups da 1ª tentativa.
        pasta_backups = Path(self.shop).parent / 'backups'
        antes = sorted(p.name for p in pasta_backups.glob('*.db'))
        segunda = migrate_datas(self.auth, self.shop)
        self.assertFalse(segunda['aplicado'])
        self.assertEqual(segunda['backups'], resultado['backups'])
        self.assertEqual(sorted(p.name for p in pasta_backups.glob('*.db')), antes)

    def test_para_iso(self):
        self.assertEqual(para_iso('19/10/2026'), '2026-10-19')
        self.assertEqual(para_iso('2026-10-19'), '2026-10-19')
        self.assertIsNone(para_iso(''))
        self.assertIsNone(para_iso(None))
        with self.assertRaises(ValueError):
            para_iso('31/02/2026')
        self.assertTrue(re.fullmatch(r'\d{4}-\d{2}-\d{2}', para_iso('01/01/2026')))


if __name__ == '__main__':
    unittest.main()
