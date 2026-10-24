from config import AUTH_DB_PATH
from security.store import Store

PERMISSIONS = {
    'administrador': {'os.read','os.write','os.close','os.delete','os.assign','os.work','finance.read','finance.write','backup'},
    'gerente': {'os.read','os.write','os.close','os.assign','finance.read','finance.write'},
    'atendimento': {'os.read','os.write'},
    'mecanico': {'os.read','os.work'},
    'financeiro': {'os.read','finance.read','finance.write'},
}


def authorize(permission, token=None):
    if token is None:
        import streamlit as st
        token = st.session_state.get('auth_token')
    identity = Store(AUTH_DB_PATH).identity(token)
    if identity['must_change'] or permission not in PERMISSIONS.get(identity['role'], set()):
        raise PermissionError('Seu perfil não tem permissão para esta operação.')
    return identity


def allowed(permission):
    try:
        authorize(permission)
        return True
    except PermissionError:
        return False
