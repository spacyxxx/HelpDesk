# HelpDesk

Sistema web de gerenciamento de chamados de suporte técnico. A primeira entrega da API permite verificar que o servidor está em execução.

## Executar com Docker Compose

Este fluxo requer os arquivos locais `compose.yaml` e `.env.example`, mantidos fora do repositório público.

Abra o Docker Desktop e um terminal PowerShell na raiz do projeto. Se ainda não tiver um arquivo `.env`, copie o modelo e preencha `POSTGRES_PASSWORD` com uma senha exclusiva para o ambiente local.

```powershell
Copy-Item .env.example .env
```

Com o `.env` preparado, construa a imagem e suba os dois serviços:

```powershell
docker compose up -d --build --wait
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/health
docker compose exec backend python -m alembic -c alembic.ini upgrade head
```

O Compose espera o PostgreSQL ficar saudável antes de iniciar a API. Os dois serviços devem aparecer como saudáveis. A rota retorna `{"status":"ok"}` e a documentação abre em [Swagger UI](http://127.0.0.1:8000/docs). O último comando aplica as revisões disponíveis pela rede interna do Compose. A rota de saúde verifica a API, e o Alembic usa uma conexão com o banco.

Se a porta 8000 estiver ocupada, ajuste `BACKEND_PORT` no `.env` e use essa porta no navegador. Para parar os serviços, execute `docker compose stop`. O volume do PostgreSQL preserva os dados.

## Executar no VS Code

Abra a pasta do projeto no VS Code e abra um terminal PowerShell pelo menu **Terminal → Novo Terminal**. Execute os comandos a partir da raiz do projeto.

Se ainda não tiver o ambiente virtual, crie-o com Python. O ambiente de desenvolvimento foi verificado com Python 3.15.2.

```powershell
python -m venv venv
```

Instale as dependências e inicie o servidor usando o Python do ambiente virtual.

```powershell
.\venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

`app.main:app` indica o módulo e o objeto que o Uvicorn carrega. A opção `--app-dir backend` permite executá-lo da raiz do projeto, e `--reload` reinicia o servidor quando o código muda. Mantenha o terminal aberto enquanto usa a API. Pressione **Ctrl+C** para encerrar.

## Testar no navegador

- [Estado da API](http://127.0.0.1:8000/health) retorna HTTP 200 e o JSON `{"status": "ok"}`. A rota verifica se a aplicação responde.
- [Documentação interativa](http://127.0.0.1:8000/docs) permite executar a rota em **GET /health → Try it out → Execute**.

## PostgreSQL local

No Windows, use o [Docker Desktop com o backend WSL 2](https://docs.docker.com/desktop/setup/install/windows-install/). Com o Docker em execução, abra o PowerShell na raiz do projeto. Se ainda não tiver um arquivo `.env`, crie-o a partir do modelo.

```powershell
Copy-Item .env.example .env
```

Preencha `POSTGRES_PASSWORD` no `.env` com uma senha exclusiva para o ambiente local. O Git ignora esse arquivo. Se a porta 5432 estiver ocupada no Windows, ajuste `POSTGRES_PORT` no `.env`.

```powershell
docker compose config --quiet
docker compose up -d --wait db
docker compose ps
docker compose exec db psql -h 127.0.0.1 -U helpdesk -d helpdesk -W -v ON_ERROR_STOP=1 -Atc "SELECT 1;"
```

Informe a senha do `.env` quando o `psql` pedir. Se tiver alterado o banco ou o usuário, ajuste também `-d` ou `-U`. A consulta deve imprimir `1`. O `--wait` aguarda o teste de prontidão do contêiner, e a consulta confirma que o banco aceita as credenciais e executa SQL.

O PostgreSQL fica acessível no Windows em `127.0.0.1` na porta definida por `POSTGRES_PORT`. Use `docker compose stop db` para parar o serviço. O volume `postgres_data` guarda os dados entre recriações do contêiner. As variáveis `POSTGRES_*` inicializam o usuário e o banco quando o volume está vazio. Para alterar a senha de um banco já inicializado, altere-a também no PostgreSQL.

## Sessão de banco e migrações

Com o serviço `db` saudável e as dependências do backend instaladas, execute na raiz do projeto:

```powershell
.\venv\Scripts\python.exe -c "from backend.app.database.session import get_session_factory; from sqlalchemy import text; session = get_session_factory()(); print(session.scalar(text('SELECT 1'))); session.close()"
.\venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
.\venv\Scripts\python.exe -m alembic -c backend/alembic.ini current
```

A primeira linha testa o acesso pelo SQLAlchemy e imprime `1`. A segunda aplica as revisões disponíveis. A terceira mostra a revisão aplicada. A revisão `60a9686789ba` cria a tabela de usuários.

A API e o Alembic leem a mesma configuração de banco no `.env`. Variáveis definidas no ambiente têm precedência. O host padrão da API local é `127.0.0.1` e pode ser configurado com `POSTGRES_HOST`. As rotas que precisarem do banco poderão receber uma sessão via `Depends(get_db)`. A dependência fecha a sessão ao fim da requisição, e o serviço decide quando confirmar a transação.

Para inspecionar a tabela e suas restrições no PostgreSQL pelo Compose, execute:

```powershell
docker compose exec db psql -U helpdesk -d helpdesk -c '\d users'
```

Se você personalizou o usuário ou o banco no `.env`, ajuste os argumentos `-U` e `-d`. A saída mostra a chave primária, o índice único sobre `lower(email)` e a restrição que limita os perfis a `admin`, `technician` e `employee`.

## Gerenciar usuários pelo terminal

Com o Compose em execução e a migração aplicada, liste, crie ou atualize usuários:

```powershell
docker compose exec backend python -m app.manage_users list
docker compose exec backend python -m app.manage_users create --name "Ana Ribeiro" --email ana@example.com --role employee
docker compose exec backend python -m app.manage_users update 1 --name "Ana Ribeiro" --email ana@example.com --role technician
```

Use o ID exibido pela listagem no lugar de `1`. Informe o nome, o e-mail e o perfil desejados ao atualizar. Na criação, o terminal pede uma senha de 6 a 30 caracteres e a confirmação sem eco. O banco guarda o hash Argon2id, e a saída exibe ID, nome, e-mail e perfil.

### Criar o primeiro administrador

Com o backend em execução e o `JWT_SECRET` configurado no `.env`, aplique a migração e cadastre a conta com o perfil `admin`:

```powershell
docker compose exec backend python -m alembic -c alembic.ini upgrade head
docker compose exec backend python -m app.manage_users create --name "Administrador" --email admin@example.com --role admin
```

Substitua o e-mail do exemplo pelo que você vai usar. Digite e confirme a senha quando o terminal pedir. Depois, faça login pelo Swagger com essa conta e confirme que `GET /users` retorna HTTP 200.

## Testar o login pelo Swagger

Em um ambiente novo, configure `JWT_SECRET` no `.env` com um segredo aleatório de pelo menos 32 bytes. Recrie o backend com `docker compose up -d --build --wait backend` para carregar a configuração.

1. Abra a [documentação interativa](http://127.0.0.1:8000/docs) e escolha **POST /auth/login → Try it out**.
2. Preencha `email` e `password` com os dados de uma conta criada pelo terminal e clique em **Execute**.
3. Credenciais válidas retornam HTTP 200, um `access_token` válido por 30 minutos e `token_type` igual a `bearer`. Senha incorreta ou e-mail desconhecido retornam o mesmo erro HTTP 401.

## Testar rotas protegidas

1. Faça login no Swagger. Clique em **Authorize** e cole apenas o valor de `access_token`. O Swagger acrescenta o prefixo `Bearer` ao cabeçalho.
2. Execute **GET /auth/me** para ver o ID, nome, e-mail e perfil da própria conta.
3. Execute **GET /users** para testar a permissão. Administradores recebem a lista com HTTP 200. Técnicos e funcionários recebem HTTP 403.

Sem token válido, ambas as rotas retornam HTTP 401. O backend consulta o perfil atual no banco a cada requisição protegida.

## Testar o ciclo de chamados no Swagger

Faça login com o perfil correspondente e atualize o token em **Authorize** a cada troca de conta.

| Perfil | Ações sobre chamados |
| --- | --- |
| Funcionário | Abre e acompanha os próprios chamados. Pode fechar ou reabrir um chamado próprio que esteja resolvido. |
| Técnico | Vê os chamados abertos sem responsável e os atribuídos a si. Pode assumir um chamado disponível, registrar diagnóstico e atualizar o andamento dos que atende. |
| Administrador | Vê todos os chamados, gerencia categorias, atribui ou reatribui atendimentos, altera prioridades e pode fechar ou reabrir chamados resolvidos. |

1. Com um administrador, crie uma categoria usando `POST /categories` ou consulte uma existente em `GET /categories`.
2. Como funcionário, use `POST /tickets` com `title`, `description` e `category_id`. Anote o `public_id` retornado.
3. Como técnico, use `POST /tickets/{public_id}/claim` para iniciar o atendimento. Em `PATCH /tickets/{public_id}/status`, envie `{"status":"RESOLVED","solution":"Fila de impressão reiniciada"}`.
4. Como solicitante, confira a solução usando `GET /tickets/{public_id}` e envie `{"status":"CLOSED"}` à rota de status para confirmar. O fechamento é definitivo.

Na listagem, `queue=available` mostra os chamados disponíveis no seu recorte e `queue=mine` mostra os atribuídos à sua conta. Um código desconhecido ou fora da visibilidade do perfil retorna HTTP 404.

## Rodar os testes automatizados

Com o PostgreSQL local rodando e o `.env` configurado, execute na raiz do projeto:

```powershell
.\venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.\venv\Scripts\python.exe -m pytest -q
```

A suíte usa o PostgreSQL configurado para criar um banco temporário, aplicar a migração e testar as rotas via HTTPX. Ao terminar, ela remove o banco temporário. O usuário configurado precisa de permissão para criar bancos na instância local.
