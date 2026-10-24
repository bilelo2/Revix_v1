"""Pré-cálculo fiscal e rascunho NFS-e sem emissões ou acesso a sistemas fiscais.
Não presume alíquotas oficiais nem substitui cálculo tributário contábil.
"""
from decimal import Decimal, ROUND_HALF_UP
import re

def _money(v):
    return Decimal(str(v)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

def calcular_impostos(data):
    base_s=_money(data['base_servicos']); base_p=_money(data['base_pecas'])
    as_ = Decimal(str(data['aliquota_servicos'])); ap=Decimal(str(data['aliquota_pecas']))
    if min(base_s,base_p,as_,ap)<0 or max(as_,ap)>100: raise ValueError('Valores ou alíquotas inválidos.')
    imp_s=_money(base_s*as_/100); imp_p=_money(base_p*ap/100)
    return {'base_servicos':float(base_s),'base_pecas':float(base_p),'imposto_servicos':float(imp_s),'imposto_pecas':float(imp_p),'total_estimado':float(imp_s+imp_p), 'aviso':'Simulação. Confira regime, município, retenções e regras com a contabilidade antes de recolher.'}

def preparar_nfse(data):
    cnpj=re.sub(r'\D','',data['cnpj_prestador']); doc=re.sub(r'\D','',data['documento_tomador'])
    if len(cnpj)!=14 or len(doc) not in (11,14): raise ValueError('Informe documentos com 14 (CNPJ) e 11 ou 14 (tomador) dígitos.')
    if not data['codigo_servico'].strip() or not data['descricao_servico'].strip() or not data['numero_os'].strip():
        raise ValueError('Informe OS, código e descrição do serviço.')
    return {'emissao_realizada':False,'status':'RASCUNHO','dados':{**data,'cnpj_prestador':cnpj,'documento_tomador':doc,'valor_servico':float(_money(data['valor_servico']))},'pendente':'Integrar emissor NFS-e autorizado e validar tributação, município e identificação fiscal.'}
