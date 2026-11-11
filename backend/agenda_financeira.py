"""Agenda de contas a pagar do BG Performance. Sem alterações destrutivas no banco existente."""
import sqlite3
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from config import DB_PATH
from legacy.pg_compat import db_connection, is_postgres


def connect():
    return db_connection(DB_PATH)


def initialize():
    if is_postgres():
        return  # Tables created once by init_postgres.py
    with connect() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS agenda_contas (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          descricao TEXT NOT NULL, favorecido TEXT NOT NULL DEFAULT '',
          categoria TEXT NOT NULL DEFAULT 'Outros', valor_centavos INTEGER NOT NULL CHECK(valor_centavos > 0),
          vencimento TEXT NOT NULL, codigo_barras TEXT NOT NULL DEFAULT '',
          observacoes TEXT NOT NULL DEFAULT '', pago_em TEXT,
          criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          atualizado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
        db.execute('CREATE INDEX IF NOT EXISTS ix_agenda_vencimento ON agenda_contas(vencimento, pago_em)')


def _valor_centavos(value):
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            raise ValueError()
        cents = int((amount * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        if cents <= 0 or cents > 10**12:
            raise ValueError()
        return cents
    except (ValueError, TypeError, InvalidOperation, OverflowError):
        raise ValueError('Informe valor válido maior que zero.')


def _date(value, field='Data'):
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError()
        return value
    except (TypeError, ValueError):
        raise ValueError(f'{field}: use a data no formato AAAA-MM-DD.')


def _serialize(row, today):
    data = dict(row)
    data['valor'] = data.pop('valor_centavos') / 100
    dias = (date.fromisoformat(data['vencimento']) - today).days
    data['dias_para_vencer'] = dias
    data['situacao'] = ('PAGO' if data['pago_em'] else 'VENCIDO' if dias < 0 else 'VENCE_HOJE' if dias == 0 else 'A_VENCER')
    return data


def list_contas(today=None):
    initialize()
    today = today or date.today()
    with connect() as db:
        rows = db.execute('SELECT * FROM agenda_contas ORDER BY pago_em IS NOT NULL, vencimento ASC, id DESC').fetchall()
    return [_serialize(r, today) for r in rows]


def create_conta(body):
    initialize()
    desc = body.descricao.strip()
    if not 1 <= len(desc) <= 180:
        raise ValueError('Descrição deve ter 1 a 180 caracteres.')
    venc = _date(body.vencimento, 'Vencimento')
    cents = _valor_centavos(body.valor)
    with connect() as db:
        cur = db.execute('''INSERT INTO agenda_contas(descricao,favorecido,categoria,valor_centavos,vencimento,codigo_barras,observacoes)
            VALUES(?,?,?,?,?,?,?)''', (desc, body.favorecido.strip()[:180], body.categoria.strip()[:80], cents, venc,
                                      body.codigo_barras.strip()[:180], body.observacoes.strip()[:1000]))
        return {'id':cur.lastrowid}


def update_conta(conta_id, body):
    initialize()
    with connect() as db:
        found = db.execute('SELECT pago_em FROM agenda_contas WHERE id=?', (conta_id,)).fetchone()
        if not found: raise ValueError('Conta não encontrada.')
        if found['pago_em']: raise ValueError('Conta paga não pode ser editada.')
        desc = body.descricao.strip()
        if not 1 <= len(desc) <= 180: raise ValueError('Descrição inválida.')
        db.execute('''UPDATE agenda_contas SET descricao=?, favorecido=?, categoria=?, valor_centavos=?,
                     vencimento=?, codigo_barras=?, observacoes=?, atualizado_em=CURRENT_TIMESTAMP WHERE id=?''',
                   (desc, body.favorecido.strip()[:180], body.categoria.strip()[:80], _valor_centavos(body.valor),
                    _date(body.vencimento, 'Vencimento'), body.codigo_barras.strip()[:180], body.observacoes.strip()[:1000], conta_id))
    return {'ok': True}


def mark_paid(conta_id, paid_date):
    initialize()
    paid_date = _date(paid_date, 'Pagamento')
    with connect() as db:
        cur = db.execute('''UPDATE agenda_contas SET pago_em=?, atualizado_em=CURRENT_TIMESTAMP
                         WHERE id=? AND pago_em IS NULL''', (paid_date, conta_id))
        if cur.rowcount != 1:
            raise ValueError('Conta inexistente ou já paga.')
    return {'ok':True}


def delete_conta(conta_id):
    initialize()
    with connect() as db:
        found = db.execute('SELECT pago_em FROM agenda_contas WHERE id=?',(conta_id,)).fetchone()
        if not found: raise ValueError('Conta não encontrada.')
        if found['pago_em']: raise ValueError('Não é possível excluir uma conta já paga.')
        db.execute('DELETE FROM agenda_contas WHERE id=?',(conta_id,))
    return {'ok':True}


def alerts(today=None):
    rows = list_contas(today)
    relevant = [x for x in rows if not x['pago_em'] and x['dias_para_vencer'] <= 7]
    return {'contas': relevant, 'vencidas':sum(x['dias_para_vencer']<0 for x in relevant),
            'hoje':sum(x['dias_para_vencer']==0 for x in relevant),
            'proximas':sum(0<x['dias_para_vencer']<=7 for x in relevant)}
