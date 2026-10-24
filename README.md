# BG Performance — React + TypeScript + FastAPI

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
