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
