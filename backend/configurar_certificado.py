"""Configuração local permanente do A1: apenas o caminho vai para o JSON local.

A senha nunca é gravada em arquivo: vai para o keyring do sistema ou, em
alternativa, para a variável de ambiente BG_NFSE_CERT_PASSWORD.
"""
from getpass import getpass
from pathlib import Path
import json
from fiscal_certificado import CONFIG_FILE, guardar_senha_keyring, verificar_certificado


def main():
    print('BG Performance — Configuração local do certificado A1')
    path = Path(input('Caminho completo do arquivo .pfx/.p12: ').strip().strip('"')).expanduser()
    if path.suffix.lower() not in ('.pfx', '.p12') or not path.is_file():
        raise SystemExit('Arquivo inexistente ou formato inválido.')
    password = getpass('Senha do certificado (não aparece na tela): ')
    if not password:
        raise SystemExit('Senha vazia não permitida.')
    # Nunca gravar cert_password: o arquivo fica apenas com o caminho do A1.
    CONFIG_FILE.write_text(json.dumps({'cert_path': str(path.resolve())}, ensure_ascii=False, indent=2), encoding='utf-8')
    try:
        CONFIG_FILE.chmod(0o600)
    except OSError:
        pass
    try:
        guardar_senha_keyring(password)
    except RuntimeError as exc:
        raise SystemExit(f'{exc} O caminho foi salvo sem senha; defina BG_NFSE_CERT_PASSWORD antes de iniciar o backend.') from exc
    result = verificar_certificado()
    print(result['mensagem'])
    if not result['valido']:
        print('Configuração salva, mas a validação não passou. Confira o certificado.')
    else:
        print('Configuração válida. Nas próximas inicializações, basta iniciar normalmente o backend.')
    print('Política de segredo: backend/nfse_local.json é local e ignorado pelo Git; ele contém somente cert_path.')
    print('A senha fica no keyring do sistema ou em BG_NFSE_CERT_PASSWORD (esta variável sobrepõe o keyring).')
    print('Se uma senha já esteve versionada em commits/configurações antigas, rotacione-a: remover o arquivo do Git não apaga o histórico.')


if __name__ == '__main__':
    main()
