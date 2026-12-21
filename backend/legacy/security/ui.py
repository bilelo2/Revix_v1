from datetime import datetime, timezone
import streamlit as st
from config import AUTH_DB_PATH, OFICINA_NOME, LOGO_PATH
from security.store import Store, ROLES, GENERIC_LOGIN_ERROR

LABELS = {'administrador':'Administrador', 'gerente':'Gerente', 'atendimento':'Atendimento',
          'mecanico':'Mecânico', 'financeiro':'Financeiro'}


def clear_session():
    st.session_state.clear()


def require_login():
    store = Store(AUTH_DB_PATH)
    token = st.session_state.get('auth_token')
    if token:
        try:
            user = store.identity(token)
            if user['must_change']:
                st.title('Defina sua senha pessoal')
                password_form(store, token, mandatory=True)
                if st.button('Sair'):
                    store.logout(token)
                    clear_session()
                    st.rerun()
                st.stop()
            return store, token, user
        except PermissionError:
            clear_session()
            st.warning('Sessão encerrada. Entre novamente.')
    left, center, right = st.columns([1, 2, 1])
    with center:
        st.image(LOGO_PATH, width=180)
        st.title(OFICINA_NOME)
        st.caption('Acesse sua conta para continuar.')
        if not store.initialized():
            st.info('Primeiro acesso: o responsável pela instalação precisa criar a conta de administrador pelo utilitário local. Consulte o LEIA-ME.')
            st.stop()
        with st.form('login'):
            username = st.text_input('Usuário', max_chars=80)
            password = st.text_input('Senha', type='password', max_chars=256)
            submit = st.form_submit_button('Entrar', type='primary', width='stretch')
        if submit:
            token = store.login(username, password)
            if token:
                clear_session()
                st.session_state.auth_token = token
                st.rerun()
            st.error(GENERIC_LOGIN_ERROR)
        st.caption('Esqueceu sua senha? Solicite a redefinição ao administrador.')
    st.stop()


def password_form(store, token, mandatory=False):
    with st.form('change_password'):
        old = st.text_input('Senha atual', type='password', max_chars=256)
        new = st.text_input('Nova senha — mínimo de 12 caracteres', type='password', max_chars=256)
        confirm = st.text_input('Repita a nova senha', type='password', max_chars=256)
        submit = st.form_submit_button('Salvar nova senha')
    if submit:
        try:
            if new != confirm:
                raise ValueError('As senhas não coincidem.')
            store.change_password(token, old, new)
            clear_session()
            st.success('Senha alterada. Entre novamente com a nova senha.')
            st.button('Voltar ao login', on_click=clear_session)
            st.stop()
        except (ValueError, PermissionError) as exc:
            st.error(str(exc))


def render_users(store, token):
    store.identity(token, 'usuarios')
    st.title('Gestão de usuários')
    st.caption('Cadastre funcionários, escolha perfis e controle os acessos.')
    st.caption('Mecânicos acessam as OS não finalizadas, sem valores. Exclusão e gestão de usuários são exclusivas do administrador.')
    users = store.list_users(token)
    st.dataframe([{'Nome':u['name'], 'Usuário':u['username'], 'Perfil':LABELS[u['role']],
                   'Situação':'Ativo' if u['active'] else 'Desativado'} for u in users], width='stretch', hide_index=True)
    create, edit, audit = st.tabs(['Novo funcionário', 'Editar acesso', 'Histórico'])
    with create:
        with st.form('create_user', clear_on_submit=True):
            name = st.text_input('Nome completo', max_chars=120)
            username = st.text_input('Login do funcionário', max_chars=80)
            role = st.selectbox('Perfil', list(ROLES), index=2, format_func=LABELS.get)
            password = st.text_input('Senha provisória — mínimo de 12 caracteres', type='password', max_chars=256)
            submit = st.form_submit_button('Cadastrar funcionário', type='primary')
        if submit:
            try:
                store.create_user(token, username, name, role, password)
                st.success('Funcionário cadastrado. A troca da senha será exigida no primeiro acesso.')
            except (ValueError, PermissionError) as exc:
                st.error(str(exc))
    with edit:
        selected = st.selectbox('Funcionário', users, format_func=lambda u: f"{u['name']} ({u['username']})")
        with st.form(f"edit_{selected['id']}"):
            name = st.text_input('Nome', value=selected['name'], max_chars=120)
            role = st.selectbox('Perfil de acesso', list(ROLES), index=list(ROLES).index(selected['role']), format_func=LABELS.get)
            active = st.checkbox('Usuário ativo', value=bool(selected['active']))
            save = st.form_submit_button('Salvar alterações')
        if save:
            try:
                store.update_user(token, selected['id'], name, role, active)
                st.rerun()
            except (ValueError, PermissionError) as exc:
                st.error(str(exc))
        with st.form(f"reset_{selected['id']}"):
            password = st.text_input('Nova senha provisória', type='password', max_chars=256)
            confirm = st.checkbox('Confirmo a redefinição e o encerramento das sessões deste usuário')
            reset = st.form_submit_button('Redefinir senha')
        if reset:
            try:
                if not confirm:
                    raise ValueError('Confirme a redefinição antes de continuar.')
                store.reset_password(token, selected['id'], password)
                st.success('Senha redefinida. O funcionário deverá trocá-la no próximo acesso.')
            except (ValueError, PermissionError) as exc:
                st.error(str(exc))
    with audit:
        rows = store.audit_log(token)
        for row in rows:
            row['at'] = datetime.fromtimestamp(row['at'], tz=timezone.utc).strftime('%d/%m/%Y %H:%M UTC')
        st.caption('Últimos 100 eventos de acesso e gestão de usuários. O histórico de OS e pagamentos depende da integração dos módulos.')
        st.dataframe(rows, width='stretch', hide_index=True)
