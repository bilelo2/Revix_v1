# -*- coding: utf-8 -*-
"""Estoque: itens, notas fiscais de entrada, movimentos e relatórios.

Valores em centavos e quantidades em milésimos (inteiros) no banco; a API fala
em reais/unidades decimais. O saldo é sempre a soma dos movimentos não
excluídos. O mecânico nunca recebe preços nem valores de nota.
"""
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import func, text
from database.models import EstoqueItemModel, EstoqueNotaModel, EstoqueMovimentoModel
from database.services import _iso, _event
from security.access import authorize
from security.store import permissions_for
from tenancy import tenant_session, new_tenant_row
from utils.erros import NaoEncontrado

UNIDADES = ('un', 'L', 'kg', 'm', 'cx', 'par', 'kit')
MOTIVOS_MAX = 300
MAX_CENTAVOS = 100_000_000_00
MAX_MILESIMOS = 1_000_000_000


def _centavos(valor, campo='Valor'):
    try:
        d = Decimal(str(valor))
    except Exception:
        raise ValueError('%s inválido.' % campo) from None
    if not d.is_finite() or d < 0:
        raise ValueError('%s inválido.' % campo)
    c = int((d * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    if c > MAX_CENTAVOS:
        raise ValueError('%s acima do limite.' % campo)
    return c


def _milesimos(valor, campo='Quantidade'):
    try:
        d = Decimal(str(valor))
    except Exception:
        raise ValueError('%s inválida.' % campo) from None
    if not d.is_finite() or d < 0:
        raise ValueError('%s inválida.' % campo)
    m = d * 1000
    if m != m.to_integral_value():
        raise ValueError('%s aceita no máximo 3 casas decimais.' % campo)
    if m > MAX_MILESIMOS:
        raise ValueError('%s acima do limite.' % campo)
    return int(m)


def _reais(c):
    return float(Decimal(c) / 100)


def _qtd(m):
    return float(Decimal(m) / 1000)


def _linha_cents(milesimos, preco_cent):
    return int((Decimal(milesimos) * Decimal(preco_cent) / 1000).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _ve_precos(user):
    return 'estoque.precos' in permissions_for(user['role'])


def _saldos(db, tenant_id):
    rows = (db.query(EstoqueMovimentoModel.item_id, func.sum(EstoqueMovimentoModel.quantidade_milli))
            .filter_by(tenant_id=tenant_id, excluido=0).group_by(EstoqueMovimentoModel.item_id))
    return {item_id: int(total or 0) for item_id, total in rows}


def _saldo(db, tenant_id, item_id):
    return _saldos(db, tenant_id).get(item_id, 0)


def _item_dict(it, saldo, precos):
    out = {'id': it.id, 'codigo': it.codigo, 'nome': it.nome, 'unidade': it.unidade,
           'minimo': _qtd(it.minimo_milli), 'ativo': bool(it.ativo), 'saldo': _qtd(saldo)}
    if precos:
        out['preco_compra'] = _reais(it.preco_compra_cent)
        out['preco_venda'] = _reais(it.preco_venda_cent)
    return out


def _item(db, tenant_id, item_id):
    it = db.query(EstoqueItemModel).filter_by(tenant_id=tenant_id, id=item_id).first()
    if not it:
        raise NaoEncontrado('Item não encontrado.')
    return it


def listar_itens(tenant_id, token=None):
    user = authorize('estoque.read', token, tenant_id)
    precos = _ve_precos(user)
    with tenant_session(tenant_id) as db:
        saldos = _saldos(db, tenant_id)
        q = db.query(EstoqueItemModel).filter_by(tenant_id=tenant_id)
        if not precos:
            q = q.filter_by(ativo=1)
        return [_item_dict(i, saldos.get(i.id, 0), precos) for i in q.order_by(EstoqueItemModel.nome)]


def _validar_item(dados):
    codigo = str(dados.get('codigo') or '').strip()
    nome = str(dados.get('nome') or '').strip()
    if not codigo or not nome:
        raise ValueError('Informe código e nome do item.')
    unidade = str(dados.get('unidade') or 'un')
    if unidade not in UNIDADES:
        raise ValueError('Unidade inválida.')
    return (codigo[:40], nome[:200], unidade,
            _centavos(dados.get('preco_compra', 0), 'Preço de compra'),
            _centavos(dados.get('preco_venda', 0), 'Preço de venda'),
            _milesimos(dados.get('minimo', 0), 'Estoque mínimo'))


def salvar_item(tenant_id, dados, item_id=None, token=None):
    user = authorize('estoque.precos', token, tenant_id)
    codigo, nome, unidade, pc, pv, minimo = _validar_item(dados)
    with tenant_session(tenant_id) as db:
        db.execute(text('BEGIN IMMEDIATE'))
        igual = db.query(EstoqueItemModel).filter_by(tenant_id=tenant_id, codigo=codigo).first()
        if igual and igual.id != item_id:
            raise ValueError('Já existe um item com este código.')
        if item_id is None:
            it = new_tenant_row(EstoqueItemModel, codigo=codigo, nome=nome, unidade=unidade,
                                preco_compra_cent=pc, preco_venda_cent=pv, minimo_milli=minimo, ativo=1)
            db.add(it)
            db.flush()
            acao = 'estoque_item_criado'
        else:
            it = _item(db, tenant_id, item_id)
            it.codigo, it.nome, it.unidade = codigo, nome, unidade
            it.preco_compra_cent, it.preco_venda_cent, it.minimo_milli = pc, pv, minimo
            if 'ativo' in dados:
                it.ativo = 1 if dados['ativo'] else 0
            acao = 'estoque_item_alterado'
        _event(db, user, acao, it.id)
        db.commit()
        return _item_dict(it, _saldo(db, tenant_id, it.id), True)


def _nota_dict(n, itens=None):
    out = {'id': n.id, 'fornecedor': n.fornecedor, 'numero': n.numero, 'serie': n.serie,
           'data_emissao': n.data_emissao, 'data_entrada': n.data_entrada,
           'valor_total': _reais(n.valor_total_cent), 'observacao': n.observacao or ''}
    if itens is not None:
        out['itens'] = itens
    return out


def registrar_nota(tenant_id, dados, token=None):
    user = authorize('estoque.precos', token, tenant_id)
    fornecedor = str(dados.get('fornecedor') or '').strip()[:200]
    numero = str(dados.get('numero') or '').strip()[:40]
    serie = str(dados.get('serie') or '').strip()[:10]
    if not fornecedor or not numero:
        raise ValueError('Informe fornecedor e número da nota.')
    emissao, entrada = _iso(dados.get('data_emissao')), _iso(dados.get('data_entrada'))
    linhas = dados.get('itens') or []
    if not linhas or len(linhas) > 200:
        raise ValueError('A nota precisa de 1 a 200 itens.')
    total = _centavos(dados.get('valor_total'), 'Valor total')
    parsed, soma = [], 0
    for ln in linhas:
        qtd, preco = _milesimos(ln.get('quantidade')), _centavos(ln.get('preco_unitario'), 'Preço unitário')
        if qtd <= 0:
            raise ValueError('A quantidade de cada item deve ser maior que zero.')
        venda = None if ln.get('preco_venda') in (None, '') else _centavos(ln['preco_venda'], 'Preço de venda')
        parsed.append((int(ln['item_id']), qtd, preco, venda))
        soma += _linha_cents(qtd, preco)
    if soma != total:
        raise ValueError('O valor total da nota não confere com a soma dos itens.')
    with tenant_session(tenant_id) as db:
        db.execute(text('BEGIN IMMEDIATE'))
        for outra in db.query(EstoqueNotaModel).filter_by(tenant_id=tenant_id, numero=numero, serie=serie, excluida=0):
            if outra.fornecedor.casefold() == fornecedor.casefold():
                raise ValueError('Esta nota já foi lançada para o fornecedor.')
        itens = {}
        for item_id, *_ in parsed:
            itens[item_id] = _item(db, tenant_id, item_id)
        nota = new_tenant_row(EstoqueNotaModel, fornecedor=fornecedor, numero=numero, serie=serie,
                              data_emissao=emissao, data_entrada=entrada, valor_total_cent=total,
                              observacao=str(dados.get('observacao') or '')[:2000], excluida=0,
                              criada_por=user['id'])
        db.add(nota)
        db.flush()
        for item_id, qtd, preco, venda in parsed:
            db.add(new_tenant_row(EstoqueMovimentoModel, item_id=item_id, tipo='ENTRADA', quantidade_milli=qtd,
                                  preco_cent=preco, data=entrada, nota_id=nota.id,
                                  motivo='Nota fiscal %s' % numero, os_numero='', usuario_id=user['id'], excluido=0))
            itens[item_id].preco_compra_cent = preco
            if venda is not None:
                itens[item_id].preco_venda_cent = venda
        _event(db, user, 'estoque_nota_lancada', nota.id)
        db.commit()
        return _nota_dict(nota)


def listar_notas(tenant_id, token=None, de=None, ate=None, fornecedor=None):
    authorize('estoque.precos', token, tenant_id)
    with tenant_session(tenant_id) as db:
        q = db.query(EstoqueNotaModel).filter_by(tenant_id=tenant_id, excluida=0)
        if de:
            q = q.filter(EstoqueNotaModel.data_entrada >= _iso(de))
        if ate:
            q = q.filter(EstoqueNotaModel.data_entrada <= _iso(ate))
        notas = q.order_by(EstoqueNotaModel.id.desc()).all()
        if fornecedor:
            termo = fornecedor.casefold()
            notas = [n for n in notas if termo in n.fornecedor.casefold()]
        return [_nota_dict(n) for n in notas]


def excluir_nota(tenant_id, nota_id, token=None):
    user = authorize('estoque.precos', token, tenant_id)
    with tenant_session(tenant_id) as db:
        db.execute(text('BEGIN IMMEDIATE'))
        nota = db.query(EstoqueNotaModel).filter_by(tenant_id=tenant_id, id=nota_id, excluida=0).first()
        if not nota:
            raise NaoEncontrado('Nota não encontrada.')
        movs = db.query(EstoqueMovimentoModel).filter_by(tenant_id=tenant_id, nota_id=nota.id, excluido=0).all()
        saldos = _saldos(db, tenant_id)
        for m in movs:
            saldos[m.item_id] = saldos.get(m.item_id, 0) - m.quantidade_milli
        if any(s < 0 for s in saldos.values()):
            raise ValueError('Há saídas que dependem desta nota. Ajuste o estoque antes de excluí-la.')
        nota.excluida = 1
        for m in movs:
            m.excluido = 1
        _event(db, user, 'estoque_nota_excluida', nota.id)
        db.commit()
    return True


def movimentar(tenant_id, dados, token=None):
    user = authorize('estoque.move', token, tenant_id)
    tipo = dados.get('tipo')
    if tipo not in ('SAIDA', 'AJUSTE'):
        raise ValueError('Tipo de movimento inválido.')
    motivo = str(dados.get('motivo') or '').strip()[:MOTIVOS_MAX]
    if not motivo:
        raise ValueError('Informe o motivo.')
    qtd = _milesimos(dados.get('quantidade'))
    if tipo == 'SAIDA' and qtd <= 0:
        raise ValueError('A quantidade deve ser maior que zero.')
    data = _iso(dados.get('data')) if dados.get('data') else None
    with tenant_session(tenant_id) as db:
        db.execute(text('BEGIN IMMEDIATE'))
        it = _item(db, tenant_id, int(dados['item_id']))
        if not it.ativo:
            raise ValueError('Item inativo.')
        saldo = _saldo(db, tenant_id, it.id)
        if tipo == 'SAIDA':
            if qtd > saldo:
                raise ValueError('Saldo insuficiente em estoque.')
            delta = -qtd
        else:
            delta = qtd - saldo
            if delta == 0:
                raise ValueError('A contagem é igual ao saldo atual.')
        from datetime import date
        db.add(new_tenant_row(EstoqueMovimentoModel, item_id=it.id, tipo=tipo, quantidade_milli=delta,
                              preco_cent=it.preco_compra_cent, data=data or date.today().isoformat(),
                              nota_id=None, motivo=motivo, os_numero=str(dados.get('os_numero') or '')[:20],
                              usuario_id=user['id'], excluido=0))
        _event(db, user, 'estoque_movimento', it.id)
        db.commit()
        return {'item_id': it.id, 'saldo': _qtd(saldo + delta)}


def relatorio_posicao(tenant_id, token=None):
    authorize('estoque.precos', token, tenant_id)
    with tenant_session(tenant_id) as db:
        saldos = _saldos(db, tenant_id)
        linhas, tc, tv = [], Decimal(0), Decimal(0)
        for it in db.query(EstoqueItemModel).filter_by(tenant_id=tenant_id, ativo=1).order_by(EstoqueItemModel.nome):
            s = saldos.get(it.id, 0)
            vc, vv = _linha_cents(s, it.preco_compra_cent), _linha_cents(s, it.preco_venda_cent)
            tc, tv = tc + vc, tv + vv
            linhas.append({**_item_dict(it, s, True), 'valor_compra': _reais(vc), 'valor_venda': _reais(vv)})
        return {'itens': linhas, 'total_compra': _reais(tc), 'total_venda': _reais(tv)}


def relatorio_abaixo_minimo(tenant_id, token=None):
    authorize('estoque.precos', token, tenant_id)
    with tenant_session(tenant_id) as db:
        saldos = _saldos(db, tenant_id)
        return [_item_dict(i, saldos.get(i.id, 0), True)
                for i in db.query(EstoqueItemModel).filter_by(tenant_id=tenant_id, ativo=1).order_by(EstoqueItemModel.nome)
                if i.minimo_milli > 0 and saldos.get(i.id, 0) <= i.minimo_milli]


def relatorio_movimentos(tenant_id, token=None, de=None, ate=None, item_id=None):
    authorize('estoque.precos', token, tenant_id)
    with tenant_session(tenant_id) as db:
        q = db.query(EstoqueMovimentoModel, EstoqueItemModel).join(
            EstoqueItemModel, EstoqueItemModel.id == EstoqueMovimentoModel.item_id).filter(
            EstoqueMovimentoModel.tenant_id == tenant_id, EstoqueMovimentoModel.excluido == 0)
        if de:
            q = q.filter(EstoqueMovimentoModel.data >= _iso(de))
        if ate:
            q = q.filter(EstoqueMovimentoModel.data <= _iso(ate))
        if item_id:
            q = q.filter(EstoqueMovimentoModel.item_id == int(item_id))
        return [{'id': m.id, 'data': m.data, 'tipo': m.tipo, 'item_id': i.id, 'codigo': i.codigo, 'nome': i.nome,
                 'quantidade': _qtd(m.quantidade_milli), 'preco_unitario': _reais(m.preco_cent),
                 'motivo': m.motivo, 'os_numero': m.os_numero or '', 'nota_id': m.nota_id}
                for m, i in q.order_by(EstoqueMovimentoModel.id.desc())]


def relatorio_notas(tenant_id, token=None, de=None, ate=None, fornecedor=None):
    notas = listar_notas(tenant_id, token, de, ate, fornecedor)
    return {'notas': notas, 'total': float(sum((Decimal(str(n['valor_total'])) for n in notas), Decimal(0)))}
