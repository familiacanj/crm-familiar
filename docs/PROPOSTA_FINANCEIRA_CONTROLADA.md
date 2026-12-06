# Proposta financeira para aprovação

Esta proposta não altera o banco nem autoriza publicação. Os detalhes abaixo precisam ser aprovados antes da implementação.

## Extratos

Na área Início, adicionar uma ação “Ver extrato” ao resumo selecionado e manter o seletor de mês. O extrato pessoal reúne receitas, despesas com parcelas pessoal/casa e transferências enviadas, restrito ao titular e às autorizações existentes para menores ou relatórios. O familiar reúne movimentos compartilhados e descrições sanitizadas. Meses encerrados permanecem consultáveis. Ordenar por data e identificador estável, com paginação e valores negativos/positivos explícitos; não somar a parcela familiar como entrada de caixa.

## Fechamento e controle de acesso

Usar o mês vigente em America/Sao_Paulo para conferir o período original e o novo período em toda edição, exclusão ou decisão. O servidor e funções transacionais devem aplicar a mesma regra, incluindo acessos diretos ao banco. Transferências e lançamentos vinculados devem ser bloqueados de forma consistente. Planejamento de orçamento e lançamentos financeiros são estruturas distintas: definir explicitamente se o bloqueio de períodos antigos cobre ambos antes de mudar o comportamento. Reduzir os privilégios diretos de escrita em entries e bill_payments e testar RLS e API com todos os papéis. Não depender do relógio ou do controle da tela.

## Edição e exclusão

Lançamentos exclusivamente pessoais podem ser alterados pelo titular durante o mês vigente. Uma exclusão operacional marca o registro e remove-o dos cálculos, preservando versão anterior e autor. Em lançamentos familiares, somente gestor autorizado pode aplicar mudança. Operações devem ser atômicas, com bloqueio das linhas envolvidas, validação de período e família, controle de versão para evitar edição concorrente e idempotência em repetição. Recálculos de mês, ano e saldos transportados devem excluir itens operacionalmente excluídos.

## Despesas mistas

Manter um lançamento pessoal e seu movimento familiar vinculado. Alterações exclusivamente pessoais não podem modificar o valor familiar. Mudanças que afetem valor familiar, data, categoria ou exclusão da parcela compartilhada exigem autorização familiar e atualização atômica dos dois lados. A auditoria compartilhada registra somente dados familiares; a descrição pessoal fica privada. Definir com o produto como tratar uma exclusão parcial e um total que deixe de fechar antes de implementar.

## Transferências e reembolsos antigos

Bloquear novas operações família→pessoal na API e na função de banco, preservando registros históricos e leitura dos cálculos. Desativar a criação de novos reembolsos e pagamentos relacionados ao fluxo antigo após mapear dependências, sem apagar tabelas ou dados. Uma correção de contribuição incorreta deve ser um ajuste administrativo auditado, não um pagamento de volta: reverter contabilmente o lançamento errado dentro do mês, com checagem de saldo e transação única. A regra para dinheiro já utilizado e eventual saldo negativo exige decisão explícita antes da implementação.

## Solicitações e auditoria

Criar pedido com identificador, família, lançamento, proposta limitada à parcela compartilhada, justificativa, versão original e estados pendente/aprovado/recusado/expirado. Um gestor autorizado decide; o original permanece intacto até aprovação. Na aprovação conferir novamente papel, versão e mês; registrar decisão e aplicar a alteração atomicamente. Proposta para aprovação: pedidos ainda pendentes ao fechar o mês expiram sem alterar o lançamento; consultar histórico continua permitido.

Registrar eventos imutáveis de criação, solicitação, decisão, edição e exclusão, com ator, momento, motivo e dados anteriores/posteriores estritamente necessários. Manter trilhas pessoais e familiares separadas, sem expor descrições privadas de adultos. Notificações devem atingir somente solicitante e gestores autorizados.

## Validação antes de publicar

Em ambiente isolado, usar proprietários, administradores, adultos, menores, responsáveis, superadministrador e outra família. Testar API e acesso direto, meses atuais/passados/futuros, mudança de data, concorrência, idempotência, saldos, reversão, privacidade, exportações e falhas no meio da transação. Confirmar restauração de backup antes de migrar. Publicação depende de homologação e autorização separada.
