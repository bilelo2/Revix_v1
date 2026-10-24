"""Recuperação LOCAL de acesso BG Performance. Não expõe rota HTTP.

Salve na raiz backend/ e rode: python recuperar_acesso.py
Opção para selecionar explicitamente um banco existente:
  python recuperar_acesso.py --db "CAMINHO_COMPLETO\\bg_acessos.db"
"""
import argparse
import getpass
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import time

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / 'legacy'))
from security.store import password_hash  # noqa: E402


def database_path(explicit=None):
    if explicit:
        return Path(explicit).expanduser().resolve()
    root = os.environ.get('BG_DATA_DIR')
    return (Path(root).expanduser() if root else BASE / 'legacy' / 'dados').resolve() / 'bg_acessos.db'


def main():
    parser = argparse.ArgumentParser(description='Recuperação local de senhas do BG Performance')
    parser.add_argument('--db', help='Caminho para um arquivo bg_acessos.db existente')
    args = parser.parse_args()
    target = database_path(args.db)
    print(f'Banco de autenticação selecionado: {target}')
    if not target.is_file():
        print('ERRO: banco não encontrado. Nada foi alterado. Confira BG_DATA_DIR ou informe --db.')
        return 1
    if target.name != 'bg_acessos.db':
        print('ERRO: selecione apenas o banco de autenticação bg_acessos.db.')
        return 1

    # Checar estruturas e usuários antes de fazer qualquer alteração.
    with sqlite3.connect(f'file:{target.as_posix()}?mode=ro', uri=True) as db:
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
    backup = target.with_name(f'bg_acessos.backup-{time.strftime("%Y%m%d-%H%M%S")}.db')
    with sqlite3.connect(target) as source, sqlite3.connect(backup) as dest:
        source.backup(dest)
    with sqlite3.connect(target) as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('UPDATE users SET password=?,must_change=1,failures=0,locked_until=0 WHERE id=?', (digest, uid))
        db.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
        db.execute('INSERT INTO audit(at,actor,action,target,detail) VALUES (?,?,?,?,?)',
                   (time.time(), None, 'recuperacao_local_senha', uid, json.dumps({'via': 'console_local'})))
        db.commit()
    print(f'OK: senha provisória redefinida. Backup criado em: {backup}')
    print('Entre com a senha provisória e troque-a no primeiro acesso.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
