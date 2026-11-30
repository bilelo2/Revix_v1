# T4 — Fase 3 (backend): contratos estáveis para portal QR e app Android

Escopo: **apenas `backend/` e `docs/`**. Nenhum commit, nenhum push, nenhum
dado real tocado. Todos os testes usam `tempfile`/`BG_DATA_DIR`; a migração 003
foi exercitada somente em bancos criados em tempdir. Frontend, portal QR e
Android **não** foram alterados nesta rodada.

## Contratos implementados

### 1. Refresh token (`usuarios.db`)
- Nova tabela `refresh_tokens(token_hash, user_id, tenant_id, expires_at,
  familia, revoked_at, criado_em, rotacionado_em, substituido_por)` com índices
  por família e tenant/usuário. Tokens brutos **nunca** aparecem em claro:
  as colunas de token guardam apenas SHA-256 e o par da rotação fica cifrado
  (Fernet) em `substituido_por`, com chave do servidor fora do banco.
- `POST /api/auth/login` e `POST /api/platform/login` passam a devolver,
  além de `token`/`user`, os campos aditivos `refresh_token` e `expires_in`.
  Callers legados que chamam `Store.login()`/`Store.platform_login()`
  continuam recebendo só a string do access token (`with_refresh=False`).
- `POST /api/auth/refresh` com `{"refresh_token": "..."}` devolve
  `{"token", "refresh_token", "user", "expires_in"}`. Não exige access token
  nem senha; funciona para conta de oficina e da plataforma. Cada uso
  rotaciona o token dentro da mesma família. Apresentar um token já revogado
  **após** a janela de replay (`REFRESH_REPLAY_SECONDS`, padrão 30s) revoga toda
  a família e apaga as sessões: 401 e novo login obrigatório. Dentro da janela,
  retry/concorrência devolve o mesmo par rotacionado, inclusive em outro
  worker. Troca/reset de senha e desativação de tenant revogam a família.
- `POST /api/auth/logout` sem refresh_token é **logout everywhere**: revoga
  todos os refresh do usuário e apaga todas as suas sessões. Com refresh
  próprio, revoga apenas aquela família e as sessões da família. Com refresh
  **alheio**, não toca no outro usuário: aplica à família da sessão corrente e
  registra auditoria `refresh_alheio_ignorado`.
- A rotação é **persistida no banco** (`rotacionado_em`, `substituido_por` na
  linha antiga): qualquer worker devolve o mesmo par por
  `REFRESH_REPLAY_SECONDS` (padrão 30s). `substituido_por` contém apenas
  ciphertext Fernet; a chave vem de `BG_REFRESH_SECRET` ou de
  `<DATA_DIR>/.bg_refresh_secret` (arquivo irmão, fora dos backups dos dois
  bancos). Revogações de segurança usam selo
  `revoked_at=0` — antes de qualquer replay, uma revogação definitiva na
  família resulta em 401 sem emitir nada, e o cache local da família é
  limpo. Retry após a janela de replay é reuso (família e sessões revogadas).
  Tanto o replay quanto a rotação normal exigem usuário ativo, sem bloqueio
  e com tenant ativo.
- Access token continua opaco: 8h de validade, 30 min de ociosidade
  (`SESSION_SECONDS`, `IDLE_SECONDS`). Refresh padrão: 30 dias
  (`BG_REFRESH_SECONDS`).

### 2. Idempotência
- Tabela `idempotency_keys(tenant_id, chave, user_id, endpoint, request_hash,
  response_snapshot, criado_em)` em `usuarios.db`, PK `(tenant_id, chave)`.
- `IdempotencyRoute` (route class do FastAPI) aplica o header
  `Idempotency-Key` somente em `POST /api/orders`,
  `PUT /api/orders/{numero}`, `POST /api/finance/payments` e
  `PUT /api/orders/{numero}/work`. `Idempotency-Key` entrou no `Allow-Headers`
  do CORS.
- A reserva tem estado `in_progress`/`done` e lease
  (`BG_IDEMPOTENCY_LEASE_SECONDS`, padrão 10s). Retry idêntico **aguarda** o
  snapshot em vez de apagar a reserva da primeira requisição: concorrência com
  a mesma chave/payload executa uma única operação e devolve o mesmo corpo.
  `registrar()`/`descartar()` são condicionais ao `criado_em` da reserva.
  Mesma chave com payload, endpoint/query string ou usuário diferentes →
  **409**. Chave inválida → 422. Reserve expirada sem snapshot devolve **425**
  (nunca é retomada, para não duplicar uma execução órfã em outro worker).
  Execução que termina em erro libera a chave.

### 3. Paginação de `GET /api/orders`
- A rota canônica `GET /api/orders` **sempre** devolve
  `{"items": [...], "total": n, "limit": l, "offset": o}`, inclusive sem
  parâmetros (`limit=50`, `offset=0`). Parâmetros vazios (`?limit=&offset=&q=&status=`)
  são tratados como "não informados". `limit` máximo 200; `offset` ≥ 0;
  `status` é validado contra `STATUS_OPTIONS` (422 para desconhecido, valores
  legados `ABERTA`/`PRONTO / FINALIZADA` são normalizados); `q` busca numero,
  cliente, placa, marca/modelo, defeito e diagnóstico como texto literal
  (`%`, `_` e SQL não são interpretados) e é limitado a 200 caracteres.
  Tudo vem de `svc.listar_ordens_servico(tenant_id, token)`, portanto é
  escopado ao tenant e ao papel (mecânico só vê as suas).
- Modo legado (array) ficou explícito em `GET /api/orders/legacy/list`, com a
  mesma autorização. Os testes e chamadores internos das fases anteriores
  foram ajustados para o envelope canônico.

### 4. Leitura técnica do mecânico
- `GET /api/orders/{numero}/technical` exige `role=mecanico` e OS atribuída
  (`responsavel_id`). Qualquer outra OS do mesmo tenant, de outro tenant ou
  de outro papel devolve 403/404. `must_change` continua bloqueando (403).
- Resposta (whitelist): `numero`, `versao`, `status`, `data`, `responsavel_id`,
  `cliente_nome`, veículo, `defeito`, `diagnostico`, `fotos`. Nenhum campo
  financeiro (valores, descontos, totais, recebimentos, documento fiscal).
  `versao` é devolvida para alimentar o `PUT /api/orders/{numero}/work`, que
  já valida a versão informada.

### 5. Upload de fotos
- `POST /api/orders/{numero}/photos` (multipart, campo `files`) reutiliza as
  validações centralizadas em `legacy/utils/photos.py` (≤ 20 por vez e ≤ 20
  na OS, ≤ 8 MB, ≤ 25 Mpx, PNG/JPEG). Grava via `fotos_store` em
  `IMG_DIR/<tenant_id>/` com `publico_no_portal=0`. Exige `os.write` ou
  `os.work`; o mecânico só anexa à OS atribuída. Resposta:
  `{"numero", "fotos": [paths], "total"}`.
- Continua **sem rota que sirva arquivos**: um token de outra oficina recebe
  403/404 ao tentar ver a OS ou usar o caminho da foto como anexo próprio.

### 6. CEP no backend
- `GET /api/cep/{cep}` autenticado (`os.read`). Aceita `12345678` ou
  `12345-678`; CEP inválido → 422, inexistente → 404, falha de fonte → 503.
- Contrato estável: `cep`, `logradouro`, `complemento`, `bairro`,
  `localidade`, `uf`, `ibge`. Duas fontes públicas sem chave (ViaCEP e
  BrasilAPI), fallback e cache LRU **apenas para sucesso**. Falhas ficam num
  cache separado com TTL curto (`BG_CEP_FALHA_TTL`, padrão 30s) para não
  transformar indisponibilidade transitória em 503 persistente. URLs e
  exceções ficam apenas no log do servidor.

### 7. Branding
- `GET /api/tenant/branding` autenticado (somente sessão de oficina):
  `{"nome", "telefone", "endereco", "logo", "slug"}`. Prioridade do nome:
  `branding_nome_exibicao` > `tenants.nome` > `branding_nome` (legado, fixado
  como "Revix" no provisionamento). Consulta com whitelist de chaves: nenhum
  CNPJ, inscrição municipal, código de serviço ou documento fiscal é
  lido/devolvido.

### 8. Migração 003 — datas ISO
- `backend/migrations/datas.py` (`003_datas_iso`) converte `data` de
  `ordens_servico`, `livro_caixa` e `bg_recebimentos` de `dd/mm/aaaa` para
  `yyyy-MM-dd`. Roda automaticamente na inicialização do ORM, depois do
  `create_all`, com backup prévio dos dois bancos em `<DATA_DIR>/backups`,
  comparação de contagens antes/depois, validação de todas as linhas e
  `integrity_check`. Marcador em `bg_migrations` torna a execução idempotente.
  Datas inválidas **não derrubam o startup**: são registradas em
  `bg_datas_quarentena` (commit isolado, com table/rowid/valor), nenhuma
  alteração parcial é gravada e o marcador permanece não aplicado para nova
  tentativa após a correção dos dados. `bg_migrations_estado` guarda os
  caminhos do backup da primeira tentativa, que é reaproveitado nos retries
  (sem criar um backup novo a cada startup).
- Agenda já era ISO. Novos registros usam ISO; `dd/mm/aaaa` ainda é aceito na
  entrada por compatibilidade, mas é normalizado antes de gravar. Formatação
  pt-BR passa a ser só da apresentação.

## Decisões tomadas
1. `GET /api/orders` é sempre envelope (contrato canônico único). O array
   legado sobrevive apenas em `/api/orders/legacy/list`; testes/callers
   internos foram ajustados.
2. Campos novos de login (`refresh_token`, `expires_in`) são **aditivos**;
   a API de `Store` legada continua devolvendo string.
3. Idempotência e refresh vivem em `usuarios.db`, fora das tabelas de domínio
   e fora da allowlist de exportação por tenant do `backup_manager`.
4. Reuso de refresh **após a janela de replay** é comprometimento da família
   (revoga sessões e tokens); dentro da janela, concorrência/retry é tolerado
   via par persistido no banco. Revogação definitiva (selo 0) sempre vence.
5. `branding_publico` segue a prioridade explícita `branding_nome_exibicao` >
   `tenants.nome` > `branding_nome` (documento e código alinhados).
6. CEP usa serviços públicos sem credencial; apenas sucesso é cacheado e
   falhas têm TTL curto.
7. Logout sem refresh_token é logout everywhere; com token próprio é escopado
   à família; refresh alheio nunca é revogado e é auditado.

## Pontos em aberto (decisão do usuário)
1. **Frontend/portal/Android:** atualizar consumidores para o envelope
   `{items,total,limit,offset}` e para o body de logout com refresh token;
   `/api/orders/legacy/list` é temporário e pode ser removido após a migração.
2. **Leitura/URL de fotos:** continua sem endpoint que sirva arquivos. É
   preciso definir autenticação ou link assinado, TTL e se `publico_no_portal`
   será usado pelo portal QR (pendência herdada da Fase 2).
3. **Escrita de branding:** não há `PUT /api/tenant/branding`. Falta decidir
   quem pode alterar telefone/endereço/logo, se logo é upload ou URL e de onde
   vem o endereço (tenant_config vs. cadastro fiscal — que não deve vazar).
4. **CEP:** definir se a rota deve ser pública para o portal QR sem login e se
   o TTL de falha de 30s (`BG_CEP_FALHA_TTL`) é suficiente.
5. **Idempotência:** definir retenção/limpeza das chaves e snapshots (hoje
   permanecem em `usuarios.db`; não entram no backup por oficina) e ajustar
   `BG_IDEMPOTENCY_LEASE_SECONDS` se operações demorarem mais que 10s.
6. **Refresh:** confirmar os TTLs (`BG_REFRESH_SECONDS`=30 dias,
   `BG_REFRESH_GRACE_SECONDS`=1s de cache local,
   `BG_REFRESH_REPLAY_SECONDS`=30s de replay persistido) e a política da chave
   Fernet: por padrão ela está em `<DATA_DIR>/.bg_refresh_secret`; backups que
   copiam só os dois bancos não a incluem, então um restore não recupera a
   janela de replay (o cliente precisa fazer login novamente — aceitável).
7. **Idempotência:** reserva expirada sem snapshot exige intervenção (425) ou
   nova chave; não há rotina automática de limpeza de reservas órfãs.
8. **Migração 003:** a quarentena é acionável via `bg_datas_quarentena`, mas
   não há rotina automática de correção — é preciso editar os registros e
   reiniciar. Confirmar janela de rollout em produção.

## Comando e resultado exatos (raiz do repositório)

```
$ python -m unittest discover -s backend/tests -v
...
Ran 106 tests in 25.259s

OK
```

`LASTEXITCODE=0`. O tempo varia entre execuções. Durante a execução aparece
um `DeprecationWarning` do SQLAlchemy e mensagens de stdout do teste de
configuração de certificado; não são falhas.

Revisões sucessivas acrescentaram 40 testes: logout sem refresh_token,
revogação cruzada negada, refresh concorrente, replay persistido sem cache
local, conta bloqueada/tenant desativado, logout everywhere, concorrência de
idempotência, reserva expirada (425), query string no hash, parâmetros vazios/
q malicioso/status inválido em `/api/orders`, limites de 8 MB/25 Mpx,
expiração de cache de CEP, quarentena e reaproveitamento de backup da
migração 003, ausência de token em claro em qualquer coluna do banco e
`ensure_auth_schema` concorrente/idempotente.
