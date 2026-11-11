# -*- coding: utf-8 -*-
from datetime import datetime
from decimal import Decimal
from pathlib import Path
import os
from sqlalchemy import text
from database.models import (SessionLocal, OrdemServicoModel, LivroCaixaModel,
                             RecebimentoModel, EventoModel, SequenciaModel)
from config import ISS_ALIQUOTA, IMG_DIR, AUTH_DB_PATH
from security.access import authorize
from security.store import Store
from modules.os_helpers import normalize_status
from utils.formatters import cents, decimal_value

STATUSES = {'ORÇAMENTO','APROVADO','EM EXECUÇÃO','AGUARDANDO PEÇA','PRONTO','FINALIZADA'}
CATEGORIES = {
    'ENTRADA': ['Serviço Avulso','Venda de Peça Balcão','Rendimento / Aporte','Outras Entradas'],
    'SAÍDA': ['Peças / Insumos','Ferramentas / Equipamentos','Impostos/Tributos','Água / Luz / Internet','Aluguel','Salários / Comissões','Outros Custos'],
}


def _date(value):
    try:
        return datetime.strptime(value, '%d/%m/%Y').date()
    except (ValueError, TypeError):
        raise ValueError('Data inválida. Use dia/mês/ano.') from None


def _event(db, user, action, target):
    db.add(EventoModel(usuario_id=user['id'], acao=action, alvo=str(target)))


def _items(items):
    if not isinstance(items, list):
        raise ValueError('Os itens precisam ser uma lista.')
    result = []
    for item in items:
        desc = str(item.get('descricao', item.get('desc', ''))).strip()
        qty = decimal_value(item.get('qtd', 1))
        unit = cents(item.get('valor_unitario', item.get('unit', 0)))
        if not desc or len(desc) > 1000 or qty <= 0 or qty > 100000 or unit < 0 or unit > 100000000:
            raise ValueError('Confira descrição, quantidade e preço dos itens.')
        result.append({'descricao':desc, 'qtd':float(qty), 'valor_unitario':float(unit), 'total':float(cents(qty*unit))})
    return result


def _discount(subtotal, kind, value):
    """Returns discount and payable total using Decimal cents and safe bounds."""
    if kind not in ('valor', 'percentual'):
        raise ValueError('Tipo de desconto inválido.')
    if value is None:
        value = 0
    amount = decimal_value(value)
    if not amount.is_finite() or amount < 0:
        raise ValueError('Desconto inválido.')
    if kind == 'percentual' and amount > 100:
        raise ValueError('O desconto percentual não pode ultrapassar 100%.')
    discount = cents(subtotal * amount / 100) if kind == 'percentual' else cents(amount)
    if discount > subtotal:
        raise ValueError('O desconto não pode ultrapassar o subtotal.')
    return discount, cents(subtotal - discount)


def _dict(obj):
    value = obj.to_dict()
    value['status'] = normalize_status(value['status'])
    for key, amount in [('pecas_lista','valor_pecas'),('servicos_lista','valor_servicos')]:
        value[key] = _items(value[key])
        if not value[key] and cents(value[amount] or 0) > 0:
            value[key] = [{'descricao':'Valor anterior sem detalhamento', 'qtd':1, 'valor_unitario':float(cents(value[amount])), 'total':float(cents(value[amount]))}]
        value[amount] = float(sum((cents(i['total']) for i in value[key]), Decimal(0))) if value[key] else float(cents(value[amount] or 0))
    subtotal = cents(value['valor_pecas']) + cents(value['valor_servicos'])
    discount, net = _discount(subtotal, value.get('desconto_tipo') or 'valor', value.get('desconto_valor') or 0)
    value['subtotal'] = float(subtotal)
    value['desconto_aplicado'] = float(discount)
    value['total'] = float(net)
    return value


def _load(db, numero, user):
    obj = db.query(OrdemServicoModel).filter_by(numero=str(numero), excluida=0).first()
    if not obj or (user['role'] == 'mecanico' and obj.responsavel_id != user['id']):
        raise PermissionError('OS indisponível para seu acesso.')
    return obj


def listar_ordens_servico(token=None):
    user = authorize('os.read', token)
    with SessionLocal() as db:
        query = db.query(OrdemServicoModel).filter_by(excluida=0)
        if user['role'] == 'mecanico':
            query = query.filter_by(responsavel_id=user['id'])
        rows = [_dict(obj) for obj in query.order_by(OrdemServicoModel.id.desc()).all()]
        if user['role'] == 'mecanico':
            visible = {'numero','data','status','veic_marca','veic_modelo','veic_placa','veic_cor','veic_km','defeito','diagnostico','versao','responsavel_id'}
            rows = [{k:v for k,v in row.items() if k in visible} for row in rows]
        return rows


def obter_os(numero, token=None):
    user = authorize('os.read', token)
    if user['role'] == 'mecanico':
        raise PermissionError('Use a consulta técnica das OS atribuídas.')
    with SessionLocal() as db:
        return _dict(_load(db, numero, user))


def _next(db):
    seq = db.get(SequenciaModel, 'os')
    maximum = max([int(n[0]) for n in db.query(OrdemServicoModel.numero).all() if str(n[0]).isdigit()] or [0])
    if not seq:
        seq = SequenciaModel(nome='os', valor=maximum)
        db.add(seq)
    seq.valor = max(seq.valor, maximum) + 1
    return f'{seq.valor:05d}'


def proximo_numero_os(token=None):
    # Preview only; saving allocates the actual number under a write lock.
    authorize('os.write', token)
    with SessionLocal() as db:
        return f"{max([int(n[0]) for n in db.query(OrdemServicoModel.numero).all() if str(n[0]).isdigit()] or [0])+1:05d}"


def salvar_ou_atualizar_os(dados, token=None):
    user = authorize('os.write', token)
    with SessionLocal() as db:
        db.execute(text('SELECT pg_advisory_xact_lock(529101)' if os.getenv('REVIX_DATABASE_BACKEND') == 'postgresql' else 'BEGIN IMMEDIATE'))
        existing = bool(dados.get('numero'))
        obj = _load(db, dados['numero'], user) if existing else OrdemServicoModel(numero=_next(db), versao=1, excluida=0)
        if existing and dados.get('versao') != obj.versao:
            raise ValueError('Esta OS foi alterada por outro usuário. Reabra a OS antes de editar.')
        status = normalize_status(dados.get('status'))
        if status not in STATUSES:
            raise ValueError('Status inválido.')
        if status == 'FINALIZADA' or (existing and normalize_status(obj.status) == 'FINALIZADA'):
            authorize('os.close', token)
        if not str(dados.get('cliente_nome', '')).strip():
            raise ValueError('Informe o nome do cliente.')
        parts = _items(dados.get('pecas_lista', []))
        services = _items(dados.get('servicos_lista', []))
        for key in ('cliente_nome','cliente_tel','cliente_cep','cliente_num','cliente_bairro','cliente_rua','cliente_cidade','cliente_uf',
                    'veic_marca','veic_modelo','veic_placa','veic_cor','veic_km','defeito','diagnostico'):
            setattr(obj, key, str(dados.get(key) or '').strip())
        obj.data = dados.get('data') or datetime.now().strftime('%d/%m/%Y')
        _date(obj.data)
        obj.status = status
        obj.pecas_lista, obj.servicos_lista = parts, services
        obj.valor_pecas = float(sum((cents(i['total']) for i in parts), Decimal(0)))
        obj.valor_servicos = float(sum((cents(i['total']) for i in services), Decimal(0)))
        subtotal = cents(obj.valor_pecas) + cents(obj.valor_servicos)
        kind = dados.get('desconto_tipo', 'valor')
        amount = dados.get('desconto_valor', 0)
        discount, payable = _discount(subtotal, kind, amount)
        obj.desconto_tipo = kind
        obj.desconto_valor = float(decimal_value(amount))
        obj.total = float(payable)
        if existing:
            paid = sum(r.valor_centavos for r in db.query(RecebimentoModel).filter_by(numero_os=obj.numero))
            if int(cents(obj.total)*100) < paid:
                raise ValueError('O total não pode ficar abaixo dos recebimentos registrados.')
        photos = dados.get('fotos', [])
        if not isinstance(photos, list):
            raise ValueError('Lista de fotos inválida.')
        for photo in photos:
            if not Path(photo).resolve().is_relative_to(Path(IMG_DIR).resolve()):
                raise ValueError('Foto fora da pasta autorizada. Revise os anexos desta OS.')
        obj.fotos = photos
        if existing:
            obj.versao += 1
        else:
            db.add(obj)
        _event(db, user, 'os_atualizada' if existing else 'os_criada', obj.numero)
        db.commit()
        db.refresh(obj)
        return _dict(obj)


def deletar_ordem_servico(numero_os, token=None):
    user = authorize('os.delete', token)
    with SessionLocal() as db:
        db.execute(text('BEGIN IMMEDIATE'))
        obj = _load(db, numero_os, user)
        if db.query(RecebimentoModel).filter_by(numero_os=obj.numero).first():
            raise ValueError('OS com recebimentos não pode ser excluída.')
        # Logical deletion preserves the record, its numbering, and the audit trail.
        obj.excluida = 1
        obj.versao += 1
        _event(db, user, 'os_excluida', obj.numero)
        db.commit()
        return True


def listar_mecanicos(token=None):
    authorize('os.assign', token)
    store = Store(AUTH_DB_PATH)
    with store.connect() as db:
        return [dict(r) for r in db.execute("SELECT id,name FROM users WHERE active=1 AND role='mecanico' ORDER BY name")]


def atribuir_os(numero, responsavel_id, versao, token=None):
    user = authorize('os.assign', token)
    ids = {m['id'] for m in listar_mecanicos(token)}
    if responsavel_id is not None and responsavel_id not in ids:
        raise ValueError('Escolha um mecânico ativo.')
    with SessionLocal() as db:
        db.execute(text('BEGIN IMMEDIATE'))
        obj = _load(db, numero, user)
        if obj.versao != versao:
            raise ValueError('A OS mudou. Atualize a tela.')
        obj.responsavel_id = responsavel_id
        obj.versao += 1
        _event(db, user, 'os_atribuida', obj.numero)
        db.commit()


def atualizar_trabalho(numero, diagnostico, status, versao, token=None):
    user = authorize('os.work', token)
    if status not in {'EM EXECUÇÃO','AGUARDANDO PEÇA','PRONTO'}:
        raise ValueError('Status técnico inválido.')
    with SessionLocal() as db:
        db.execute(text('BEGIN IMMEDIATE'))
        obj = _load(db, numero, user)
        if normalize_status(obj.status) in {'ORÇAMENTO','FINALIZADA'}:
            raise ValueError('Esta OS não está liberada para atualização técnica.')
        if obj.versao != versao:
            raise ValueError('A OS mudou. Atualize a tela.')
        obj.diagnostico = str(diagnostico)[:20000]
        obj.status = status
        obj.versao += 1
        _event(db, user, 'trabalho_atualizado', obj.numero)
        db.commit()


def listar_livro_caixa(token=None):
    authorize('finance.read', token)
    with SessionLocal() as db:
        return [m.to_dict() for m in db.query(LivroCaixaModel).order_by(LivroCaixaModel.id.desc())]


def adicionar_lancamento_caixa(tipo, categoria, descricao, valor, data_str, token=None):
    user = authorize('finance.write', token)
    _date(data_str)
    amount = cents(valor)
    if amount <= 0 or amount > 100000000 or categoria not in CATEGORIES.get(tipo, []):
        raise ValueError('Confira o tipo, a categoria e o valor positivo do lançamento.')
    with SessionLocal() as db:
        obj = LivroCaixaModel(data=data_str, tipo=tipo, categoria=categoria, descricao=str(descricao)[:2000], valor=float(amount))
        db.add(obj)
        db.flush()
        _event(db, user, 'caixa_registrado', obj.id)
        db.commit()
        return obj.to_dict()


def registrar_recebimento(numero, valor, data_str, metodo, chave, token=None):
    user = authorize('finance.write', token)
    _date(data_str)
    amount = int(cents(valor)*100)
    if amount <= 0 or metodo not in {'PIX','Dinheiro','Cartão','Transferência'} or not chave or len(chave)>64:
        raise ValueError('Confira os dados do recebimento.')
    with SessionLocal() as db:
        db.execute(text('BEGIN IMMEDIATE'))
        repeated = db.query(RecebimentoModel).filter_by(chave=chave).first()
        if repeated:
            if (repeated.numero_os, repeated.valor_centavos, repeated.data, repeated.metodo) != (str(numero), amount, data_str, metodo):
                raise ValueError('Esta operação já foi utilizada com outros dados.')
            return repeated.id
        obj = _load(db, numero, user)
        if normalize_status(obj.status) == 'ORÇAMENTO':
            raise ValueError('A OS precisa ser aprovada antes de receber pagamentos.')
        current = sum(r.valor_centavos for r in db.query(RecebimentoModel).filter_by(numero_os=obj.numero))
        if current + amount > int(cents(_dict(obj)['total'])*100):
            raise ValueError('O recebimento ultrapassa o saldo da OS.')
        receipt = RecebimentoModel(numero_os=obj.numero, valor_centavos=amount, data=data_str, metodo=metodo, chave=chave)
        db.add(receipt)
        _event(db, user, 'recebimento_os', obj.numero)
        db.commit()
        return receipt.id


def listar_recebimentos(token=None):
    authorize('finance.read', token)
    with SessionLocal() as db:
        return [{'id':r.id,'numero_os':r.numero_os,'valor':r.valor_centavos/100,'data':r.data,'metodo':r.metodo}
                for r in db.query(RecebimentoModel).order_by(RecebimentoModel.id.desc())]


def calcular_totais_financeiros(token=None):
    authorize('finance.read', token)
    orders = listar_ordens_servico(token)
    movements = listar_livro_caixa(token)
    receipts = listar_recebimentos(token)
    closed = [o for o in orders if normalize_status(o['status']) == 'FINALIZADA']
    parts = sum((cents(o['valor_pecas']) for o in closed), Decimal(0))
    services = sum((cents(o['valor_servicos']) for o in closed), Decimal(0))
    incoming = sum((cents(m['valor']) for m in movements if m['tipo']=='ENTRADA'), Decimal(0))
    costs = sum((cents(m['valor']) for m in movements if m['tipo']=='SAÍDA' and m['categoria']!='Impostos/Tributos'), Decimal(0))
    taxes = sum((cents(m['valor']) for m in movements if m['tipo']=='SAÍDA' and m['categoria']=='Impostos/Tributos'), Decimal(0))
    paid = sum((cents(r['valor']) for r in receipts), Decimal(0))
    approved = [o for o in orders if o['status'] != 'ORÇAMENTO']
    paid_by_os = {o['numero']:sum((cents(r['valor']) for r in receipts if r['numero_os']==o['numero']),Decimal(0)) for o in orders}
    pending = sum((max(Decimal(0),cents(o['total'])-paid_by_os[o['numero']]) for o in approved),Decimal(0))
    # ISS estimate is informational only: never subtract it on top of taxes already paid.
    values = {'faturamento_os':parts+services,'faturamento_pecas':parts,'faturamento_servicos':services,
        'outras_entradas':incoming,'custos':costs,'tributos':taxes,'iss_automatico':cents(services*Decimal(str(ISS_ALIQUOTA))),
        'recebido_os':paid,'saldo_caixa':paid+incoming-costs-taxes,'a_receber':pending}
    return {k:float(v) for k,v in values.items()}, closed


def listar_eventos(token=None):
    authorize('backup', token)
    with SessionLocal() as db:
        return [{'data_utc':e.data, 'usuario_id':e.usuario_id, 'acao':e.acao, 'alvo':e.alvo}
                for e in db.query(EventoModel).order_by(EventoModel.id.desc()).limit(200)]
