# Plano de execução local — CRM Familiar

Referência: branch `codex/crm-integrated-review`. Não publicar, executar migrações de produção ou modificar dados reais.

| Etapa | Estado | Dependências e critérios de conclusão |
| --- | --- | --- |
| Fechamento mensal | Parcial | Proteger todas as gravações e cascatas, virada e concorrência; testar transações reais, inclusive histórico de recorrências. |
| Permissões e privacidade | Parcial | Testar leitura e escrita com todos os perfis, famílias e responsáveis, pela API e pelo banco. |
| Contribuições | Parcial | Pendência, decisão, recebimento direto, saldos, idempotência, auditoria e notificações completos; testar concorrência e jornadas autenticadas. |
| Extratos e correções | Pendente | Contribuições e proteção de período; testar edição, exclusão operacional e divisão mista com atomicidade. |
| Solicitações e aprovações | Pendente | Extratos, integridade de vínculos e fechamento; testar decisões simultâneas e privacidade. |
| Auditoria e notificações | Parcial | Eventos comuns para a Central e avisos existentes; rastrear ator correto e alterações financeiras, testar destinatários e deduplicação. |
| Comunicados e vencimentos | Pendente | Central e permissões; testar destinatários, leitura e datas. |
| Relatórios, exportação e responsividade | Pendente | Cálculos e histórico estabilizados; testar resultados e telas. |
| Instalação limpa e homologação integrada | Pendente | Reproduzir todas as migrações, executar regressão e validar navegador e PWA com identidades fictícias. |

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
