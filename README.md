# HelpDesk

Central de suporte para equipes de TI. O funcionário abre um chamado, o técnico registra o atendimento e o solicitante confirma a solução ou reabre o caso. A equipe acompanha os prazos de primeira resposta e resolução por meio do painel e de alertas internos.

[Instalação](docs/instalacao.md) · [Demonstração](docs/demonstracao.md) · [API](docs/api.md) · [Arquitetura](docs/arquitetura.md)

![Visão geral do administrador com indicadores de SLA e chamados recentes por prioridade, status e responsável](docs/imagens/painel.png)

## O que cada perfil pode fazer

| Perfil | Acesso |
| --- | --- |
| Funcionário | Abre e acompanha os próprios chamados, conversa com o suporte e confirma ou reabre uma solução. |
| Técnico | Assume chamados da fila, registra diagnósticos e notas internas e resolve os casos sob sua responsabilidade. |
| Administrador | Gerencia contas e categorias, define prioridades, redistribui chamados e consulta relatórios. |

## Como experimentar

O HelpDesk roda no seu computador com todas as funcionalidades. Uma instalação nova começa com o banco vazio. Crie o administrador e use essa conta para cadastrar um técnico e um funcionário. Alterne entre os três perfis para experimentar cada etapa do atendimento.

1. Siga o [guia com Docker Compose](docs/instalacao.md#docker-compose) para criar a configuração local, preparar o banco e cadastrar o administrador. Se preferir, use [Python e PostgreSQL](docs/instalacao.md#python-e-postgresql).
2. Entre no [HelpDesk local](http://127.0.0.1:8000/) e acompanhe um chamado de impressora pelos três perfis. [Roteiro com capturas de tela](docs/demonstracao.md)
3. Para testar as mesmas ações por HTTP, abra o [Swagger local](http://127.0.0.1:8000/docs) e siga os [exemplos da API](docs/api.md).

## Tecnologias

- **Backend** em Python com FastAPI, Pydantic, autenticação JWT e senhas protegidas com Argon2id.
- **Persistência** em PostgreSQL com SQLAlchemy e migrações Alembic.
- **Interface** em HTML, CSS e JavaScript com Bootstrap e Chart.js.
- **Execução e testes** com Docker, Docker Compose, Pytest e HTTPX.

O [guia de arquitetura](docs/arquitetura.md) acompanha uma requisição do navegador até o banco. A [especificação](SPECIFICATION.md) detalha as regras de acesso, o cálculo de prazos e os indicadores.
