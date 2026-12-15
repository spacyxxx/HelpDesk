# HelpDesk

Central de suporte para equipes de TI. O funcionário abre um chamado, o técnico registra o atendimento e o solicitante confirma a solução ou reabre o caso. A equipe acompanha os prazos de primeira resposta e resolução por meio do painel e de alertas internos.

## Comece aqui

Com Python 3.10 ou mais recente e Docker Compose v2, abra o Docker e [baixe o projeto em ZIP](https://github.com/spacyxxx/HelpDesk/archive/refs/heads/main.zip). Extraia o arquivo e abra o terminal na pasta que contém este README. Se você já clonou o projeto, use a mesma pasta.

| Quero… | Comando | Como entrar |
| --- | --- | --- |
| [Experimentar a demo](docs/demonstracao.md#demo-com-docker) | `python scripts/demo.py` | Escolha um dos três perfis sem senha. Explore 50 chamados fictícios e os relatórios dos últimos 30 dias. |
| [Criar minha central](docs/instalacao.md#docker-compose) | `python scripts/start.py` | Cadastre o primeiro administrador no terminal e entre com seu e-mail e senha. Você começa sem chamados. |

**Abra o endereço exibido no terminal.** Na primeira execução, o Docker pode levar alguns minutos para baixar as imagens. No macOS e Linux, use `python3` se necessário.

Os dois modos usam bancos separados e podem funcionar ao mesmo tempo. Para parar, execute `python scripts/demo.py stop` ou `python scripts/start.py stop`. Para retomar, repita o comando de início. Os dados ficam salvos.

[Instalação e primeiro acesso](docs/instalacao.md) · [Roteiro de atendimento](docs/demonstracao.md#roteiro-manual) · [API](docs/api.md) · [Arquitetura](docs/arquitetura.md) ? [Roadmap](docs/ROADMAP.md)

![Visão geral do administrador com indicadores de SLA e chamados recentes por prioridade, status e responsável](docs/imagens/painel.png)

## O que cada perfil pode fazer

| Perfil | Acesso |
| --- | --- |
| Funcionário | Abre e acompanha os próprios chamados, conversa com o suporte e confirma ou reabre uma solução. |
| Técnico | Assume chamados da fila, registra diagnósticos e notas internas e resolve os casos sob sua responsabilidade. |
| Administrador | Gerencia contas e categorias, define prioridades, redistribui chamados e consulta relatórios. |

## Tecnologias

- **Backend** em Python com FastAPI, Pydantic, autenticação JWT e senhas protegidas com Argon2id.
- **Persistência** em PostgreSQL com SQLAlchemy e migrações Alembic.
- **Interface** em HTML, CSS e JavaScript com Bootstrap e Chart.js.
- **Execução e testes** com Docker, Docker Compose, Pytest e HTTPX.

O [guia de arquitetura](docs/arquitetura.md) acompanha uma requisição do navegador até o banco. A [especificação](docs/SPECIFICATION.md) detalha as regras de acesso, o cálculo de prazos e os indicadores.

## Licen?a

O c?digo do HelpDesk ? distribu?do sob a [licen?a MIT](LICENSE). As depend?ncias mant?m suas pr?prias licen?as.
