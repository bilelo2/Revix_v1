"""Extrai somente informações confirmadas de uma OS para um rascunho fiscal.
Não gera XML DPS, não calcula ISS e não transmite NFS-e.
"""
from decimal import Decimal, ROUND_HALF_UP

def _money(value):
    return Decimal(str(value or 0)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

def preview_from_order(order, config=None):
    config=config or {}
    rows = order.get('servicos_lista') or []
    gross = sum((_money(it.get('qtd')) * _money(it.get('valor_unitario')) for it in rows), Decimal('0'))
    desc = '; '.join(str(it.get('descricao') or '').strip() for it in rows if str(it.get('descricao') or '').strip())
    if len(desc)>2000: desc=desc[:2000]
    discount=_money(order.get('desconto_aplicado'))
    return {
        'numero_os':str(order.get('numero') or ''),
        'descricao_servico':desc,
        'valor_servicos_bruto':float(gross.quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)),
        'desconto_os_total':float(discount),
        'total_os':float(_money(order.get('total'))),
        'pecas_presentes':bool(order.get('pecas_lista')),
        'cnpj_prestador':config.get('cnpj',''), 'documento_tomador':order.get('cliente_documento',''), 'codigo_servico':config.get('codigo_servico') or '140101',
        'inscricao_municipal':config.get('inscricao_municipal',''),
        'avisos':[
          'Confirme CPF/CNPJ do tomador e dados do prestador antes de validar o rascunho.',
          'O desconto da OS não foi rateado entre serviços e peças; informe manualmente o valor tributável de serviços.',
          'O código 140101 é apenas sugestão inicial; confirme sua classificação fiscal com a contabilidade.',
          'Esta prévia não é uma DPS válida e não emite NFS-e.'
        ]
    }
