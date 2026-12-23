# -*- coding: utf-8 -*-
"""Painel da plataforma: detalhe de oficina, planos, assinaturas e suporte.

Tabelas próprias em ``usuarios.db`` (padrão de ``agenda_financeira.py``). Nada
aqui lê dados de domínio das oficinas (O.S., financeiro, estoque): só
contagens de usuários, último login e o que a própria plataforma grava.
Valores em centavos; datas em AAAA-MM-DD; horários em UTC ISO.
"""
import calendar
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from config import AUTH_DB_PATH
from utils.erros import NaoEncontrado

CATEGORIAS = ('duvida', 'reclamacao')
DIAS_AVISO = 7
MAX_TEXTO = 2000


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


@contextmanager
def _connect():
    db = sqlite3.connect(AUTH_DB_PATH, timeout=20)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA busy_timeout=20000')
    try:
        _init(db)
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _init(db):
    db.executescript('''
    CREATE TABLE IF NOT EXISTS planos (
      id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL UNIQUE,
      preco_cent INTEGER NOT NULL CHECK(preco_cent > 0), ativo INTEGER NOT NULL DEFAULT 1);
    CREATE TABLE IF NOT EXISTS assinaturas (
      tenant_id INTEGER PRIMARY KEY, plano_id INTEGER NOT NULL, proximo_vencimento TEXT NOT NULL,
      bloquear_atraso INTEGER NOT NULL DEFAULT 0, dias_tolerancia INTEGER NOT NULL DEFAULT 5,
      observacao TEXT NOT NULL DEFAULT '', atualizada_em TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS assinatura_pagamentos (
      id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id INTEGER NOT NULL, valor_cent INTEGER NOT NULL,
      data TEXT NOT NULL, referencia TEXT NOT NULL DEFAULT '', metodo TEXT NOT NULL DEFAULT 'manual',
      provedor_ref TEXT NOT NULL DEFAULT '', registrado_por INTEGER, criado_em TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS ix_pag_tenant ON assinatura_pagamentos(tenant_id, id);
    CREATE TABLE IF NOT EXISTS suporte_conversas (
      id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id INTEGER NOT NULL, assunto TEXT NOT NULL,
      categoria TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'aberto', criada_por_id INTEGER NOT NULL,
      criada_por_nome TEXT NOT NULL, criada_em TEXT NOT NULL, atualizada_em TEXT NOT NULL,
      nao_lida_plataforma INTEGER NOT NULL DEFAULT 1, nao_lida_oficina INTEGER NOT NULL DEFAULT 0);
    CREATE INDEX IF NOT EXISTS ix_sup_tenant ON suporte_conversas(tenant_id, atualizada_em);
    CREATE TABLE IF NOT EXISTS suporte_mensagens (
      id INTEGER PRIMARY KEY AUTOINCREMENT, conversa_id INTEGER NOT NULL, autor_tipo TEXT NOT NULL,
      autor_id INTEGER NOT NULL, autor_nome TEXT NOT NULL, texto TEXT NOT NULL, criada_em TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS ix_sup_msg ON suporte_mensagens(conversa_id, id);
    ''')


def _cents(valor):
    try:
        d = Decimal(str(valor))
        if not d.is_finite():
            raise ValueError()
        c = int((d * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        if not 0 < c <= 10**9:
            raise ValueError()
        return c
    except (ValueError, TypeError, InvalidOperation):
        raise ValueError('Informe um valor válido maior que zero.') from None


def _data(valor, campo='Data'):
    try:
        d = date.fromisoformat(str(valor))
        if d.isoformat() != str(valor):
            raise ValueError()
        return d
    except ValueError:
        raise ValueError(f'{campo}: use o formato AAAA-MM-DD.') from None


def somar_mes(d):
    mes = d.month % 12 + 1
    ano = d.year + (1 if d.month == 12 else 0)
    return date(ano, mes, min(d.day, calendar.monthrange(ano, mes)[1]))


def _texto(valor, campo, limite):
    t = str(valor or '').strip()
    if not t or len(t) > limite:
        raise ValueError(f'{campo}: informe de 1 a {limite} caracteres.')
    return t


# -- planos e assinaturas ---------------------------------------------------
def listar_planos():
    with _connect() as db:
        return [dict(id=r['id'], nome=r['nome'], preco=r['preco_cent'] / 100, ativo=bool(r['ativo']))
                for r in db.execute('SELECT * FROM planos ORDER BY ativo DESC, nome')]


def salvar_plano(plano_id, nome, preco, ativo=True):
    nome, cents = _texto(nome, 'Nome do plano', 60), _cents(preco)
    with _connect() as db:
        try:
            if plano_id:
                if not db.execute('UPDATE planos SET nome=?,preco_cent=?,ativo=? WHERE id=?',
                                  (nome, cents, int(bool(ativo)), plano_id)).rowcount:
                    raise ValueError('Plano não encontrado.')
                return {'id': plano_id}
            return {'id': db.execute('INSERT INTO planos(nome,preco_cent,ativo) VALUES (?,?,?)',
                                     (nome, cents, int(bool(ativo)))).lastrowid}
        except sqlite3.IntegrityError:
            raise ValueError('Já existe um plano com esse nome.') from None


def definir_assinatura(tenant_id, plano_id, proximo_vencimento, bloquear_atraso=False,
                       dias_tolerancia=5, observacao=''):
    venc = _data(proximo_vencimento, 'Vencimento').isoformat()
    if not 0 <= int(dias_tolerancia) <= 60:
        raise ValueError('A tolerância deve ficar entre 0 e 60 dias.')
    with _connect() as db:
        if not db.execute('SELECT 1 FROM tenants WHERE id=?', (tenant_id,)).fetchone():
            raise ValueError('Oficina não encontrada.')
        if not db.execute('SELECT 1 FROM planos WHERE id=? AND ativo=1', (plano_id,)).fetchone():
            raise ValueError('Plano inexistente ou inativo.')
        db.execute('INSERT INTO assinaturas(tenant_id,plano_id,proximo_vencimento,bloquear_atraso,'
                   'dias_tolerancia,observacao,atualizada_em) VALUES (?,?,?,?,?,?,?) '
                   'ON CONFLICT(tenant_id) DO UPDATE SET plano_id=excluded.plano_id,'
                   'proximo_vencimento=excluded.proximo_vencimento,bloquear_atraso=excluded.bloquear_atraso,'
                   'dias_tolerancia=excluded.dias_tolerancia,observacao=excluded.observacao,'
                   'atualizada_em=excluded.atualizada_em',
                   (tenant_id, plano_id, venc, int(bool(bloquear_atraso)), int(dias_tolerancia),
                    str(observacao or '')[:300], _agora()))


def registrar_pagamento(tenant_id, valor=None, data=None, referencia='', actor_id=None):
    """Pagamento manual: avança o vencimento em um mês."""
    with _connect() as db:
        a = db.execute('SELECT a.*,p.preco_cent FROM assinaturas a JOIN planos p ON p.id=a.plano_id '
                       'WHERE a.tenant_id=?', (tenant_id,)).fetchone()
        if not a:
            raise ValueError('Esta oficina ainda não tem assinatura.')
        cents = _cents(valor) if valor not in (None, '') else a['preco_cent']
        pago_em = _data(data, 'Data do pagamento').isoformat() if data else date.today().isoformat()
        novo = somar_mes(date.fromisoformat(a['proximo_vencimento'])).isoformat()
        db.execute('INSERT INTO assinatura_pagamentos(tenant_id,valor_cent,data,referencia,registrado_por,criado_em) '
                   'VALUES (?,?,?,?,?,?)', (tenant_id, cents, pago_em, str(referencia or '')[:120], actor_id, _agora()))
        db.execute('UPDATE assinaturas SET proximo_vencimento=?,atualizada_em=? WHERE tenant_id=?',
                   (novo, _agora(), tenant_id))
        return {'proximo_vencimento': novo}


def listar_pagamentos(tenant_id):
    with _connect() as db:
        return [dict(id=r['id'], valor=r['valor_cent'] / 100, data=r['data'], referencia=r['referencia'],
                     metodo=r['metodo']) for r in db.execute(
            'SELECT * FROM assinatura_pagamentos WHERE tenant_id=? ORDER BY id DESC LIMIT 60', (tenant_id,))]


def _assinatura_dict(db, tenant_id, ativo, hoje=None):
    hoje = hoje or date.today()
    a = db.execute('SELECT a.*,p.nome plano,p.preco_cent FROM assinaturas a JOIN planos p ON p.id=a.plano_id '
                   'WHERE a.tenant_id=?', (tenant_id,)).fetchone()
    if not a:
        return {'situacao': 'SUSPENSA' if not ativo else 'SEM_ASSINATURA', 'plano': None, 'bloqueada': False}
    dias = (date.fromisoformat(a['proximo_vencimento']) - hoje).days
    situacao = ('SUSPENSA' if not ativo else 'ATRASADA' if dias < 0
                else 'VENCE_EM_BREVE' if dias <= DIAS_AVISO else 'EM_DIA')
    bloqueada = bool(a['bloquear_atraso']) and -dias > a['dias_tolerancia']
    return {'plano_id': a['plano_id'], 'plano': a['plano'], 'preco': a['preco_cent'] / 100,
            'proximo_vencimento': a['proximo_vencimento'], 'dias_para_vencer': dias, 'situacao': situacao,
            'bloquear_atraso': bool(a['bloquear_atraso']), 'dias_tolerancia': a['dias_tolerancia'],
            'bloqueada': bloqueada, 'observacao': a['observacao']}


def assinatura_da_oficina(tenant_id):
    with _connect() as db:
        t = db.execute('SELECT ativo FROM tenants WHERE id=?', (tenant_id,)).fetchone()
        return _assinatura_dict(db, tenant_id, bool(t and t['ativo']))


def listar_assinaturas():
    with _connect() as db:
        return [{'tenant_id': t['id'], 'slug': t['slug'], 'nome': t['nome'], 'ativo': bool(t['ativo']),
                 **_assinatura_dict(db, t['id'], bool(t['ativo']))}
                for t in db.execute('SELECT id,slug,nome,ativo FROM tenants ORDER BY nome')]


def mensagem_bloqueio_login(slug):
    """Texto claro para oficina suspensa ou com assinatura bloqueada; None se liberada.

    O código da oficina não é segredo (aparece nas telas), então responder
    por ele não abre porta para adivinhar senhas."""
    slug = str(slug or '').strip().lower()
    with _connect() as db:
        t = db.execute('SELECT id,ativo FROM tenants WHERE slug=?', (slug,)).fetchone()
        if not t:
            return None
        if not t['ativo']:
            m = db.execute("SELECT valor FROM tenant_config WHERE tenant_id=? AND chave='suspensao_motivo'",
                           (t['id'],)).fetchone()
            extra = f" Motivo: {m['valor']}." if m and m['valor'] else ''
            return 'Esta oficina está suspensa.' + extra + ' Fale com o suporte da plataforma.'
        if _assinatura_dict(db, t['id'], True).get('bloqueada'):
            return 'O acesso desta oficina foi bloqueado por assinatura em atraso. Regularize o pagamento com a plataforma.'
    return None


# -- oficina: detalhe e suspensão --------------------------------------------
def detalhe_oficina(tenant_id):
    with _connect() as db:
        t = db.execute('SELECT id,slug,nome,ativo,criado_em FROM tenants WHERE id=?', (tenant_id,)).fetchone()
        if not t:
            raise ValueError('Oficina não encontrada.')
        us = db.execute('SELECT COUNT(*) n, SUM(active) ativos FROM users WHERE tenant_id=? AND is_platform=0',
                        (tenant_id,)).fetchone()
        ult = db.execute("SELECT MAX(at) at FROM audit WHERE tenant_id=? AND action='login'", (tenant_id,)).fetchone()
        agora = datetime.now(timezone.utc).timestamp()
        admins = [dict(id=r['id'], username=r['username'], nome=r['name'], ativo=bool(r['active']),
                       falhas=r['failures'], bloqueado=r['locked_until'] > agora,
                       troca_pendente=bool(r['must_change']),
                       recusas=db.execute("SELECT COUNT(*) n FROM audit WHERE target=? AND action='login_recusado'",
                                          (r['id'],)).fetchone()['n'])
                  for r in db.execute("SELECT id,username,name,active,failures,locked_until,must_change FROM users WHERE tenant_id=? "
                                      "AND role='administrador' AND is_platform=0 ORDER BY id", (tenant_id,))]
        motivo = db.execute("SELECT valor FROM tenant_config WHERE tenant_id=? AND chave='suspensao_motivo'",
                            (tenant_id,)).fetchone()
        abertas = db.execute("SELECT COUNT(*) n FROM suporte_conversas WHERE tenant_id=? AND status='aberto'",
                             (tenant_id,)).fetchone()['n']
        return {'id': t['id'], 'slug': t['slug'], 'nome': t['nome'], 'ativo': bool(t['ativo']),
                'criado_em': t['criado_em'], 'usuarios_total': us['n'] or 0, 'usuarios_ativos': us['ativos'] or 0,
                'ultimo_acesso': (datetime.fromtimestamp(ult['at'], timezone.utc).isoformat(timespec='seconds')
                                  if ult and ult['at'] else None),
                'admins': admins, 'suspensao_motivo': motivo['valor'] if motivo else '',
                'assinatura': _assinatura_dict(db, tenant_id, bool(t['ativo'])), 'conversas_abertas': abertas}


def guardar_motivo_suspensao(tenant_id, motivo):
    with _connect() as db:
        db.execute('DELETE FROM tenant_config WHERE tenant_id=? AND chave=?', (tenant_id, 'suspensao_motivo'))
        if motivo:
            db.execute('INSERT INTO tenant_config(tenant_id,chave,valor) VALUES (?,?,?)',
                       (tenant_id, 'suspensao_motivo', str(motivo).strip()[:200]))


# -- suporte -------------------------------------------------------------------
def _conv(r):
    return {'id': r['id'], 'tenant_id': r['tenant_id'], 'assunto': r['assunto'], 'categoria': r['categoria'],
            'status': r['status'], 'criada_por': r['criada_por_nome'], 'criada_em': r['criada_em'],
            'atualizada_em': r['atualizada_em'], 'nao_lida_plataforma': bool(r['nao_lida_plataforma']),
            'nao_lida_oficina': bool(r['nao_lida_oficina'])}


def abrir_conversa(tenant_id, user, assunto, categoria, texto):
    assunto, texto = _texto(assunto, 'Assunto', 120), _texto(texto, 'Mensagem', MAX_TEXTO)
    if categoria not in CATEGORIAS:
        raise ValueError('Escolha a categoria: dúvida ou reclamação.')
    agora = _agora()
    with _connect() as db:
        cid = db.execute('INSERT INTO suporte_conversas(tenant_id,assunto,categoria,criada_por_id,criada_por_nome,'
                         'criada_em,atualizada_em) VALUES (?,?,?,?,?,?,?)',
                         (tenant_id, assunto, categoria, user['id'], user['name'], agora, agora)).lastrowid
        db.execute('INSERT INTO suporte_mensagens(conversa_id,autor_tipo,autor_id,autor_nome,texto,criada_em) '
                   "VALUES (?,'oficina',?,?,?,?)", (cid, user['id'], user['name'], texto, agora))
        return {'id': cid}


def enviar_mensagem(conversa_id, autor_tipo, user, texto, tenant_id=None):
    """``tenant_id`` obriga a conversa a ser da oficina (quando a autora é a oficina)."""
    texto = _texto(texto, 'Mensagem', MAX_TEXTO)
    agora = _agora()
    with _connect() as db:
        c = db.execute('SELECT * FROM suporte_conversas WHERE id=?', (conversa_id,)).fetchone()
        if not c or (tenant_id is not None and c['tenant_id'] != tenant_id):
            raise NaoEncontrado('Conversa não encontrada.')
        if c['status'] != 'aberto':
            raise ValueError('Esta conversa está resolvida. Reabra para responder.')
        db.execute('INSERT INTO suporte_mensagens(conversa_id,autor_tipo,autor_id,autor_nome,texto,criada_em) '
                   'VALUES (?,?,?,?,?,?)', (conversa_id, autor_tipo, user['id'], user['name'], texto, agora))
        marca = 'nao_lida_plataforma' if autor_tipo == 'oficina' else 'nao_lida_oficina'
        db.execute(f'UPDATE suporte_conversas SET atualizada_em=?,{marca}=1 WHERE id=?', (agora, conversa_id))
        return {'tenant_id': c['tenant_id'], 'assunto': c['assunto']}


def listar_conversas(tenant_id=None, status=None):
    sql, args = 'SELECT c.*,t.nome oficina,t.slug FROM suporte_conversas c JOIN tenants t ON t.id=c.tenant_id', []
    cond = []
    if tenant_id is not None:
        cond.append('c.tenant_id=?'); args.append(tenant_id)
    if status in ('aberto', 'resolvido'):
        cond.append('c.status=?'); args.append(status)
    if cond:
        sql += ' WHERE ' + ' AND '.join(cond)
    with _connect() as db:
        return [{**_conv(r), 'oficina': r['oficina'], 'slug': r['slug']}
                for r in db.execute(sql + ' ORDER BY c.atualizada_em DESC LIMIT 200', args)]


def ler_conversa(conversa_id, lado, tenant_id=None):
    """Devolve a conversa com mensagens e zera o contador de não lidas do ``lado``."""
    with _connect() as db:
        c = db.execute('SELECT c.*,t.nome oficina,t.slug FROM suporte_conversas c JOIN tenants t ON t.id=c.tenant_id '
                       'WHERE c.id=?', (conversa_id,)).fetchone()
        if not c or (tenant_id is not None and c['tenant_id'] != tenant_id):
            raise NaoEncontrado('Conversa não encontrada.')
        campo = 'nao_lida_plataforma' if lado == 'plataforma' else 'nao_lida_oficina'
        db.execute(f'UPDATE suporte_conversas SET {campo}=0 WHERE id=?', (conversa_id,))
        msgs = [dict(id=m['id'], autor_tipo=m['autor_tipo'], autor=m['autor_nome'], texto=m['texto'],
                     criada_em=m['criada_em'])
                for m in db.execute('SELECT * FROM suporte_mensagens WHERE conversa_id=? ORDER BY id', (conversa_id,))]
        return {**_conv(c), 'oficina': c['oficina'], 'slug': c['slug'], 'mensagens': msgs}


def mudar_status(conversa_id, status):
    if status not in ('aberto', 'resolvido'):
        raise ValueError('Status inválido.')
    with _connect() as db:
        if not db.execute('UPDATE suporte_conversas SET status=?,atualizada_em=? WHERE id=?',
                          (status, _agora(), conversa_id)).rowcount:
            raise NaoEncontrado('Conversa não encontrada.')


def nao_lidas(lado, tenant_id=None):
    campo = 'nao_lida_plataforma' if lado == 'plataforma' else 'nao_lida_oficina'
    sql, args = f"SELECT COUNT(*) n FROM suporte_conversas WHERE {campo}=1", []
    if tenant_id is not None:
        sql += ' AND tenant_id=?'; args.append(tenant_id)
    with _connect() as db:
        return db.execute(sql, args).fetchone()['n']
