# Especificação do HelpDesk

## 1. Visão do projeto

**Nome:** HelpDesk.

**Objetivo:** construir um sistema web profissional e funcional de gerenciamento de chamados de suporte técnico, destinado a empresas e departamentos de TI.

O projeto será utilizado como portfólio, demonstrando conhecimentos de desenvolvimento full stack, APIs REST, bancos relacionais, arquitetura de software, segurança, testes e boas práticas.

O sistema deve ser funcional, não apenas uma demonstração visual.

## 2. Stack tecnológica

- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy, Alembic
- **Banco de dados:** PostgreSQL
- **Frontend:** HTML5, CSS3, JavaScript, Bootstrap, Chart.js
- **Segurança:** JWT e controle de acesso por papéis (RBAC)
- **Qualidade e infra:** Pytest, HTTPX, Docker Compose

Preserve a arquitetura e a separação de responsabilidades existentes.

Verifique a compatibilidade das dependências com a versão do Python utilizada antes de consolidar novas dependências.

## 3. Perfis e permissões

### Funcionário

- Realizar login.
- Abrir chamados.
- Visualizar apenas seus próprios chamados.
- Acompanhar o status e histórico público.
- Adicionar comentários públicos.
- Visualizar a solução registrada.
- Avaliar o atendimento quando o recurso de avaliação estiver disponível.
- Não atribuir chamados, alterar prioridades administrativas ou acessar notas internas.

### Técnico

- Visualizar chamados disponíveis e atribuídos a si.
- Assumir chamados disponíveis.
- Atualizar o status dos chamados sob sua responsabilidade.
- Registrar diagnósticos e soluções.
- Adicionar comentários públicos e notas internas.
- Resolver chamados.
- Visualizar informações operacionais necessárias ao atendimento.

### Administrador

- Gerenciar usuários e perfis.
- Gerenciar categorias.
- Visualizar todos os chamados.
- Atribuir e reatribuir chamados.
- Gerenciar prioridades.
- Acompanhar técnicos e indicadores.
- Visualizar relatórios, dashboard e SLA.
- Acompanhar o histórico de alterações.

Todas as permissões devem ser verificadas no backend, independentemente das restrições da interface.

## 4. Chamados

Cada chamado deverá possuir, no mínimo:

- Identificador interno.
- Identificador público único, como HD-000001.
- Título.
- Descrição.
- Categoria.
- Prioridade.
- Status.
- Funcionário solicitante.
- Técnico responsável, quando atribuído.
- Data de criação.
- Data da última atualização.
- Data da primeira resposta, quando aplicável.
- Data de resolução, quando aplicável.
- Diagnóstico, quando aplicável.
- Descrição da solução.

### Prioridades

- LOW.
- MEDIUM.
- HIGH.
- CRITICAL.

### Status

- OPEN.
- IN_PROGRESS.
- WAITING_USER.
- WAITING_THIRD_PARTY.
- RESOLVED.
- CLOSED.

### Regras de negócio

- Novos chamados começam como OPEN.
- Apenas usuários autorizados podem assumir ou atribuir chamados.
- Impedir que dois técnicos assumam simultaneamente o mesmo chamado.
- Validar as transições de status permitidas.
- Não permitir resolução sem descrição da solução.
- Registrar automaticamente a data de resolução.
- Preservar o histórico das alterações.
- Impedir acesso indevido aos chamados de outros funcionários.
- Definir e documentar as transições, condições de fechamento e eventuais regras de reabertura antes da implementação.

### Ciclo de vida

| Estado atual | Próximo estado | Condição |
| --- | --- | --- |
| OPEN | IN_PROGRESS | O técnico assume o chamado disponível ou inicia o atendimento de um chamado já atribuído a si. A atribuição administrativa, por si só, mantém o chamado aberto. |
| IN_PROGRESS | WAITING_USER ou WAITING_THIRD_PARTY | O técnico responsável sinaliza de quem depende a continuidade do atendimento. |
| WAITING_USER ou WAITING_THIRD_PARTY | IN_PROGRESS | O técnico responsável retoma o atendimento. |
| IN_PROGRESS | RESOLVED | O técnico responsável informa uma solução com conteúdo. O sistema grava a data de resolução. |
| RESOLVED | CLOSED | O solicitante confirma a solução ou um administrador encerra o chamado. |
| RESOLVED | IN_PROGRESS | O solicitante ou um administrador reabre o chamado quando o problema persiste, antes do fechamento. |

O estado CLOSED é definitivo. Na reabertura, o chamado mantém o técnico responsável e a data da primeira resposta. A solução e a data de resolução atuais são limpas para permitir uma nova resolução. O histórico preserva o atendimento anterior quando a auditoria estiver integrada.

A primeira entrada em IN_PROGRESS registra a primeira resposta. A atribuição ou reatribuição administrativa exige um usuário com perfil técnico e se aplica a chamados abertos ou em atendimento, inclusive durante a espera. O técnico responsável pode registrar diagnóstico nesses mesmos estados. Um chamado fechado não aceita alterações.

O identificador público é gerado pelo banco a partir do ID interno, com o prefixo HD- e pelo menos seis dígitos.
O funcionário autenticado é o solicitante na abertura. A prioridade inicial é MEDIUM e pode ser alterada depois por um administrador.

### Consulta de chamados

Lista e detalhe aplicam o mesmo recorte por perfil. Funcionários veem os próprios chamados. Técnicos veem os chamados OPEN sem responsável e os atribuídos a si. Administradores veem todos. Um chamado fora do recorte retorna HTTP 404, assim como um código inexistente.

A lista permite filtrar por status, prioridade e categoria, pesquisar por título ou código público e paginar por limite e deslocamento. O filtro `queue` recorta os disponíveis (`available`) ou os atribuídos ao próprio usuário (`mine`) dentro da visibilidade do perfil.

O detalhe inclui a descrição e a solução registrada. O diagnóstico é visível no detalhe apenas para administradores e para o técnico responsável.

## 5. Categorias

Permitir o gerenciamento administrativo das categorias de chamados.
Usuários autenticados podem consultar as categorias. Administradores podem criar, renomear e excluir categorias. Categorias vinculadas a chamados devem ser preservadas.

Exemplos:

- Hardware.
- Software.
- Redes.
- Acessos e permissões.
- Impressoras.
- Sistemas internos.
- Outros.

Esses exemplos podem ser utilizados como categorias iniciais, não como chamados fictícios para simular métricas.

## 6. Comentários e notas internas

Implementar comentários públicos acessíveis aos usuários autorizados a visualizar o chamado.

Implementar notas internas acessíveis somente aos técnicos e administradores autorizados.

Cada registro deve conter autoria, conteúdo e data de criação.

Notas internas não devem ser retornadas nas respostas destinadas aos funcionários.

## 7. Histórico e auditoria

Registrar automaticamente eventos relevantes:

- Criação do chamado.
- Atribuição e reatribuição.
- Mudanças de status.
- Mudanças de prioridade.
- Resolução.
- Outras alterações relevantes.

Registrar autor, chamado relacionado, tipo de evento, data e hora e valores anteriores e posteriores, quando aplicável.

Garantir consistência transacional entre as alterações e seus registros de auditoria.

Apresentar uma timeline na página de detalhes do chamado, respeitando a visibilidade de cada evento.

## 8. Dashboard

O dashboard usa dados do PostgreSQL. As telas **Visão geral** e **Relatórios** seguem o frontend aprovado em `helpdesk-prototipo`, conforme a referência registrada no AGENTS.md. Os relatórios usam Chart.js e oferecem também as tabelas de dados previstas no protótipo.

### Visibilidade por perfil

| Perfil | Visão geral | Relatórios |
| --- | --- | --- |
| Funcionário | Chamados abertos pela própria conta. | Acesso negado. |
| Técnico | Chamados atribuídos à própria conta e chamados `OPEN` sem responsável, inclusive nas contagens. | Acesso negado. |
| Administrador | Todos os chamados. | Todos os chamados dentro dos filtros selecionados. |

O backend aplica o recorte de acesso antes de agregar ou listar dados. A API de relatórios devolve HTTP 401 para requisições sem autenticação válida e HTTP 403 para perfis sem acesso.

### Visão geral

| Elemento | Definição no recorte do perfil |
| --- | --- |
| Abertos | Quantidade com status atual `OPEN`, inclusive chamados já atribuídos que ainda aguardam o início do atendimento. |
| Em andamento | Quantidade com status atual `IN_PROGRESS`. As duas esperas têm contagens próprias por status. |
| Resolvidos hoje | Quantidade com status atual `RESOLVED` ou `CLOSED` e `resolved_at` no dia corrente em `America/Sao_Paulo`, inclusive chamados abertos em dias anteriores. O fechamento preserva a data de resolução. |
| Meus chamados | Total de chamados abertos pelo funcionário, em qualquer status. O cartão aparece no perfil de funcionário. |
| Chamados recentes | Até sete chamados ordenados por `created_at` decrescente, com desempate pelo ID decrescente. |
| Atividades recentes | Até 16 entradas do histórico em ordem decrescente de data, com desempate determinístico por ID e tipo. O painel mostra as quatro primeiras e permite expandir as demais. Atribuições, diagnósticos e notas internas seguem a regra do histórico. |
| SLA dentro do prazo | Cartão para técnico e administrador. Representa a porcentagem dos chamados ativos autorizados com os dois marcos dentro do prazo, segundo a política da seção 9. Quando o denominador for zero, exibe `—`. |

O cartão de SLA mantém o percentual e a contagem visíveis e inclui o botão **PRAZOS**. Ao abrir a janela, técnicos e administradores consultam os limites de primeira resposta e de resolução das quatro prioridades. A consulta usa a mesma política dos relatórios, com as permissões de acesso a Relatórios preservadas.

### Filtros dos relatórios

- Período de abertura de 7, 30 ou 90 dias de calendário, ou todo o período. O padrão é **Últimos 30 dias**, incluindo hoje. Use `created_at` no intervalo entre a meia-noite local do primeiro dia e a meia-noite local seguinte a hoje, com início inclusivo e fim exclusivo. O calendário usa `America/Sao_Paulo`, e as comparações usam os instantes correspondentes no PostgreSQL.
- Categoria por `category_id`, prioridade atual e técnico por `assignee_id` atual. A opção **Sem responsável** seleciona `assignee_id IS NULL`. Os filtros preenchidos são combinados com `AND` e afetam todos os indicadores e gráficos.
- As contagens refletem o estado atual dos chamados que foram abertos no período. A reatribuição e a mudança de prioridade alteram seus respectivos agrupamentos. Por exemplo, um chamado aberto há uma semana e resolvido hoje conta entre os resolvidos do relatório de 30 dias e em **Resolvidos hoje** na Visão geral.

### Indicadores e gráficos dos relatórios

| Indicador | Fórmula ou agrupamento no recorte filtrado |
| --- | --- |
| Total de chamados | `COUNT(*)`, com uma ocorrência por chamado. |
| Abertos e em andamento | Contagens de `OPEN` e `IN_PROGRESS`, respectivamente. A distribuição por status agrupa pelos seis estados do ciclo de vida. |
| Resolvidos | Contagem dos chamados em `RESOLVED` ou `CLOSED` com `resolved_at` preenchido. Um chamado reaberto volta a contar após nova resolução. |
| Críticos | Contagem dos chamados com prioridade atual `CRITICAL`, em qualquer status. |
| Tempo médio de resolução | Média de `resolved_at - created_at` sobre o mesmo conjunto do indicador **Resolvidos**. A duração usa horas corridas desde a abertura original, inclusive esperas e reaberturas. A interface exibe horas com até uma casa decimal e usa `—` quando nenhum chamado entra na média. |
| Chamados por categoria | Contagem por `category_id`, com o nome atual da categoria. Gráfico de barras. |
| Chamados por prioridade | Contagem pela prioridade atual. Gráfico de rosca. |
| Chamados por técnico | Contagem por `assignee_id`, com um grupo para **Sem responsável**. Técnicos com nomes iguais permanecem em grupos distintos pelo ID. Gráfico de barras. |
| Aberturas por dia | Contagem por dia local de `created_at`, em ordem crescente de data. No intervalo fixo com resultados, dias sem aberturas contam zero. Em **Todo o período**, a série contém os dias com aberturas. Gráfico de linha. |

Um recorte vazio retorna contagens zero, média ausente e séries vazias. As somas das distribuições por status, categoria, prioridade, técnico e dia conferem com o total filtrado. A API usa apenas registros reais do PostgreSQL. A tela de Relatórios termina nos gráficos ou na mensagem de resultado vazio. A tabela **Prazos de SLA** continua disponível pelo botão **PRAZOS** na Visão geral. A exportação de relatórios segue como funcionalidade secundária.

### Exemplo de conferência

Considere cinco chamados abertos no mesmo dia local, um `OPEN`, um `IN_PROGRESS`, um `WAITING_USER`, um `RESOLVED` após duas horas e um `CLOSED` após ter sido resolvido em seis horas. Se dois têm prioridade crítica, o relatório desse dia retorna total **5**, abertos **1**, em andamento **1**, resolvidos **2**, críticos **2** e tempo médio de **4 h**. Com um chamado sem responsável e dois para cada um de dois técnicos, o agrupamento por técnico retorna **1**, **2** e **2**. Ao reabrir o chamado resolvido em duas horas, o total continua **5**, em andamento passa a **2**, resolvidos cai para **1** e a média passa a **6 h**.

## 9. SLA

### Prazos aprovados

Cada chamado tem dois vencimentos independentes, gravados em `tickets.first_response_due_at` para a primeira resposta e `tickets.resolution_due_at` para a resolução. Ambos começam na abertura original (`created_at`) e usam a prioridade atual.

| Prioridade | Primeira resposta | Resolução |
| --- | --- | --- |
| CRITICAL | 15 minutos | 4 horas |
| HIGH | 1 hora | 8 horas |
| MEDIUM | 4 horas | 24 horas |
| LOW | 8 horas | 48 horas |

### Contagem e ciclo do chamado

- Some a duração de cada marco a `created_at` em horas corridas, incluindo noites, fins de semana e feriados. Por exemplo, 24 horas equivalem a 1.440 minutos de tempo decorrido. Use instantes com fuso horário, sem arredondar as comparações. O calendário comercial fica para uma evolução futura.
- Cada chamado começa com prioridade `MEDIUM`. Ao alterar a prioridade, recalcule **ambos os vencimentos** a partir da abertura, inclusive para marcos já cumpridos. As datas dos atendimentos e o histórico permanecem intactos. A nova prioridade pode mudar a classificação de uma resposta ou resolução passada.
- Aplique a mesma regra aos chamados existentes, usando a abertura, a prioridade e as datas já registradas. A data de implantação do SLA não reinicia a contagem.

| Ação ou transição | Efeito nos prazos |
| --- | --- |
| Atribuir, reatribuir, comentar, registrar nota ou diagnóstico | Preserva os dois prazos. Essas ações, por si só, não registram a primeira resposta. |
| Assumir o chamado ou iniciar o atendimento atribuído | A primeira entrada em `IN_PROGRESS` grava `first_response_at`. A resolução continua contando desde a abertura. |
| Aguardar usuário ou terceiro e retomar o atendimento | A contagem continua em `WAITING_USER` e `WAITING_THIRD_PARTY`. A retomada preserva a primeira resposta. |
| Resolver | A entrada em `RESOLVED` grava `resolved_at`. O tempo até a confirmação do solicitante não altera o resultado enquanto o chamado permanecer resolvido. |
| Fechar | `CLOSED` é definitivo. A primeira resposta, a data da solução e os vencimentos são preservados. |
| Reabrir | A volta de `RESOLVED` para `IN_PROGRESS` preserva a primeira resposta e limpa a resolução atual. O prazo de resolução volta a ser avaliado desde a abertura, incluindo o tempo que o chamado passou resolvido. Pode estar vencido já na reabertura. A solução anterior fica no histórico. |

### Classificação dos marcos e indicador

Para cada marco, compare o vencimento com a data registrada (`first_response_at` ou `resolved_at`). Se o marco estiver pendente, use o instante atual. Confira os dois marcos com o mesmo instante de referência.

| Situação | Regra por marco |
| --- | --- |
| Violado | O instante comparado é posterior ao vencimento. |
| Próximo do vencimento | O marco está pendente e restam entre 0% e 20% da duração, inclusive. |
| Dentro do prazo | O marco foi cumprido até o vencimento, inclusive, ou ainda restam mais de 20% da duração. |

A situação do chamado é a mais grave entre os dois marcos. Uma primeira resposta atrasada mantém o chamado como violado mesmo que a resolução ocorra no prazo, considerando a mesma prioridade.

O cartão **SLA dentro do prazo** segue o recorte de acesso da seção 8. O denominador inclui os chamados visíveis em `OPEN`, `IN_PROGRESS`, `WAITING_USER` e `WAITING_THIRD_PARTY`. O numerador inclui somente os ativos com os dois marcos **Dentro do prazo**. Chamados em alerta permanecem no denominador. Exiba o percentual arredondado ao inteiro mais próximo ou `—` quando não houver ativos.

No detalhe, **Prazos de atendimento** mostra a situação geral e, para cada marco, o vencimento, a data do registro quando disponível e a situação. Administradores e técnicos veem o painel apenas nos chamados a que têm acesso. O técnico pode consultar o SLA na fila disponível antes de assumir o chamado. O acesso ao diagnóstico e às notas internas continua restrito. O funcionário mantém o cartão **Meus chamados** e não recebe os dados de SLA.

### Exemplos para conferência

- Um chamado crítico aberto às 09:00 entra em alerta de primeira resposta às 09:12. Um atendimento iniciado exatamente às 09:15 cumpre o prazo. A resolução entra em alerta às 12:12 e vence às 13:00. Se o chamado for resolvido às 12:30 e reaberto às 13:01, a resolução já estará atrasada.
- Um chamado médio aberto às 09:00 e atendido às 09:20 cumpriu o prazo inicial. Se a prioridade mudar para crítica, o novo limite de resposta será 09:15 e a primeira resposta passará a constar como violada.
- Entre quatro chamados ativos, dois dentro do prazo, um próximo do vencimento e um violado resultam em **50%** no cartão.

## 10. Notificações

Implementar notificações internas no sistema para eventos relevantes:

- Novo chamado.
- Atribuição de chamado.
- Alteração de status.
- Novo comentário.
- Resolução.
- SLA próximo do vencimento.
- SLA violado.

Permitir marcar notificações como lidas.

Os avisos de atividade são gravados na mesma transação do chamado ou comentário. O autor da ação fica fora dos destinatários. A abertura gera avisos para administradores e técnicos da fila disponível. As demais ações seguem o vínculo atual com o chamado.

| Evento | Destinatários |
| --- | --- |
| Atribuição ou reatribuição | Solicitante, novo técnico responsável e administradores |
| Mudança de status, resolução, reabertura ou comentário público | Solicitante, técnico responsável e administradores |
| Primeira resposta ou resolução em alerta ou vencida | Administradores e técnico responsável |

Cada evento ou comentário público gera no máximo um aviso por destinatário. Ao assumir um chamado, a atribuição e a mudança de status são eventos distintos. O aviso de atribuição é genérico. Notas internas, diagnósticos e alterações de prioridade não geram avisos de atividade. A nova prioridade pode mudar o estado dos prazos.

O servidor verifica os marcos pendentes dos chamados ativos ao iniciar e a cada 30 segundos. Cada destinatário recebe no máximo um alerta por chamado, marco e situação de SLA, inclusive após reabertura. A verificação usa a situação atual da seção 9. Não há recuperação de eventos anteriores à implantação ou de alertas que já passaram.

O sino mostra o total de avisos não lidos, limitado visualmente a **99+**. Em **Suporte → Notificações**, a conta pode consultar seu histórico do mais recente ao mais antigo, abrir um chamado e marcar avisos como lidos individualmente ou em lote. Abrir o chamado preserva o estado de leitura. Se o acesso ao chamado for revogado, o aviso de atividade mostra **Chamado indisponível** sem código, título ou link. Os alertas de SLA exigem que a conta ainda seja de administrador ou do técnico responsável.

E-mail e outros canais externos ficam como evoluções futuras.

## 11. Interface visual

O HelpDesk deverá possuir aparência de um software SaaS profissional e moderno.

O frontend em `helpdesk-prototipo` permanece como referência visual, com os ajustes solicitados para o login, o cartão de SLA e o detalhe do chamado. O login segue a imagem fornecida pelo usuário, com fundo azul-marinho, headset, marca HelpDesk, campos de e-mail e senha com ícones e botão **Entrar**. A composição centralizada adapta-se ao computador e ao celular. O controle de visibilidade da senha começa com a senha oculta e volta a ocultá-la ao enviar o formulário.

No detalhe do chamado, **Histórico do chamado** pode ser recolhido e exibe três eventos por página, dos mais recentes aos mais antigos. Mensagens e dados adicionais podem ser expandidos no próprio evento. **Comentários** fica no fim da coluna principal no computador e depois dos dados e prazos no celular. Conversas longas têm rolagem interna. **Dados do chamado** omite a primeira resposta, que permanece disponível nos prazos de SLA e no histórico conforme as permissões.

O cartão **Prazos de atendimento** começa recolhido ao abrir um chamado. O título, a situação geral do SLA e a seta permanecem visíveis. Clicar no cabeçalho expande ou recolhe os dois prazos. **Premissas do SLA** continua com abertura independente. A atualização automática preserva a escolha do usuário.

As etiquetas de prioridade e status usam fundo suave, cantos arredondados, ponto colorido e texto. As prioridades seguem as cores da tabela de prazos, com **Baixa** em cinza azulado, **Média** em azul, **Alta** em laranja e **Crítica** em vermelho. O status **Aberto** usa verde-claro.

Diretrizes:

- Interface limpa e consistente.
- Sidebar de navegação.
- Cabeçalho com informações do usuário.
- Cards de indicadores.
- Tabelas organizadas.
- Filtros e pesquisa de chamados.
- Badges de prioridade e status.
- Formulários claros.
- Timeline de atendimento.
- Gráficos de dashboard.
- Layout responsivo.
- Estados de carregamento, erro e ausência de dados.
- Navegação adequada ao perfil autenticado.

Telas previstas:

- Login.
- Dashboard.
- Listagem de chamados.
- Meus chamados.
- Abertura de chamado.
- Detalhes do chamado.
- Chamados disponíveis para atendimento.
- Chamados atribuídos ao técnico.
- Gerenciamento de usuários.
- Gerenciamento de categorias.
- Notificações.
- Relatórios e indicadores.

A identidade visual detalhada deverá ser aprovada pelo usuário antes do desenvolvimento do frontend.

## 12. Segurança

- Hash seguro de senhas.
- Autenticação JWT.
- Validação de assinatura e expiração dos tokens.
- Controle de acesso por perfil e propriedade do recurso.
- Validação de entradas com Pydantic.
- Variáveis de ambiente para configurações sensíveis.
- Proteção de credenciais e segredos.
- Consultas parametrizadas.
- Respostas sem exposição indevida de informações sensíveis.
- Tratamento adequado de erros.
- Configurações seguras para publicação.

## 13. Testes obrigatórios

A suíte deverá cobrir, no mínimo:

- Login válido e inválido.
- Tokens inválidos e expirados.
- Funcionário abre chamado.
- Funcionário acompanha seus próprios chamados.
- Funcionário não acessa chamados de outros usuários.
- Técnico assume chamado disponível.
- Funcionário não consegue assumir chamado.
- Dois técnicos não conseguem assumir simultaneamente o mesmo chamado.
- Alterações válidas e inválidas de status.
- Técnico resolve chamado com solução registrada.
- Resolução sem solução é recusada.
- Data de resolução registrada.
- Histórico de alterações consistente.
- Notas internas protegidas.
- Métricas do dashboard corretas.
- Cálculo de SLA.
- Permissões e duplicidade de notificações.

Utilizar testes isolados e um banco de testes apropriado.

## 14. Funcionalidades secundárias

Após concluir e validar o núcleo do sistema, considerar:

- Avaliação do atendimento.
- Anexos em chamados.
- Base de conhecimento.
- Exportação de relatórios.

Essas funcionalidades são melhorias planejadas e não devem comprometer a entrega do núcleo do projeto.

## 15. Entrega final

- Sistema funcional.
- Código organizado.
- Banco de dados persistente.
- Migrações reproduzíveis.
- Testes automatizados.
- Documentação da API.
- README completo.
- Instruções de instalação e execução.
- Documentação da arquitetura.
- Capturas de tela.
- Demonstração do sistema.
- Repositório GitHub organizado.
- Publicação em ambiente autorizado.

## 16. Regras de desenvolvimento

- Trabalhe conforme o roadmap.
- Consulte a especificação antes de implementar funcionalidades.
- Preserve as etapas já concluídas.
- Não altere a arquitetura ou a stack sem aprovação.
- Explique as implementações de forma didática.
- Informe como posso testar pessoalmente cada funcionalidade.
- Utilize dados reais nas funcionalidades entregues.
- Não faça commits ou pushes sem autorização.
- Atualize PROGRESS.md após cada etapa.
- Apresente pendências e decisões ainda necessárias.
- Não invente funcionalidades concluídas.
