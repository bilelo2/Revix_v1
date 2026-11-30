# Vercel + Railway: configurar o login do Revix

A Vercel publica o React, mas o proxy do Vite em `vite.config.ts` funciona **somente em desenvolvimento**. Para produção, o frontend agora aceita uma URL pública do backend.

## 1. Railway
- Confirme que o serviço FastAPI está online e abre `https://SEU-SERVICO.up.railway.app/api/health`, retornando JSON com `ok: true`.
- Configure a variável `BG_CORS_ORIGINS` na Railway para a origem exata do site, por exemplo: `https://seu-revix.vercel.app` (sem barra final). Separe várias origens com vírgula. Não use `*` para acesso autenticado.
- Confirme que a instância da Railway utiliza um banco de usuários persistente; caso contrário, sessões podem ser invalidadas no reinício. Não execute rotinas que recriem o esquema nem envie credenciais ao GitHub.

## 2. Vercel
- Abra Project > Settings > Environment Variables.
- Adicione `VITE_API_BASE_URL` com a origem HTTPS pública da Railway, **sem** `/api` no final; exemplo: `https://seu-servico.up.railway.app`.
- Aplique à opção Production (e Preview, se necessário) e faça um novo Deploy. Variáveis `VITE_*` são públicas no bundle; **nunca coloque senhas, tokens ou URLs de PostgreSQL**.
- Em Project Settings, Root Directory deve ser `frontend`. Build: `npm run build`, Output: `dist`.
- Se configurar cache de npm nas variáveis de ambiente, use `NPM_CONFIG_CACHE` (ex.: `/tmp/npm-cache`). `NPM_CONFIG_CACHE_DIR` não é reconhecida pelo npm: remova-a do painel da Vercel caso esteja definida.

## 3. Verificações
1. Abra `https://SEU-SERVICO.up.railway.app/api/health`; resposta deve ser JSON.
2. Abra a página da Vercel, DevTools > Network e clique em Entrar.
3. `POST https://SEU-SERVICO.up.railway.app/api/auth/login` deve retornar 200 com token para credenciais válidas; um 401 nessa rota indica problema de usuário/senha/estado da conta no backend.
4. `GET .../api/auth/me` deve retornar 200 com `Authorization: Bearer ...`. Se login for 200 e /auth/me for 401, inspecione armazenamento de sessão no Railway e logs sem divulgar tokens.
5. Erro de CORS indica divergência entre a origem da Vercel e `BG_CORS_ORIGINS`; resposta HTML indica caminho incorreto (como uma rota da Vercel em vez do FastAPI).

Este patch configura o endereço do backend e torna erros mais claros. Não altera contas, senhas, esquema SQL nem o ambiente de produção automaticamente.
