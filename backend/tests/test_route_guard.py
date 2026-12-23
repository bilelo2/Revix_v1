"""Varredura de app.routes: nenhuma rota de domínio sem tenant fail-closed.

Allowlist documentada (sem tenant de oficina):
  /api/health, /api/setup, /api/auth/login, /api/platform/login,
  /api/auth/recovery/confirm, /api/auth/refresh (Fase 3: credencial é o refresh
  token; serve oficina e plataforma), /v/{token}, /api/platform/bootstrap
  (one-shot, segredo de instalação), /api/platform/recover (emergência,
  segredo BG_PLATFORM_RECOVERY_TOKEN; desligada sem a variável), /api/platform/* demais rotas (exige
  is_platform), /api/admin/backups (backups globais: plataforma apenas).
Rotas de conta (/auth/me, /auth/logout, /auth/password) aceitam sessão de
oficina ou da plataforma; todas as demais rotas precisam de tenant_user().
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
if 'BG_DATA_DIR' not in os.environ:
    os.environ['BG_DATA_DIR'] = tempfile.mkdtemp(prefix='bg-t4-routes-')

from fastapi.routing import APIRoute  # noqa: E402
import main  # noqa: E402

PUBLIC = {
    '/api/health', '/api/setup', '/api/auth/login', '/api/platform/login',
    '/api/auth/recovery/confirm', '/api/auth/refresh', '/v/{token}',
    '/api/platform/bootstrap', '/api/platform/recover',
}
SESSION = {'/api/auth/me', '/api/auth/logout', '/api/auth/password'}
PLATFORM_ONLY_PREFIXES = ('/api/platform/', '/api/admin/backups')


def _dependencias(dependant):
    for sub in dependant.dependencies:
        yield sub
        yield from _dependencias(sub)


def _flags(rota, nome):
    return [d.call for d in _dependencias(rota.dependant)
            if getattr(d.call, nome, False)]


class RouteGuardTests(unittest.TestCase):
    def test_toda_rota_de_dominio_exige_tenant(self):
        rotas = [r for r in main.app.routes if isinstance(r, APIRoute)]
        self.assertTrue(rotas)
        erros = []
        for rota in rotas:
            if rota.path in PUBLIC:
                continue
            plataforma = bool(_flags(rota, '__platform_required__'))
            if (rota.path.startswith(PLATFORM_ONLY_PREFIXES)
                    or (plataforma and rota.path not in SESSION)):
                if not plataforma:
                    erros.append('plataforma ausente: ' + rota.path)
                continue
            if rota.path in SESSION:
                if not _flags(rota, '__session_required__'):
                    erros.append('rota de conta sem dependência de sessão: ' + rota.path)
                continue
            if not _flags(rota, '__tenant_required__'):
                erros.append('domínio sem tenant: ' + rota.path)
        self.assertEqual(erros, [], '\n'.join(erros))

    def test_require_legado_foi_fundido(self):
        self.assertFalse(hasattr(main, 'require'))
        self.assertTrue(callable(main.tenant_user))
        self.assertTrue(callable(main.platform_user))

    def test_allowlist_nao_expoe_rotas_de_dominio(self):
        for caminho in PUBLIC:
            self.assertFalse(caminho.startswith('/api/orders'))
            self.assertFalse(caminho.startswith('/api/finance'))
            self.assertFalse(caminho.startswith('/api/mechanics'))

    def test_audit_access_exige_backup(self):
        rota = next(r for r in main.app.routes
                    if isinstance(r, APIRoute) and r.path == '/api/audit/access')
        permissoes = []
        for dependencia in _dependencias(rota.dependant):
            permissoes += [c.cell_contents for c in (dependencia.call.__closure__ or ())
                           if isinstance(c.cell_contents, str)]
        self.assertIn('backup', permissoes)

    def test_cors_inclui_patch(self):
        middleware = [m for m in main.app.user_middleware
                      if getattr(m, 'cls', None).__name__ == 'CORSMiddleware']
        self.assertTrue(middleware)
        self.assertIn('PATCH', middleware[0].kwargs['allow_methods'])


if __name__ == '__main__':
    unittest.main()
