# -*- coding: utf-8 -*-
"""Serviços de domínio. Toda função exige ``tenant_id`` posicional: não há
tenant implícito nem fallback. Consultas ORM rodam dentro de tenant_session(),
que aplica with_loader_criteria fail-closed.
"""
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from sqlalchemy import text
from database.models import (SessionLocal, OrdemServicoModel, LivroCaixaModel,
                             RecebimentoModel, EventoModel, SequenciaModel,
                             ChecklistModel)
from tenancy import tenant_session, new_tenant_row
from config import ISS_ALIQUOTA, AUTH_DB_PATH, IMG_DIR
from security.access import authorize
from security.store import Store, permissions_for
from modules.os_helpers import normalize_status
from database import notificacoes
from utils.formatters import cents, decimal_value
from utils.erros import NaoEncontrado
import re
import fotos_store

STATUSES = {'ORÇAMENTO','APROVADO','EM EXECUÇÃO','AGUARDANDO PEÇA','PRONTO','FINALIZADA'}
CATEGORIES = {
    'ENTRADA': ['Serviço Avulso','Venda de Peça Balcão','Rendimento / Aporte','Outras Entradas'],
    'SAÍDA': ['Peças / Insumos','Ferramentas / Equipamentos','Impostos/Tributos','Água / Luz / Internet','Aluguel','Salários / Comissões','Outros Custos'],
}


# Fase 3: ISO é o formato de persistência/API. dd/mm/aaaa continua aceito na
# entrada por compatibilidade com clientes antigos, mas nunca é gravado.
_DATE_FORMATS = ('%Y-%m-%d', '%d/%m/%Y')


def _date(value):
    texto = str(value or '').strip()
    for formato in _DATE_FORMATS:
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    raise ValueError('Data inválida. Use aaaa-mm-dd (dd/mm/aaaa ainda é aceito).')


def _iso(value):
    return _date(value).isoformat()


def _event(db, user, action, target):
    db.add(new_tenant_row(EventoModel, usuario_id=user['id'], acao=action, alvo=str(target)))


MAX_ITENS = 200
PLACA_ANTIGA = re.compile(r'^[A-Z]{3}[0-9]{4}$')
PLACA_MERCOSUL = re.compile(r'^[A-Z]{3}[0-9][A-Z][0-9]{2}$')


def normalizar_placa(valor):
    """Maiúsculas, sem traço/espaço; vazio é aceito; formato inválido é 422."""
    placa = re.sub(r'[\s-]', '', str(valor or '')).upper()
    if placa and not (PLACA_ANTIGA.match(placa) or PLACA_MERCOSUL.match(placa)):
        raise ValueError('Placa inválida. Use ABC1234 ou ABC1D23.')
    return placa


def publico_foto(path):
    """Identificador relativo a IMG_DIR (<tenant>/<arquivo>); nunca caminho de disco."""
    p = Path(str(path))
    try:
        return p.resolve().relative_to(Path(IMG_DIR).resolve()).as_posix()
    except (ValueError, OSError):
        return p.name


def registrar_evento(tenant_id, user, acao, alvo):
    """Registra evento de auditoria do tenant (tabela bg_eventos)."""
    with tenant_session(tenant_id) as db:
        _event(db, user, acao, alvo)
        db.commit()


def _items(items):
    if not isinstance(items, list):
        raise ValueError('Os itens precisam ser uma lista.')
    if len(items) > MAX_ITENS:
        raise ValueError('Cada lista de itens aceita no máximo %d itens.' % MAX_ITENS)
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


def _dict(obj, tenant_id=None):
    value = obj.to_dict()
    # fotos_json é legado/somente leitura: a tabela fotos é a autoridade
    # quando existem anexos registrados para esta OS.
    if tenant_id is not None:
        autoridade = fotos_store.listar_paths(tenant_id, value['numero'])
        if autoridade:
            value['fotos'] = [publico_foto(a) for a in autoridade]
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


def _load(db, tenant_id, numero, user):
    obj = db.query(OrdemServicoModel).filter_by(tenant_id=tenant_id, numero=str(numero), excluida=0).first()
    if not obj:
        raise NaoEncontrado('OS não encontrada.')
    return obj


def _somente_consulta(user, obj):
    """O mecânico vê toda OS, mas não altera as finalizadas."""
    if user['role'] == 'mecanico' and normalize_status(obj.status) == 'FINALIZADA':
        raise PermissionError('OS finalizada: somente consulta.')


def listar_ordens_servico(tenant_id, token=None):
    user = authorize('os.read', token, tenant_id)
    with tenant_session(tenant_id) as db:
        query = db.query(OrdemServicoModel).filter_by(tenant_id=tenant_id, excluida=0)
        rows = [_dict(obj, tenant_id) for obj in query.order_by(OrdemServicoModel.id.desc()).all()]
        if user['role'] == 'mecanico':
            visible = {'numero','data','status','cliente_nome','fotos','veic_marca','veic_modelo','veic_placa','veic_cor','veic_km','defeito','diagnostico','versao','responsavel_id'}
            rows = [{k:v for k,v in row.items() if k in visible} for row in rows]
        return rows


def obter_os(tenant_id, numero, token=None):
    user = authorize('os.read', token, tenant_id)
    if user['role'] == 'mecanico':
        raise PermissionError('Use a consulta técnica da OS.')
    with tenant_session(tenant_id) as db:
        return _dict(_load(db, tenant_id, numero, user), tenant_id)


# Contrato técnico do app do mecânico: nunca inclui valores, descontos,
# recebimentos, documento do cliente nem qualquer outro dado financeiro.
CAMPOS_TECNICOS = ('numero', 'versao', 'status', 'data', 'responsavel_id',
                   'cliente_nome', 'veic_marca', 'veic_modelo', 'veic_placa',
                   'veic_cor', 'veic_km', 'defeito', 'diagnostico', 'fotos')


def dados_tecnicos(tenant_id, numero, token=None):
    """Leitura técnica do mecânico: qualquer OS, sem dados financeiros."""
    user = authorize('os.read', token, tenant_id)
    if user['role'] != 'mecanico':
        raise PermissionError('Leitura técnica restrita ao mecânico.')
    with tenant_session(tenant_id) as db:
        registro = _dict(_load(db, tenant_id, numero, user), tenant_id)
        return {chave: registro.get(chave) for chave in CAMPOS_TECNICOS}


def verificar_os_para_anexo(tenant_id, numero, token=None):
    """Valida tenant/acesso antes de gravar anexos, sem expor a OS."""
    user = authorize('os.read', token, tenant_id)
    with tenant_session(tenant_id) as db:
        _somente_consulta(user, _load(db, tenant_id, numero, user))
    return True


def remover_foto(tenant_id, numero, arquivo, token=None):
    """Desvincula a foto da OS e do checklist; o arquivo fica no disco."""
    user = authorize('os.read', token, tenant_id)
    if not ({'os.write', 'os.work'} & permissions_for(user['role'])):
        raise PermissionError('Seu perfil não pode remover fotos.')
    with tenant_session(tenant_id) as db:
        db.execute(text('BEGIN IMMEDIATE'))
        obj = _load(db, tenant_id, numero, user)
        _somente_consulta(user, obj)
        atuais = _dict(obj, tenant_id).get('fotos') or []
        alvo = next((f for f in atuais if str(f).replace('\\', '/').split('/')[-1] == arquivo), None)
        if alvo is None:
            raise NaoEncontrado('Foto não encontrada.')
        restantes = [f for f in atuais if f != alvo]
        # Sem isto a lista legada reapareceria quando a tabela fotos esvaziasse.
        obj.fotos_json = json.dumps(restantes)
        row = db.query(ChecklistModel).filter_by(tenant_id=tenant_id, numero_os=obj.numero).first()
        if row:
            dados = json.loads(row.dados_json)
            usadas = dados.get('fotos') or []
            if any(f['ident'] == alvo for f in usadas):
                dados['fotos'] = [f for f in usadas if f['ident'] != alvo]
                row.dados_json = json.dumps(dados, ensure_ascii=False)
                row.versao += 1
        _event(db, user, 'foto_removida', obj.numero)
        db.commit()
    fotos_store.sincronizar_os(tenant_id, numero, restantes)
    return restantes


def _next(db, tenant_id):
    seq = db.get(SequenciaModel, (tenant_id, 'os'))
    maximum = max([int(n[0]) for n in db.query(OrdemServicoModel.numero)
                   .filter_by(tenant_id=tenant_id).all()
                   if str(n[0]).isdigit()] or [0])
    if not seq:
        seq = SequenciaModel(tenant_id=tenant_id, nome='os', valor=maximum)
        db.add(seq)
    seq.valor = max(seq.valor, maximum) + 1
    return f'{seq.valor:05d}'


def proximo_numero_os(tenant_id, token=None):
    authorize('os.write', token, tenant_id)
    # Preview only; saving allocates the actual number under a write lock.
    with tenant_session(tenant_id) as db:
        maximum = max([int(n[0]) for n in db.query(OrdemServicoModel.numero)
                       .filter_by(tenant_id=tenant_id).all() if str(n[0]).isdigit()] or [0])
        return f"{maximum+1:05d}"


def salvar_ou_atualizar_os(tenant_id, dados, token=None):
    user = authorize('os.write', token, tenant_id)
    with tenant_session(tenant_id) as db:
        db.execute(text('BEGIN IMMEDIATE'))
        existing = bool(dados.get('numero'))
        obj = (_load(db, tenant_id, dados['numero'], user) if existing
               else new_tenant_row(OrdemServicoModel, numero=_next(db, tenant_id), versao=1, excluida=0))
        if existing and dados.get('versao') != obj.versao:
            raise ValueError('Esta OS foi alterada por outro usuário. Reabra a OS antes de editar.')
        status_anterior = normalize_status(obj.status) if existing else ''
        status = normalize_status(dados.get('status'))
        if status not in STATUSES:
            raise ValueError('Status inválido.')
        if status == 'FINALIZADA' or (existing and normalize_status(obj.status) == 'FINALIZADA'):
            authorize('os.close', token, tenant_id)
        if not str(dados.get('cliente_nome', '')).strip():
            raise ValueError('Informe o nome do cliente.')
        parts = _items(dados.get('pecas_lista', []))
        services = _items(dados.get('servicos_lista', []))
        for key in ('cliente_nome','cliente_tel','cliente_cep','cliente_num','cliente_bairro','cliente_rua','cliente_cidade','cliente_uf',
                    'veic_marca','veic_modelo','veic_placa','veic_cor','veic_km','defeito','diagnostico',
                    'previsao','observacoes'):
            setattr(obj, key, str(dados.get(key) or '').strip())
        obj.veic_placa = normalizar_placa(obj.veic_placa)
        obj.data = _iso(dados['data']) if dados.get('data') else datetime.now().strftime('%Y-%m-%d')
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
            paid = sum(r.valor_centavos for r in db.query(RecebimentoModel)
                       .filter_by(tenant_id=tenant_id, numero_os=obj.numero))
            if int(cents(obj.total)*100) < paid:
                raise ValueError('O total não pode ficar abaixo dos recebimentos registrados.')
        photos = dados.get('fotos', [])
        if not isinstance(photos, list) or len(photos) > 40:
            raise ValueError('Lista de fotos inválida.')
        for photo in photos:
            if not fotos_store.permite_path(tenant_id, photo):
                raise ValueError('Foto fora da pasta autorizada desta oficina. Revise os anexos desta OS.')
        # Não se escreve mais em fotos_json: a tabela fotos passa a ser a
        # fonte de autoridade. A sincronização ocorre após o commit da OS.
        if existing:
            obj.versao += 1
        else:
            db.add(obj)
        db.flush()  # id disponível para vincular a expiração dos links
        _event(db, user, 'os_atualizada' if existing else 'os_criada', obj.numero)
        if existing:
            notificacoes.avisar_status(db, user, obj.numero, status_anterior, status)
        else:
            notificacoes.avisar_os_criada(db, user, obj.numero, obj.cliente_nome)
        import portal  # Fase 4
        anterior = status_anterior
        if status == 'FINALIZADA':
            # Marca o instante da transição, não a data de abertura da OS.
            if anterior != 'FINALIZADA' or not obj.finalizada_em:
                obj.finalizada_em = portal.agora_iso()
            expira = portal._expiracao_os(status, obj.finalizada_em)
            sql, params = portal.expirar_os_sql(
                tenant_id, obj.id, expira, forcar=(anterior != 'FINALIZADA'))
            db.execute(text(sql), params)
        elif anterior == 'FINALIZADA' or obj.finalizada_em:
            # Reabertura: zera o instante e a expiração dos links na MESMA
            # transação, para listar_links não mostrar 'expirado' sem acesso.
            obj.finalizada_em = ''
            sql, params = portal.limpar_expiracao_os_sql(tenant_id, obj.id)
            db.execute(text(sql), params)
        db.commit()
        fotos_store.sincronizar_os(tenant_id, obj.numero, photos)
        db.refresh(obj)
        return _dict(obj, tenant_id)


def deletar_ordem_servico(tenant_id, numero_os, token=None):
    user = authorize('os.delete', token, tenant_id)
    with tenant_session(tenant_id) as db:
        db.execute(text('BEGIN IMMEDIATE'))
        obj = _load(db, tenant_id, numero_os, user)
        if db.query(RecebimentoModel).filter_by(tenant_id=tenant_id, numero_os=obj.numero).first():
            raise ValueError('OS com recebimentos não pode ser excluída.')
        # Logical deletion preserves the record, its numbering, and the audit trail.
        obj.excluida = 1
        obj.versao += 1
        _event(db, user, 'os_excluida', obj.numero)
        # Fase 4: revoga na mesma transação todo link desta OS. Link nenhum
        # permanece válido após a exclusão, mesmo para a oficina correta.
        import portal
        sql, params = portal.revogar_os_sql(tenant_id, obj.id)
        db.execute(text(sql), params)
        db.commit()
        fotos_store.sincronizar_os(tenant_id, obj.numero, [])
        return True


def listar_mecanicos(tenant_id, token=None):
    authorize('os.assign', token, tenant_id)
    store = Store(AUTH_DB_PATH)
    with store.connect() as db:
        return [dict(r) for r in db.execute(
            "SELECT id,name FROM users WHERE tenant_id=? AND is_platform=0 AND active=1 "
            "AND role='mecanico' ORDER BY name", (tenant_id,))]


def atribuir_os(tenant_id, numero, responsavel_id, versao, token=None):
    user = authorize('os.assign', token, tenant_id)
    ids = {m['id'] for m in listar_mecanicos(tenant_id, token)}
    if responsavel_id is not None and responsavel_id not in ids:
        raise ValueError('Escolha um mecânico ativo.')
    with tenant_session(tenant_id) as db:
        db.execute(text('BEGIN IMMEDIATE'))
        obj = _load(db, tenant_id, numero, user)
        if obj.versao != versao:
            raise ValueError('A OS mudou. Atualize a tela.')
        obj.responsavel_id = responsavel_id
        obj.versao += 1
        _event(db, user, 'os_atribuida', obj.numero)
        db.commit()


def atualizar_trabalho(tenant_id, numero, diagnostico, status, versao, token=None):
    user = authorize('os.work', token, tenant_id)
    with tenant_session(tenant_id) as db:
        db.execute(text('BEGIN IMMEDIATE'))
        obj = _load(db, tenant_id, numero, user)
        atual = normalize_status(obj.status)
        if atual == 'FINALIZADA':
            raise ValueError('Esta OS não está liberada para atualização técnica.')
        # Em orçamento grava só o diagnóstico: aprovar não é papel do mecânico.
        if atual == 'ORÇAMENTO':
            status = atual
        elif status not in {'EM EXECUÇÃO','AGUARDANDO PEÇA','PRONTO'}:
            raise ValueError('Status técnico inválido.')
        if obj.versao != versao:
            raise ValueError('A OS mudou. Atualize a tela.')
        obj.diagnostico = str(diagnostico)[:20000]
        notificacoes.avisar_status(db, user, obj.numero, atual, status)
        obj.status = status
        obj.versao += 1
        _event(db, user, 'trabalho_atualizado', obj.numero)
        db.commit()


def listar_livro_caixa(tenant_id, token=None):
    authorize('finance.read', token, tenant_id)
    with tenant_session(tenant_id) as db:
        return [m.to_dict() for m in db.query(LivroCaixaModel)
                .filter_by(tenant_id=tenant_id, excluida=0).order_by(LivroCaixaModel.id.desc())]


def excluir_lancamento_caixa(tenant_id, lancamento_id, token=None):
    """Exclusão lógica: some das listas e somas; o evento fica na auditoria."""
    user = authorize('finance.write', token, tenant_id)
    with tenant_session(tenant_id) as db:
        db.execute(text('BEGIN IMMEDIATE'))
        obj = db.query(LivroCaixaModel).filter_by(
            tenant_id=tenant_id, id=lancamento_id, excluida=0).first()
        if not obj:
            raise NaoEncontrado('Lançamento não encontrado.')
        obj.excluida = 1
        _event(db, user, 'caixa_excluido', obj.id)
        db.commit()
    return True


def adicionar_lancamento_caixa(tenant_id, tipo, categoria, descricao, valor, data_str, token=None):
    user = authorize('finance.write', token, tenant_id)
    data_iso = _iso(data_str)
    amount = cents(valor)
    if amount <= 0 or amount > 100000000 or categoria not in CATEGORIES.get(tipo, []):
        raise ValueError('Confira o tipo, a categoria e o valor positivo do lançamento.')
    with tenant_session(tenant_id) as db:
        obj = new_tenant_row(LivroCaixaModel, data=data_iso, tipo=tipo, categoria=categoria,
                             descricao=str(descricao)[:2000], valor=float(amount))
        db.add(obj)
        db.flush()
        _event(db, user, 'caixa_registrado', obj.id)
        db.commit()
        return obj.to_dict()


def registrar_recebimento(tenant_id, numero, valor, data_str, metodo, chave, token=None):
    user = authorize('finance.write', token, tenant_id)
    data_iso = _iso(data_str)
    amount = int(cents(valor)*100)
    if amount <= 0 or metodo not in {'PIX','Dinheiro','Cartão','Transferência'} or not chave or len(chave)>64:
        raise ValueError('Confira os dados do recebimento.')
    with tenant_session(tenant_id) as db:
        db.execute(text('BEGIN IMMEDIATE'))
        repeated = db.query(RecebimentoModel).filter_by(tenant_id=tenant_id, chave=chave).first()
        if repeated:
            if (repeated.numero_os, repeated.valor_centavos, repeated.data, repeated.metodo) != (str(numero), amount, data_iso, metodo):
                raise ValueError('Esta operação já foi utilizada com outros dados.')
            return repeated.id
        obj = _load(db, tenant_id, numero, user)
        if normalize_status(obj.status) == 'ORÇAMENTO':
            raise ValueError('A OS precisa ser aprovada antes de receber pagamentos.')
        current = sum(r.valor_centavos for r in db.query(RecebimentoModel)
                      .filter_by(tenant_id=tenant_id, numero_os=obj.numero))
        if current + amount > int(cents(_dict(obj)['total'])*100):
            raise ValueError('O recebimento ultrapassa o saldo da OS.')
        receipt = new_tenant_row(RecebimentoModel, numero_os=obj.numero, valor_centavos=amount,
                                 data=data_iso, metodo=metodo, chave=chave)
        db.add(receipt)
        _event(db, user, 'recebimento_os', obj.numero)
        db.commit()
        return receipt.id


def listar_recebimentos(tenant_id, token=None):
    authorize('finance.read', token, tenant_id)
    with tenant_session(tenant_id) as db:
        return [{'id':r.id,'numero_os':r.numero_os,'valor':r.valor_centavos/100,'data':r.data,'metodo':r.metodo}
                for r in db.query(RecebimentoModel).filter_by(tenant_id=tenant_id)
                .order_by(RecebimentoModel.id.desc())]


def calcular_totais_financeiros(tenant_id, token=None):
    authorize('finance.read', token, tenant_id)
    orders = listar_ordens_servico(tenant_id, token)
    movements = listar_livro_caixa(tenant_id, token)
    receipts = listar_recebimentos(tenant_id, token)
    closed = [o for o in orders if normalize_status(o['status']) == 'FINALIZADA']
    # Valores líquidos: o desconto da OS é rateado entre serviços e peças, de
    # modo que peças + serviços == total da OS.
    parts = Decimal(0)
    services = Decimal(0)
    for o in closed:
        bruto_s = cents(o['valor_servicos'])
        subtotal = cents(o['valor_pecas']) + bruto_s
        desc = cents(o.get('desconto_aplicado') or 0)
        desc_s = cents(desc * bruto_s / subtotal) if subtotal > 0 else Decimal(0)
        services += bruto_s - desc_s
        parts += cents(o['total']) - (bruto_s - desc_s)
    incoming = sum((cents(m['valor']) for m in movements if m['tipo']=='ENTRADA'), Decimal(0))
    costs = sum((cents(m['valor']) for m in movements if m['tipo']=='SAÍDA' and m['categoria']!='Impostos/Tributos'), Decimal(0))
    taxes = sum((cents(m['valor']) for m in movements if m['tipo']=='SAÍDA' and m['categoria']=='Impostos/Tributos'), Decimal(0))
    paid = sum((cents(r['valor']) for r in receipts), Decimal(0))
    approved = [o for o in orders if o['status'] != 'ORÇAMENTO']
    paid_by_os = {o['numero']:sum((cents(r['valor']) for r in receipts if r['numero_os']==o['numero']),Decimal(0)) for o in orders}
    pending = sum((max(Decimal(0),cents(o['total'])-paid_by_os[o['numero']]) for o in approved),Decimal(0))
    values = {'faturamento_os':parts+services,'faturamento_pecas':parts,'faturamento_servicos':services,
        'outras_entradas':incoming,'custos':costs,'tributos':taxes,'iss_automatico':cents(services*Decimal(str(ISS_ALIQUOTA))),
        'recebido_os':paid,'saldo_caixa':paid+incoming-costs-taxes,'a_receber':pending}
    return {k:float(v) for k,v in values.items()}, closed


def listar_eventos(tenant_id, token=None):
    authorize('backup', token, tenant_id)
    with Store(AUTH_DB_PATH).connect() as adb:
        nomes = {r['id']: r['name'] for r in adb.execute(
            'SELECT id,name FROM users WHERE tenant_id=?', (tenant_id,))}
    with tenant_session(tenant_id) as db:
        return [{'data_utc':(e.data.replace(tzinfo=timezone.utc).isoformat(timespec='seconds')
                             if e.data else None),
                 'usuario_id':e.usuario_id, 'usuario_nome':nomes.get(e.usuario_id),
                 'acao':e.acao, 'alvo':e.alvo}
                for e in db.query(EventoModel).filter_by(tenant_id=tenant_id)
                .order_by(EventoModel.id.desc()).limit(200)]


class ConflitoChecklist(ValueError):
    """Outra pessoa gravou o checklist depois da leitura."""


_CAMPOS_CABECALHO = ('numero', 'status', 'data', 'cliente_nome', 'cliente_tel', 'veic_marca',
                     'veic_modelo', 'veic_placa', 'veic_cor', 'veic_km', 'defeito', 'fotos',
                     'responsavel_id')


def obter_checklist(tenant_id, numero, token=None):
    """Cabeçalho da OS (sem valores) + checklist salvo (versão 0 se não existir)."""
    user = authorize('os.read', token, tenant_id)
    with tenant_session(tenant_id) as db:
        os_ = _dict(_load(db, tenant_id, numero, user), tenant_id)
        row = db.query(ChecklistModel).filter_by(tenant_id=tenant_id, numero_os=os_['numero']).first()
        return {'os': {k: os_.get(k) for k in _CAMPOS_CABECALHO},
                'versao': row.versao if row else 0,
                'atualizado_em': row.atualizado_em if row else None,
                'dados': json.loads(row.dados_json) if row else {}}


def salvar_checklist(tenant_id, numero, dados, versao, token=None):
    user = authorize('os.read', token, tenant_id)
    if not ({'os.write', 'os.work'} & permissions_for(user['role'])):
        raise PermissionError('Seu perfil pode apenas consultar o checklist.')
    with tenant_session(tenant_id) as db:
        db.execute(text('BEGIN IMMEDIATE'))
        obj = _load(db, tenant_id, numero, user)
        _somente_consulta(user, obj)
        os_ = _dict(obj, tenant_id)
        anexadas = set(os_.get('fotos') or [])
        for foto in dados.get('fotos', []):
            if foto['ident'] not in anexadas:
                raise ValueError('Foto não anexada a esta OS.')
        row = db.query(ChecklistModel).filter_by(tenant_id=tenant_id, numero_os=os_['numero']).first()
        if (row.versao if row else 0) != versao:
            raise ConflitoChecklist('O checklist foi alterado por outra pessoa. Recarregue antes de salvar.')
        if row is None:
            row = new_tenant_row(ChecklistModel, numero_os=os_['numero'], versao=0)
            db.add(row)
        row.versao = versao + 1
        row.atualizado_em = datetime.now(timezone.utc).isoformat()
        row.atualizado_por = user['id']
        row.dados_json = json.dumps(dados, ensure_ascii=False)
        _event(db, user, 'checklist_salvo', os_['numero'])
        db.commit()
        return {'versao': row.versao, 'atualizado_em': row.atualizado_em, 'dados': dados}
