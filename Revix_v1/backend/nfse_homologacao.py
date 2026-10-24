"""Offline DPS validation/signing package. Never transmits invoices.

The XML must be supplied as an already-compliant DPS document; this module
intentionally does NOT invent tax fields or map preliminary OS drafts to DPS.
"""
from __future__ import annotations

import base64
import gzip
from pathlib import Path
from typing import Optional

MAX_XML_BYTES = 300_000


def _parse_xml(xml: bytes):
    if not xml or len(xml) > MAX_XML_BYTES:
        raise ValueError('XML vazio ou maior que 300 KB.')
    from lxml import etree
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False,
                             huge_tree=False, remove_blank_text=False)
    try:
        root = etree.fromstring(xml, parser)
    except etree.XMLSyntaxError as exc:
        raise ValueError('XML inválido: erro de sintaxe.') from exc
    if root.getroottree().docinfo.doctype:
        raise ValueError('DTD não permitido em DPS.')
    if root.tag.rsplit('}', 1)[-1] != 'DPS':
        raise ValueError('O elemento raiz deve ser DPS.')
    return root


def validate_dps(xml_text: str, xsd_path: str) -> dict:
    """Validate using a supplied copy of the official XSD. Never fetch schemas."""
    from lxml import etree
    root = _parse_xml(xml_text.encode('utf-8'))
    if not xsd_path:
        return {'xml_bem_formado': True, 'xsd_valido': False,
                'mensagem': 'Informe um arquivo XSD oficial para validar o leiaute; assinatura bloqueada.'}
    schema_file = Path(xsd_path).expanduser().resolve()
    if not schema_file.is_file() or schema_file.suffix.lower() != '.xsd':
        raise ValueError('Arquivo XSD não encontrado.')
    try:
        schema_parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
        schema = etree.XMLSchema(etree.parse(str(schema_file), schema_parser))
    except (etree.XMLSchemaParseError, etree.XMLSyntaxError, OSError) as exc:
        raise ValueError('XSD inválido ou dependências XSD locais ausentes.') from exc
    valid = schema.validate(root)
    return {'xml_bem_formado': True, 'xsd_valido': valid,
            'mensagem': 'DPS passou na validação XSD.' if valid else 'DPS reprovada no XSD oficial.',
            'erros': [str(x)[:300] for x in list(schema.error_log)[:5]]}


def pack_xml(xml: bytes) -> str:
    _parse_xml(xml)
    return base64.b64encode(gzip.compress(xml, mtime=0)).decode('ascii')


def prepare_signed_dps(xml_text: str, xsd_path: str, cert_path: str, cert_password: str) -> dict:
    """Offline signature, only after successful official XSD validation.

    The caller must separately confirm the signature profile demanded by
    the current NFS-e technical manual before enabling transmissions.
    """
    checked = validate_dps(xml_text, xsd_path)
    if not checked['xsd_valido']:
        raise ValueError('Assinatura bloqueada: DPS sem validação XSD aprovada.')
    try:
        from signxml import XMLSigner, methods
        from lxml import etree
        from cryptography.hazmat.primitives.serialization import pkcs12, Encoding
    except ImportError as exc:
        raise ValueError('Instale signxml e cryptography conforme requirements.') from exc
    location = Path(cert_path).expanduser()
    if not location.is_file() or location.suffix.lower() not in ('.pfx', '.p12'):
        raise ValueError('Certificado A1 não encontrado.')
    if location.stat().st_size > 2_000_000:
        raise ValueError('Certificado maior que o permitido.')
    key, certificate, _chain = pkcs12.load_key_and_certificates(location.read_bytes(), cert_password.encode())
    if key is None or certificate is None:
        raise ValueError('Certificado ou chave privada ausente.')
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    start = getattr(certificate, 'not_valid_before_utc', None) or certificate.not_valid_before.replace(tzinfo=timezone.utc)
    end = getattr(certificate, 'not_valid_after_utc', None) or certificate.not_valid_after.replace(tzinfo=timezone.utc)
    if not start <= now < end:
        raise ValueError('Certificado A1 fora da validade.')
    root = _parse_xml(xml_text.encode('utf-8'))
    ids = root.xpath('//*[local-name()="infDPS"]/@Id')
    if len(ids) != 1 or not ids[0]:
        raise ValueError('A DPS deve conter infDPS com atributo Id único.')
    signer = XMLSigner(method=methods.enveloped, signature_algorithm='rsa-sha256', digest_algorithm='sha256', c14n_algorithm='http://www.w3.org/TR/2001/REC-xml-c14n-20010315')
    pem = key.private_bytes(Encoding.PEM, __import__('cryptography').hazmat.primitives.serialization.PrivateFormat.PKCS8,
                            __import__('cryptography').hazmat.primitives.serialization.NoEncryption())
    cert_pem = certificate.public_bytes(Encoding.PEM)
    signed = signer.sign(root, key=pem, cert=cert_pem, reference_uri='#'+ids[0], id_attribute='Id')
    signed_xml = etree.tostring(signed, encoding='utf-8', xml_declaration=True)
    # A post-signature XSD check detects schema incompatibilities, if any.
    signed_check = validate_dps(signed_xml.decode('utf-8'), xsd_path)
    if not signed_check['xsd_valido']:
        raise ValueError('XML assinado não passou no XSD: confira o perfil de assinatura requerido.')
    return {'assinatura_local': True, 'transmitido': False,
            'xml_assinado': signed_xml.decode('utf-8'),
            'requisicao_api_exemplo': {'dpsXmlGZipB64': pack_xml(signed_xml)},
            'aviso': 'PACOTE LOCAL: não enviado à SEFIN. Exige validação final do perfil XMLDSig e homologação.'}
