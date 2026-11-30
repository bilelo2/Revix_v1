from config import AUTH_DB_PATH
from security.store import Store, permissions_for, ROLES, PERMISSIONS  # noqa: F401


def authorize(permission, token, tenant_id=None):
    """Autorização unificada: uma única checagem de permissão e de tenant.

    O token **sempre** vem da requisição: não existe fallback de sessão do
    Streamlit. ``tenant_id`` é obrigatório para operações de domínio: um token
    de outra oficina (ou da plataforma, sem tenant) nunca é aceito.
    """
    if not token:
        raise PermissionError('Token da requisição ausente. Entre novamente.')
    identity = Store(AUTH_DB_PATH).identity(token, permission)
    if tenant_id is not None:
        if identity['is_platform'] or identity.get('tenant_id') != tenant_id:
            raise PermissionError('Acesso negado para este tenant.')
    elif identity['is_platform'] or identity.get('tenant_id') is None:
        raise PermissionError('Conta da plataforma não acessa dados de domínio.')
    return identity


def allowed(permission, token, tenant_id=None):
    try:
        authorize(permission, token, tenant_id=tenant_id)
        return True
    except PermissionError:
        return False
