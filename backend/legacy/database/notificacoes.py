# -*- coding: utf-8 -*-
"""Central de avisos: O.S. criada, status alterado e contas a vencer.

O aviso é gravado junto com a operação que o gerou. Cada aviso carrega a
permissão necessária para vê-lo; ninguém vê o que ele mesmo causou. Avisos de
vencimento nascem na primeira consulta do dia, uma vez por conta e por fase.
"""
from datetime import date, timezone
from sqlalchemy.exc import IntegrityError
from database.models import NotificacaoModel, NotificacaoLeituraModel
from security.access import authorize
from security.store import permissions_for
from tenancy import tenant_session, new_tenant_row

LIMITE = 100
DIAS_ANTECEDENCIA = 3
DIAS_ATRASO_MAX = 30


def _bonito(status):
    return str(status or '').strip().capitalize()


def _autor(user):
    return str(user.get('name') or user.get('username') or 'usuário')[:60]


def avisar(db, user, tipo, titulo, texto='', os_numero='', permissao='os.read', chave=None):
    """Grava um aviso na sessão ``db`` (quem chama faz o commit)."""
    db.add(new_tenant_row(
        NotificacaoModel, tipo=tipo, titulo=titulo[:200], texto=texto[:400], os_numero=str(os_numero or ''),
        permissao=permissao, autor_id=(user or {}).get('id') or 0, chave=chave))


def avisar_os_criada(db, user, os_numero, cliente):
    avisar(db, user, 'os_criada', f'Nova O.S. {os_numero}',
           f'{cliente} · cadastrada por {_autor(user)}', os_numero)


def avisar_status(db, user, os_numero, anterior, novo):
    if anterior == novo:
        return
    avisar(db, user, 'os_status', f'O.S. {os_numero}: {_bonito(anterior)} → {_bonito(novo)}',
           f'Alterado por {_autor(user)}', os_numero)


def _gerar_vencimentos(tenant_id, hoje=None):
    import agenda_financeira as agenda
    hoje = hoje or date.today()
    for c in agenda.list_contas(tenant_id, hoje):
        if c['situacao'] == 'PAGO':
            continue
        dias = c['dias_para_vencer']
        if dias < -DIAS_ATRASO_MAX or dias > DIAS_ANTECEDENCIA:
            continue
        fase, titulo = (('atraso', f"Conta vencida: {c['descricao']}") if dias < 0 else
                        ('hoje', f"Conta vence hoje: {c['descricao']}") if dias == 0 else
                        ('3d', f"Conta vence em {dias} dia{'s' if dias > 1 else ''}: {c['descricao']}"))
        chave = f"venc:{c['id']}:{c['vencimento']}:{fase}"
        with tenant_session(tenant_id) as db:
            if db.query(NotificacaoModel.id).filter_by(tenant_id=tenant_id, chave=chave).first():
                continue
            valor = f"R$ {c['valor']:,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.')
            avisar(db, None, 'vencimento', titulo, f"{valor} · vencimento {c['vencimento'][8:]}/{c['vencimento'][5:7]}",
                   permissao='finance.read', chave=chave)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()


def listar(tenant_id, token=None):
    user = authorize('inicio', token, tenant_id)
    try:
        _gerar_vencimentos(tenant_id)
    except Exception:  # aviso de vencimento nunca derruba a consulta
        pass
    perms = permissions_for(user['role'])
    with tenant_session(tenant_id) as db:
        rows = [n for n in db.query(NotificacaoModel).filter_by(tenant_id=tenant_id)
                .order_by(NotificacaoModel.id.desc()).limit(LIMITE * 3)
                if n.permissao in perms and n.autor_id != user['id']][:LIMITE]
        lidas = {r[0] for r in db.query(NotificacaoLeituraModel.notificacao_id)
                 .filter_by(tenant_id=tenant_id, usuario_id=user['id'])}
        itens = [{'id': n.id, 'tipo': n.tipo, 'titulo': n.titulo, 'texto': n.texto, 'os_numero': n.os_numero,
                  'criada_em': n.criada_em.replace(tzinfo=timezone.utc).isoformat(timespec='seconds') if n.criada_em else None,
                  'lida': n.id in lidas} for n in rows]
    return {'itens': itens, 'nao_lidas': sum(1 for i in itens if not i['lida'])}


def marcar_lida(tenant_id, notificacao_id, token=None):
    user = authorize('inicio', token, tenant_id)
    marcar(tenant_id, user, [notificacao_id])


def marcar_todas(tenant_id, token=None):
    user = authorize('inicio', token, tenant_id)
    ids = [i['id'] for i in listar(tenant_id, token)['itens'] if not i['lida']]
    marcar(tenant_id, user, ids)


def marcar(tenant_id, user, ids):
    perms = permissions_for(user['role'])
    with tenant_session(tenant_id) as db:
        ja = {r[0] for r in db.query(NotificacaoLeituraModel.notificacao_id)
              .filter_by(tenant_id=tenant_id, usuario_id=user['id'])}
        for n in db.query(NotificacaoModel).filter(NotificacaoModel.tenant_id == tenant_id,
                                                   NotificacaoModel.id.in_(ids or [0])):
            if n.id not in ja and n.permissao in perms:
                db.add(new_tenant_row(NotificacaoLeituraModel, notificacao_id=n.id, usuario_id=user['id']))
        db.commit()


def avisar_oficina(tenant_id, tipo, titulo, texto='', permissao='usuarios'):
    """Aviso gerado pela plataforma (sem usuário autor) dentro de uma oficina."""
    with tenant_session(tenant_id) as db:
        avisar(db, None, tipo, titulo, texto, permissao=permissao)
        db.commit()
