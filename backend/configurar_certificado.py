"""Configuração local permanente do A1, sem precisar de variáveis a cada execução."""
from getpass import getpass
from pathlib import Path
import json
from fiscal_certificado import CONFIG_FILE, verificar_certificado


def main():
    print('BG Performance — Configuração local do certificado A1')
    path = Path(input('Caminho completo do arquivo .pfx/.p12: ').strip().strip('"')).expanduser()
    if path.suffix.lower() not in ('.pfx', '.p12') or not path.is_file():
        raise SystemExit('Arquivo inexistente ou formato inválido.')
    password = getpass('Senha do certificado (não aparece na tela): ')
    if not password:
        raise SystemExit('Senha vazia não permitida.')
    CONFIG_FILE.write_text(json.dumps({'cert_path': str(path.resolve()), 'cert_password': password}, ensure_ascii=False, indent=2), encoding='utf-8')
    try:
        CONFIG_FILE.chmod(0o600)
    except OSError:
        pass
    result = verificar_certificado()
    print(result['mensagem'])
    if not result['valido']:
        print('Configuração salva, mas a validação não passou. Confira o certificado.')
    else:
        print('Configuração válida. Nas próximas inicializações, basta iniciar normalmente o backend.')
    print('Proteja o arquivo backend/nfse_local.json; não o coloque em ZIP nem em repositórios.')

if __name__ == '__main__':
    main()
