# -*- coding: utf-8 -*-
"""001_tenant_inicial: migração versionada para o núcleo multi-tenant.

Executada uma única vez por banco (marcadores em ``bg_migrations``). Antes de
qualquer alteração, os dois bancos (usuarios.db e oficina.db) são copiados para
``<DATA_DIR>/backups``. A migração é conservadora: só converte bancos legados,
não apaga registros e valida contagens, nulos e integridade referencial ao fim.

Uso (também feito automaticamente por ``database.models`` na inicialização)::

    from migrations.inicial import migrate
    migrate('/caminho/usuarios.db', '/caminho/oficina.db')
"""
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

MIGRATION_ID = '001_tenant_inicial'
DEFAULT_SLUG = os.getenv('BG_DEFAULT_TENANT_SLUG', 'revix')
DEFAULT_NOME = os.getenv('BG_DEFAULT_TENANT_NOME', 'Revix')
DEFAULT_BRANDING = 'Revix'

# Tabelas cujas contagens são comparadas antes/depois da migração.
AUTH_TABLES = ('users', 'sessions', 'audit', 'password_recovery')
SHOP_TABLES = ('ordens_servico', 'livro_caixa', 'bg_recebimentos', 'bg_eventos',
               'bg_sequencias', 'nfse_prestador_config', 'nfse_documento_os',
               'agenda_contas')


@contextmanager
def _connect(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path), timeout=30)
    db.row_factory = sqlite3.Row
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _exists(db, table):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())


def _columns(db, table):
    return {row[1] for row in db.execute('PRAGMA table_info(%s)' % table)}


def _counts(db, tables):
    return {name: int(db.execute('SELECT COUNT(*) FROM %s' % name).fetchone()[0])
            for name in tables if _exists(db, name)}


def _migrated(db):
    if not _exists(db, 'bg_migrations'):
        return False
    return bool(db.execute('SELECT 1 FROM bg_migrations WHERE id=?', (MIGRATION_ID,)).fetchone())


def _mark(db):
    db.execute('CREATE TABLE IF NOT EXISTS bg_migrations ('
               'id TEXT PRIMARY KEY, aplicado_em TEXT NOT NULL)')
    db.execute('INSERT OR IGNORE INTO bg_migrations(id,aplicado_em) VALUES (?,?)',
               (MIGRATION_ID, datetime.now(timezone.utc).isoformat()))


def _ensure_auth_structure(db):
    """Cria tabelas de plataforma/tenant. Não altera tabelas users legadas."""
    db.execute('''CREATE TABLE IF NOT EXISTS tenants (
        id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT NOT NULL UNIQUE,
        nome TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1,
        criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
    db.execute('''CREATE TABLE IF NOT EXISTS tenant_config (
        tenant_id INTEGER NOT NULL, chave TEXT NOT NULL, valor TEXT NOT NULL,
        PRIMARY KEY (tenant_id, chave))''')
    db.execute('CREATE TABLE IF NOT EXISTS bg_migrations ('
               'id TEXT PRIMARY KEY, aplicado_em TEXT NOT NULL)')
    # Em banco novo as tabelas já nascem com tenant_id; em banco legado o
    # CREATE IF NOT EXISTS não altera nada e a reconstrução abaixo cuida disso.
    db.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY, tenant_id INTEGER NOT NULL, username TEXT NOT NULL,
        name TEXT NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL,
        active INTEGER NOT NULL DEFAULT 1, must_change INTEGER NOT NULL DEFAULT 1,
        failures INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0,
        email TEXT NOT NULL DEFAULT '', is_platform INTEGER NOT NULL DEFAULT 0,
        UNIQUE (tenant_id, username))''')
    db.execute('''CREATE TABLE IF NOT EXISTS sessions (
        token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
        tenant_id INTEGER NOT NULL, created REAL NOT NULL, touched REAL NOT NULL,
        familia TEXT)''')
    db.execute('''CREATE TABLE IF NOT EXISTS audit (
        id INTEGER PRIMARY KEY, at REAL NOT NULL, actor INTEGER REFERENCES users(id),
        tenant_id INTEGER NOT NULL, action TEXT NOT NULL, target INTEGER, detail TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS password_recovery (
        user_id INTEGER PRIMARY KEY REFERENCES users(id), code_hash TEXT NOT NULL,
        expires REAL NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
        last_sent REAL NOT NULL, tenant_id INTEGER NOT NULL)''')
    # Fase 3: refresh tokens com rotação/detecção de reuso (família) e chaves
    # de idempotência. Ambas as tabelas ficam em usuarios.db e são sempre
    # escritas com o tenant da sessão — nunca com um tenant implícito.
    db.execute('''CREATE TABLE IF NOT EXISTS refresh_tokens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        token_hash TEXT NOT NULL UNIQUE,
        user_id INTEGER NOT NULL REFERENCES users(id),
        tenant_id INTEGER NOT NULL,
        expires_at REAL NOT NULL,
        familia TEXT NOT NULL,
        revoked_at REAL,
        criado_em REAL NOT NULL,
        rotacionado_em REAL,
        substituido_por TEXT)''')
    # Antes dos índices: um banco da revisão anterior pode não ter todas as
    # colunas ainda (concorrência de workers / ALTER pendente).
    _ensure_fase3_columns(db)
    db.execute('CREATE INDEX IF NOT EXISTS ix_refresh_familia ON refresh_tokens(familia)')
    db.execute('CREATE INDEX IF NOT EXISTS ix_refresh_tenant_user ON refresh_tokens(tenant_id,user_id)')
    db.execute('''CREATE TABLE IF NOT EXISTS idempotency_keys (
        tenant_id INTEGER NOT NULL,
        chave TEXT NOT NULL,
        user_id INTEGER NOT NULL,
        endpoint TEXT NOT NULL,
        request_hash TEXT NOT NULL,
        response_snapshot TEXT,
        criado_em REAL NOT NULL,
        estado TEXT NOT NULL DEFAULT 'in_progress',
        PRIMARY KEY (tenant_id, chave))''')
    db.execute('CREATE INDEX IF NOT EXISTS ix_idempotency_tenant ON idempotency_keys(tenant_id,criado_em)')
    _seed_default_tenant(db)


def _alter_coluna_se_faltar(db, sql):
    """ALTER protegido: outro worker pode ter criado a coluna primeiro."""
    try:
        db.execute(sql)
    except sqlite3.OperationalError as exc:
        if 'duplicate column name' not in str(exc).lower():
            raise


def _ensure_fase3_columns(db):
    """Colunas da Fase 3 em bancos existentes, com ALTER idempotente.

    Não abrimos ``BEGIN IMMEDIATE`` aqui: ``ensure_auth_schema`` também é
    chamado de dentro de transações de escrita já abertas pelo mesmo processo
    (ex.: provisionamento de tenant), e uma segunda conexão travaria o DB.
    A concorrência entre workers é resolvida capturando "duplicate column
    name" — quem ALTERou primeiro vence, os demais seguem.
    """
    if _exists(db, 'refresh_tokens'):
        colunas = _columns(db, 'refresh_tokens')
        if 'rotacionado_em' not in colunas:
            _alter_coluna_se_faltar(
                db, 'ALTER TABLE refresh_tokens ADD COLUMN rotacionado_em REAL')
        if 'substituido_por' not in colunas:
            _alter_coluna_se_faltar(
                db, 'ALTER TABLE refresh_tokens ADD COLUMN substituido_por TEXT')
    if _exists(db, 'sessions') and 'familia' not in _columns(db, 'sessions'):
        _alter_coluna_se_faltar(db, 'ALTER TABLE sessions ADD COLUMN familia TEXT')


def _seed_default_tenant(db):
    row = db.execute('SELECT id FROM tenants WHERE slug=?', (DEFAULT_SLUG,)).fetchone()
    if row:
        return int(row['id'])
    cursor = db.execute('INSERT INTO tenants(slug,nome,ativo) VALUES (?,?,1)',
                        (DEFAULT_SLUG, DEFAULT_NOME))
    tid = int(cursor.lastrowid)
    db.execute('INSERT OR IGNORE INTO tenant_config(tenant_id,chave,valor) VALUES (?,?,?)',
               (tid, 'branding_nome', DEFAULT_BRANDING))
    db.execute('INSERT OR IGNORE INTO tenant_config(tenant_id,chave,valor) VALUES (?,?,?)',
               (tid, 'branding_logo', '/logo.png'))
    return tid


def ensure_auth_schema(path):
    """Garante o schema mínimo de plataforma ao abrir um arquivo de autenticação."""
    with _connect(path) as db:
        _ensure_auth_structure(db)


def default_tenant_id(auth_path):
    """ID do tenant padrão; cria-o se o banco de autenticação ainda não o tiver."""
    with _connect(auth_path) as db:
        _ensure_auth_structure(db)
        return int(db.execute('SELECT id FROM tenants ORDER BY id LIMIT 1').fetchone()[0])


def _backup(auth_path, db_path, label=None):
    destino = Path(auth_path).parent / 'backups'
    destino.mkdir(parents=True, exist_ok=True)
    selo = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
    criados = []
    for path in (auth_path, db_path):
        origem = Path(path)
        if not origem.is_file():
            continue
        alvo = destino / ('antes_%s_%s_%s.db' % (label or MIGRATION_ID, selo, origem.stem))
        with _connect(origem) as source, _connect(alvo) as target:
            source.backup(target)
        criados.append(str(alvo))
    return criados


def backup_antes(auth_path, db_path, label):
    """Cópia explícita dos dois bancos antes de uma migração versionada."""
    return _backup(auth_path, db_path, label)


def _rebuild_users(db, tid):
    """Remove o UNIQUE(username) global; FKs ligadas são recriadas depois."""
    db.execute('''CREATE TABLE users_novo (
        id INTEGER PRIMARY KEY,
        tenant_id INTEGER NOT NULL,
        username TEXT NOT NULL,
        name TEXT NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL,
        active INTEGER NOT NULL DEFAULT 1,
        must_change INTEGER NOT NULL DEFAULT 1,
        failures INTEGER NOT NULL DEFAULT 0,
        locked_until REAL NOT NULL DEFAULT 0,
        email TEXT NOT NULL DEFAULT '',
        is_platform INTEGER NOT NULL DEFAULT 0,
        UNIQUE (tenant_id, username))''')
    originais = _columns(db, 'users')
    extras = ''.join(',%s' % col for col in ('email',) if col in originais)
    db.execute('''INSERT INTO users_novo
        (id,tenant_id,username,name,password,role,active,must_change,failures,locked_until,email,is_platform)
        SELECT id,?,username,name,password,role,active,must_change,failures,locked_until%s,0
        FROM users''' % (extras or ",''"), (tid,))
    db.execute('DROP TABLE users')
    db.execute('ALTER TABLE users_novo RENAME TO users')


def _rebuild_sessions(db, tid):
    db.execute('''CREATE TABLE sessions_novo (
        token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
        tenant_id INTEGER NOT NULL, created REAL NOT NULL, touched REAL NOT NULL,
        familia TEXT)''')
    cols = _columns(db, 'sessions')
    tenant_expr = 'tenant_id' if 'tenant_id' in cols else str(tid)
    familia_expr = 'familia' if 'familia' in cols else 'NULL'
    db.execute('''INSERT INTO sessions_novo(token_hash,user_id,tenant_id,created,touched,familia)
        SELECT token_hash,user_id,%s,created,touched,%s FROM sessions'''
               % (tenant_expr, familia_expr))
    db.execute('DROP TABLE sessions')
    db.execute('ALTER TABLE sessions_novo RENAME TO sessions')
    db.execute('CREATE INDEX IF NOT EXISTS ix_sessions_tenant ON sessions(tenant_id)')


def _rebuild_audit(db, tid):
    db.execute('''CREATE TABLE audit_novo (
        id INTEGER PRIMARY KEY, at REAL NOT NULL, actor INTEGER REFERENCES users(id),
        tenant_id INTEGER NOT NULL, action TEXT NOT NULL, target INTEGER, detail TEXT NOT NULL)''')
    cols = _columns(db, 'audit')
    tenant_expr = 'tenant_id' if 'tenant_id' in cols else str(tid)
    db.execute('''INSERT INTO audit_novo(id,at,actor,tenant_id,action,target,detail)
        SELECT id,at,actor,%s,action,target,detail FROM audit''' % tenant_expr)
    db.execute('DROP TABLE audit')
    db.execute('ALTER TABLE audit_novo RENAME TO audit')
    db.execute('CREATE INDEX IF NOT EXISTS ix_audit_tenant ON audit(tenant_id,at)')


def _rebuild_recovery(db, tid):
    db.execute('''CREATE TABLE password_recovery_novo (
        user_id INTEGER PRIMARY KEY REFERENCES users(id), code_hash TEXT NOT NULL,
        expires REAL NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
        last_sent REAL NOT NULL, tenant_id INTEGER NOT NULL)''')
    cols = _columns(db, 'password_recovery')
    tenant_expr = 'tenant_id' if 'tenant_id' in cols else str(tid)
    db.execute('''INSERT INTO password_recovery_novo
        (user_id,code_hash,expires,attempts,last_sent,tenant_id)
        SELECT user_id,code_hash,expires,attempts,last_sent,%s FROM password_recovery''' % tenant_expr)
    db.execute('DROP TABLE password_recovery')
    db.execute('ALTER TABLE password_recovery_novo RENAME TO password_recovery')


def _validate(db, tables, antes, label):
    depois = _counts(db, tables)
    if antes != depois:
        raise RuntimeError('Contagens alteradas em %s: %r != %r' % (label, antes, depois))
    for table in tables:
        if 'tenant_id' in _columns(db, table):
            nulos = db.execute('SELECT COUNT(*) FROM %s WHERE tenant_id IS NULL' % table).fetchone()[0]
            if nulos:
                raise RuntimeError('tenant_id nulo em %s.%s' % (label, table))
    problems = [tuple(r) for r in db.execute('PRAGMA foreign_key_check')]
    if problems:
        raise RuntimeError('FKs não íntegras em %s: %r' % (label, problems[:5]))
    if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
        raise RuntimeError('integrity_check falhou em %s' % label)
    return depois


def migrate_auth(auth_path):
    """Converte usuarios.db. Seguro para bancos já migrados ou recém-criados."""
    with _connect(auth_path) as db:
        db.execute('PRAGMA foreign_keys=OFF')
        structure = _exists(db, 'users')
        antes = _counts(db, AUTH_TABLES)
        _ensure_auth_structure(db)
        tid = int(db.execute('SELECT id FROM tenants WHERE slug=?', (DEFAULT_SLUG,)).fetchone()[0])
        if not structure:
            # Banco novo: estrutura já nasce tenant-aware (mesma forma do rebuild).
            db.execute('''CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY, tenant_id INTEGER NOT NULL, username TEXT NOT NULL,
                name TEXT NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1, must_change INTEGER NOT NULL DEFAULT 1,
                failures INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0,
                email TEXT NOT NULL DEFAULT '', is_platform INTEGER NOT NULL DEFAULT 0,
                UNIQUE (tenant_id, username))''')
        elif 'tenant_id' not in _columns(db, 'users'):
            _rebuild_users(db, tid)
        else:
            cols = _columns(db, 'users')
            if 'is_platform' not in cols:
                db.execute('ALTER TABLE users ADD COLUMN is_platform INTEGER NOT NULL DEFAULT 0')
            if 'email' not in cols:
                db.execute('ALTER TABLE users ADD COLUMN email TEXT NOT NULL DEFAULT \'\'')

        if 'tenant_id' not in _columns(db, 'sessions'):
            _rebuild_sessions(db, tid)
        if 'tenant_id' not in _columns(db, 'audit'):
            _rebuild_audit(db, tid)
        if 'tenant_id' not in _columns(db, 'password_recovery'):
            _rebuild_recovery(db, tid)
        db.execute('CREATE INDEX IF NOT EXISTS ix_users_tenant ON users(tenant_id)')
        db.execute('PRAGMA foreign_keys=ON')
        _validate(db, AUTH_TABLES, antes, 'usuarios.db')
        _mark(db)
    return True


def _add_tenant_columns(db, table, tid, indexes=()):
    if not _exists(db, table):
        return
    cols = _columns(db, table)
    if 'tenant_id' not in cols:
        db.execute('ALTER TABLE %s ADD COLUMN tenant_id INTEGER NOT NULL DEFAULT %d' % (table, tid))
    db.execute('UPDATE %s SET tenant_id=? WHERE tenant_id IS NULL' % table, (tid,))
    for name, sql in indexes:
        db.execute(sql)


def _ensure_agenda_columns(db):
    """Banco legado de agenda pode não ter pago_em/campos da versão atual."""
    if not _exists(db, 'agenda_contas'):
        return
    atuais = _columns(db, 'agenda_contas')
    colunas = {
        'favorecido': "TEXT NOT NULL DEFAULT ''",
        'categoria': "TEXT NOT NULL DEFAULT 'Outros'",
        'codigo_barras': "TEXT NOT NULL DEFAULT ''",
        'observacoes': "TEXT NOT NULL DEFAULT ''",
        'pago_em': 'TEXT',
        # ALTER TABLE no SQLite exige DEFAULT constante; CURRENT_TIMESTAMP
        # só é usado no CREATE TABLE da versão atual do módulo da agenda.
        'criado_em': "TEXT NOT NULL DEFAULT ''",
        'atualizado_em': "TEXT NOT NULL DEFAULT ''",
    }
    for nome, tipo in colunas.items():
        if nome not in atuais:
            db.execute('ALTER TABLE agenda_contas ADD COLUMN %s %s' % (nome, tipo))


def _rebuild_sequence(db, tid, maximum):
    """bg_sequencias passa a ter PK composta (tenant_id, nome)."""
    db.execute('''CREATE TABLE bg_sequencias_novo (
        tenant_id INTEGER NOT NULL, nome TEXT NOT NULL, valor INTEGER NOT NULL,
        PRIMARY KEY (tenant_id, nome))''')
    cols = _columns(db, 'bg_sequencias')
    tenant_expr = 'tenant_id' if 'tenant_id' in cols else str(tid)
    db.execute('''INSERT OR REPLACE INTO bg_sequencias_novo(tenant_id,nome,valor)
        SELECT %s,nome,valor FROM bg_sequencias''' % tenant_expr)
    db.execute('DROP TABLE bg_sequencias')
    db.execute('ALTER TABLE bg_sequencias_novo RENAME TO bg_sequencias')
    current = db.execute('SELECT valor FROM bg_sequencias WHERE tenant_id=? AND nome=?',
                         (tid, 'os')).fetchone()
    if current:
        db.execute('UPDATE bg_sequencias SET valor=? WHERE tenant_id=? AND nome=?',
                   (maximum, tid, 'os'))
    else:
        db.execute('INSERT INTO bg_sequencias(tenant_id,nome,valor) VALUES (?,?,?)',
                   (tid, 'os', maximum))
    db.execute('CREATE INDEX IF NOT EXISTS ix_seq_tenant_nome ON bg_sequencias(tenant_id,nome)')


def _rebuild_fiscal_config(db, tid):
    """Uma linha de configuração fiscal por tenant (a antiga era id=1 global)."""
    if not _exists(db, 'nfse_prestador_config'):
        return
    cols = _columns(db, 'nfse_prestador_config')
    if 'tenant_id' in cols:
        return
    db.execute('''CREATE TABLE nfse_prestador_config_novo (
        tenant_id INTEGER PRIMARY KEY, cnpj TEXT NOT NULL DEFAULT '',
        inscricao_municipal TEXT NOT NULL DEFAULT '',
        codigo_servico TEXT NOT NULL DEFAULT '140101')''')
    db.execute('''INSERT OR IGNORE INTO nfse_prestador_config_novo
        (tenant_id,cnpj,inscricao_municipal,codigo_servico)
        SELECT ?,cnpj,inscricao_municipal,codigo_servico FROM nfse_prestador_config WHERE id=1''', (tid,))
    db.execute('DROP TABLE nfse_prestador_config')
    db.execute('ALTER TABLE nfse_prestador_config_novo RENAME TO nfse_prestador_config')


def _rebuild_fiscal_documents(db, tid):
    if not _exists(db, 'nfse_documento_os'):
        return
    cols = _columns(db, 'nfse_documento_os')
    if 'tenant_id' in cols:
        return
    db.execute('''CREATE TABLE nfse_documento_os_novo (
        tenant_id INTEGER NOT NULL, numero_os TEXT NOT NULL, documento TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (tenant_id, numero_os))''')
    db.execute('''INSERT OR IGNORE INTO nfse_documento_os_novo(tenant_id,numero_os,documento)
        SELECT ?,numero_os,documento FROM nfse_documento_os''', (tid,))
    db.execute('DROP TABLE nfse_documento_os')
    db.execute('ALTER TABLE nfse_documento_os_novo RENAME TO nfse_documento_os')
    db.execute('CREATE INDEX IF NOT EXISTS ix_nfse_doc_tenant ON nfse_documento_os(tenant_id)')


def migrate_oficina(auth_path, db_path):
    """Converte oficina.db. Retorna False se as tabelas ainda não existem."""
    if not Path(db_path).is_file():
        return False
    with _connect(db_path) as db:
        structure = _exists(db, 'ordens_servico')
        if not structure:
            return False
        if _migrated(db):
            return False
        antes = _counts(db, SHOP_TABLES)
        tid = default_tenant_id(auth_path)
        db.execute('PRAGMA foreign_keys=OFF')
        _add_tenant_columns(db, 'ordens_servico', tid, (
            ('ix_os_tenant_numero', 'CREATE UNIQUE INDEX IF NOT EXISTS ix_os_tenant_numero ON ordens_servico(tenant_id,numero)'),
        ))
        _add_tenant_columns(db, 'livro_caixa', tid, (
            ('ix_caixa_tenant', 'CREATE INDEX IF NOT EXISTS ix_caixa_tenant ON livro_caixa(tenant_id)'),
        ))
        _add_tenant_columns(db, 'bg_recebimentos', tid, (
            ('ix_rec_tenant_chave', 'CREATE UNIQUE INDEX IF NOT EXISTS ix_rec_tenant_chave ON bg_recebimentos(tenant_id,chave)'),
        ))
        _add_tenant_columns(db, 'bg_eventos', tid, (
            ('ix_eventos_tenant', 'CREATE INDEX IF NOT EXISTS ix_eventos_tenant ON bg_eventos(tenant_id)'),
        ))
        maximum = max([int(n[0]) for n in db.execute('SELECT numero FROM ordens_servico')
                       if re.fullmatch(r'\d+', str(n[0] or ''))] or [0])
        if _exists(db, 'bg_sequencias'):
            _rebuild_sequence(db, tid, maximum)
        if _exists(db, 'nfse_prestador_config'):
            _rebuild_fiscal_config(db, tid)
        if _exists(db, 'nfse_documento_os'):
            _rebuild_fiscal_documents(db, tid)
        _ensure_agenda_columns(db)
        _add_tenant_columns(db, 'agenda_contas', tid, (
            ('ix_agenda_tenant', 'CREATE INDEX IF NOT EXISTS ix_agenda_tenant ON agenda_contas(tenant_id,vencimento)'),
            ('ix_agenda_tenant_venc_pago', 'CREATE INDEX IF NOT EXISTS ix_agenda_tenant_venc_pago '
             'ON agenda_contas(tenant_id,vencimento,pago_em)'),
        ))
        db.execute('PRAGMA foreign_keys=ON')
        _validate(db, SHOP_TABLES, antes, 'oficina.db')
        _mark(db)
    return True


def ensure_domain_seeds(auth_path, db_path):
    """Garante a sequência initial (os=0) para o tenant padrão em banco novo."""
    with _connect(db_path) as db:
        if not _exists(db, 'bg_sequencias'):
            return
        tid = default_tenant_id(auth_path)
        maximum = max([int(n[0]) for n in db.execute('SELECT numero FROM ordens_servico')
                       if re.fullmatch(r'\d+', str(n[0] or ''))] or [0])
        db.execute('INSERT OR IGNORE INTO bg_sequencias(tenant_id,nome,valor) VALUES (?,?,?)',
                   (tid, 'os', maximum))
        # Nesta altura as tabelas já são tenant-aware (create_all): registrar o
        # marcador evita um segundo backup na próxima inicialização.
        _mark(db)


def migrate(auth_path, db_path):
    """Aplica a migração 001 com backup prévio e validação dos dois bancos.

    Retorna um resumo com ``aplicado``, ``backups`` e os marcadores executados.
    """
    with _connect(auth_path) as auth:
        # Schema antigo = precisa de conversão; banco novo já nasce tenant-aware.
        auth_legado = _exists(auth, 'users') and 'tenant_id' not in _columns(auth, 'users')
        _ensure_auth_structure(auth)
        auth_done = _migrated(auth)
        if not auth_done and not auth_legado:
            _mark(auth)
            auth_done = True
    with _connect(db_path) as shop:
        shop_existe = _exists(shop, 'ordens_servico')
        shop_legado = shop_existe and 'tenant_id' not in _columns(shop, 'ordens_servico')
        shop_done = shop_existe and _migrated(shop)
        if shop_existe and not shop_done and not shop_legado:
            _mark(shop)
            shop_done = True

    if not (auth_legado or shop_legado):
        # Nada a converter: não há backup de bancos vazios/novos.
        return {'aplicado': False, 'backups': [], 'auth': False, 'oficina': False}
    if auth_done and shop_done:
        return {'aplicado': False, 'backups': [], 'auth': False, 'oficina': False}

    backups = _backup(auth_path, db_path)
    feito_auth = migrate_auth(auth_path) if not auth_done else False
    feito_oficina = migrate_oficina(auth_path, db_path) if not shop_done else False
    ensure_domain_seeds(auth_path, db_path)
    return {'aplicado': bool(feito_auth or feito_oficina), 'backups': backups,
            'auth': bool(feito_auth), 'oficina': bool(feito_oficina)}
