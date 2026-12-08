# Roadmap do TechDesk

O plano prevê oito semanas, com cinco sessões de duas horas por semana, totalizando 80 horas. Cada linha corresponde a uma sessão. Os critérios indicam como verificar a entrega. Consulte PROGRESS.md para o estado real e aguarde autorização antes de iniciar a próxima etapa. Se uma tarefa exceder a sessão, registre o que falta e retome antes de avançar.

## Semana 1 — Fundação e infraestrutura

| Dia | Tarefa e objetivo | Critério de conclusão |
| --- | --- | --- |
| 1 | Criar a estrutura inicial, preparar o ambiente Python e configurar Git e GitHub. | Pacotes iniciais versionados, ambiente virtual utilizável e branch remota configurada. |
| 2 | Criar a aplicação FastAPI mínima, declarar dependências e documentar a execução local. | `GET /health` retorna 200, `/docs` abre e o README permite reproduzir a execução. |
| 3 | Configurar PostgreSQL com Docker Compose e preparar as variáveis de ambiente. | O serviço inicia e aceita uma conexão com as credenciais locais configuradas. |
| 4 | Configurar SQLAlchemy, sessão de banco e Alembic. | A aplicação abre e fecha uma sessão e o Alembic executa o fluxo de migração no banco local. |
| 5 | Integrar o backend ao Compose e revisar a instalação do zero. | Backend e banco sobem pelo Compose, e o fluxo documentado reproduz a verificação de saúde. |

## Semana 2 — Usuários e autenticação

| Dia | Tarefa e objetivo | Critério de conclusão |
| --- | --- | --- |
| 1 | Modelar usuários e os perfis administrador, técnico e funcionário. | Migração aplicada e restrições de identidade e perfil verificadas no PostgreSQL. |
| 2 | Implementar criação administrativa de usuários e armazenamento de senhas. | Um usuário pode ser criado pelo fluxo autorizado e a senha é armazenada como hash. |
| 3 | Implementar login e emissão de JWT. | Credenciais válidas geram token com expiração e credenciais inválidas recebem erro. |
| 4 | Resolver o usuário autenticado e aplicar permissões por perfil. | Rotas protegidas recusam token inválido e acesso sem permissão. |
| 5 | Testar o fluxo e documentar a criação do primeiro administrador. | Há instruções reproduzíveis de bootstrap e testes de login, token expirado e acesso negado. |

## Semana 3 — Chamados

| Dia | Tarefa e objetivo | Critério de conclusão |
| --- | --- | --- |
| 1 | Modelar chamados, categorias, prioridades e status. | Migrações e restrições do banco validadas. |
| 2 | Implementar abertura de chamados. | Um funcionário autenticado cria um chamado persistido e recebe o identificador. |
| 3 | Implementar listagem, filtros e detalhes conforme a visibilidade do usuário. | Um funcionário acompanha os próprios chamados e o acesso indevido é recusado. |
| 4 | Implementar atribuição a técnicos e transições de status até a resolução. | Atribuições e transições válidas persistem e as inválidas são recusadas. |
| 5 | Testar o ciclo do chamado e documentar as regras de acesso. | Abertura, consulta, atribuição, resolução e acesso negado são cobertos por testes. |

## Semana 4 — Frontend

| Dia | Tarefa e objetivo | Critério de conclusão |
| --- | --- | --- |
| 1 | Criar o layout Bootstrap e integrar a tela de login. | O login usa a API e informa erros de autenticação na interface. |
| 2 | Criar a lista de chamados com filtros e estados da interface. | A lista apresenta resultados reais da API, além dos estados vazio e de erro. |
| 3 | Criar formulários de abertura e página de detalhes. | Um funcionário consegue abrir e acompanhar o chamado pela interface. |
| 4 | Integrar atribuição e resolução às telas autorizadas. | Técnico e administrador executam as ações permitidas e veem a atualização persistida. |
| 5 | Revisar responsividade, navegação por teclado e fluxos por perfil. | Login e ciclo de chamados são verificáveis nos três perfis, em tela estreita e larga. |

## Semana 5 — Comentários e auditoria

| Dia | Tarefa e objetivo | Critério de conclusão |
| --- | --- | --- |
| 1 | Modelar comentários e notas internas com autoria e visibilidade. | Migração aplicada e vínculos com usuário e chamado verificados. |
| 2 | Implementar leitura e criação de comentários públicos. | Usuários autorizados publicam e leem comentários persistidos. |
| 3 | Implementar notas internas e integrar as duas interações ao frontend. | Perfis autorizados veem notas internas e respostas ao funcionário são filtradas no backend. |
| 4 | Registrar alterações do chamado com autor, data e mudança na mesma transação. | Atribuição, prioridade e status geram histórico consistente com a alteração persistida. |
| 5 | Exibir histórico conforme a permissão e testar visibilidade e consistência. | Testes cobrem notas internas, acesso ao histórico e ausência de evento após falha da transação. |

## Semana 6 — Dashboard

| Dia | Tarefa e objetivo | Critério de conclusão |
| --- | --- | --- |
| 1 | Definir métricas, fórmulas, filtros e visibilidade por perfil. | Cada indicador tem definição verificável e regra de acesso documentada. |
| 2 | Implementar consultas agregadas no PostgreSQL. | Contagens por status, prioridade e período conferem com os registros de teste. |
| 3 | Expor métricas e tempo de resolução pela API. | A API respeita filtros e permissões e representa períodos sem registros corretamente. |
| 4 | Integrar o Chart.js aos resultados reais. | Gráficos e indicadores atualizam quando filtros mudam e exibem o estado vazio. |
| 5 | Validar números, acessos e consultas. | Testes cobrem totais, recortes por período e isolamento entre perfis. |

## Semana 7 — SLA e notificações

| Dia | Tarefa e objetivo | Critério de conclusão |
| --- | --- | --- |
| 1 | Definir políticas de SLA por prioridade e documentar a contagem do prazo. | Marcos, prazos e comportamento nas transições estão especificados. |
| 2 | Calcular e persistir prazos de SLA conforme a política. | Testes verificam os limites do prazo e o efeito das transições relevantes. |
| 3 | Identificar chamados com prazo próximo ou vencido. | Chamados reais exibem a situação calculada com base nas datas persistidas. |
| 4 | Persistir notificações no aplicativo para eventos definidos, incluindo vencimento de SLA. | O destinatário autorizado recebe o aviso decorrente do evento e pode marcá-lo como lido. |
| 5 | Testar limites de tempo, permissões e duplicidade. | Reprocessar um evento preserva uma única notificação para cada destinatário previsto. |

## Semana 8 — Testes, segurança, documentação e publicação

| Dia | Tarefa e objetivo | Critério de conclusão |
| --- | --- | --- |
| 1 | Revisar a suíte e cobrir lacunas dos cenários críticos. | Os fluxos principais passam com Pytest, HTTPX e PostgreSQL de testes. |
| 2 | Revisar autenticação, permissões, dados expostos e configuração de segredos. | Acessos indevidos são recusados nos cenários verificados e os achados estão corrigidos ou registrados. |
| 3 | Validar migrações e configuração de execução para publicação. | Uma instalação limpa inicia a aplicação com o esquema atualizado e passa na verificação de saúde. |
| 4 | Finalizar README e instruções de configuração, testes e uso por perfil. | Uma pessoa consegue reproduzir o fluxo local seguindo a documentação. |
| 5 | Publicar no destino autorizado e verificar a instalação publicada. | Após aprovação, o ambiente publicado passa na verificação de saúde e no fluxo de login e chamados. |

O roteiro prevê notificações dentro do aplicativo para caber na Semana 7. Canais externos e o destino da publicação dependem de definição e autorização do usuário.
