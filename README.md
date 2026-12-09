# HelpDesk

Sistema web de gerenciamento de chamados de suporte técnico. A primeira entrega da API permite verificar que o servidor está em execução.

## Executar com Docker Compose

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

A primeira linha testa o acesso pelo SQLAlchemy e imprime `1`. A segunda aplica as revisões disponíveis. A terceira mostra a revisão aplicada. Até que a primeira revisão seja criada, o comando pode terminar sem imprimir um identificador.

A API e o Alembic leem a mesma configuração de banco no `.env`. Variáveis definidas no ambiente têm precedência. O host padrão da API local é `127.0.0.1` e pode ser configurado com `POSTGRES_HOST`. As rotas que precisarem do banco poderão receber uma sessão via `Depends(get_db)`. A dependência fecha a sessão ao fim da requisição, e o serviço decide quando confirmar a transação.
