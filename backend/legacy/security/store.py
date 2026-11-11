"""Autenticação local. Nunca reutilizar esta base como banco de ordens de serviço."""
import hashlib
import hmac
import json
import secrets
import sqlite3
import time
import os
import re
import smtplib
from email.message import EmailMessage
from contextlib import contextmanager
from pathlib import Path
from pg_compat import db_connection, is_postgres

ROLES = {
    'administrador': {'inicio', 'os_modulo', 'financeiro', 'usuarios'},
    'gerente': {'inicio', 'os_modulo', 'financeiro'},
    'atendimento': {'os_modulo'},
    'mecanico': {'os_modulo'},
    'financeiro': {'financeiro'},
}
SESSION_SECONDS = 8 * 60 * 60
IDLE_SECONDS = 30 * 60
GENERIC_LOGIN_ERROR = 'Usuário ou senha inválidos, ou acesso temporariamente bloqueado.'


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
        if is_postgres():
            # All tables are managed by init_postgres.py; never run SQLite DDL here.
            return
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1, must_change INTEGER NOT NULL DEFAULT 1,
                failures INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
                created REAL NOT NULL, touched REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS audit (
                id INTEGER PRIMARY KEY, at REAL NOT NULL, actor INTEGER,
                action TEXT NOT NULL, target INTEGER, detail TEXT NOT NULL);
            ''')
            cols = {r['name'] for r in db.execute('PRAGMA table_info(users)')}
            if 'email' not in cols:
                db.execute("ALTER TABLE users ADD COLUMN email TEXT NOT NULL DEFAULT ''")
            db.execute('''CREATE TABLE IF NOT EXISTS password_recovery (
                user_id INTEGER PRIMARY KEY REFERENCES users(id),
                code_hash TEXT NOT NULL, expires REAL NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0, last_sent REAL NOT NULL)''')
        # Best effort: ACLs on Windows must be configured by the operator.
        Path(path).chmod(0o600)

    @contextmanager
    def connect(self):
        with db_connection(self.path) as db:
            if not is_postgres():
                db.execute('PRAGMA foreign_keys=ON')
            yield db

    def _audit(self, db, actor, action, target=None, detail=None):
        db.execute('INSERT INTO audit(at,actor,action,target,detail) VALUES (?,?,?,?,?)',
                   (time.time(), actor, action, target, json.dumps(detail or {}, ensure_ascii=False)))

    def initialized(self):
        with self.connect() as db:
            return bool(db.execute('SELECT 1 FROM users LIMIT 1').fetchone())

    def bootstrap(self, username, name, password, email=""):
        username = username_key(username)
        hashed = password_hash(password)
        email = validate_email(email)
        if not name.strip() or len(name.strip()) > 120:
            raise ValueError('Informe um nome de até 120 caracteres.')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM users LIMIT 1').fetchone():
                raise ValueError('Já existe uma conta. Use a gestão de usuários.')
            uid = db.execute("INSERT INTO users(username,name,password,role,must_change,email) VALUES (?,?,?,'administrador',0,?)",
                             (username, name.strip(), hashed, email)).lastrowid
            self._audit(db, uid, 'primeiro_administrador', uid)

    def login(self, username, password):
        now = time.time()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            user = db.execute('SELECT * FROM users WHERE username=?', (username.strip().lower(),)).fetchone()
            # Same password derivation for unknown users to reduce timing differences.
            encoded = user['password'] if user else 'scrypt$' + '00' * 16 + '$' + '00' * 64
            matched = password_matches(password, encoded)
            if not user:
                self._audit(db, None, 'login_recusado')
                return None
            if not user['active'] or user['locked_until'] > now:
                self._audit(db, None, 'login_recusado', user['id'])
                return None
            if not matched:
                fails = user['failures'] + 1
                db.execute('UPDATE users SET failures=?,locked_until=? WHERE id=?',
                           (0 if fails >= 5 else fails, now + 900 if fails >= 5 else 0, user['id']))
                self._audit(db, None, 'login_recusado', user['id'])
                return None
            db.execute('UPDATE users SET failures=0,locked_until=0 WHERE id=?', (user['id'],))
            db.execute('DELETE FROM sessions WHERE created<? OR touched<?', (now-SESSION_SECONDS, now-IDLE_SECONDS))
            token = secrets.token_urlsafe(32)
            db.execute('INSERT INTO sessions VALUES (?,?,?,?)', (self._token_hash(token), user['id'], now, now))
            self._audit(db, user['id'], 'login', user['id'])
            return token

    @staticmethod
    def _token_hash(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def _identity(self, db, token, permission=None, allow_password_change=False):
        if not token:
            raise PermissionError('Entre novamente para continuar.')
        now = time.time()
        row = db.execute('''SELECT u.*,s.created,s.touched FROM sessions s
            JOIN users u ON u.id=s.user_id WHERE s.token_hash=?''', (self._token_hash(token),)).fetchone()
        if not row or not row['active'] or now-row['created'] > SESSION_SECONDS or now-row['touched'] > IDLE_SECONDS:
            raise PermissionError('Sessão encerrada. Entre novamente.')
        if row['must_change'] and not allow_password_change:
            raise PermissionError('Troque a senha provisória para continuar.')
        if permission and permission not in ROLES.get(row['role'], set()):
            raise PermissionError('Seu perfil não tem permissão para esta operação.')
        db.execute('UPDATE sessions SET touched=? WHERE token_hash=?', (now, self._token_hash(token)))
        return {key: row[key] for key in ('id', 'username', 'name', 'role', 'active', 'must_change')}

    def identity(self, token, permission=None):
        with self.connect() as db:
            return self._identity(db, token, permission, allow_password_change=permission is None)

    def logout(self, token):
        with self.connect() as db:
            row = db.execute('SELECT user_id FROM sessions WHERE token_hash=?', (self._token_hash(token),)).fetchone()
            db.execute('DELETE FROM sessions WHERE token_hash=?', (self._token_hash(token),))
            if row:
                self._audit(db, row['user_id'], 'logout')

    def list_users(self, token):
        with self.connect() as db:
            self._identity(db, token, 'usuarios')
            return [dict(r) for r in db.execute('SELECT id,username,name,role,active,must_change,email FROM users ORDER BY name')]

    def create_user(self, token, username, name, role, password, email=""):
        username = username_key(username)
        if role not in ROLES or not name.strip() or len(name.strip()) > 120:
            raise ValueError('Confira o nome e o perfil.')
        hashed = password_hash(password)
        email = validate_email(email)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            actor = self._identity(db, token, 'usuarios')
            try:
                uid = db.execute('INSERT INTO users(username,name,password,role,email) VALUES (?,?,?,?,?)',
                                 (username, name.strip(), hashed, role, email)).lastrowid
            except (sqlite3.IntegrityError, __import__('psycopg').errors.UniqueViolation):
                raise ValueError('Esse login já está cadastrado.') from None
            self._audit(db, actor['id'], 'usuario_criado', uid, {'role': role})

    def update_user(self, token, uid, name, role, active, email=""):
        if role not in ROLES or not name.strip() or len(name.strip()) > 120:
            raise ValueError('Confira o nome e o perfil.')
        email = validate_email(email)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            actor = self._identity(db, token, 'usuarios')
            old = db.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
            if not old:
                raise ValueError('Usuário não encontrado.')
            if actor['id'] == uid and (not active or role != 'administrador'):
                raise ValueError('Você não pode remover seu próprio acesso de administrador.')
            if old['active'] and old['role'] == 'administrador' and (not active or role != 'administrador'):
                count = db.execute("SELECT COUNT(*) FROM users WHERE active=1 AND role='administrador'").fetchone()[0]
                if count <= 1:
                    raise ValueError('Mantenha ao menos um administrador ativo.')
            db.execute('UPDATE users SET name=?,role=?,active=?,email=? WHERE id=?', (name.strip(), role, int(active), email, uid))
            if role != old['role'] or bool(active) != bool(old['active']):
                db.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
            self._audit(db, actor['id'], 'usuario_atualizado', uid, {'role': role, 'active': bool(active)})

    def reset_password(self, token, uid, password):
        hashed = password_hash(password)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            actor = self._identity(db, token, 'usuarios')
            if not db.execute('SELECT 1 FROM users WHERE id=?', (uid,)).fetchone():
                raise ValueError('Usuário não encontrado.')
            db.execute('UPDATE users SET password=?,must_change=1,failures=0,locked_until=0 WHERE id=?', (hashed, uid))
            db.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
            self._audit(db, actor['id'], 'senha_redefinida', uid)

    def generate_recovery_key(self, token, uid):
        """Issue one time recovery key to an active user, only as administrator."""
        now = time.time()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            actor = self._identity(db, token, 'usuarios')
            row = db.execute('SELECT id,active FROM users WHERE id=?', (uid,)).fetchone()
            if not row or not row['active']:
                raise ValueError('Usuário inexistente ou inativo.')
            # 24 characters, grouped for transcription; never store or audit plaintext.
            raw = secrets.token_hex(12).upper()
            key = '-'.join(raw[i:i+6] for i in range(0, 24, 6))
            digest = hmac.new(self._recovery_secret(), f'{uid}:{raw}'.encode(), hashlib.sha256).hexdigest()
            db.execute('INSERT INTO password_recovery(user_id,code_hash,expires,attempts,last_sent) VALUES (?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET code_hash=excluded.code_hash,expires=excluded.expires,attempts=0,last_sent=excluded.last_sent',
                (uid, digest, now + 1800, 0, now))
            self._audit(db, actor['id'], 'chave_recuperacao_emitida', uid)
        return {'key': key, 'expires_in_minutes': 30}

    def _recovery_secret(self):
        if is_postgres():
            # Stable across deployments and replicas; configure this in Railway Variables.
            secret = os.environ.get('BG_RECOVERY_SECRET', '')
            if len(secret) < 32:
                raise RuntimeError('BG_RECOVERY_SECRET is required (minimum 32 characters)')
            return secret.encode('utf-8')
        secret_file = Path(self.path).with_name('.bg_recovery_secret')
        if not secret_file.exists():
            try:
                fd = os.open(secret_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(fd, 'wb') as f:
                    f.write(secrets.token_bytes(32))
            except FileExistsError:
                pass
        return secret_file.read_bytes()

    def confirm_password_recovery(self, username, code, password):
        import re
        hashed = password_hash(password)
        normalized = code.replace('-', '').replace(' ', '').upper()
        if not re.fullmatch(r'[0-9A-F]{24}', normalized):
            raise ValueError('Chave inválida ou expirada.')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT id FROM users WHERE username=? AND active=1', (username.strip().lower(),)).fetchone()
            record = db.execute('SELECT * FROM password_recovery WHERE user_id=?', (row['id'],)).fetchone() if row else None
            if not record or record['expires'] < time.time() or record['attempts'] >= 5:
                raise ValueError('Chave inválida ou expirada.')
            db.execute('UPDATE password_recovery SET attempts=attempts+1 WHERE user_id=?', (row['id'],))
            digest = hmac.new(self._recovery_secret(), f"{row['id']}:{normalized}".encode(), hashlib.sha256).hexdigest()
            ok = hmac.compare_digest(digest, record['code_hash'])
            if ok:
                db.execute('UPDATE users SET password=?,must_change=0,failures=0,locked_until=0 WHERE id=?', (hashed,row['id']))
                db.execute('DELETE FROM sessions WHERE user_id=?', (row['id'],))
                db.execute('DELETE FROM password_recovery WHERE user_id=?', (row['id'],))
                self._audit(db, row['id'], 'senha_recuperada_chave', row['id'])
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
            self._audit(db, actor['id'], 'senha_alterada', actor['id'])

    def audit_log(self, token):
        with self.connect() as db:
            self._identity(db, token, 'usuarios')
            return [dict(r) for r in db.execute('''SELECT a.at,u.username AS responsavel,a.action,a.target,a.detail
                FROM audit a LEFT JOIN users u ON u.id=a.actor ORDER BY a.id DESC LIMIT 100''')]
