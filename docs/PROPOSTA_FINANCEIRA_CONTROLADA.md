# Proposta financeira controlada — para revisão

Esta proposta reúne as regras confirmadas em 06/12/2026. Sua aprovação não autoriza automaticamente publicação ou migração de produção. O texto final recebido menciona “FIM DO PROMPT”, mas essa marca não aparece como linha final no arquivo.

## 1. O que será preservado

- Login Google, convites, PWA, identidade visual, navegação e privacidade das finanças pessoais.
- Despesa da casa paga diretamente pelo integrante é registrada sem aprovação prévia: saída pessoal, despesa e contribuição familiar e realizado da categoria, sem alterar o caixa familiar. Compra mista mantém a separação e é lançada uma única vez.
- Extratos e relatórios de meses encerrados permanecem disponíveis para consulta; as autorizações de responsáveis por menores e de compartilhamento de relatórios continuam aplicáveis.
- Histórico financeiro anterior, inclusive eventuais transferências inversas e reembolsos já registrados, continua íntegro e considerado nos cálculos históricos. Nenhum dado real será apagado ou reclassificado automaticamente.

## 2. Contribuições em dinheiro

### Entrega direta ao administrador

O proprietário ou administrador autorizado registra o recebimento, seleciona o integrante contribuinte e informa valor, data e identificação da operação. A confirmação da entrega gera, em uma única transação, o crédito no caixa e o lançamento pessoal vinculado do integrante, com categoria e descrição compartilhada mínimas. O integrante é notificado. O gestor não ganha acesso ao restante das finanças pessoais do contribuinte.

### Transferência informada pelo integrante

O integrante informa uma transferência; ela fica **pendente** e não aumenta o caixa nem é considerada contribuição confirmada. Somente proprietário ou administrador autorizado pode confirmar o recebimento. A confirmação gera atomicamente o débito pessoal e o crédito familiar vinculados, registra ator e horário e notifica o integrante. A recusa registra motivo, mantém o caixa inalterado e notifica o solicitante.

**Proposta para aprovação:** enquanto pendente, mostrar o compromisso separado do saldo pessoal efetivo, sem debitar esse saldo; opcionalmente exibir um saldo projetado identificado como estimativa. Isso não presume que o dinheiro continua na conta bancária real. A contabilização efetiva ocorrerá na confirmação. Definir com o proprietário como representar o dinheiro já enviado mas ainda não recebido, sem confundir o saldo do aplicativo com o saldo bancário.

### Evitar duplicidade

Cada intenção recebe um identificador estável; confirmação bloqueia a pendência e usa chave idempotente e restrição única no banco. Repetições devolvem o mesmo resultado; duas confirmações concorrentes não geram dois créditos. Se o administrador recebeu dinheiro já informado pelo integrante, deve confirmar a pendência correspondente em vez de criar outra contribuição. A tela deve procurar pendências do integrante e alertar sobre possíveis correspondências por valor e data, sem bloquear automaticamente contribuições legítimas com valores iguais. Definir a regra final de vinculação manual e tratamento de duplicidade não percebida.

## 3. Proibição de devolução e caminhos antigos

Não permitir novas transferências do caixa para finanças pessoais, saque para uso pessoal, reembolso de despesa voluntariamente paga como contribuição, nem cancelamento unilateral de contribuição confirmada. Bloquear na interface, no backend e nas funções ou privilégios de banco, respeitando os caminhos diretos existentes. Antes disso, mapear todos os consumidores e registros antigos; manter leitura e fórmulas necessárias ao histórico.

Correção de erro de lançamento é uma operação administrativa auditada, distinta de devolução. Não implementar estorno de contribuição confirmada até aprovar uma regra técnica específica, incluindo dinheiro já usado, saldo insuficiente, concorrência e efeitos sobre meses posteriores. Registros financeiros não devem ser fisicamente apagados para corrigir uma contribuição.

## 4. Exclusão administrativa de pagamento indevido

No mês aberto, proprietário ou administrador autorizado poderá excluir operacionalmente a parcela familiar de um pagamento indevido, com justificativa obrigatória. A operação deve, atomicamente, retirar o valor da despesa familiar, da contribuição do integrante e do realizado da categoria; corrigir a saída pessoal vinculada; recalcular indicadores; registrar auditoria e notificar o titular. O saldo do caixa não muda quando a despesa foi paga diretamente com recursos pessoais.

Em despesa mista, preservar a parcela exclusivamente pessoal legítima e sua descrição privada. Uma forma proposta é manter o registro pessoal com a parcela pessoal válida e marcar a parcela familiar como excluída, com vínculo e eventos de auditoria preservados. O gestor recebe apenas dados necessários à parcela familiar. Se a descrição ou os valores não permitirem uma correção segura sem expor informação privada, impedir a operação e orientar solicitação ao titular. Testar falha de qualquer parte para garantir reversão completa.

## 5. Fechamento mensal

Meses encerrados ficam somente para consulta: bloquear criação retroativa, edição, exclusão, confirmação e aprovação que os alterem, bem como alterações do planejamento. Validar o mês de origem e de destino, a data informada e a data de efetivação no servidor e nas operações do banco. Usar America/Sao_Paulo; o frontend apenas orienta e não é a proteção principal. Restringir escrita direta nas tabelas e testar políticas e privilégios para todos os papéis.

**Proposta para aprovação:** solicitações de correção sem decisão expiram no fechamento. Transferências aguardando confirmação permanecem pendentes; quando confirmadas em mês posterior, a efetivação ocorre exclusivamente no mês vigente e preserva a data original da solicitação. Nenhuma pendência reabre o mês encerrado.

## 6. Extratos, edição e solicitações

Em Início, oferecer “Ver extrato” para a área e mês selecionados. O pessoal mostra receitas, despesas pessoais, despesas da casa, mistas, transferências pendentes e confirmadas e exclusões visíveis ao titular. O familiar mostra contribuições confirmadas, despesas diretas dos integrantes, saídas do caixa, pendências destinadas ao gestor e histórico autorizado. Valores pendentes não entram nos totais efetivos. Meses encerrados são consultáveis. Paginação e ordenação estável evitam omissões em volumes grandes.

O titular pode editar despesas exclusivamente pessoais no mês aberto. O integrante comum solicita correção quando houver parcela familiar; o original permanece intacto até a decisão de um gestor autorizado. A aprovação ou recusa verifica família, papel, versão do registro e fechamento; alteração e auditoria são atômicas. Para mistas, a parcela pessoal nunca é exposta no pedido familiar além do estritamente necessário. Exclusões operacionais preservam histórico e saem dos cálculos conforme a parcela e as regras aprovadas.

## 7. Notificações e auditoria

Notificar pessoas envolvidas e gestores autorizados sobre transferência pendente, confirmação, recusa, solicitação, aprovação ou recusa de correção e exclusão administrativa. Cada evento deve ter destinatários específicos, estado de leitura e histórico, sem detalhes pessoais indevidos. Push, som e vibração podem ser tratados em etapa futura.

Registrar identificador do lançamento, operação, autor, momento, decisão, responsável, justificativa e valores anteriores e posteriores necessários. Separar trilha pessoal da familiar, restringir acesso por família e papel e evitar descrição privada na trilha compartilhada. Salvar alteração, evento de auditoria e notificações de maneira transacional ou com mecanismo confiável de entrega posterior.

## 8. Alterações previstas e preservação

- **Telas:** estados pendente/confirmada/recusada, identificação do contribuinte, confirmação por gestor, extratos, histórico e notificações; mudanças devem respeitar o layout atual.
- **Backend:** operações específicas para solicitação, recebimento, decisão, correção e consulta; autorização por família e perfil, validação de mês, idempotência e respostas claras. Bloquear operações antigas incompatíveis.
- **Supabase:** estruturas para pendências, auditoria e notificações; funções transacionais, restrições de unicidade, controle de concorrência e políticas/privilégios mínimos. Revisar `entries` e `bill_payments`, além das funções financeiras e vínculos existentes. O desenho exato de tabelas, índices e migrações será aprovado antes da execução.
- **Migração:** inventariar e reconciliar dados históricos somente por leitura, validar backup e restauração, executar migrações aditivas em ambiente isolado e homologar compatibilidade com versões existentes. Não converter automaticamente transferências antigas confirmadas em pendências. Preparar reversão e observar cálculos antes de qualquer migração de produção.

## 9. Testes e critérios de aceite

Usar dados fictícios em ambiente isolado. Testar proprietário, administrador, integrante adulto, menor, responsável autorizado, superadministrador e usuário de outra família; consulta, inclusão, alteração e exclusão pela API e pelos caminhos de banco autorizados. Confirmar que nenhum adulto acessa dados pessoais de outro sem autorização prevista.

Exercitar recebimento direto e transferência pendente/confirmada/recusada; repetição e confirmações simultâneas; entrega direta que corresponde a uma pendência; valores iguais legítimos; datas e mudança de mês. Verificar que somente confirmação aumenta o caixa e que cada lado é registrado uma vez.

Testar despesa familiar direta, mista e exclusão administrativa, inclusive falhas intermediárias: parcela pessoal preservada quando legítima, caixa inalterado, realizado e contribuições corrigidos, notificação e auditoria, nenhuma descrição privada exposta. Testar meses encerrados, mudança da data e virada de mês em São Paulo; nenhuma operação pode alterar período encerrado.

Validar saldo transportado, relatórios anual pessoal e familiar e exportações, acesso ao histórico, notificações, login, convites, PWA e responsividade. Comparar resultados com cenários calculados manualmente e testar restauração de backup antes de publicação. Homologação e autorização do proprietário são necessárias antes da produção.

## 10. Decisões para aprovação

1. Como apresentar o saldo pessoal pendente e projetado e a data de efetivação quando o dinheiro já saiu da conta bancária.
2. Como o gestor deve associar uma entrega direta a uma pendência e tratar uma duplicidade já confirmada.
3. Regra técnica de correção administrativa de contribuição confirmada, especialmente se o caixa já utilizou o valor.
4. Tratamento de pendências e pedidos na virada do mês, incluindo criação de nova operação no mês aberto.
5. Apresentação e correção das parcelas de despesa mista, especialmente quando a parcela pessoal legítima é contestada.
6. Campos visíveis em auditoria e notificações, retenção e quem recebe cada evento.

## Aprovação de 06/12/2026

As seis decisões foram aprovadas: pendências separadas e saldo projetado; prevenção de duplicidade; nenhuma edição ou estorno de contribuição confirmada nesta etapa; correções pendentes expiram no fechamento enquanto transferências pendentes permanecem abertas e são efetivadas no mês corrente; proteção da parcela pessoal mista; auditoria e notificação obrigatórias. Central de notificações, comunicados por superadministrador e gestores familiares e avisos de vencimento também foram autorizados. Implementação e homologação permanecem em andamento.

### Atualização local — 07/12/2026

Foi implementada uma primeira camada de edição/exclusão de entradas e despesas pessoais no mês aberto. Despesas mistas sincronizam o vínculo familiar atomicamente; movimentações com pedido de reembolso associado são protegidas contra edição e exclusão; transferência e contribuição confirmadas não entram no fluxo operacional. Cada alteração grava valores anteriores/posteriores, e o titular consulta sua própria trilha sem receber metadados de idempotência. A exclusão exige confirmação na interface. Validação local passou em duas bases fictícias com rollback e nos testes de API. A etapa não está homologada por navegador autenticado e não está liberada para produção.

Também foi implementado localmente o fechamento mensal da família, com resumo agregado, proteção do banco, idempotência e serialização real entre gravações e fechamento. Só proprietário/administrador pode fechar o mês atual. Despesas pessoais puras continuam separadas; parcelas familiares ficam bloqueadas. Testes concorrentes e SQL passaram em duas stacks locais; homologação autenticada e instalação integral limpa permanecem pendentes.

## Checkpoint histórico — Estado da implementação em 06/12/2026

A regra aprovada continua sendo a referência. O bloqueio de saída inversa e de pagamento de reembolso possui proteção parcial local na API e gatilhos testados em Supabase de homologação. Não há ainda fluxo de contribuição pendente implementado, fechamento completo, preservação de recorrências ou matriz de permissões concluída. As migrações parciais não devem ser publicadas isoladamente.

Implementacao parcial local: gatilhos de fechamento protegem registros financeiros datados e entradas pessoais em seis tabelas, com testes isolados. Ainda nao equivalem a fechamento transacional completo nem preservacao de recorrencias; verificar conflitos com manutencao historica e exclusao de conta antes de homologar.

Validacao adicional no Supabase local: insercoes validas no mes aberto e privacidade de receitas para seis identidades ficticias passaram; a matriz de privacidade e o fechamento integral permanecem incompletos.

Protecao local adicional revalida periodos no fim das transacoes. Teste de virada usa relogio simulado; concorrencia, antecipacao de constraints, recorrencias e todos os fluxos financeiros permanecem pendentes. Nao equivale ao fechamento completo.

Base de pendencias criada apenas no banco local de teste; API, telas, confirmacao concorrente, recebimento direto, auditoria e notificacoes completas permanecem pendentes. O comportamento publicado/local da API atual ainda registra transferencias imediatamente; nao publicar esta etapa isolada.

Integracao local em andamento: envio gera pendencia; gestores podem confirmar, recusar ou registrar entrega direta; UI apresenta pendencias e saldo projetado. Testes automatizados e concorrencia parcial passaram, mas ainda faltam homologacao por navegador, cobertura completa de caminhos legados, auditoria/notificacoes e fechamento integral. Nao publicar como concluido.

Foi adicionada localmente auditoria de decisoes e leitura de notificacoes de contribuicao. Solicitação, ator da entrega direta, cobertura financeira integral e homologacao visual continuam pendentes; nao considerar a funcionalidade concluida.

RPC antiga de transferencia imediata foi restrita no Supabase local; a confirmacao usa funcao privilegiada com verificacao de gestor. Testes basicos e concorrencia passaram, mas revisao de todas as escritas diretas e homologacao autenticada ainda estao pendentes.

Protecao local exige vinculo confirmado para novos creditos familiares, com testes SQL e concorrencia. Protecao contra todas as escritas privilegiadas e homologacao integrada permanecem pendentes.

Instalacao limpa local adicional aplicou 36 migracoes com a variante de homologacao para superadministrador e passou oito testes SQL. O teste de privacidade exigiu correcao do trigger adiado; seguranca de todas as operacoes e homologacao por navegador permanecem pendentes.

A tabela de pendencias foi protegida contra escrita direta do papel da API e recebeu auditoria de solicitacao no ambiente local. A auditoria ainda precisa identificar o administrador iniciador em entrega direta; validacao integral, notificacoes unificadas e homologacao continuam pendentes.

## Conferência de implementação — 07/12/2026

Este checkpoint substitui os estados “em andamento” e “pendente” descritos nos registros datados de 06/12 e checkpoints anteriores; esses trechos foram mantidos como histórico. No código e no Supabase local, estão implementados os fluxos de fechamento transacional, recorrências históricas, restrições de cascata, contribuições pendentes e confirmação, extratos, operações pessoais auditadas, correção aprovada de despesas mistas, notificações internas, comunicados, avisos de vencimento e exportações anuais. As proteções financeiras e as políticas foram exercitadas com dados fictícios.

A API atual não aceita novos pedidos ou pagamentos de reembolso e não permite transferir dinheiro do caixa familiar para as finanças pessoais. As rotas antigas de pagamento retornam 403 e os gatilhos/constraints locais rejeitam as gravações incompatíveis. A listagem antiga é somente leitura e as estruturas e cálculos permanecem para preservar o histórico; não são uma funcionalidade operacional disponível na interface.

Verificação desta conferência: 128 testes de backend passaram (10 avisos de depreciação; três módulos legados direcionados a preview externo foram excluídos), sete scripts frontend, TypeScript, ESLint direcionado, build web/PWA, 17 suites SQL e três testes concorrentes passaram no Supabase local limpo. Estes resultados não equivalem à homologação visual e autenticada no PWA. Essa homologação permanece bloqueada por revisão automática de segurança (`blocked by policy`) e não foi contornada. Push, publicação, migração remota e escrita em dados reais não foram executados.

Registro histórico de 06/12: restrições locais de chaves estrangeiras ainda não cobriam todas as cascatas e o fluxo de desativação ainda precisava de implementação. O estado posterior está registrado na conferência de 07/12 acima.


## Estado técnico local — 06/12/2026

- Planejamento recorrente: snapshots por família/referência/ano/mês são capturados antes de uma mudança e prevalecem apenas quando não existe valor mensal explícito. O valor recorrente atual segue editável para períodos abertos; não há reconstrução retroativa de alterações anteriores à migração.
- Isolamento: titular só pode escrever planejamento pessoal numa família de que participa. Políticas de leitura de responsável por menor permanecem separadas; testes com identidades, famílias e dados sintéticos passaram nas duas bases locais.
- Extratos: endpoints de leitura pessoal/familiar trazem lançamentos confirmados e pendências com status distinto; itens pessoais não entram no extrato familiar. Pagamentos de contas são incluídos; a saída de caixa correspondente não é duplicada.
- Notificações: a Central consome eventos existentes de contribuição e altera o `read_at` do evento, sem criar outra cópia do aviso. Comunicados gerais/familiares, push e avisos automáticos de vencimento ainda não foram implementados.
- Limites: endpoints e UI não foram homologados em sessão autenticada; três testes legados apontam para preview externo e ficaram fora do conjunto isolado. Fechamento integral, auditoria operacional e edição/exclusão continuam pendentes.

## Registro de execução local — 07/12/2026

- Fechamento familiar transacional e proteção de recorrências foram exercitados com concorrência real no Postgres local. Edição/exclusão de lançamentos pessoais tem trilha antes/depois e sincroniza despesas mistas na mesma transação. As migrações correspondentes são locais e não foram publicadas.
- A Central foi ampliada para comunicados globais/familiares e avisos derivados de vencimentos; contribuições mantêm a tabela de eventos original. Papéis são verificados na API e novamente pelas funções SQL; comunicados registram auditoria e recibos de leitura são separados por usuário.
- A regressão corrigiu um acesso inválido a `family_id` no gatilho de fechamento de `goal_deposits`, que só contém `goal_id`. Todos os SQL transacionais e concorrência local passaram após o ajuste.
- Status: mudanças implementadas e testadas apenas em dois bancos Docker isolados já existentes; não houve implantação limpa completa nem homologação autenticada no PWA, push, produção ou alteração de dados reais. Permanecem pendentes pedidos/aprovações, homologação autenticada e instalação integral das migrações desde zero.

## Solicitações de correção de despesas familiares — implementação local

A etapa aprovada para correção de despesas mistas foi implementada localmente. Mudanças que alterem a parcela familiar exigem pedido justificado e decisão de owner/admin; o lançamento permanece original enquanto pendente. Aprovação ajusta a divisão pessoal/familiar de forma transacional, preserva o total pago e escreve auditoria. Recusa não altera valores. Remover a parcela familiar deixa movimento histórico marcado como corrigido, sem devolução de dinheiro. A API e o banco bloqueiam edição/exclusão direta de despesas vinculadas à família.

Privacidade: a fila administrativa recebe somente a parcela familiar anterior/nova, motivo, solicitante, categoria e data. Descrição privada, total completo e valor pessoal ficam na fotografia de auditoria acessível apenas pelo titular. Eventos existentes se integram à Central sem duplicar notificações.

Testes locais aprovados: 125 backend; sete scripts frontend; TypeScript, ESLint focal, build web/PWA, 17 arquivos SQL em duas stacks locais e concorrência PostgreSQL real de fechamento/confirmacão. Homologação visual autenticada e instalação limpa completa ainda não foram obtidas. Nenhuma publicação ou escrita em produção.

Também foram testadas decisões concorrentes em duas conexões reais do PostgreSQL local. Uma aprovação prevaleceu e a recusa simultânea foi rejeitada como decisão duplicada; os totais mantiveram a soma original e nenhum evento/auditoria de decisão duplicado foi criado.

A reprodução limpa do banco foi validada em uma terceira stack Docker local: 51 migrações, 17 suites SQL e corridas reais de fechamento/contribuições/correções. A migration de superadministrador foi usada em cópia externa somente com identidade fictícia para que nenhum dado/usuário real fosse introduzido. As duas bases anteriores foram preservadas. Homologação autenticada pelo navegador/PWA segue pendente por bloqueio automático de segurança.

As exportações anuais existentes receberam três testes automatizados: duas planilhas Excel são geradas e reabertas, e o HTML de impressão é checado contra vazamento de descrição pessoal e injeção de conteúdo. Os testes passaram. Isso valida formato/escopo dos arquivos e não substitui revisão visual das páginas em viewport autenticado.
