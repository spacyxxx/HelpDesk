[HelpDesk](../README.md) / API

# API HTTP

A URL local é `http://127.0.0.1:8000`. A API recebe JSON. O [Swagger UI](http://127.0.0.1:8000/docs) permite executar as operações e consultar os campos de cada resposta. O contrato também está disponível em [OpenAPI](http://127.0.0.1:8000/openapi.json).

## Autenticação

1. Abra **POST /auth/login → Try it out** e preencha `email` e `password` com uma conta criada na [instalação](instalacao.md).
2. Clique em **Execute**. Copie o valor de `access_token` e cole em **Authorize**. O Swagger inclui o prefixo `Bearer`.
3. Execute `GET /auth/me` e confira `role`. Troque o token ao mudar de perfil.

O JWT vale por 30 minutos. Em outros clientes HTTP, envie `Authorization: Bearer <access_token>`. A API consulta o perfil atual da conta a cada requisição protegida.

## Exemplo de atendimento

Use as contas do [roteiro de demonstração](demonstracao.md). Substitua `1` pelo ID retornado por `GET /categories` e `HD-000001` pelo `public_id` da criação.

**Funcionário** · `POST /tickets`

```json
{
  "title": "Impressora do financeiro parada",
  "description": "A fila de impressão travou.",
  "category_id": 1
}
```

A resposta `201` inclui o código público, o status `OPEN` e a prioridade `MEDIUM`.

**Técnico** · `POST /tickets/HD-000001/claim`

Envie a requisição com o corpo vazio. A resposta `200` traz `IN_PROGRESS` e a data da primeira resposta. Para resolver, envie `PATCH /tickets/HD-000001/status` com o corpo abaixo.

```json
{
  "status": "RESOLVED",
  "solution": "Reiniciei a fila e imprimi uma página de teste."
}
```

**Funcionário** · `PATCH /tickets/HD-000001/status`

Confira a solução com `GET /tickets/HD-000001` e confirme o atendimento.

```json
{"status": "CLOSED"}
```

Consulte `GET /tickets/HD-000001/history`. O fechamento aparece primeiro. Para reabrir um caso ainda resolvido, use `IN_PROGRESS` no lugar de `CLOSED`.

## Referência de rotas

### Acesso e cadastros

| Método e rota | Uso | Acesso |
| --- | --- | --- |
| `GET /health` | Confirma que a API responde | Público |
| `POST /auth/login` | Emite o JWT | Público |
| `GET /auth/me` | Consulta a própria conta | Autenticado |
| `GET /users` | Lista contas | Administrador |
| `POST /users` | Cria conta com `name`, `email`, `role` e `password` | Administrador |
| `PUT /users/{user_id}` | Atualiza nome, e-mail e perfil | Administrador |
| `GET /categories` | Lista categorias | Autenticado |
| `POST /categories` | Cria categoria com `name` | Administrador |
| `PUT /categories/{category_id}` | Renomeia categoria | Administrador |
| `DELETE /categories/{category_id}` | Exclui uma categoria sem chamados | Administrador |

Os perfis aceitos são `admin`, `technician` e `employee`. Para mudar o perfil do último administrador, defina outro administrador primeiro.

### Chamados

`{public_id}` representa o código exibido na interface. A consulta aplica o perfil e o vínculo com o chamado antes de devolver os dados.

| Método e rota | Uso | Acesso |
| --- | --- | --- |
| `POST /tickets` | Abre chamado | Funcionário |
| `GET /tickets` | Pesquisa e lista | Conforme o perfil |
| `GET /tickets/{public_id}` | Exibe detalhes | Conforme o perfil |
| `GET /tickets/{public_id}/history` | Consulta eventos visíveis | Conforme o perfil |
| `GET /tickets/{public_id}/comments` | Lê a conversa pública | Quem vê o chamado |
| `POST /tickets/{public_id}/comments` | Publica `content` | Quem vê o chamado |
| `GET /tickets/{public_id}/notes` | Lê notas internas | Responsável ou administrador |
| `POST /tickets/{public_id}/notes` | Registra `content` interno | Responsável ou administrador |
| `POST /tickets/{public_id}/claim` | Assume chamado disponível | Técnico |
| `PATCH /tickets/{public_id}/assignment` | Define `technician_id` | Administrador |
| `PATCH /tickets/{public_id}/priority` | Altera `priority` | Administrador |
| `PATCH /tickets/{public_id}/diagnosis` | Registra `diagnosis` | Técnico responsável |
| `PATCH /tickets/{public_id}/status` | Altera `status` e exige `solution` ao resolver | Conforme a [transição](arquitetura.md#ciclo-do-chamado) |

A lista aceita `q` para título ou código, `status`, `priority`, `category_id`, `queue`, `limit` (1 a 100, padrão 50) e `offset` (padrão 0). Para o técnico, `available` seleciona a fila livre e `mine` os chamados sob sua responsabilidade.

```http
GET /tickets?queue=available&status=OPEN&limit=10&offset=0
```

### Indicadores e notificações

| Método e rota | Uso | Acesso |
| --- | --- | --- |
| `GET /dashboard/overview` | Indicadores, chamados e atividades recentes | Conforme o perfil |
| `GET /dashboard/reports` | Totais e séries para os gráficos | Administrador |
| `GET /notifications` | Lista avisos recentes e anteriores | Própria conta |
| `GET /notifications/unread-count` | Retorna `unread` | Própria conta |
| `PATCH /notifications/{notification_id}/read` | Marca um aviso como lido | Própria conta |
| `PATCH /notifications/read-all` | Marca os avisos visíveis como lidos | Própria conta |

Os relatórios combinam `period` (`7`, `30`, `90` ou `all`), `category_id`, `priority` e `technician` (ID ou `none`). O período padrão abrange os últimos 30 dias de abertura, no fuso de São Paulo.

## Como interpretar uma resposta

| HTTP | Significado no HelpDesk |
| --- | --- |
| 200 / 201 / 204 | Sucesso, criação ou sucesso com corpo vazio |
| 401 | Faça login novamente e confira o cabeçalho de autorização. |
| 403 | O perfil atual carece de permissão para a ação. |
| 404 | O recurso é inexistente ou está fora do alcance da conta. |
| 409 | Há conflito com o estado atual. Recarregue o registro antes de tentar novamente. |
| 422 | Confira os campos indicados em `detail`, como a solução exigida na resolução. |
| 503 | Confira a configuração de `JWT_SECRET` no servidor. |
