# -*- coding: utf-8 -*-
"""Provisionamento da plataforma (Fase 1/T4).

O administrador da plataforma tem ``is_platform=1`` e nenhum tenant de
domínio: não pode ler ordens, financeiro, mecânicos, usuários ou auditoria de
qualquer oficina. Toda operação com tabelas de plataforma passa por
``platform_session()`` (allowlist explícita).

O arquivo se chama ``revix_platform.py`` para não sombrear o módulo padrão
``platform`` (usado por SQLAlchemy e por outros pacotes).
"""
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from config import AUTH_DB_PATH, DB_PATH
from tenancy import platform_session, TenantModel
from tenant_slug import normalizar_slug, slug_unico, validar_slug
from legacy.security.store import Store, _esquecer_familia


def _metadata(tenant):
    return {
        'id': int(tenant.id),
        'slug': tenant.slug,
        'nome': tenant.nome,
        'ativo': bool(tenant.ativo),
        'criado_em': tenant.criado_em,
    }


def _nova_sequencia(tenant_id):
    with closing(sqlite3.connect(DB_PATH, timeout=30)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS bg_sequencias ('
                   'tenant_id INTEGER NOT NULL, nome TEXT NOT NULL, valor INTEGER NOT NULL, '
                   'PRIMARY KEY (tenant_id, nome))')
        db.execute('INSERT OR IGNORE INTO bg_sequencias(tenant_id,nome,valor) VALUES (?,?,0)',
                   (tenant_id, 'os'))
        db.commit()


def _branding_inicial(tenant_id):
    with closing(sqlite3.connect(AUTH_DB_PATH, timeout=30)) as db:
        db.executemany('INSERT OR IGNORE INTO tenant_config(tenant_id,chave,valor) VALUES (?,?,?)',
                       [(tenant_id, 'branding_nome', 'Revix'),
                        (tenant_id, 'branding_logo', '/logo.png')])
        db.commit()


def _inserir_tenant(base, nome):
    """Checagem de slug + INSERT sob BEGIN IMMEDIATE, com retry em colisão."""
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    for _ in range(6):
        with platform_session() as db:
            db.execute(text('BEGIN IMMEDIATE'))  # trava escrita antes de checar
            existe = lambda slug: db.query(TenantModel).filter_by(slug=slug).first() is not None
            slug = validar_slug(slug_unico(base, existe))
            tenant = TenantModel(slug=slug, nome=nome, ativo=1,
                                 criado_em=datetime.now(timezone.utc).isoformat())
            db.add(tenant)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                continue
            db.refresh(tenant)
            return tenant
    raise ValueError('Não foi possível gerar um slug único para a oficina.')


def _compensar(tid):
    """Remove tenant e todos os efeitos colaterais em outros bancos."""
    with platform_session() as db:
        db.query(TenantModel).filter_by(id=tid).delete()
        db.commit()
    with closing(sqlite3.connect(AUTH_DB_PATH, timeout=30)) as db:
        db.execute('DELETE FROM tenant_config WHERE tenant_id=?', (tid,))
        db.commit()
    with closing(sqlite3.connect(DB_PATH, timeout=30)) as db:
        db.execute('DELETE FROM bg_sequencias WHERE tenant_id=?', (tid,))
        db.commit()


def criar_tenant(nome, admin, slug=None, actor_id=None):
    """Cria oficina + administrador. Slug é imutável; colisões ganham -2/-3."""
    nome = str(nome or '').strip()
    if not nome or len(nome) > 120:
        raise ValueError('Informe o nome da oficina (até 120 caracteres).')
    if not isinstance(admin, dict):
        raise ValueError('Informe os dados do administrador.')
    base = slug if slug is not None else normalizar_slug(nome)
    if slug is not None:
        validar_slug(base)

    tenant = _inserir_tenant(base, nome)
    tid = int(tenant.id)
    try:
        _branding_inicial(tid)
        _nova_sequencia(tid)
        with Store(AUTH_DB_PATH).connect() as db:
            Store(AUTH_DB_PATH)._insert_user(
                db, tid, admin.get('username'),
                admin.get('nome') or admin.get('name'),
                admin.get('password'), 'administrador',
                admin.get('email', ''), must_change=0)
            Store(AUTH_DB_PATH)._audit(db, actor_id, 'tenant_criado', tid,
                                       detail={'tenant': tenant.slug}, tenant_id=tid)
    except Exception:
        _compensar(tid)
        raise
    return _metadata(tenant)


def listar_tenants():
    """Somente metadados — nenhum dado de domínio ou de usuário."""
    with platform_session() as db:
        return [_metadata(t) for t in db.query(TenantModel).order_by(TenantModel.id).all()]


def obter_tenant(tenant_id):
    with platform_session() as db:
        tenant = db.get(TenantModel, int(tenant_id))
        return _metadata(tenant) if tenant else None


def atualizar_tenant(tenant_id, nome=None, ativo=None, slug=None):
    """Renomeia/ativa/desativa. ``slug`` é imutável e sua presença é erro."""
    if slug is not None:
        raise ValueError('O slug do tenant é imutável.')
    if nome is not None and (not str(nome).strip() or len(str(nome).strip()) > 120):
        raise ValueError('Informe o nome da oficina (até 120 caracteres).')
    with platform_session() as db:
        tenant = db.get(TenantModel, int(tenant_id))
        if not tenant:
            raise ValueError('Tenant não encontrado.')
        if nome is not None:
            tenant.nome = str(nome).strip()
        if ativo is not None:
            tenant.ativo = int(bool(ativo))
        db.commit()
        db.refresh(tenant)
        resultado = _metadata(tenant)
    if ativo is not None and not ativo:
        with closing(sqlite3.connect(AUTH_DB_PATH, timeout=30)) as db:
            familias = [r[0] for r in db.execute(
                'SELECT DISTINCT familia FROM refresh_tokens WHERE tenant_id=?',
                (int(tenant_id),)).fetchall()]
            db.execute('DELETE FROM sessions WHERE tenant_id=?', (int(tenant_id),))
            # Refresh tokens também deixam de valer quando a oficina é desativada.
            # 0 = revogação definitiva (fora da janela de graça de rotação).
            db.execute('''UPDATE refresh_tokens SET revoked_at=?,rotacionado_em=NULL,
                substituido_por=NULL WHERE tenant_id=? AND revoked_at IS NULL''',
                       (0.0, int(tenant_id)))
            db.commit()
        for familia in familias:
            _esquecer_familia(familia)
    store = Store(AUTH_DB_PATH)
    with store.connect() as db:
        store._audit(db, None, 'tenant_desativado' if ativo is False else 'tenant_atualizado',
                     int(tenant_id), detail={}, tenant_id=int(tenant_id))
    return resultado


def branding(tenant_id):
    with closing(sqlite3.connect(AUTH_DB_PATH, timeout=30)) as db:
        return {chave: valor for chave, valor in db.execute(
            'SELECT chave,valor FROM tenant_config WHERE tenant_id=?', (tenant_id,))}


# Chaves de identidade visual expostas por /api/tenant/branding. Nenhuma
# configuração fiscal (CNPJ, inscrição municipal, código de serviço) entra
# nesta lista: o contrato é estável e seguro para portal/app.
_BRANDING_KEYS = ("branding_nome", "branding_nome_exibicao", "branding_telefone",
                  "branding_endereco", "branding_logo")


def branding_publico(tenant_id):
    """Identidade visual do tenant para impressão/WhatsApp (sem dados fiscais)."""
    if not isinstance(tenant_id, int) or isinstance(tenant_id, bool) or tenant_id <= 0:
        raise PermissionError('Tenant inválido para branding.')
    marcadores = ','.join('?' for _ in _BRANDING_KEYS)
    with closing(sqlite3.connect(AUTH_DB_PATH, timeout=30)) as db:
        db.row_factory = sqlite3.Row
        config = {r['chave']: r['valor'] for r in db.execute(
            'SELECT chave,valor FROM tenant_config WHERE tenant_id=? AND chave IN (%s)'
            % marcadores, (tenant_id, *_BRANDING_KEYS)).fetchall()}
        tenant = db.execute('SELECT slug,nome FROM tenants WHERE id=?',
                            (tenant_id,)).fetchone()
    # Prioridade documentada: branding_nome_exibicao > tenants.nome >
    # branding_nome (chave legada, muitas vezes "Revix").
    nome = (config.get('branding_nome_exibicao')
            or (tenant['nome'] if tenant else '')
            or config.get('branding_nome'))
    return {
        'nome': str(nome or ''),
        'telefone': str(config.get('branding_telefone') or ''),
        'endereco': str(config.get('branding_endereco') or ''),
        'logo': str(config.get('branding_logo') or '/logo.png'),
        'slug': str(tenant['slug'] if tenant else ''),
    }


def criar_admin_plataforma(username, nome, email, password):
    return Store(AUTH_DB_PATH).criar_admin_plataforma(username, nome, email, password)
