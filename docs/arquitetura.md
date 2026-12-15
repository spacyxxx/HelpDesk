[HelpDesk](../README.md) / Arquitetura

# Como um chamado percorre o sistema

O FastAPI serve a interface e a API na mesma aplicação. O navegador envia requisições HTTP com JSON. O PostgreSQL guarda usuários, categorias, chamados, mensagens, eventos e avisos.

```mermaid
flowchart LR
    UI["Navegador"] -->|HTTP| API["FastAPI"]
    API --> Auth["JWT e perfil atual"]
    API --> Dados["Validação com Pydantic"]
    Auth --> Regras["Serviços"]
    Dados --> Regras
    Regras --> Sessao["SQLAlchemy"]
    Sessao --> Banco[("PostgreSQL")]
    Alertas["Verificação de SLA"] --> Regras
    Alembic["Alembic"] -->|Migrações| Banco
```

## Exemplo de uma operação

Quando o técnico clica em **Assumir chamado**, estas etapas acontecem dentro de uma requisição.

1. A [interface](../backend/app/web/static/ticket-actions.js) envia `POST /tickets/{public_id}/claim`. O navegador mantém o token em memória.
2. A [dependência de autenticação](../backend/app/dependencies/auth.py) valida a assinatura e a expiração do JWT e consulta a conta no banco. O [roteador](../backend/app/routers/tickets.py) exige o perfil técnico.
3. O [serviço de chamados](../backend/app/services/tickets.py) seleciona o chamado visível e bloqueia a linha com `FOR UPDATE` até o fim da transação. Se dois técnicos tentarem assumir o mesmo caso, apenas um consegue concluir o aceite.
4. O serviço registra o responsável, a entrada em `IN_PROGRESS` e a primeira resposta. A atribuição e a mudança de status geram eventos. O [serviço de notificações](../backend/app/services/notification_delivery.py) grava os avisos na mesma transação.
5. A confirmação da transação grava o conjunto completo. Se a gravação falhar antes da confirmação, o fechamento da sessão descarta as mudanças pendentes.

## Ciclo do chamado

| Situação | Quem age | Resultado |
| --- | --- | --- |
| `OPEN` sem responsável | Administrador atribui | Continua aberto até o técnico iniciar. |
| `OPEN` | Técnico assume ou inicia o que já recebeu | `IN_PROGRESS` e registro da primeira resposta |
| `IN_PROGRESS` | Responsável aguarda usuário ou terceiro | `WAITING_USER` ou `WAITING_THIRD_PARTY` |
| Em espera | Responsável retoma | `IN_PROGRESS` |
| `IN_PROGRESS` | Responsável informa a solução | `RESOLVED` e data de resolução |
| `RESOLVED` | Solicitante ou administrador reabre | `IN_PROGRESS` com o mesmo técnico e a primeira resposta original |
| `RESOLVED` | Solicitante confirma ou administrador encerra | `CLOSED`, estado definitivo |

A reabertura limpa a solução e a data de resolução atuais. O histórico preserva a solução anterior.

## Visibilidade

O funcionário acompanha seus chamados. O técnico vê a fila aberta sem responsável e os casos atribuídos a ele. O administrador vê todos. O backend aplica essas regras à lista, ao detalhe e aos indicadores.

O diagnóstico, as notas internas e os eventos de atribuição ficam disponíveis ao técnico responsável e à administração. Quando o chamado muda de responsável, o técnico anterior perde o acesso. Os avisos de atividade antigos passam a mostrar **Chamado indisponível**.

## Prazos e alertas

O SLA mede dois intervalos a partir da abertura, em horas corridas. A espera e a reabertura mantêm essa referência. Alterar a prioridade recalcula os dois vencimentos.

| Prioridade | Primeira resposta | Resolução |
| --- | ---: | ---: |
| Crítica | 15 min | 4 h |
| Alta | 1 h | 8 h |
| Média | 4 h | 24 h |
| Baixa | 8 h | 48 h |

Um prazo pendente entra em alerta quando restam até 20% do intervalo. A violação começa após o vencimento. O painel calcula a porcentagem de chamados ativos visíveis com os dois marcos dentro do prazo.

A [rotina de alertas](../backend/app/main.py) consulta o banco ao iniciar e a cada 30 segundos. Uma restrição de unicidade evita entregas repetidas do mesmo aviso ao destinatário. A interface agrupa avisos por chamado. O ✓ do grupo registra cada leitura individualmente. Se a conexão cair, atualize a lista e marque os avisos restantes.

## Onde encontrar cada parte

| Diretório | Responsabilidade |
| --- | --- |
| [web](../backend/app/web/) | HTML, CSS, JavaScript, Bootstrap e gráficos Chart.js |
| [routers](../backend/app/routers/) e [schemas](../backend/app/schemas/) | Rotas, validação de entrada e campos de resposta |
| [dependencies](../backend/app/dependencies/) e [core](../backend/app/core/) | Conta autenticada, permissões, sessão e configurações |
| [services](../backend/app/services/) | Regras de atendimento, notificações e cálculos dos relatórios |
| [models](../backend/app/models/) e [database](../backend/app/database/) | Tabelas, relacionamentos e conexão |
| [migrations](../backend/migrations/versions/) | Evolução do esquema com Alembic |
| [tests](../backend/tests/) | Cenários HTTP e de persistência com PostgreSQL temporário |

[Guia da API](api.md) · [Como executar os testes](instalacao.md#testes-automatizados)
