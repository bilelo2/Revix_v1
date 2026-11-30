"""OFFLINE ONLY: signer for an already-XSD-compliant DPS. No transmissions."""
import argparse
import os
from pathlib import Path
from getpass import getpass
from fiscal_certificado import configuracao
from nfse_homologacao import prepare_signed_dps

def main():
    parser = argparse.ArgumentParser(description='Assinatura OFFLINE de DPS; não emite NFS-e.')
    parser.add_argument('--xml', required=True, help='DPS XML oficial preparada e revisada')
    parser.add_argument('--xsd', required=True, help='Arquivo XSD oficial, com dependências locais')
    parser.add_argument('--saida', required=True, help='Pasta de saída, fora de frontend/public')
    args = parser.parse_args()
    try:
        cfg = configuracao()
    except ValueError as exc:
        # Configuração legada (cert_password) falha com mensagem clara, sem traceback.
        raise SystemExit(str(exc)) from exc
    if not cfg['path']:
        raise SystemExit('Configure o A1 pelo Patch 09 primeiro.')
    # Helper offline: se não houver senha no env/keyring, pede interativamente.
    # Mantido para uso manual; a senha nunca é gravada em arquivo.
    password = cfg['password'] or getpass('Senha A1: ')
    result = prepare_signed_dps(Path(args.xml).read_text(encoding='utf-8'),args.xsd,cfg['path'],password)
    output = Path(args.saida).expanduser().resolve()
    output.mkdir(parents=True,exist_ok=True)
    xml_target = output / 'DPS_ASSINADA_TESTE.xml'
    json_target = output / 'REQUISICAO_TESTE_NAO_ENVIADA.json'
    if xml_target.exists() or json_target.exists():
        raise SystemExit('Arquivos de teste já existem. Use outra pasta para não sobrescrever.')
    xml_target.write_text(result['xml_assinado'],encoding='utf-8')
    import json
    json_target.write_text(json.dumps(result['requisicao_api_exemplo'],indent=2),encoding='utf-8')
    print('Assinatura local gerada. NENHUMA NFS-e foi enviada ou emitida.')

if __name__=='__main__':main()
