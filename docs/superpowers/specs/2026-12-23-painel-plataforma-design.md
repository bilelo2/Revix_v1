# Painel da plataforma: oficinas, admins, assinaturas e suporte

## Intenção
O dono da plataforma precisa operar várias oficinas: ver e controlar cada uma, gerir quem administra a plataforma, acompanhar assinaturas e atender dúvidas e reclamações. Cobrança hoje é de teste e manual, mas a parte deve ficar pronta para ligar um provedor (Pix/boleto) depois.

## Metas / não-metas
- Metas: detalhe por oficina; admins da plataforma; planos e assinaturas manuais; chat de suporte com avisos.
- Não-metas agora: cobrança automática, app Android do painel e do chat, e-mail/WhatsApp, anexos no chat.
- Anti-meta: a plataforma nunca lê dados de domínio (O.S., financeiro, estoque) de uma oficina.

## Abordagens consideradas
1. **Tabelas novas em `usuarios.db` com SQL próprio** (padrão de `agenda_financeira.py`), módulo `painel_plataforma.py`. Escolhida: isola o painel do domínio das oficinas e não depende do ORM multi-tenant.
2. Novos modelos ORM de plataforma: exigiria ampliar a allowlist de `platform_session`; mais risco para o isolamento.
3. Serviço separado: exagero para o tamanho atual.

## Decisões
- **Oficina**: detalhe com plano, vencimento, usuários (total/ativos), último acesso (último `login` na auditoria), admins, conversas abertas. Redefinir senha de admin da oficina (provisória por padrão, sessões encerradas). Suspender com motivo (reusa `ativo=0`, que já derruba sessões); o login de oficina suspensa responde mensagem clara (o código de oficina não é segredo).
- **Admins da plataforma**: listar, criar, ativar/desativar, redefinir senha; não permite desativar a si mesmo nem o último ativo.
- **Assinaturas**: `planos(nome, preço)`, `assinaturas(oficina, plano, próximo vencimento, bloquear_atraso, dias_tolerancia)`, `pagamentos` (manual; campo `provedor_ref` reservado). "Registrar pagamento" avança o vencimento em 1 mês. Situação: EM_DIA, VENCE_EM_BREVE (≤7 dias), ATRASADA, SUSPENSA. Bloqueio por atraso é opcional por oficina (padrão desligado) e vale no login, com aviso antes.
- **Suporte**: conversa (assunto, categoria dúvida/reclamação, status aberto/resolvido) com mensagens; quem escreve pela oficina: administrador e gerente. Contadores de não lidas dos dois lados; resposta da plataforma gera aviso na oficina (sistema de avisos já existente). Atualização por consulta a cada 30 s.
- **Telas** (site): plataforma ganha Oficinas (detalhe), Admins, Assinaturas, Suporte; oficina ganha Suporte e uma faixa com a situação da assinatura.

## Ficou para quem constrói
Textos exatos das mensagens, ordem das colunas, limites de tamanho (texto do chat até 2000 caracteres).
