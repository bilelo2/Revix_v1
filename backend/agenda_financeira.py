"""Agenda de contas a pagar do BG Performance. Sem alterações destrutivas no banco existente.

Toda função pública de dado exige ``tenant_id`` e toda consulta filtra por
``WHERE tenant_id = ?``. Helpers de conexão/schema são privados justamente para
não existir caminho público sem tenant.
"""
import sqlite3
from contextlib import contextmanager
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

import re

from config import DB_PATH
from utils.erros import NaoEncontrado

# Categorias aceitas na agenda (o front usa 'Outros' como padrão).
CATEGORIAS = ('Outros', 'Aluguel', 'Fornecedores', 'Peças', 'Água', 'Energia',
              'Internet', 'Tributos', 'Salários', 'Financiamentos')
_BARRAS_RE = re.compile(r'^\d{44}$|^\d{47}$|^\d{48}$')


def _categoria(valor):
    cat = str(valor or '').strip() or 'Outros'
    if cat not in CATEGORIAS:
        raise ValueError('Categoria inválida. Use uma das: %s.' % ', '.join(CATEGORIAS))
    return cat


def _barras(valor):
    bruto = str(valor or '').strip()
    if not bruto:
        return ''
    digitos = re.sub(r'[\s.\-]', '', bruto)
    if not _BARRAS_RE.match(digitos):
        raise ValueError('Código de barras inválido: informe 44, 47 ou 48 dígitos.')
    return digitos


def _tenant(tenant_id):
    if not isinstance(tenant_id, int) or isinstance(tenant_id, bool) or tenant_id <= 0:
        raise PermissionError('Tenant inválido para a agenda financeira.')
    return tenant_id


@contextmanager
def _connect():
    db = sqlite3.connect(DB_PATH, timeout=20)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA busy_timeout=20000')
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _initialize():
    with _connect() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS agenda_contas (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          tenant_id INTEGER NOT NULL,
          descricao TEXT NOT NULL, favorecido TEXT NOT NULL DEFAULT '',
          categoria TEXT NOT NULL DEFAULT 'Outros', valor_centavos INTEGER NOT NULL CHECK(valor_centavos > 0),
          vencimento TEXT NOT NULL, codigo_barras TEXT NOT NULL DEFAULT '',
          observacoes TEXT NOT NULL DEFAULT '', pago_em TEXT,
          criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          atualizado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
        db.execute('CREATE INDEX IF NOT EXISTS ix_agenda_tenant ON agenda_contas(tenant_id,vencimento)')
        # Fase 2: índice composto cobre a listagem já filtrada pelo tenant.
        db.execute('CREATE INDEX IF NOT EXISTS ix_agenda_tenant_venc_pago '
                   'ON agenda_contas(tenant_id,vencimento,pago_em)')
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


def list_contas(tenant_id, today=None):
    tid = _tenant(tenant_id)
    _initialize()
    today = today or date.today()
    with _connect() as db:
        rows = db.execute('SELECT * FROM agenda_contas WHERE tenant_id=? '
                          'ORDER BY pago_em IS NOT NULL, vencimento ASC, id DESC',
                          (tid,)).fetchall()
    return [_serialize(r, today) for r in rows]


def create_conta(tenant_id, body):
    tid = _tenant(tenant_id)
    _initialize()
    desc = body.descricao.strip()
    if not 1 <= len(desc) <= 180:
        raise ValueError('Descrição deve ter 1 a 180 caracteres.')
    venc = _date(body.vencimento, 'Vencimento')
    cents = _valor_centavos(body.valor)
    categoria = _categoria(body.categoria)
    barras = _barras(body.codigo_barras)
    with _connect() as db:
        cur = db.execute('''INSERT INTO agenda_contas(tenant_id,descricao,favorecido,categoria,valor_centavos,
            vencimento,codigo_barras,observacoes) VALUES(?,?,?,?,?,?,?,?)''',
            (tid, desc, body.favorecido.strip()[:180], categoria, cents,
             venc, barras, body.observacoes.strip()[:1000]))
        return {'id': cur.lastrowid}


def update_conta(tenant_id, conta_id, body):
    tid = _tenant(tenant_id)
    _initialize()
    with _connect() as db:
        found = db.execute('SELECT pago_em FROM agenda_contas WHERE tenant_id=? AND id=?',
                           (tid, conta_id)).fetchone()
        if not found:
            raise NaoEncontrado('Conta não encontrada.')
        if found['pago_em']:
            raise ValueError('Conta paga não pode ser editada.')
        desc = body.descricao.strip()
        if not 1 <= len(desc) <= 180:
            raise ValueError('Descrição inválida.')
        categoria = _categoria(body.categoria)
        barras = _barras(body.codigo_barras)
        db.execute('''UPDATE agenda_contas SET descricao=?, favorecido=?, categoria=?, valor_centavos=?,
                      vencimento=?, codigo_barras=?, observacoes=?, atualizado_em=CURRENT_TIMESTAMP
                      WHERE tenant_id=? AND id=?''',
                     (desc, body.favorecido.strip()[:180], categoria,
                      _valor_centavos(body.valor), _date(body.vencimento, 'Vencimento'),
                      barras, body.observacoes.strip()[:1000],
                      tid, conta_id))
    return {'ok': True}


def mark_paid(tenant_id, conta_id, paid_date):
    tid = _tenant(tenant_id)
    _initialize()
    paid_date = _date(paid_date, 'Pagamento')
    with _connect() as db:
        if not db.execute('SELECT 1 FROM agenda_contas WHERE tenant_id=? AND id=?',
                          (tid, conta_id)).fetchone():
            raise NaoEncontrado('Conta não encontrada.')
        cur = db.execute('''UPDATE agenda_contas SET pago_em=?, atualizado_em=CURRENT_TIMESTAMP
                          WHERE tenant_id=? AND id=? AND pago_em IS NULL''',
                          (paid_date, tid, conta_id))
        if cur.rowcount != 1:
            raise ValueError('Conta já paga.')
    return {'ok': True}


def delete_conta(tenant_id, conta_id):
    tid = _tenant(tenant_id)
    _initialize()
    with _connect() as db:
        found = db.execute('SELECT pago_em FROM agenda_contas WHERE tenant_id=? AND id=?',
                           (tid, conta_id)).fetchone()
        if not found:
            raise NaoEncontrado('Conta não encontrada.')
        if found['pago_em']:
            raise ValueError('Não é possível excluir uma conta já paga.')
        db.execute('DELETE FROM agenda_contas WHERE tenant_id=? AND id=?', (tid, conta_id))
    return {'ok': True}


def alerts(tenant_id, today=None):
    tid = _tenant(tenant_id)
    rows = list_contas(tid, today)
    relevant = [x for x in rows if not x['pago_em'] and x['dias_para_vencer'] <= 7]
    return {'contas': relevant, 'vencidas': sum(x['dias_para_vencer'] < 0 for x in relevant),
            'hoje': sum(x['dias_para_vencer'] == 0 for x in relevant),
            'proximas': sum(0 < x['dias_para_vencer'] <= 7 for x in relevant)}
