# -*- coding: utf-8 -*-
"""Varredura estática: SQL cru de fiscal/agenda/fotos exige tenant em toda query."""
import ast
import inspect
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / 'legacy'))
if 'BG_DATA_DIR' not in os.environ:
    os.environ['BG_DATA_DIR'] = tempfile.mkdtemp(prefix='bg-t4-sqlguard-')

import fotos_store  # noqa: E402
import fiscal_registry  # noqa: E402
import agenda_financeira  # noqa: E402
import backup_manager  # noqa: E402
import tenancy  # noqa: E402
from security.access import authorize  # noqa: E402

TABELAS = ('nfse_prestador_config', 'nfse_documento_os', 'agenda_contas', 'fotos',
           'ordens_servico', 'livro_caixa', 'bg_recebimentos', 'bg_eventos', 'bg_sequencias')

PUBLICAS = {
    fiscal_registry: ('get_document', 'set_document', 'get_config', 'save_config'),
    agenda_financeira: ('list_contas', 'create_conta', 'update_conta', 'mark_paid',
                        'delete_conta', 'alerts'),
    fotos_store: ('validar_tenant', 'tenant_dir', 'registrar_foto', 'listar_paths',
                  'sincronizar_os', 'permite_path'),
}


def _const_str(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        return _const_str(node.left)
    return None


def _sqls(modulo):
    arvore = ast.parse(Path(modulo.__file__).read_text(encoding='utf-8'))
    for no in ast.walk(arvore):
        if not (isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute)
                and no.func.attr == 'execute' and no.args):
            continue
        sql = _const_str(no.args[0])
        if sql:
            yield sql


class RawSqlGuardTests(unittest.TestCase):
    def test_funcoes_publicas_exigem_tenant_id_posicional(self):
        for modulo, nomes in PUBLICAS.items():
            for nome in nomes:
                funcao = getattr(modulo, nome)
                with self.subTest(modulo=modulo.__name__, funcao=nome):
                    self.assertEqual(list(inspect.signature(funcao).parameters)[0], 'tenant_id')
                    with self.assertRaises(TypeError):
                        funcao()

    def test_sql_cru_sem_where_tenant(self):
        erros = []
        for modulo in (fiscal_registry, agenda_financeira, fotos_store, backup_manager):
            for sql in _sqls(modulo):
                minusculo = sql.lower()
                if not any(tabela in minusculo for tabela in TABELAS):
                    continue
                inicio = sql.lstrip().upper()
                if inicio.startswith(('CREATE', 'DROP', 'PRAGMA', 'ALTER')):
                    continue
                if inicio.startswith('INSERT'):
                    if 'TENANT_ID' not in sql.upper():
                        erros.append('%s: INSERT sem tenant_id: %s' % (modulo.__name__, sql))
                elif 'WHERE TENANT_ID' not in sql.upper():
                    erros.append('%s: sem WHERE tenant_id: %s' % (modulo.__name__, sql))
        self.assertEqual(erros, [], '\n'.join(erros))

    def test_chave_antiga_id_1_nao_volta(self):
        fonte = Path(fiscal_registry.__file__).read_text(encoding='utf-8')
        self.assertNotIn('CHECK(id=1)', fonte)
        self.assertNotIn('WHERE id=1', fonte)
        # PK composta e config por tenant continuam presentes.
        self.assertIn('PRIMARY KEY (tenant_id, numero_os)', fonte)
        self.assertIn('tenant_id INTEGER PRIMARY KEY', fonte)

    def test_tabela_fotos_na_migracao_e_na_allowlist(self):
        self.assertIn('fotos', tenancy.TENANT_TABLES)
        mig = (BACKEND / 'migrations' / 'fotos.py').read_text(encoding='utf-8')
        self.assertIn('002_fotos_por_tenant', mig)
        self.assertIn('tenant_id INTEGER NOT NULL', mig)
        self.assertIn('backup_antes(', mig)
        self.assertIn('publico_no_portal', mig)

    def test_sem_fallback_de_sessao_streamlit(self):
        for nome in ('security/access.py', 'utils/photos.py'):
            fonte = (BACKEND / 'legacy' / nome).read_text(encoding='utf-8')
            self.assertNotIn('import streamlit', fonte)
        fascada = mock.MagicMock()
        with mock.patch.dict(sys.modules, {'streamlit': fascada}):
            with self.assertRaises(PermissionError):
                authorize('os.write', None, 1)
            with self.assertRaises(PermissionError):
                photos = __import__('utils.photos', fromlist=['save_photos'])
                photos.save_photos(1, [], {}, None)
        fascada.assert_not_called()

    def test_operacao_global_de_backup_bloqueada_para_admin_de_oficina(self):
        with self.assertRaises(PermissionError) as erro:
            backup_manager.backup_global()
        self.assertIn('plataforma', str(erro.exception))
        with self.assertRaises(PermissionError):
            backup_manager.list_global_backups()
        with self.assertRaises(PermissionError):
            backup_manager.backup_tenant(0)


if __name__ == '__main__':
    unittest.main()
