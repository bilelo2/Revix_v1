"""A1 configuration and local certificate verification. No fiscal transmission.

Priority: environment variable > OS keyring for the password; environment
variable > local JSON for the path. The local JSON must contain only cert_path:
passwords are never stored in files or returned by the API.
"""
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

CONFIG_FILE = Path(__file__).resolve().parent / 'nfse_local.json'

# Identificadores estáveis do segredo no keyring do sistema operacional.
KEYRING_SERVICE = 'bg-performance-nfse'
KEYRING_USERNAME = 'certificado-a1'

_LEGACY_WARNING = (
    'backend/nfse_local.json contém "cert_password", formato legado inseguro. '
    'Remova essa chave e reconfigure com: python configurar_certificado.py '
    '(senha via BG_NFSE_CERT_PASSWORD ou keyring do sistema; serviço '
    f'"{KEYRING_SERVICE}", usuário "{KEYRING_USERNAME}"). '
    'O valor antigo NÃO foi usado; como esteve versionado, a senha do '
    'certificado precisa ser rotacionada.'
)


def senha_keyring():
    """Retorna (senha, disponível) do keyring do SO, sem expor a senha."""
    try:
        import keyring
    except ImportError:
        return '', False
    try:
        return keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME) or '', True
    except Exception:
        # Backend pode faltar em ambiente headless: sinalize a indisponibilidade
        # sem quebrar a API e sem revelar qualquer informação sobre a senha.
        return '', False


def guardar_senha_keyring(password):
    """Grava a senha A1 no keyring do SO. Nunca grava em arquivo."""
    try:
        import keyring
        keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, password)
    except Exception as exc:
        raise RuntimeError(
            'Não foi possível salvar a senha no keyring do sistema. '
            'Configure um backend de keyring ou use BG_NFSE_CERT_PASSWORD.'
        ) from exc


def configuracao():
    """Retorna path/password e o estado do keyring, sem expor o segredo."""
    local = {}
    if CONFIG_FILE.exists():
        try:
            local = json.loads(CONFIG_FILE.read_text(encoding='utf-8'))
            if not isinstance(local, dict):
                raise ValueError('Configuração deve ser objeto JSON')
        except (ValueError, OSError) as exc:
            raise ValueError('Arquivo nfse_local.json inválido.') from exc
        if 'cert_password' in local:
            raise ValueError(_LEGACY_WARNING)
    senha_env = os.environ.get('BG_NFSE_CERT_PASSWORD')
    if senha_env:
        password, keyring_disponivel = senha_env, True
    else:
        password, keyring_disponivel = senha_keyring()
    return {
        'path': os.environ.get('BG_NFSE_CERT_PATH') or local.get('cert_path', ''),
        'password': password,
        # Sinal internamente quando o keyring falhou; nunca é devolvido pela API.
        'keyring_disponivel': keyring_disponivel,
    }


def mascara_documento_no_titular(valor):
    """Mascara CPF/CNPJ em um Common Name, com ou sem pontuação.

    Detecta sequências de dígitos e separadores (`.`, `/`, `-`, espaço), conta
    apenas os dígitos e troca todos eles por `*`, preservando a pontuação e o
    restante do texto.
    """
    texto = str(valor or '')

    def _mascara(excorrente):
        trecho = excorrente.group(0)
        if len(re.sub(r'\D', '', trecho)) not in (11, 14):
            return trecho
        return re.sub(r'\d', '*', trecho)

    return re.sub(r'[\d./\-\s]{11,40}', _mascara, texto)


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
        mensagem = 'Informe a senha em BG_NFSE_CERT_PASSWORD ou no keyring do sistema (python configurar_certificado.py).'
        if not cfg.get('keyring_disponivel', True):
            mensagem += ' Backend de keyring indisponível.'
        return {'configurado': True, 'valido': False, 'mensagem': mensagem}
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
                # CN pode conter o CNPJ da oficina: nunca devolver o número cheio.
                'titular': mascara_documento_no_titular(cn[0].value) if cn else 'Não identificado',
                'inicio_validade': start.date().isoformat(), 'fim_validade': end.date().isoformat(),
                'chave_privada_presente': True,
                'mensagem': 'A1 lido localmente com sucesso.' if start <= now < end else 'Certificado fora da validade.'}
    except Exception:
        return {'configurado': True, 'valido': False,
                'mensagem': 'Falha ao abrir o certificado. Confira arquivo, senha e integridade.'}
