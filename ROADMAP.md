# Roadmap do TechDesk

O plano prevê oito semanas, com cinco sessões de duas horas por semana, totalizando 80 horas. Cada linha corresponde a uma sessão. Os critérios indicam como verificar a entrega. Consulte [SPECIFICATION.md](SPECIFICATION.md) para os requisitos e PROGRESS.md para o estado real e aguarde autorização antes de iniciar a próxima etapa. Se uma tarefa exceder a sessão, registre o que falta e retome antes de avançar.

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
| 2 | Implementar gerenciamento administrativo de usuários e perfis e armazenamento de senhas. | O administrador consegue gerenciar usuários e seus perfis e a senha é armazenada como hash. |
| 3 | Implementar login e emissão de JWT. | Credenciais válidas geram token com expiração e credenciais inválidas recebem erro. |
| 4 | Resolver o usuário autenticado e aplicar permissões por perfil. | Rotas protegidas recusam token inválido e acesso sem permissão. |
| 5 | Testar o fluxo e documentar a criação do primeiro administrador. | Há instruções reproduzíveis de bootstrap e testes de login, token expirado e acesso negado. |

## Semana 3 — Chamados

| Dia | Tarefa e objetivo | Critério de conclusão |
| --- | --- | --- |
| 1 | Modelar chamados, categorias, prioridades e status. Definir transições, fechamento e eventual reabertura. | Campos e restrições validados, com regras do ciclo documentadas antes da implementação. |
| 2 | Implementar abertura de chamados e gerenciamento administrativo de categorias. | O chamado é criado como OPEN com identificador público único e administradores conseguem gerenciar categorias. |
| 3 | Implementar listagem, filtros e detalhes conforme a visibilidade do usuário. | Funcionários veem os próprios chamados, técnicos veem os disponíveis e os atribuídos a si, e administradores veem todos. |
| 4 | Implementar atribuição, reatribuição, aceite pelo técnico, mudanças de prioridade, diagnóstico e transições de status. | Apenas um técnico assume cada chamado. A resolução exige solução e grava a data automaticamente. |
| 5 | Testar o ciclo do chamado e documentar as regras de acesso. | Testes cobrem abertura, isolamento entre funcionários, aceite concorrente, transições válidas e inválidas e resolução com e sem solução. |

## Semana 4 — Frontend

| Dia | Tarefa e objetivo | Critério de conclusão |
| --- | --- | --- |
| 1 | Obter aprovação da identidade visual antes de criar o layout Bootstrap com sidebar e cabeçalho e integrar a tela de login. | O login usa a API e informa erros de autenticação na interface. |
| 2 | Criar as listas de chamados próprios, disponíveis e atribuídos, com pesquisa, filtros, badges e estados da interface. | A lista apresenta resultados reais da API, além dos estados vazio e de erro. |
| 3 | Criar formulários de abertura e página de detalhes. | Um funcionário consegue abrir e acompanhar o chamado pela interface. |
| 4 | Integrar atribuição e resolução e as telas administrativas de usuários e categorias. | Técnicos executam as ações de atendimento permitidas e administradores gerenciam atribuições, usuários e categorias nas telas autorizadas. |
| 5 | Revisar responsividade, navegação por teclado e fluxos por perfil. | Login e ciclo de chamados são verificáveis nos três perfis, em tela estreita e larga. |

## Semana 5 — Comentários e auditoria

| Dia | Tarefa e objetivo | Critério de conclusão |
| --- | --- | --- |
| 1 | Modelar comentários e notas internas com autoria e visibilidade. | Migração aplicada e vínculos com usuário e chamado verificados. |
| 2 | Implementar leitura e criação de comentários públicos. | Usuários autorizados publicam e leem comentários persistidos. |
| 3 | Implementar notas internas e integrar as duas interações ao frontend. | Perfis autorizados veem notas internas e respostas ao funcionário são filtradas no backend. |
| 4 | Registrar criação e alterações do chamado com autoria, tipo, data e valores anteriores e posteriores quando aplicável, na mesma transação. | Atribuição, prioridade e status geram histórico consistente com a alteração persistida. |
| 5 | Exibir a timeline nos detalhes do chamado conforme a visibilidade dos eventos e testar visibilidade e consistência. | Testes cobrem notas internas, acesso ao histórico e ausência de evento após falha da transação. |

## Semana 6 — Dashboard

| Dia | Tarefa e objetivo | Critério de conclusão |
| --- | --- | --- |
| 1 | Definir métricas, fórmulas, filtros e visibilidade por perfil. | Cada indicador tem definição verificável e regra de acesso documentada. |
| 2 | Implementar consultas agregadas no PostgreSQL. | Totais e contagens por status, categoria, prioridade, técnico e período conferem com os registros de teste. |
| 3 | Expor métricas e tempo médio de resolução pela API e integrar a tela de relatórios e indicadores. | A API respeita filtros e permissões e representa períodos sem registros corretamente. |
| 4 | Integrar o Chart.js aos resultados reais. | Gráficos e indicadores atualizam quando filtros mudam e exibem o estado vazio. |
| 5 | Validar números, acessos e consultas. | Testes cobrem totais, recortes por período e isolamento entre perfis. |

## Semana 7 — SLA e notificações

| Dia | Tarefa e objetivo | Critério de conclusão |
| --- | --- | --- |
| 1 | Aprovar prazos de primeira resposta e resolução por prioridade e definir a contagem em horas corridas, inclusive nas esperas, fechamento e reabertura. | Marcos, prazos e comportamento nas transições estão especificados. |
| 2 | Calcular e persistir prazos de SLA conforme a política. | Testes verificam os limites do prazo e o efeito das transições relevantes. |
| 3 | Identificar chamados dentro do prazo, próximos do vencimento e vencidos, e integrar indicadores de SLA ao dashboard. | Chamados reais exibem a situação calculada com base nas datas persistidas. |
| 4 | Persistir notificações internas de criação, atribuição, mudanças de status, comentários, resolução e alertas de SLA, e exibi-las na interface. | O destinatário autorizado recebe o aviso decorrente do evento e pode marcá-lo como lido. |
| 5 | Testar limites de tempo, permissões e duplicidade. | Reprocessar um evento preserva uma única notificação para cada destinatário previsto. |

## Semana 8 — Testes, segurança, documentação e publicação

| Dia | Tarefa e objetivo | Critério de conclusão |
| --- | --- | --- |
| 1 | Revisar a suíte e cobrir lacunas dos cenários críticos. | Os fluxos principais passam com Pytest, HTTPX e PostgreSQL de testes. |
| 2 | Revisar autenticação, permissões, dados expostos e configuração de segredos. | Acessos indevidos são recusados nos cenários verificados e os achados estão corrigidos ou registrados. |
| 3 | Validar migrações e configuração de execução para publicação. | Uma instalação limpa inicia a aplicação com o esquema atualizado e passa na verificação de saúde. |
| 4 | Finalizar README, documentação da API e da arquitetura, instruções de execução, capturas de tela e demonstração. | Uma pessoa consegue reproduzir o fluxo local seguindo a documentação. |
| 5 | Publicar no destino autorizado e verificar a instalação publicada. | Após aprovação, o ambiente publicado passa na verificação de saúde e no fluxo de login e chamados. |

Avaliação do atendimento, anexos, base de conhecimento, exportação de relatórios e canais externos ficam para depois da validação do núcleo. O destino da publicação depende de autorização do usuário.
