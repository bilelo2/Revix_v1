# Revix — React + TypeScript + FastAPI

Conversão inicial funcional do aplicativo Streamlit para arquitetura cliente/servidor.

## Pré-requisitos
- Python 3.11+ e Node.js 20+.
- **Não coloque o projeto em um servidor público sem revisão de segurança, HTTPS, políticas de backup e testes de produção.**

## 1. Iniciar API

No terminal, a partir da pasta `backend`:

Windows (PowerShell):
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:BG_DATA_DIR = 'C:\caminho\seguro\bg-dados'
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Linux/macOS:
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export BG_DATA_DIR="$HOME/bg-dados"
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Acesse a documentação da API: http://127.0.0.1:8000/docs

## 2. Iniciar interface

Em outro terminal, na pasta `frontend`:
```bash
npm install
npm run dev
```
Abra http://127.0.0.1:5173 no navegador.

## 3. Usar os bancos já existentes

**Faça cópias dos dois bancos originais e de `imagens_os` com o Streamlit DESLIGADO.**

A pasta apontada por `BG_DATA_DIR` deve conter:
```text
bg-dados/
  bg_performance.db
  bg_acessos.db
  imagens_os/
```

A API reutiliza os modelos e serviços do sistema anterior, incluindo tabelas, formato de OS, autenticação, permissões e histórico. Confirme o funcionamento primeiro numa cópia dos bancos, nunca diretamente nos dados de produção. `BG_DATA_DIR` é opcional; sem ele, novos bancos vazios serão criados em `backend/legacy/dados/`. **Dados reais não acompanham este ZIP.**

Para criar um sistema do zero, deixe o diretório vazio, inicie o serviço e cadastre o primeiro administrador pela tela de acesso.

## Funcionalidades nesta versão
- Login, logout, troca de senha provisória e configuração inicial;
- Perfis do sistema original e autorizações no backend;
- Dashboard com gráficos, OS, indicadores financeiros restritos por perfil;
- Consulta, cadastro, edição e exclusão lógica de OS, itens de peças/serviços e atribuição a mecânicos;
- Painel técnico de atualização do diagnóstico e status;
- Recebimentos e caixa com lançamentos, extratos e exportação CSV;
- Gerenciamento de usuários, redefinição de senhas e auditoria de eventos;
- Responsividade em telas pequenas.

## Limitações e migrações pendentes
- As telas de fotografias/anexos e de emissão de PDF **não foram migradas**; os dados antigos são preservados, mas esses fluxos ainda dependem do Streamlit legado;
- Não há ainda restauração/geração de backups pela interface React;
- Não há integração fiscal ou emissão de nota fiscal;
- A interface ainda precisa de validação E2E em navegador com os dados e fluxos reais;
- Senhas e sessões do sistema original são mantidas quando se copiam os bancos de acesso;
- SQLite foi preservado para compatibilidade; PostgreSQL não faz parte desta etapa;
- Para uso pela internet, faltam HTTPS, hospedagem, monitoramento, backups gerenciados e testes de segurança.

**Importante:** este pacote é uma **primeira migração**, não substituição integral certificada do aplicativo original.

## Política de senhas

Criação, troca e redefinição de senhas: **mínimo 4 e máximo 256 caracteres**. Senhas antigas continuam válidas. Recomenda-se preferir senhas longas e únicas, especialmente para administrador.

## Certificado A1 (configuração local)

- `backend/nfse_local.json` é um arquivo **local e ignorado pelo Git** (regra `/backend/nfse_local.json` no `.gitignore`). Ele deve conter **apenas `cert_path`**. O modelo versionado é `backend/nfse_local.EXEMPLO.json` — não coloque senha nele nem em nenhum outro arquivo versionado;
- A senha do certificado é lida do **keyring do sistema operacional** (serviço `bg-performance-nfse`, usuário `certificado-a1`) ou da variável de ambiente `BG_NFSE_CERT_PASSWORD`, que **sobrepõe** o keyring. Para gravar a senha no keyring, rode `python configurar_certificado.py` na pasta `backend`. `BG_NFSE_CERT_PATH` sobrepõe o `cert_path` do JSON;
- Configurações legadas que contenham `cert_password` no JSON **falham com erro claro**: o valor antigo não é usado. Reconfigure com `python configurar_certificado.py`. A rota `certificate-status` nunca devolve a senha;
- **Reconfiguração local pendente:** o `backend/nfse_local.json` desta máquina ainda contém a chave legada `cert_password`. Ele não foi alterado nem lido nesta correção, e a nova senha depende do usuário. Até a reconfiguração ser feita, o backend (inclusive `certificate-status`) e a assinatura offline falharão com erro claro, sem usar o valor antigo;
- **Pendente de segurança:** uma senha de certificado já esteve versionada em commits antigos. Remover o arquivo do Git não apaga o histórico, portanto é obrigatório **rotacionar (trocar) a senha do certificado A1** com o fornecedor/responsável antes de usar o certificado em produção. Não reescrever o histórico do repositório.

## Atualização de cadastro e OS — 19/10/2026
- Telefone com máscara brasileira `(DD) 99999-9999` e CEP `99999-999`;
- Autopreenchimento da rua, bairro, cidade e UF via ViaCEP (conexão à internet necessária). Número permanece manual;
- Marcas e modelos de carros consultados na FIPE API e apresentados por ordem alfabética. A lista é por modelo/versão e não representa necessariamente todos os veículos já vendidos no país. Há preenchimento manual se o serviço estiver indisponível;
- Rolagem interna da OS no navegador e botão **Imprimir OS** (impressão HTML do navegador, não um PDF fiscal);
- Persistência de `cliente_cidade` e `cliente_uf`. Ao inicializar com banco legado, a migração cria cópia de backup antes de adicionar colunas. **Utilize primeiro uma cópia do banco original e valide antes de aplicar em produção**.
- PENDENTE: impostos parametrizados conforme regime tributário; agenda e notificações; envio automático via WhatsApp Business; emissão NFS-e após credenciamento/certificado/configuração.
- Testes: 4 testes automatizados do backend passaram. **Não foi possível compilar o React neste ambiente sem os pacotes npm**; execute `npm install && npm run build` e valide a tela no navegador.

### Correção do catálogo de veículos (v2.1)
O catálogo agora tenta a API FIPE Parallelum e, caso falhe, consulta a BrasilAPI.
Respostas são armazenadas em cache no backend por até 24 horas. Na janela da OS,
use **Tentar carregar marcas novamente** se a consulta falhar. A API FastAPI deve
ter conexão com a internet para carregar uma lista ainda não armazenada em cache.
Caso ambas as fontes estejam indisponíveis, os campos manuais continuam disponíveis.

### Portal do cliente via QR — exigências operacionais (Fase 4)
- **`BG_PORTAL_PUBLIC_URL` é obrigatório** para criar links/adesivos: defina a origem HTTPS pública (ex.: `https://oficina.example.com`). A origem do QR **nunca** é inferida do header `Host`; sem a variável, a criação falha com erro claro. Para desenvolvimento local é possível usar `BG_PORTAL_DEV_ALLOW_HOST=1` **junto** de `BG_PORTAL_ALLOWED_HOSTS=localhost,127.0.0.1` — não use essa combinação em produção.
- O token viaja na URL `/v/<token>`. O backend instala um filtro em `uvicorn.access` que troca o token por `hash:<prefixo SHA-256>` antes do log. **Proxy/load balancer/WAF também precisam desativar ou redacionar o access log de `/v/*`** — o filtro do Python não cobre logs escritos pelo proxy. Nunca habilite `access_log` cru do uvicorn sem esse filtro.
- Rate limit do portal é compartilhado via SQLite (`portal_rate_limits`), com `BEGIN IMMEDIATE`; todos os workers apontando para o mesmo `BG_DATA_DIR` compartilham os limites (30/token/min e 120/IP/min).
- Consulte `docs/T4_FASE4_NOTAS.md` para o contrato completo e os resultados dos testes.
