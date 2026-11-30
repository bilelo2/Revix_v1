"""Recuperação LOCAL de acesso BG Performance. Não expõe rota HTTP.

Salve na raiz backend/ e rode: python recuperar_acesso.py
Por padrão usa AUTH_DB_PATH de config.py, ou seja, <BG_DATA_DIR>/usuarios.db.
Para um banco legado já existente, informe explicitamente o caminho:
  python recuperar_acesso.py --db "CAMINHO_COMPLETO\\bg_acessos.db"
"""
import argparse
from contextlib import contextmanager
from datetime import datetime
import getpass
import json
from pathlib import Path
import sqlite3
import sys
import time

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / 'legacy'))
from config import AUTH_DB_PATH  # noqa: E402
from security.store import password_hash  # noqa: E402

# Somente bancos de autenticação podem ser alterados por esta ferramenta.
ALLOWED_DB_NAMES = {'usuarios.db', 'bg_acessos.db'}


@contextmanager
def _connect(path, read_only=False):
    """Conexão que sempre fecha (importante no Windows, inclusive para backup)."""
    target = f'file:{Path(path).as_posix()}?mode=ro' if read_only else path
    db = sqlite3.connect(target, uri=read_only)
    try:
        with db:
            yield db
    finally:
        db.close()


def database_path(explicit=None):
    if explicit:
        return Path(explicit).expanduser().resolve()
    return Path(AUTH_DB_PATH).expanduser().resolve()


def main():
    parser = argparse.ArgumentParser(description='Recuperação local de senhas do BG Performance')
    parser.add_argument('--db', help='Caminho para um banco de autenticação usuarios.db (padrão) ou bg_acessos.db (legado)')
    args = parser.parse_args()
    # Valide o nome informado e também o nome após resolução: um symlink com
    # nome permitido apontando para outro arquivo deve ser recusado.
    candidato = Path(args.db).expanduser() if args.db else Path(AUTH_DB_PATH).expanduser()
    target = database_path(args.db)
    print(f'Banco de autenticação selecionado: {target}')
    if not target.is_file():
        print('ERRO: banco não encontrado. Nada foi alterado. Confira BG_DATA_DIR ou informe --db com o caminho do banco legado.')
        return 1
    if (candidato.is_symlink() or candidato.name not in ALLOWED_DB_NAMES
            or target.name not in ALLOWED_DB_NAMES):
        print('ERRO: selecione apenas o banco de autenticação real (usuarios.db ou bg_acessos.db); '
              'symlinks não são aceitos. Nada foi alterado.')
        return 1

    # Checar estruturas e usuários antes de fazer qualquer alteração.
    with _connect(target, read_only=True) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'users', 'audit', 'sessions'}.issubset(tables):
            print('ERRO: este arquivo não contém as tabelas necessárias. Nada foi alterado.')
            return 1
        users = db.execute('SELECT id, username, active FROM users ORDER BY username').fetchall()
    if not users:
        print('ERRO: nenhum usuário neste banco. Nada foi alterado. Confira o caminho correto.')
        return 1
    print('\nUsuários existentes:')
    for uid, name, active in users:
        print(f'  {uid}: {name} ({"ativo" if active else "inativo"})')
    raw = input('\nDigite o ID do usuário para redefinir (Enter cancela): ').strip()
    if not raw:
        print('Operação cancelada.')
        return 0
    if not raw.isdigit() or int(raw) not in {u[0] for u in users}:
        print('ID inválido. Nada foi alterado.')
        return 1
    uid = int(raw)
    account = next(u for u in users if u[0] == uid)
    if not account[2]:
        print('ERRO: usuário inativo. Reativação deve ser feita por um administrador.')
        return 1
    new_password = getpass.getpass('Nova senha temporária (4 a 256 caracteres): ')
    confirmation = getpass.getpass('Confirme a nova senha: ')
    if new_password != confirmation:
        print('Senhas diferentes. Nada foi alterado.')
        return 1
    try:
        digest = password_hash(new_password)
    except ValueError as exc:
        print(f'ERRO: {exc}')
        return 1
    answer = input(f'Confirmar redefinição local de {account[1]}? (digite SIM): ').strip()
    if answer != 'SIM':
        print('Operação cancelada.')
        return 0

    # SQLite backup API lida corretamente com journal em WAL e cria cópia íntegra.
    # Microsegundos evitam colisão entre execuções simultâneas na mesma pasta.
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    backup = target.with_name(f'{target.stem}.backup-{stamp}.db')
    with _connect(target) as source, _connect(backup) as dest:
        source.backup(dest)
    with _connect(target) as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('UPDATE users SET password=?,must_change=1,failures=0,locked_until=0 WHERE id=?', (digest, uid))
        db.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
        colunas = {r[1] for r in db.execute('PRAGMA table_info(audit)')}
        if 'tenant_id' in colunas:
            linha = db.execute('SELECT tenant_id FROM users WHERE id=?', (uid,)).fetchone()
            tid = linha[0] if linha else 0
            db.execute('INSERT INTO audit(at,actor,tenant_id,action,target,detail) VALUES (?,?,?,?,?,?)',
                       (time.time(), None, tid, 'recuperacao_local_senha', uid,
                        json.dumps({'via': 'console_local'})))
        else:
            db.execute('INSERT INTO audit(at,actor,action,target,detail) VALUES (?,?,?,?,?)',
                       (time.time(), None, 'recuperacao_local_senha', uid,
                        json.dumps({'via': 'console_local'})))
        db.commit()
    print(f'OK: senha provisória redefinida. Backup criado em: {backup}')
    print('Entre com a senha provisória e troque-a no primeiro acesso.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
