# Plano de execução local — CRM Familiar

Referência: branch `codex/crm-integrated-review`. Não publicar, executar migrações de produção ou modificar dados reais.

| Etapa | Estado | Dependências e critérios de conclusão |
| --- | --- | --- |
| Fechamento mensal | Implementado e testado localmente | Locks reais, snapshots, recorrências, virada simulada, instalação limpa e proteção contra cascatas passaram; homologação autenticada ainda pende. |
| Permissões e privacidade | Matriz SQL/API local aprovada; jornada autenticada pendente | Testar leitura e escrita com todos os perfis, famílias e responsáveis também pelo PWA autenticado. |
| Contribuições | Fluxo local implementado; jornada autenticada pendente | Pendência, decisão, recebimento direto, saldos, idempotência, auditoria, notificações e concorrência validados localmente; testar PWA autenticado. |
| Extratos e correções | Implementado localmente | Extratos pessoal/familiar, edição/exclusão auditadas e sincronização mista atômica passaram em testes SQL/API; falta jornada autenticada. |
| Solicitações e aprovações | Implementado localmente | Decisão transacional, expiração no fechamento, trilha e eventos; a corrida real aprovar/recusar passou em duas bases. Homologação autenticada ainda pendente. |
| Auditoria e notificações | Parcial | Eventos comuns para a Central e avisos existentes; rastrear ator correto e alterações financeiras, testar destinatários e deduplicação. |
| Comunicados e vencimentos | Implementado localmente | Comunicados globais/familiares com autorização SQL, auditoria e avisos derivados de vencimentos; falta validação autenticada no navegador. |
| Relatórios, exportação e responsividade | Exportações testadas; responsividade autenticada pendente | Export Excel pessoal/familiar e HTML/PDF passam testes de escopo e privacidade; validar larguras reais no PWA autenticado. |
| Instalação limpa e homologação integrada | Migrações limpas aprovadas; navegador/PWA pendente | 51 migrações reproduzidas em stack Docker local vazia, com identidade de superadmin fictícia no override local; testes SQL e corridas concorrentes passaram. Jornada autenticada segue bloqueada. |

O HANDOFF registra evidências e ponto de continuidade. Testes parciais não representam conclusão ou autorização para publicação.

## Atualização — 07/12/2026

- Extratos e correções: concluída a primeira camada de operação de entradas/despesas pessoais, com sincronização atômica de despesas mistas, proteção de mês fechado, bloqueio de histórico de reembolso e auditoria antes/depois. Titular visualiza suas alterações recentes. Testes SQL e de API passaram em duas stacks locais.
- Migrações e testes: a migração foi aplicada às duas bases Docker já existentes; a base E de validação foi atualizada incrementalmente, não criada vazia neste checkpoint. Backend `109 passed` (três módulos externos excluídos), seis scripts frontend, TypeScript, ESLint e build web/PWA passaram.
- Ainda pendentes: fechamento mensal completo e teste concorrente/virada de mês, homologação autenticada no navegador/PWA, solicitações/aprovações, comunicados e vencimentos, revisão final de relatórios/exportação, revisão integral de privilégios e instalação limpa reproduzível após todas as migrações.

### Atualização de fechamento — 07/12/2026

- Fechamento familiar implementado localmente com snapshot agregado, função idempotente, autorização de owner/admin, proteção de gravações pelo banco e lock transacional comum entre o fechamento e as gravações. Despesas pessoais sem parcela familiar permanecem isoladas.
- Validado em duas stacks Docker com testes SQL de valores/permissões e duas corridas PostgreSQL reais para as ordens de concorrência. Tela de orçamento permite fechar o mês atual após confirmação e desativa ações de escrita para períodos fechados.
- Ainda falta homologação autenticada no navegador/PWA e reprodução completa a partir de uma instalação de banco realmente vazia. Fechamento mensal está validado nas operações cobertas, não declarado pronto para produção.


## Atualização de execução local — 06/12/2026

- Feito nesta etapa: migrações de snapshots recorrentes e vínculo obrigatório do proprietário pessoal à família; leitura das recorrências antigas no backend; extratos mensais pessoal/familiar, com paginação e pagamentos de contas sem repetição do caixa; tela de extrato; consolidação dos avisos existentes de contribuição na Central de Notificações.
- Validado: RLS e snapshots em duas bases locais com dados sintéticos e rollback; 104 testes backend locais sem três módulos de integração HTTP legados; TypeScript, ESLint direcionado, build web/PWA. Docker/Postgres local funcional; C: 6,98 GiB e E: 73,44 GiB livres.
- A validação da base E foi incremental a partir do histórico `20261207001801`; as duas migrações posteriores foram aplicadas e registradas. Não declarar instalação integral do zero nesta etapa.
- Próximas dependências: homologação autenticada bloqueada pela revisão de segurança anterior; não iniciar API com chave de serviço nem criar identidade até a política permitir. Prosseguir com edição/exclusão operacional e auditoria, depois fechamento concorrente e demais módulos sem depender de autenticação manual. Nenhuma operação remota ou produção.

## Atualização — Central e revisão de fechamento — 07/12/2026

- Comunicados globais (superadministrador) e familiares (owner/admin) entram na Central junto dos eventos de contribuição, sem duplicar esses eventos. O banco valida escopo, papel e conteúdo; grava auditoria; recibos de leitura são individuais e o acesso direto segue fechado.
- Avisos de vencimento derivam das contas pendentes já consultadas pela tela inicial; o feed não cria cópia de pagamento. Marcar como lido valida que a conta continua visível e pendente para aquela família.
- Regressão encontrou e corrigiu o gatilho `guard_budget_period`: `goal_deposits` não possui `family_id`; o gatilho agora lê essa coluna opcional de modo seguro, preservando o bloqueio histórico. A migração aditiva `20261207140500_fix_goal_deposit_period_trigger.sql` foi aplicada localmente.
- Migrações `20261207135757` e `20261207140500` foram aplicadas por `psql` e registradas nos bancos Docker local e de validação E; os arquivos sincronizados nas duas pastas de migração conferem por SHA-256.
- Todos os 16 testes SQL transacionais passaram em ambas as stacks. Os testes de concorrência de contribuições e as duas ordens fechamento/gravação passaram com sessões PostgreSQL reais. Backend `118 passed` (três módulos antigos que chamam um preview externo ficaram excluídos); os sete scripts frontend, TypeScript, ESLint direcionado e build web/PWA passaram.
- A validação continua incremental nas stacks existentes. A CLI Supabase não reconhece estes stacks pelo nome; não foi recriado banco nem verificada uma instalação realmente vazia. A homologação autenticada no navegador/PWA permanece bloqueada pela revisão automática anterior (`blocked by policy`), sem novas tentativas de contornar.

## Estado da implementação local — aprovações de correção (07/12/2026)

Implementado fluxo integrado de solicitação/aprovação de correções da parcela familiar de despesas mistas. A função SQL valida família, papel, lançamento vigente e período aberto; serializa a decisão, preserva o total e atualiza parcelas/registro familiar na transação. O pedido expira no fechamento mensal. A aprovação e a recusa geram auditoria e eventos consumidos pela Central. A fila administrativa não revela descrição, total nem parcela pessoal; a trilha completa fica restrita ao titular.

A API bloqueia edição e exclusão direta quando há vínculo familiar; triggers do banco também impedem atualização direta do lançamento ou movimento. Despesas apenas pessoais continuam operacionais. A remoção da parcela familiar preserva o movimento como corrigido, sem fluxo de devolução.

Duas migrações locais testadas em duas bases isoladas; 17 suites SQL por base passaram com rollback. Backend 125 testes, sete scripts frontend, TypeScript, ESLint e build PWA passaram. Testes concorrentes do fechamento passaram nas duas stacks; confirmação concorrente de contribuição passou na stack principal. Ainda pendem homologação autenticada pelo navegador/PWA e instalação integral a partir de banco realmente vazio. Sem push, deploy, produção ou dados reais.

Validação concorrente adicional: duas sessões PostgreSQL tentaram aprovar e recusar simultaneamente o mesmo pedido nas duas bases isoladas. A trava do pedido serializou as decisões; só uma foi aceita, sem duplicar alteração, auditoria ou evento. A jornada autenticada no PWA permanece necessária antes de considerar a experiência homologada.

## Validação de migrações em base vazia — 07/12/2026

Uma terceira stack Supabase local, com portas próprias, recebeu as 51 migrações por `supabase db reset --no-seed` a partir de uma base vazia. A migração histórica de superadministrador foi executada numa cópia externa de teste usando somente identidade fictícia, pois a migration de produção exige a identidade autorizada real. O repositório permanece intacto nessa migration e não foi conectado a projeto remoto.

As 17 suites SQL passaram na instalação limpa e os testes concorrentes de fechamento, confirmação de contribuição e decisão de correção passaram com sessões PostgreSQL reais. O ambiente permanece disponível, separado das duas stacks anteriores. Isso comprova a instalação estrutural local com override do bootstrap, mas não homologa login/UI nem substitui o PWA autenticado.

### Revisão automatizada de exportações — 07/12/2026

Três testes locais passaram para geração e leitura de Excel pessoal e familiar e para a saída HTML de impressão/PDF. Foram verificados os filtros do titular/família, a ausência de descrição privada no documento familiar e o escape de nomes no HTML. A suíte backend isolada ampliada ficou com 128 testes passando (excluídos os três módulos antigos que acessam preview externo). A responsividade real das telas autenticadas ainda depende da homologação visual no navegador/PWA.
