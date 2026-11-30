# -*- coding: utf-8 -*-
"""Exportações locais por oficina (Fase 2/T4).

Não existe mais backup global neste módulo: operações que incluem todas as
oficinas pertencem a ``backend/backup_manager.py`` e exigem administrador da
plataforma. Aqui toda função exige ``tenant_id`` e token da requisição.
"""
import json
from datetime import datetime, timezone

from security.access import authorize
from backup_manager import BACKUP_DIR, backup_tenant, save_tenant_backup


def _destino():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    return BACKUP_DIR


def create_backup(tenant_id, token):
    """Grava exportação JSON contendo apenas as linhas deste tenant."""
    authorize('backup', token, tenant_id)
    conteudo = backup_tenant(tenant_id)
    output = save_tenant_backup(tenant_id, conteudo)
    with output.open(encoding='utf-8') as arquivo:
        verificado = json.load(arquivo)
    if verificado.get('tenant_id') != conteudo['tenant_id']:
        raise ValueError('A exportação falhou na verificação.')
    return output


def ensure_daily_backup(tenant_id, token):
    """No máximo uma exportação por dia para esta oficina."""
    authorize('backup', token, tenant_id)
    dia = datetime.now(timezone.utc).strftime('%Y%m%d')
    existentes = list(_destino().glob('oficina-%s-%sT*.json' % (int(tenant_id), dia)))
    if existentes:
        return None
    return create_backup(tenant_id, token)


__all__ = ['create_backup', 'ensure_daily_backup']
