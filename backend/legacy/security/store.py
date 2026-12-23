"""Autenticação local multi-tenant. Nunca reutilizar esta base como banco de ordens de serviço."""
import base64
import hashlib
import hmac
import json
import secrets
import sqlite3
import time
import os
from datetime import datetime, timezone
import re
import smtplib
import threading
from email.message import EmailMessage
from contextlib import contextmanager
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from config import DEFAULT_TENANT_SLUG
from migrations.inicial import ensure_auth_schema
from utils.erros import NaoEncontrado
from tenant_slug import validar_slug

# Fonte única de verdade: antes existiam ROLES (menus) e PERMISSIONS (API)
# divergentes. permissions_for() é usada por /auth/me, authorize() e Store.
_CANONICAL_PERMISSIONS = {
    'administrador': {'inicio', 'os_modulo', 'financeiro', 'usuarios',
                      'os.read', 'os.write', 'os.close', 'os.delete', 'os.assign',
                      'os.work', 'finance.read', 'finance.write', 'backup',
                      'estoque', 'estoque.read', 'estoque.move', 'estoque.precos'},
    'gerente': {'inicio', 'os_modulo', 'financeiro',
                'os.read', 'os.write', 'os.close', 'os.assign',
                'finance.read', 'finance.write',
                'estoque', 'estoque.read', 'estoque.move', 'estoque.precos'},
    'atendimento': {'inicio', 'os_modulo', 'os.read', 'os.write',
                    'estoque', 'estoque.read', 'estoque.move', 'estoque.precos'},
    'mecanico': {'inicio', 'os_modulo', 'os.read', 'os.work',
                 'estoque', 'estoque.read', 'estoque.move'},
    'financeiro': {'inicio', 'financeiro', 'os.read', 'finance.read', 'finance.write',
                   'estoque', 'estoque.read', 'estoque.move', 'estoque.precos'},
}
SESSION_SECONDS = 8 * 60 * 60
IDLE_SECONDS = 30 * 60
# Fase 3: o access token continua opaco (8h/30min de ociosidade). O refresh
# token dura 30 dias por padrão e é rotacionado a cada uso.
REFRESH_SECONDS = int(os.getenv('BG_REFRESH_SECONDS', str(30 * 24 * 60 * 60)))
# Janela curta do cache local e janela (persistida) de replay de uma rotação.
# O replay em banco permite que QUALQUER worker devolva o par já emitido.
REFRESH_GRACE_SECONDS = float(os.getenv('BG_REFRESH_GRACE_SECONDS', '1.0'))
REFRESH_REPLAY_SECONDS = float(os.getenv('BG_REFRESH_REPLAY_SECONDS', '30'))
GENERIC_LOGIN_ERROR = 'Usuário ou senha inválidos, ou acesso temporariamente bloqueado.'
PLATFORM_TENANT_ID = 0  # sessões da plataforma não carregam tenant de domínio

# Cache local (otimização): a fonte de autoridade do replay é o banco.
_ROTATIONS = {}
_ROTATIONS_LOCK = threading.Lock()
# Revogações de segurança (reuso, logout, expiração, troca de senha) usam 0
# como selo: nunca entram na janela de graça das rotações normais.
_REVOGACAO_DEFINITIVA = 0.0


def _lembrar_rotacao(hash_antigo, emitido, familia):
    agora = time.time()
    with _ROTATIONS_LOCK:
        for chave, valor in list(_ROTATIONS.items()):
            if agora - valor[2] > max(REFRESH_REPLAY_SECONDS, 5):
                _ROTATIONS.pop(chave, None)
        _ROTATIONS[hash_antigo] = (emitido['token'], emitido['refresh_token'], agora, familia)


def _lembrar_recuperar(hash_antigo):
    with _ROTATIONS_LOCK:
        return _ROTATIONS.get(hash_antigo)


def _esquecer_familia(familia):
    """Remove do cache local toda rotação de uma família revogada."""
    if not familia:
        return
    with _ROTATIONS_LOCK:
        for chave, valor in list(_ROTATIONS.items()):
            if valor[3] == familia:
                _ROTATIONS.pop(chave, None)


def _esquecer_token(hash_antigo):
    with _ROTATIONS_LOCK:
        _ROTATIONS.pop(hash_antigo, None)


def permissions_for(role):
    return set(_CANONICAL_PERMISSIONS.get(role, set()))


# Compatibilidade com callers legados (ui.py, access.py); ambos espelham a
# mesma função canônica, sem divergência de permissões.
ROLES = {role: permissions_for(role) for role in _CANONICAL_PERMISSIONS}
PERMISSIONS = ROLES


def password_hash(password):
    if len(password) < 4 or len(password) > 256:
        raise ValueError('Use uma senha entre 4 e 256 caracteres.')
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
    return f'scrypt${salt.hex()}${digest.hex()}'


def password_matches(password, encoded):
    if not isinstance(password, str) or len(password) > 256:
        return False
    try:
        method, salt, digest = encoded.split('$')
        if method != 'scrypt':
            return False
        calculated = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
        return hmac.compare_digest(calculated, bytes.fromhex(digest))
    except (ValueError, TypeError):
        return False


def validate_email(value):
    value = (value or '').strip().lower()
    if value and (len(value) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value)):
        raise ValueError('Informe um e-mail válido.')
    return value


def send_recovery_mail(destination, code):
    host = os.getenv('BG_SMTP_HOST', '').strip()
    sender = os.getenv('BG_SMTP_FROM', '').strip()
    username = os.getenv('BG_SMTP_USER', '').strip()
    password = os.getenv('BG_SMTP_PASSWORD', '')
    if not host or not sender or not username or not password:
        raise RuntimeError('Envio de recuperação ainda não configurado pelo administrador.')
    port = int(os.getenv('BG_SMTP_PORT', '465'))
    msg = EmailMessage()
    msg['From'] = sender
    msg['To'] = destination
    msg['Subject'] = 'BG Performance - Código para redefinir senha'
    msg.set_content(f'Seu código é {code}. Ele expira em 10 minutos. Se não solicitou, ignore este e-mail.')
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=12) as smtp:
            smtp.login(username, password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=12) as smtp:
            smtp.starttls()
            smtp.login(username, password)
            smtp.send_message(msg)


def username_key(value):
    value = value.strip().lower()
    if not 3 <= len(value) <= 80 or not all(c.isascii() and (c.isalnum() or c in '._-@') for c in value):
        raise ValueError('O login deve ter 3 a 80 caracteres: letras, números ou . _ - @')
    return value


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        ensure_auth_schema(self.path)
        # Best effort: ACLs on Windows must be configured by the operator.
        Path(path).chmod(0o600)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:
                yield db
        finally:
            db.close()

    def _tenant_of(self, db, actor, explicit=None):
        if explicit is not None:
            return int(explicit)
        if actor:
            row = db.execute('SELECT tenant_id FROM users WHERE id=?', (actor,)).fetchone()
            if row:
                return int(row['tenant_id'] or 0)
        return PLATFORM_TENANT_ID

    def _audit(self, db, actor, action, target=None, detail=None, tenant_id=None):
        tid = self._tenant_of(db, actor, tenant_id)
        db.execute('INSERT INTO audit(at,actor,tenant_id,action,target,detail) VALUES (?,?,?,?,?,?)',
                   (time.time(), actor, tid, action, target,
                    json.dumps(detail or {}, ensure_ascii=False)))

    def initialized(self):
        with self.connect() as db:
            return bool(db.execute('SELECT 1 FROM users LIMIT 1').fetchone())

    def _tenant_id(self, db, slug):
        row = db.execute('SELECT id,ativo FROM tenants WHERE slug=?', (str(slug or '').strip().lower(),)).fetchone()
        if not row or not row['ativo']:
            return None
        return int(row['id'])

    # -- bootstrap ---------------------------------------------------------
    def _insert_user(self, db, tenant_id, username, name, password, role,
                     email="", is_platform=0, must_change=1):
        username = username_key(username)
        hashed = password_hash(password)
        email = validate_email(email)
        if not str(name).strip() or len(str(name).strip()) > 120:
            raise ValueError('Informe um nome de até 120 caracteres.')
        if role not in ROLES:
            raise ValueError('Confira o perfil.')
        return db.execute(
            'INSERT INTO users(tenant_id,username,name,password,role,email,is_platform,must_change) '
            'VALUES (?,?,?,?,?,?,?,?)',
            (tenant_id, username, str(name).strip(), hashed, role, email,
             int(is_platform), int(must_change))).lastrowid

    def bootstrap(self, username, name, password, email=""):
        """Compatibilidade: admin do tenant padrão (CLI/legado)."""
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM users LIMIT 1').fetchone():
                raise ValueError('Já existe uma conta. Use a gestão de usuários.')
            tid = self._tenant_id(db, DEFAULT_TENANT_SLUG)
            if tid is None:
                raise ValueError('Tenant padrão inexistente.')
            uid = self._insert_user(db, tid, username, name, password, 'administrador',
                                    email, must_change=0)
            self._audit(db, uid, 'primeiro_administrador', uid, tenant_id=tid)

    def bootstrap_tenant(self, slug, nome, username, name, password, email=""):
        """POST /api/setup: cria tenant + administrador em uma transação."""
        slug = validar_slug(slug)
        if not str(nome or '').strip() or len(str(nome).strip()) > 120:
            raise ValueError('Informe o nome do tenant (até 120 caracteres).')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM users LIMIT 1').fetchone():
                raise ValueError('Sistema já configurado.')
            existente = db.execute('SELECT id FROM tenants WHERE slug=?', (slug,)).fetchone()
            if existente:
                # A migração 001 já cria o tenant padrão: o setup o reaproveita.
                tid = int(existente['id'])
                db.execute('UPDATE tenants SET nome=? WHERE id=?', (str(nome).strip(), tid))
            else:
                tid = db.execute('INSERT INTO tenants(slug,nome,ativo) VALUES (?,?,1)',
                                 (slug, str(nome).strip())).lastrowid
            db.execute('INSERT OR IGNORE INTO tenant_config(tenant_id,chave,valor) VALUES (?,?,?)',
                       (tid, 'branding_nome', 'Revix'))
            uid = self._insert_user(db, tid, username, name, password, 'administrador',
                                    email, must_change=0)
            self._audit(db, uid, 'primeiro_administrador', uid, tenant_id=tid)
            return tid

    def criar_admin_plataforma(self, username, nome, email, password):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM users WHERE is_platform=1').fetchone():
                raise ValueError('Já existe administrador da plataforma.')
            uid = self._insert_user(db, PLATFORM_TENANT_ID, username, nome, password,
                                    'administrador', email, is_platform=1, must_change=0)
            self._audit(db, uid, 'admin_plataforma_criado', uid,
                        tenant_id=PLATFORM_TENANT_ID)
            return uid

    def recuperar_admin_plataforma(self, username, nome, email, password, trocar_senha=False, reativar=True):
        """Acesso de emergência: redefine a senha de um admin da plataforma
        existente (reativando e destrancando) ou cria mais um. Quem chama já
        provou conhecer o segredo de recuperação da instalação."""
        hashed = password_hash(password)
        chave = username_key(username)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            linha = db.execute('SELECT id FROM users WHERE is_platform=1 AND username=?', (chave,)).fetchone()
            if linha:
                uid = linha['id']
                db.execute('UPDATE users SET password=?,active=CASE WHEN ? THEN 1 ELSE active END,must_change=?,'
                           'failures=0,locked_until=0 WHERE id=?',
                           (hashed, int(bool(reativar)), int(bool(trocar_senha)), uid))
                db.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
                self._revogar_refresh_usuario(db, uid)
                acao = 'admin_plataforma_senha_recuperada'
            else:
                uid = self._insert_user(db, PLATFORM_TENANT_ID, username, nome, password,
                                        'administrador', email, is_platform=1,
                                        must_change=int(bool(trocar_senha)))
                acao = 'admin_plataforma_criado_por_recuperacao'
            self._audit(db, uid, acao, uid, tenant_id=PLATFORM_TENANT_ID)
            return uid

    # -- painel da plataforma -------------------------------------------------
    def admins_plataforma(self):
        with self.connect() as db:
            return [{'id': r['id'], 'username': r['username'], 'nome': r['name'], 'email': r['email'],
                     'ativo': bool(r['active']), 'trocar_senha': bool(r['must_change'])}
                    for r in db.execute('SELECT * FROM users WHERE is_platform=1 ORDER BY id')]

    def username_admin_plataforma(self, uid):
        with self.connect() as db:
            r = db.execute('SELECT username FROM users WHERE id=? AND is_platform=1', (uid,)).fetchone()
        if not r:
            raise ValueError('Administrador da plataforma não encontrado.')
        return r['username']

    def existe_admin_plataforma(self, username):
        with self.connect() as db:
            return bool(db.execute('SELECT 1 FROM users WHERE is_platform=1 AND username=?',
                                   (username_key(username),)).fetchone())

    def definir_ativo_admin_plataforma(self, uid, ativo, actor_id):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM users WHERE id=? AND is_platform=1', (uid,)).fetchone():
                raise ValueError('Administrador da plataforma não encontrado.')
            if not ativo:
                if uid == actor_id:
                    raise ValueError('Você não pode desativar a própria conta.')
                outros = db.execute('SELECT COUNT(*) n FROM users WHERE is_platform=1 AND active=1 AND id<>?',
                                    (uid,)).fetchone()['n']
                if not outros:
                    raise ValueError('Deve restar ao menos um administrador ativo da plataforma.')
            db.execute('UPDATE users SET active=?,failures=0,locked_until=0 WHERE id=?', (int(bool(ativo)), uid))
            if not ativo:
                db.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
                self._revogar_refresh_usuario(db, uid)
            self._audit(db, actor_id, 'admin_plataforma_ativado' if ativo else 'admin_plataforma_desativado',
                        uid, tenant_id=PLATFORM_TENANT_ID)

    def redefinir_senha_admin_oficina(self, tenant_id, uid, password, trocar_senha, actor_id):
        """A plataforma redefine a senha de um administrador de oficina (não vê a senha antiga)."""
        hashed = password_hash(password)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute("SELECT 1 FROM users WHERE id=? AND tenant_id=? AND role='administrador' "
                              'AND is_platform=0', (uid, tenant_id)).fetchone():
                raise ValueError('Administrador da oficina não encontrado.')
            db.execute('UPDATE users SET password=?,active=1,must_change=?,failures=0,locked_until=0 WHERE id=?',
                       (hashed, int(bool(trocar_senha)), uid))
            db.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
            self._revogar_refresh_usuario(db, uid)
            self._audit(db, actor_id, 'senha_admin_oficina_redefinida_pela_plataforma', uid, tenant_id=tenant_id)

    def plataforma_configurada(self):
        with self.connect() as db:
            return bool(db.execute('SELECT 1 FROM users WHERE is_platform=1').fetchone())

    # -- login -------------------------------------------------------------
    def _issue_refresh(self, db, user_id, tenant_id, familia=None):
        """Emite refresh opaco e devolve ``(bruto, familia)`` (só hash no banco)."""
        bruto = secrets.token_urlsafe(48)
        agora = time.time()
        familia = familia or secrets.token_hex(16)
        db.execute('''INSERT INTO refresh_tokens
            (token_hash,user_id,tenant_id,expires_at,familia,criado_em)
            VALUES (?,?,?,?,?,?)''',
                   (self._token_hash(bruto), int(user_id), int(tenant_id or 0),
                    agora + REFRESH_SECONDS, familia, agora))
        return bruto, familia

    def _emit_session(self, db, row):
        """Cria access token + refresh token da família atual."""
        agora = time.time()
        token = secrets.token_urlsafe(32)
        tid = int(row['tenant_id'] or 0)
        db.execute('DELETE FROM sessions WHERE created<? OR touched<?',
                   (agora - SESSION_SECONDS, agora - IDLE_SECONDS))
        refresh, familia = self._issue_refresh(db, row['id'], tid)
        db.execute('INSERT INTO sessions(token_hash,user_id,tenant_id,created,touched,familia) '
                   'VALUES (?,?,?,?,?,?)',
                   (self._token_hash(token), row['id'], tid, agora, agora, familia))
        return {'token': token, 'refresh_token': refresh}

    def _revogar_refresh_usuario(self, db, user_id):
        familias = [r[0] for r in db.execute(
            'SELECT DISTINCT familia FROM refresh_tokens WHERE user_id=?',
            (int(user_id),)).fetchall()]
        db.execute('UPDATE refresh_tokens SET revoked_at=?,rotacionado_em=NULL,'
                   'substituido_por=NULL WHERE user_id=? AND revoked_at IS NULL',
                   (_REVOGACAO_DEFINITIVA, int(user_id)))
        for familia in familias:
            _esquecer_familia(familia)

    def revogar_refresh_usuario(self, user_id):
        """Revoga toda família de refresh de um usuário (troca/reset de senha)."""
        with self.connect() as db:
            self._revogar_refresh_usuario(db, user_id)

    def _authenticate(self, db, row, password, with_refresh=False):
        """Aplica política de bloqueio; devolve token (legado) ou par token/refresh."""
        now = time.time()
        encoded = row['password'] if row else 'scrypt$' + '00' * 16 + '$' + '00' * 64
        matched = password_matches(password, encoded)
        if not row:
            return None
        if not row['active'] or row['locked_until'] > now:
            self._audit(db, None, 'login_recusado', row['id'], tenant_id=row['tenant_id'])
            return None
        if not matched:
            fails = row['failures'] + 1
            db.execute('UPDATE users SET failures=?,locked_until=? WHERE id=?',
                       (0 if fails >= 5 else fails, now + 900 if fails >= 5 else 0, row['id']))
            self._audit(db, None, 'login_recusado', row['id'], tenant_id=row['tenant_id'])
            return None
        db.execute('UPDATE users SET failures=0,locked_until=0 WHERE id=?', (row['id'],))
        emitido = self._emit_session(db, row)
        self._audit(db, row['id'], 'login', row['id'], tenant_id=row['tenant_id'])
        return emitido if with_refresh else emitido['token']

    def _conta_utilizavel(self, db, usuario, agora):
        """Usuário ativo, sem bloqueio e (se oficina) com tenant ativo."""
        if not usuario or not usuario['active'] or usuario['locked_until'] > agora:
            return False
        if not usuario['is_platform']:
            tenant = db.execute('SELECT ativo FROM tenants WHERE id=?',
                                (usuario['tenant_id'],)).fetchone()
            if not tenant or not tenant['ativo']:
                return False
        return True

    def _emitir_par(self, db, usuario, familia=None):
        """Emite access + refresh dentro da transação corrente."""
        agora = time.time()
        refresh, familia = self._issue_refresh(db, usuario['id'],
                                               usuario['tenant_id'], familia)
        access = secrets.token_urlsafe(32)
        tid = int(usuario['tenant_id'] or 0)
        db.execute('INSERT INTO sessions(token_hash,user_id,tenant_id,created,touched,familia) '
                   'VALUES (?,?,?,?,?,?)',
                   (self._token_hash(access), usuario['id'], tid, agora, agora, familia))
        return {'token': access, 'refresh_token': refresh,
                'user': self._identity(db, access, allow_password_change=True)}

    def refresh(self, refresh_token):
        """Rotaciona o refresh e permite replay persistido em qualquer worker.

        Antes de qualquer janela de graça, uma revogação definitiva na família
        (selo 0: logout, troca de senha, reuso, desativação) Encerra a tentativa
        com 401 e **não emite nada**. Caso contrário, a linha antiga guarda o
        par rotacionado por ``REFRESH_REPLAY_SECONDS`` e qualquer worker pode
        devolvê-lo — sem criar nova sessão num família morta.
        """
        if not isinstance(refresh_token, str) or not 20 <= len(refresh_token) <= 512:
            raise PermissionError('Refresh token inválido. Entre novamente.')
        hash_antigo = self._token_hash(refresh_token)
        erro = None
        resultado = None
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            # Capturar o tempo DEPOIS da trava: uma requisição concorrente pode
            # ter iniciado antes da rotação da outra e ver revoked_at no futuro.
            agora = time.time()
            linha = db.execute('SELECT * FROM refresh_tokens WHERE token_hash=?',
                               (hash_antigo,)).fetchone()
            if linha is None:
                erro = PermissionError('Refresh token inválido. Entre novamente.')
            elif linha['revoked_at'] is not None:
                familia = linha['familia']
                definitiva = db.execute(
                    'SELECT 1 FROM refresh_tokens WHERE familia=? AND revoked_at=? LIMIT 1',
                    (familia, _REVOGACAO_DEFINITIVA)).fetchone()
                if definitiva is not None:
                    _esquecer_familia(familia)
                    erro = PermissionError('Sessão encerrada. Entre novamente.')
                else:
                    # 1) replay persistido (funciona em qualquer worker).
                    if (linha['substituido_por'] and linha['rotacionado_em'] is not None
                            and 0 <= agora - linha['rotacionado_em'] <= REFRESH_REPLAY_SECONDS):
                        try:
                            par = self._decifrar_par(linha['substituido_por'])
                            usuario = db.execute('SELECT * FROM users WHERE id=?',
                                                 (linha['user_id'],)).fetchone()
                            if self._conta_utilizavel(db, usuario, agora):
                                identidade = self._identity(db, par['token'],
                                                            allow_password_change=True)
                                resultado = {'token': par['token'],
                                             'refresh_token': par['refresh_token'],
                                             'user': identidade}
                        except (InvalidToken, ValueError, TypeError, KeyError, PermissionError):
                            resultado = None
                    # 2) atalho local (compatibilidade com a mesma instância).
                    if resultado is None:
                        lembrado = _lembrar_recuperar(hash_antigo)
                        if lembrado and agora - lembrado[2] <= REFRESH_GRACE_SECONDS:
                            try:
                                identidade = self._identity(db, lembrado[0],
                                                            allow_password_change=True)
                                resultado = {'token': lembrado[0],
                                             'refresh_token': lembrado[1],
                                             'user': identidade}
                            except PermissionError:
                                resultado = None
                    # Nunca emite um novo par aqui se não há replay válido.
                    if resultado is None:
                        if (linha['rotacionado_em'] is not None
                                and agora - linha['rotacionado_em'] > REFRESH_REPLAY_SECONDS):
                            # Após a janela de replay, é reuso confirmado.
                            db.execute('UPDATE refresh_tokens SET revoked_at=?,'
                                       'rotacionado_em=NULL,substituido_por=NULL '
                                       'WHERE familia=? AND revoked_at IS NULL',
                                       (_REVOGACAO_DEFINITIVA, familia))
                            db.execute('DELETE FROM sessions WHERE user_id=?',
                                       (linha['user_id'],))
                            self._revogar_refresh_usuario(db, linha['user_id'])
                            self._audit(db, linha['user_id'], 'refresh_reuso',
                                        linha['user_id'], tenant_id=linha['tenant_id'])
                            erro = PermissionError('Reuso de refresh detectado. Entre novamente.')
                        else:
                            erro = PermissionError('Refresh token já utilizado. Entre novamente.')
            elif linha['expires_at'] <= agora:
                db.execute('UPDATE refresh_tokens SET revoked_at=?,rotacionado_em=NULL,'
                           'substituido_por=NULL WHERE id=?',
                           (_REVOGACAO_DEFINITIVA, linha['id']))
                _esquecer_token(hash_antigo)
                self._audit(db, linha['user_id'], 'refresh_expirado', linha['user_id'],
                            tenant_id=linha['tenant_id'])
                erro = PermissionError('Refresh token expirado. Entre novamente.')
            else:
                usuario = db.execute('SELECT * FROM users WHERE id=?',
                                     (linha['user_id'],)).fetchone()
                if not self._conta_utilizavel(db, usuario, agora):
                    erro = PermissionError('Conta indisponível. Entre novamente.')
                else:
                    resultado = self._emitir_par(db, usuario, linha['familia'])
                    par = self._cifrar_par({'token': resultado['token'],
                                            'refresh_token': resultado['refresh_token']})
                    db.execute('UPDATE refresh_tokens SET revoked_at=?,rotacionado_em=?,'
                               'substituido_por=? WHERE id=?',
                               (agora, agora, par, linha['id']))
                    # Remove par cifrado de rotações antigas (janela expirada).
                    db.execute('UPDATE refresh_tokens SET substituido_por=NULL '
                               'WHERE substituido_por IS NOT NULL AND rotacionado_em<?',
                               (agora - REFRESH_REPLAY_SECONDS,))
                    self._audit(db, usuario['id'], 'refresh_rotacionado', usuario['id'],
                                tenant_id=int(usuario['tenant_id'] or 0))
                    _lembrar_rotacao(hash_antigo, resultado, linha['familia'])
        if erro is not None:
            raise erro
        return resultado

    def login(self, tenant_slug, username=None, password=None, with_refresh=False):
        """Forma canônica: login(tenant_slug, username, password).

        A forma legada login(username, password) é aceita para ferramentas
        locais e usa o tenant padrão. Erros são sempre genéricos: um slug
        inexistente é indistinguível de usuário/senha incorretos.
        """
        if password is None:
            tenant_slug, username, password = DEFAULT_TENANT_SLUG, tenant_slug, username
        now = time.time()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            tid = self._tenant_id(db, tenant_slug)
            user = None
            if tid is not None:
                user = db.execute(
                    'SELECT * FROM users WHERE tenant_id=? AND username=? AND is_platform=0',
                    (tid, str(username or '').strip().lower())).fetchone()
            emitido = self._authenticate(db, user, password, with_refresh=with_refresh)
            if emitido is None:
                # Derivação dumativa também para slug inexistente.
                if user is None:
                    hashlib.scrypt(str(password or '').encode(), salt=b'\x00' * 16,
                                   n=16384, r=8, p=1)
                    self._audit(db, None, 'login_recusado', tenant_id=PLATFORM_TENANT_ID)
            return emitido

    def platform_login(self, username, password, with_refresh=False):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            user = db.execute('SELECT * FROM users WHERE username=? AND is_platform=1',
                              (str(username or '').strip().lower(),)).fetchone()
            emitido = self._authenticate(db, user, password, with_refresh=with_refresh)
            if emitido is None and user is None:
                hashlib.scrypt(str(password or '').encode(), salt=b'\x00' * 16,
                               n=16384, r=8, p=1)
                self._audit(db, None, 'login_recusado', tenant_id=PLATFORM_TENANT_ID)
            return emitido

    @staticmethod
    def _token_hash(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def _rotation_cipher(self):
        """Chave do servidor: env ou arquivo irmão do DB (fora dos backups).

        Backups integrais copiam apenas os arquivos ``usuarios.db`` e
        ``oficina.db``; o segredo fica em ``<DATA_DIR>/.bg_refresh_secret``,
        nunca na mesma base que ele protege.
        """
        material = os.getenv('BG_REFRESH_SECRET', '').strip().encode('utf-8')
        if not material:
            caminho = Path(self.path).with_name('.bg_refresh_secret')
            if not caminho.exists():
                try:
                    fd = os.open(caminho, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                    with os.fdopen(fd, 'wb') as arquivo:
                        arquivo.write(secrets.token_bytes(32))
                except FileExistsError:
                    pass  # outro worker criou primeiro
            material = caminho.read_bytes()
        return Fernet(base64.urlsafe_b64encode(hashlib.sha256(material).digest()))

    def _cifrar_par(self, par):
        return self._rotation_cipher().encrypt(
            json.dumps(par, ensure_ascii=False).encode('utf-8')).decode('ascii')

    def _decifrar_par(self, valor):
        return json.loads(self._rotation_cipher().decrypt(valor.encode('ascii')).decode('utf-8'))

    def _identity(self, db, token, permission=None, allow_password_change=False):
        if not token:
            raise PermissionError('Entre novamente para continuar.')
        now = time.time()
        row = db.execute('''SELECT u.*,s.created,s.touched,s.tenant_id AS session_tenant,
                t.slug AS tenant_slug, t.nome AS tenant_nome, t.ativo AS tenant_ativo
            FROM sessions s JOIN users u ON u.id=s.user_id
            LEFT JOIN tenants t ON t.id=u.tenant_id WHERE s.token_hash=?''',
                         (self._token_hash(token),)).fetchone()
        if not row or not row['active'] or now - row['created'] > SESSION_SECONDS \
                or now - row['touched'] > IDLE_SECONDS:
            raise PermissionError('Sessão encerrada. Entre novamente.')
        if row['must_change'] and not allow_password_change:
            raise PermissionError('Troque a senha provisória para continuar.')
        is_platform = bool(row['is_platform'])
        tenant_id = None if is_platform else int(row['tenant_id'] or 0)
        if not is_platform:
            if tenant_id <= 0 or not row['tenant_ativo'] or row['session_tenant'] != tenant_id:
                raise PermissionError('Sessão encerrada. Entre novamente.')
        if permission and permission not in permissions_for(row['role']):
            raise PermissionError('Seu perfil não tem permissão para esta operação.')
        db.execute('UPDATE sessions SET touched=? WHERE token_hash=?', (now, self._token_hash(token)))
        return {
            'id': row['id'], 'username': row['username'], 'name': row['name'],
            'role': row['role'], 'active': bool(row['active']),
            'must_change': bool(row['must_change']),
            'tenant_id': tenant_id,
            'tenant_slug': None if is_platform else row['tenant_slug'],
            'tenant_nome': None if is_platform else row['tenant_nome'],
            'is_platform': is_platform,
            'permissions': sorted(permissions_for(row['role'])),
        }

    def identity(self, token, permission=None):
        with self.connect() as db:
            return self._identity(db, token, permission, allow_password_change=permission is None)

    def logout(self, token, refresh_token=None):
        """Logout everywhere (sem token) ou logout da família atual.

        Sem refresh_token: revoga TODOS os refresh do usuário e apaga TODAS as
        sessões dele. Com refresh próprio: revoga somente aquela família e
        apaga as sessões da família. Com refresh alheio: não revoga o outro
        usuário — aplica à família da sessão corrente e audita a tentativa.
        """
        with self.connect() as db:
            row = db.execute('SELECT user_id,tenant_id,familia FROM sessions WHERE token_hash=?',
                             (self._token_hash(token),)).fetchone()
            db.execute('DELETE FROM sessions WHERE token_hash=?', (self._token_hash(token),))
            if not row:
                return
            uid = int(row['user_id'])
            tid = int(row['tenant_id'] or 0)
            familia_atual = row['familia']
            if refresh_token:
                refresh_row = db.execute(
                    'SELECT user_id,tenant_id,familia FROM refresh_tokens WHERE token_hash=?',
                    (self._token_hash(refresh_token),)).fetchone()
                proprio = bool(refresh_row and int(refresh_row['user_id']) == uid
                               and int(refresh_row['tenant_id'] or 0) == tid)
                if proprio:
                    familia = refresh_row['familia']
                else:
                    # BAIXO 7: distingue "alheio" de "sem token". Nunca
                    # super-revoga tudo por causa de um token de outrem.
                    familia = familia_atual
                    self._audit(db, uid, 'refresh_alheio_ignorado', tenant_id=tid,
                                detail={'owner': (int(refresh_row['user_id'])
                                                  if refresh_row else None)})
            else:
                familia = None
            if familia is not None:
                db.execute('UPDATE refresh_tokens SET revoked_at=?,rotacionado_em=NULL,'
                           'substituido_por=NULL WHERE familia=? AND revoked_at IS NULL',
                           (_REVOGACAO_DEFINITIVA, familia))
                db.execute('DELETE FROM sessions WHERE user_id=? AND familia=?', (uid, familia))
                _esquecer_familia(familia)
            else:
                self._revogar_refresh_usuario(db, uid)
                db.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
            self._audit(db, uid, 'refresh_revogado', tenant_id=tid)
            self._audit(db, uid, 'logout', tenant_id=tid)

    # -- gestão de usuários (sempre no tenant da sessão) -------------------
    def list_users(self, token):
        with self.connect() as db:
            actor = self._identity(db, token, 'usuarios')
            if actor['is_platform'] or actor['tenant_id'] is None:
                raise PermissionError('Conta da plataforma não acessa usuários de oficina.')
            return [dict(r) for r in db.execute(
                'SELECT id,username,name,role,active,must_change,email FROM users '
                'WHERE tenant_id=? AND is_platform=0 ORDER BY name', (actor['tenant_id'],))]

    def create_user(self, token, username, name, role, password, email=""):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            actor = self._identity(db, token, 'usuarios')
            if actor['is_platform'] or actor['tenant_id'] is None:
                raise PermissionError('Conta da plataforma não cria usuários de oficina.')
            try:
                uid = self._insert_user(db, actor['tenant_id'], username, name, password,
                                        role, email)
            except sqlite3.IntegrityError:
                raise ValueError('Esse login já está cadastrado.') from None
            self._audit(db, actor['id'], 'usuario_criado', uid,
                        detail={'role': role}, tenant_id=actor['tenant_id'])

    def _scoped_user(self, db, actor, uid):
        if actor['is_platform'] or actor['tenant_id'] is None:
            raise PermissionError('Conta da plataforma não altera usuários de oficina.')
        row = db.execute('SELECT * FROM users WHERE id=? AND tenant_id=? AND is_platform=0',
                         (uid, actor['tenant_id'])).fetchone()
        if not row:
            raise NaoEncontrado('Usuário não encontrado.')
        return row

    def update_user(self, token, uid, name, role, active, email=""):
        if role not in ROLES or not str(name).strip() or len(str(name).strip()) > 120:
            raise ValueError('Confira o nome e o perfil.')
        email = validate_email(email)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            actor = self._identity(db, token, 'usuarios')
            old = self._scoped_user(db, actor, uid)
            if actor['id'] == uid and (not active or role != 'administrador'):
                raise ValueError('Você não pode remover seu próprio acesso de administrador.')
            if old['active'] and old['role'] == 'administrador' and (not active or role != 'administrador'):
                count = db.execute(
                    "SELECT COUNT(*) FROM users WHERE active=1 AND role='administrador' AND tenant_id=?",
                    (actor['tenant_id'],)).fetchone()[0]
                if count <= 1:
                    raise ValueError('Mantenha ao menos um administrador ativo.')
            db.execute('UPDATE users SET name=?,role=?,active=?,email=? WHERE id=?',
                       (str(name).strip(), role, int(active), email, uid))
            if role != old['role'] or bool(active) != bool(old['active']):
                db.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
                self._revogar_refresh_usuario(db, uid)
            acao = ('usuario_desativado' if old['active'] and not active
                    else 'usuario_atualizado')
            self._audit(db, actor['id'], acao, uid,
                        detail={'role': role, 'active': bool(active)},
                        tenant_id=actor['tenant_id'])

    def reset_password(self, token, uid, password, old_password=None):
        hashed = password_hash(password)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            actor = self._identity(db, token, 'usuarios')
            alvo = self._scoped_user(db, actor, uid)
            if actor['id'] == uid:
                # Redefinir a própria senha equivale a trocá-la: exige a atual.
                if not old_password or not password_matches(old_password, alvo['password']):
                    raise ValueError('Para redefinir a própria senha, informe a senha atual.')
            db.execute('UPDATE users SET password=?,must_change=1,failures=0,locked_until=0 WHERE id=?',
                       (hashed, uid))
            db.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
            self._revogar_refresh_usuario(db, uid)
            self._audit(db, actor['id'], 'senha_redefinida', uid, tenant_id=actor['tenant_id'])

    def generate_recovery_key(self, token, uid):
        """Issue one time recovery key to an active user, only as administrator."""
        now = time.time()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            actor = self._identity(db, token, 'usuarios')
            row = self._scoped_user(db, actor, uid)
            if not row['active']:
                raise ValueError('Usuário inexistente ou inativo.')
            raw = secrets.token_hex(12).upper()
            key = '-'.join(raw[i:i + 6] for i in range(0, 24, 6))
            digest = hmac.new(self._recovery_secret(), f'{uid}:{raw}'.encode(), hashlib.sha256).hexdigest()
            db.execute('INSERT INTO password_recovery(user_id,code_hash,expires,attempts,last_sent,tenant_id) '
                       'VALUES (?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET '
                       'code_hash=excluded.code_hash,expires=excluded.expires,attempts=0,'
                       'last_sent=excluded.last_sent,tenant_id=excluded.tenant_id',
                       (uid, digest, now + 1800, 0, now, actor['tenant_id']))
            self._audit(db, actor['id'], 'chave_recuperacao_emitida', uid,
                        tenant_id=actor['tenant_id'])
        return {'key': key, 'expires_in_minutes': 30}

    def _recovery_secret(self):
        secret_file = Path(self.path).with_name('.bg_recovery_secret')
        if not secret_file.exists():
            try:
                fd = os.open(secret_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(fd, 'wb') as f:
                    f.write(secrets.token_bytes(32))
            except FileExistsError:
                pass
        return secret_file.read_bytes()

    def confirm_password_recovery(self, username, code, password, tenant=None):
        hashed = password_hash(password)
        normalized = code.replace('-', '').replace(' ', '').upper()
        if not re.fullmatch(r'[0-9A-F]{24}', normalized):
            raise ValueError('Chave inválida ou expirada.')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            tid = self._tenant_id(db, tenant) if tenant else None
            sql = 'SELECT id,tenant_id FROM users WHERE username=? AND active=1 AND is_platform=0'
            params = [str(username or '').strip().lower()]
            if tid is not None:
                sql += ' AND tenant_id=?'
                params.append(tid)
            rows = db.execute(sql, params).fetchall()
            # Mesmo login em dois tenants: sem slug a recuperação é ambígua.
            if len(rows) != 1:
                raise ValueError('Chave inválida ou expirada.')
            uid = rows[0]['id']
            record = db.execute('SELECT * FROM password_recovery WHERE user_id=?', (uid,)).fetchone()
            if not record or record['expires'] < time.time() or record['attempts'] >= 5:
                raise ValueError('Chave inválida ou expirada.')
            db.execute('UPDATE password_recovery SET attempts=attempts+1 WHERE user_id=?', (uid,))
            digest = hmac.new(self._recovery_secret(), f'{uid}:{normalized}'.encode(), hashlib.sha256).hexdigest()
            ok = hmac.compare_digest(digest, record['code_hash'])
            if ok:
                db.execute('UPDATE users SET password=?,must_change=0,failures=0,locked_until=0 WHERE id=?',
                           (hashed, uid))
                db.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
                self._revogar_refresh_usuario(db, uid)
                db.execute('DELETE FROM password_recovery WHERE user_id=?', (uid,))
                self._audit(db, uid, 'senha_recuperada_chave', uid, tenant_id=rows[0]['tenant_id'])
        if not ok:
            raise ValueError('Chave inválida ou expirada.')

    def change_password(self, token, old_password, new_password):
        hashed = password_hash(new_password)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            actor = self._identity(db, token, allow_password_change=True)
            old = db.execute('SELECT password FROM users WHERE id=?', (actor['id'],)).fetchone()[0]
            if not password_matches(old_password, old):
                raise ValueError('Senha atual incorreta.')
            if password_matches(new_password, old):
                raise ValueError('Escolha uma senha diferente da atual.')
            db.execute('UPDATE users SET password=?,must_change=0 WHERE id=?', (hashed, actor['id']))
            db.execute('DELETE FROM sessions WHERE user_id=?', (actor['id'],))
            self._revogar_refresh_usuario(db, actor['id'])
            self._audit(db, actor['id'], 'senha_alterada', actor['id'],
                        tenant_id=actor['tenant_id'] or PLATFORM_TENANT_ID)

    def audit_total(self, token):
        with self.connect() as db:
            actor = self._identity(db, token, 'usuarios')
            if actor['is_platform'] or actor['tenant_id'] is None:
                raise PermissionError('Conta da plataforma não acessa auditoria de oficina.')
            return db.execute('SELECT COUNT(*) FROM audit WHERE tenant_id=?',
                              (actor['tenant_id'],)).fetchone()[0]

    def audit_log(self, token, limit=100, offset=0):
        """Mais recentes primeiro; ``limit``/``offset`` explícitos (sem corte silencioso)."""
        with self.connect() as db:
            actor = self._identity(db, token, 'usuarios')
            if actor['is_platform'] or actor['tenant_id'] is None:
                raise PermissionError('Conta da plataforma não acessa auditoria de oficina.')
            linhas = [dict(r) for r in db.execute('''SELECT a.at,u.username AS responsavel,
                u.name AS responsavel_nome,a.action,a.target,a.detail
                FROM audit a LEFT JOIN users u ON u.id=a.actor
                WHERE a.tenant_id=? ORDER BY a.id DESC LIMIT ? OFFSET ?''',
                (actor['tenant_id'], int(limit), int(offset)))]
        for linha in linhas:
            # Data ISO-8601 com fuso (UTC); ``at`` (epoch) segue disponível.
            linha['data'] = datetime.fromtimestamp(linha['at'], timezone.utc).isoformat(timespec='seconds')
        return linhas
