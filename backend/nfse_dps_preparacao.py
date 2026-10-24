"""Pré-XML de conferência interna; NÃO é DPS nacional homologada.
Sem assinatura, compressão, transmissão ou mudança no banco de dados.
"""
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET
from xml.dom import minidom
from fiscal_registry import valid_cnpj, valid_cpf, digits

MUNICIPIO_TERESINA = '2211001'
CODIGO_SERVICO = '140101'

def preparar_pre_xml(dados: dict, config: dict) -> dict:
    """Gera documento de conferência sem usar o namespace oficial da DPS.
    Os campos pendentes são marcados para aprovação contábil e parametrização XSD.
    """
    cnpj = digits(dados.get('cnpj_prestador'))
    tomador = digits(dados.get('documento_tomador'))
    codigo = digits(dados.get('codigo_servico'))
    numero = str(dados.get('numero_os') or '').strip()
    descricao = str(dados.get('descricao_servico') or '').strip()
    if not valid_cnpj(cnpj) or cnpj != digits(config.get('cnpj')):
        raise ValueError('CNPJ do prestador inválido ou diferente do cadastro fiscal.')
    if not (valid_cpf(tomador) or valid_cnpj(tomador)):
        raise ValueError('CPF/CNPJ do cliente inválido.')
    if codigo != CODIGO_SERVICO or codigo != digits(config.get('codigo_servico')):
        raise ValueError('Código de serviço deve ser 140101 e coincidir com cadastro fiscal.')
    if not numero or len(numero)>40 or not descricao or len(descricao)>2000:
        raise ValueError('Confira número da OS e descrição dos serviços.')
    try:
        valor = Decimal(str(dados.get('valor_servico')))
    except (InvalidOperation, TypeError):
        raise ValueError('Valor do serviço inválido.') from None
    if not valor.is_finite() or valor <= 0 or valor > 10**10 or valor.as_tuple().exponent < -2:
        raise ValueError('Informe valor positivo com até duas casas decimais.')
    root=ET.Element('ConferenciaFiscalBG', {'versao':'1.0', 'naoEhDPS':'true'})
    def add(parent, tag, content):
        ET.SubElement(parent,tag).text=str(content)
    add(root,'NumeroOS',numero)
    prestador=ET.SubElement(root,'Prestador');add(prestador,'CNPJ',cnpj)
    add(prestador,'InscricaoMunicipal',str(config.get('inscricao_municipal') or ''))
    tom=ET.SubElement(root,'Tomador');add(tom,'Documento',tomador)
    serv=ET.SubElement(root,'Servico');add(serv,'CodigoTributacaoNacional',codigo)
    add(serv,'MunicipioPrestacaoIBGE',MUNICIPIO_TERESINA)
    add(serv,'Descricao',descricao);add(serv,'ValorInformado',format(valor,'.2f'))
    ET.SubElement(root,'Aviso').text='CONFERENCIA INTERNA. NAO E DPS. NAO ASSINAR OU TRANSMITIR.'
    raw=ET.tostring(root,encoding='utf-8')
    xml=minidom.parseString(raw).toprettyxml(indent='  ',encoding='utf-8').decode('utf-8')
    return {
        'xml_conferencia':xml,'dps_oficial':False,'assinatura_liberada':False,'envio_liberado':False,
        'pendencias':[
            'Obter XSD oficial atualizado e mapear todos os campos obrigatórios da DPS, inclusive o bloco IBS/CBS aplicável.',
            'Conferir série, número da DPS, competência, município de incidência e dados completos do tomador.',
            'Validar regime Simples Nacional, ISS, retenções e tratamento de descontos/peças com a contabilidade.',
            'Validar certificado, perfil XMLDSig e XML final conforme XSD antes de testes na SEFIN.'
        ]
    }
