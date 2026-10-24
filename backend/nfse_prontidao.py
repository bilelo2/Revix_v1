"""Checklist de prontidão fiscal. Não é validador XSD, DPS, ou autorização de emissão."""
from decimal import Decimal, InvalidOperation
from fiscal_registry import valid_cnpj, valid_cpf, digits


def verificar_prontidao(dados: dict, configuracao: dict, os: dict) -> dict:
    pendencias = []
    confirmacoes = []
    def exigir(condicao, texto):
        (confirmacoes if condicao else pendencias).append(texto)
    prestador = digits(dados.get('cnpj_prestador'))
    tomador = digits(dados.get('documento_tomador'))
    exigir(valid_cnpj(prestador) and prestador == digits(configuracao.get('cnpj')), 'CNPJ do prestador válido e igual ao cadastro fiscal')
    exigir(bool(str(configuracao.get('inscricao_municipal') or '').strip()), 'Inscrição municipal do prestador preenchida')
    exigir(valid_cpf(tomador) or valid_cnpj(tomador), 'Documento do tomador com dígitos verificadores válidos')
    exigir(digits(dados.get('codigo_servico')) == '140101' and digits(configuracao.get('codigo_servico')) == '140101', 'Código nacional 140101 confirmado no cadastro')
    exigir(str(dados.get('numero_os') or '') == str(os.get('numero') or ''), 'Número da OS confere com registro existente')
    exigir(bool(str(dados.get('descricao_servico') or '').strip()), 'Descrição de serviço preenchida')
    try:
        valor = Decimal(str(dados.get('valor_servico')))
        valor_ok = valor.is_finite() and Decimal('0') < valor <= Decimal('10000000000') and valor.as_tuple().exponent >= -2
    except (InvalidOperation, TypeError, ValueError):
        valor_ok = False
    exigir(valor_ok, 'Valor de serviço positivo e com até duas casas decimais')
    if os.get('pecas_lista'):
        pendencias.append('Confirmar tratamento fiscal das peças cadastradas na OS')
    if Decimal(str(os.get('desconto_aplicado') or 0)) > 0:
        pendencias.append('Confirmar rateio e tratamento fiscal do desconto')
    pendencias.extend([
        'Informar e conferir competência, série e numeração única da DPS',
        'Completar endereço e demais dados exigidos do tomador e local da prestação',
        'Confirmar ISS, Simples Nacional e campos IBS/CBS conforme leiaute vigente',
        'Gerar DPS oficial, validar com XSD de produção restrita vigente e conferir regras de negócio',
        'Assinar a DPS no perfil XMLDSig exigido e verificar a assinatura com o A1',
        'Homologar comunicação mTLS e resposta da SEFIN Nacional antes da produção',
    ])
    return {'confirmacoes':confirmacoes, 'pendencias':pendencias,
            'dps_oficial':False, 'xsd_validado':False, 'assinatura_validada':False,
            'emissao_habilitada':False, 'ambiente':'offline'}
