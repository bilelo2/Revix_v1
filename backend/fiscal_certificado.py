"""A1 configuration and local certificate verification. No fiscal transmission.

Priority: process env > local JSON. The JSON stays outside distributed patches.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

CONFIG_FILE = Path(__file__).resolve().parent / 'nfse_local.json'


def configuracao():
    local = {}
    if CONFIG_FILE.exists():
        try:
            local = json.loads(CONFIG_FILE.read_text(encoding='utf-8'))
            if not isinstance(local, dict):
                raise ValueError('Configuração deve ser objeto JSON')
        except (ValueError, OSError) as exc:
            raise ValueError('Arquivo nfse_local.json inválido.') from exc
    return {
        'path': os.environ.get('BG_NFSE_CERT_PATH') or local.get('cert_path', ''),
        'password': os.environ.get('BG_NFSE_CERT_PASSWORD') or local.get('cert_password', ''),
    }


def verificar_certificado():
    try:
        cfg = configuracao()
    except ValueError as exc:
        return {'configurado': False, 'valido': False, 'mensagem': str(exc)}
    location, password = str(cfg['path']).strip(), str(cfg['password'])
    if not location:
        return {'configurado': False, 'valido': False, 'mensagem': 'Informe cert_path no backend/nfse_local.json ou BG_NFSE_CERT_PATH.'}
    cert_path = Path(location).expanduser()
    if cert_path.suffix.lower() not in ('.pfx', '.p12'):
        return {'configurado': True, 'valido': False, 'mensagem': 'O certificado deve ser .pfx ou .p12.'}
    if not cert_path.is_file():
        return {'configurado': True, 'valido': False, 'mensagem': 'Certificado A1 não encontrado.'}
    if not password:
        return {'configurado': True, 'valido': False, 'mensagem': 'Informe cert_password no nfse_local.json ou BG_NFSE_CERT_PASSWORD.'}
    try:
        from cryptography.hazmat.primitives.serialization import pkcs12
        from cryptography.x509.oid import NameOID
    except ImportError:
        return {'configurado': True, 'valido': False, 'mensagem': 'Instale cryptography (requirements.txt).'}
    try:
        if cert_path.stat().st_size > 2_000_000:
            raise ValueError('Arquivo acima do tamanho permitido')
        private_key, cert, _ = pkcs12.load_key_and_certificates(cert_path.read_bytes(), password.encode())
        if private_key is None or cert is None:
            raise ValueError('Certificado ou chave privada ausente')
        now = datetime.now(timezone.utc)
        start = getattr(cert, 'not_valid_before_utc', None) or cert.not_valid_before.replace(tzinfo=timezone.utc)
        end = getattr(cert, 'not_valid_after_utc', None) or cert.not_valid_after.replace(tzinfo=timezone.utc)
        cn = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
        return {'configurado': True, 'valido': start <= now < end,
                'titular': cn[0].value if cn else 'Não identificado',
                'inicio_validade': start.date().isoformat(), 'fim_validade': end.date().isoformat(),
                'chave_privada_presente': True,
                'mensagem': 'A1 lido localmente com sucesso.' if start <= now < end else 'Certificado fora da validade.'}
    except Exception:
        return {'configurado': True, 'valido': False,
                'mensagem': 'Falha ao abrir o certificado. Confira arquivo, senha e integridade.'}
