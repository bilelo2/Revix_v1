# -*- coding: utf-8 -*-
"""Isolamento multi-tenant fail-closed (Fase 1/T4).

* ``TenantMixin``: coluna ``tenant_id`` obrigatória e indexada em toda tabela
  de domínio.
* ``current_tenant``: ContextVar com o tenant da requisição.
* ``tenant_session(tenant_id)``: escopo ORM que aplica ``with_loader_criteria``
  (incluindo aliases) e recusa qualquer consulta sem contexto.
* ``new_tenant_row()``: cria linhas já marcadas com o tenant corrente; sem
  contexto levanta ``PermissionError``.
* ``platform_session()``: sessão restrita a uma allowlist explícita de tabelas
  de plataforma (nunca tabelas de domínio).
"""
import re
from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy import Column, Integer, String, Table, create_engine, event
from sqlalchemy.orm import Session, declarative_base, sessionmaker, with_loader_criteria
from sqlalchemy.sql import visitors
from sqlalchemy.sql.elements import TextClause

from config import AUTH_DB_PATH

current_tenant = ContextVar('current_tenant', default=None)
_platform_mode = ContextVar('bg_platform_mode', default=False)

# Preenchido por database.models ao declarar os modelos de domínio.
_TENANT_MODELS = []
TENANT_TABLES = frozenset({
    'ordens_servico', 'livro_caixa', 'bg_recebimentos', 'bg_eventos',
    'bg_sequencias', 'nfse_prestador_config', 'nfse_documento_os',
    'agenda_contas', 'fotos',
})
PLATFORM_TABLES = frozenset({'tenants', 'tenant_config'})


class TenantMixin:
    """Mixin declarativo: nenhuma linha de domínio existe sem tenant."""

    tenant_id = Column(Integer, nullable=False, index=True)


def register_tenant_models(models):
    _TENANT_MODELS[:] = list(models)


def _statement_tables(statement):
    nomes = set()
    try:
        elementos = visitors.iterate(statement)
    except Exception:
        return nomes
    for item in elementos:
        tabela = getattr(item, 'table', None)
        if tabela is not None and getattr(tabela, 'name', None) in TENANT_TABLES | PLATFORM_TABLES:
            nomes.add(tabela.name)
        if isinstance(item, Table) and item.name in TENANT_TABLES | PLATFORM_TABLES:
            nomes.add(item.name)
    return nomes


# Identificador SQL simples (aspas opcionais) e, se houver, qualificação por schema.
_SQL_IDENT = (r'(?:["`\[]?[A-Za-z_][A-Za-z0-9_]*["`\]]?'
              r'(?:\s*\.\s*["`\[]?[A-Za-z_][A-Za-z0-9_]*["`\]]?)?)')
_SQL_TABLE_RE = re.compile(
    r'\b(?:FROM|JOIN|UPDATE|INSERT\s+INTO|DELETE\s+FROM)\s+'
    r'((?:%s\s*,\s*)*%s)' % (_SQL_IDENT, _SQL_IDENT),
    re.IGNORECASE,
)


def _text_tables(statement):
    """Extrai TODAS as tabelas citadas em SQL cru (TextClause).

    O visitante ORM não enxerga TextClause; sem esta extração, um
    ``SELECT * FROM users`` passaria por platform_session como "sem tabela".
    Comandos sem tabela (ex.: BEGIN IMMEDIATE) continuam permitidos.
    """
    if not isinstance(statement, TextClause):
        return set()
    sql = str(getattr(statement, 'text', '') or '')
    nomes = set()
    for encontrado in _SQL_TABLE_RE.finditer(sql):
        for parte in encontrado.group(1).split(','):
            identificador = parte.strip().split('.')[-1].strip('"`[]').lower()
            if identificador:
                nomes.add(identificador)
    return nomes


@event.listens_for(Session, 'do_orm_execute')
def _tenant_guard(state):
    tabelas = _statement_tables(state.statement) | _text_tables(state.statement)
    if _platform_mode.get():
        if tabelas - PLATFORM_TABLES:
            raise PermissionError('platform_session não acessa tabelas de domínio.')
        return
    if tabelas & TENANT_TABLES and isinstance(state.statement, TextClause):
        # SQL cru de domínio não passa pelo with_loader_criteria: recusar é a
        # única forma de manter o isolamento fail-closed.
        raise PermissionError('SQL cru de domínio não é permitido; use tenant_session() e ORM.')
    if not tabelas:
        return  # comandos sem tabela (ex.: BEGIN IMMEDIATE) não endereçam domínio
    if not getattr(state, 'is_select', False) and not getattr(state, 'is_update', False) \
            and not getattr(state, 'is_delete', False):
        return
    tenant_id = current_tenant.get()
    if tenant_id is None:
        raise PermissionError('Contexto de tenant ausente. Acesso negado.')
    filtros = [with_loader_criteria(modelo,
                                    lambda cls: cls.tenant_id == tenant_id,
                                    include_aliases=True)
               for modelo in _TENANT_MODELS]
    if filtros:
        state.statement = state.statement.options(*filtros)


@contextmanager
def tenant_session(tenant_id):
    """Escopo ORM vinculado a um tenant; nunca usa tenant padrão implícito."""
    if not isinstance(tenant_id, int) or isinstance(tenant_id, bool) or tenant_id <= 0:
        raise PermissionError('Tenant inválido para sessão de domínio.')
    token = current_tenant.set(tenant_id)
    db = Session(bind=_domain_engine(), autoflush=False, expire_on_commit=False)
    try:
        yield db
    finally:
        db.close()
        current_tenant.reset(token)


def new_tenant_row(model, **valores):
    """Instância de modelo de domínio com tenant_id obrigatório."""
    tenant_id = current_tenant.get()
    if tenant_id is None:
        raise PermissionError('Contexto de tenant ausente. Não é possível criar linha.')
    return model(tenant_id=tenant_id, **valores)


def _domain_engine():
    # Import tardio para evitar ciclo: models registra os modelos ao ser importado.
    from database.models import engine
    return engine


# --- sessão de plataforma (tabelas permitidas, nunca domínio) ---------------
PlatformBase = declarative_base()


class TenantModel(PlatformBase):
    __tablename__ = 'tenants'

    id = Column(Integer, primary_key=True, autoincrement=True)
    slug = Column(String(31), nullable=False, unique=True)
    nome = Column(String(120), nullable=False)
    ativo = Column(Integer, nullable=False, default=1)
    criado_em = Column(String(40), nullable=False)


_platform_engine = create_engine(
    'sqlite:///%s' % AUTH_DB_PATH,
    connect_args={'check_same_thread': False, 'timeout': 30},
)
PlatformSession = sessionmaker(bind=_platform_engine, autoflush=False, expire_on_commit=False)


@contextmanager
def platform_session():
    """Sessão somente para as tabelas de plataforma em usuarios.db."""
    token_modo = _platform_mode.set(True)
    token_tenant = current_tenant.set(None)
    db = PlatformSession()
    try:
        yield db
    finally:
        db.close()
        current_tenant.reset(token_tenant)
        _platform_mode.reset(token_modo)
