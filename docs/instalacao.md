[HelpDesk](../README.md) / Instalação

# Rodar o HelpDesk localmente

Escolha **Docker Compose** para instalar a aplicação e o banco juntos ou [Python e PostgreSQL](#python-e-postgresql) para executar o backend diretamente no Windows. Cada instalação usa seu próprio banco e suas próprias contas.

## Docker Compose

### 1. Baixe o projeto

Instale o Git e abra o Docker Desktop com contêineres Linux ou use o Docker Engine com Compose v2. Execute no PowerShell ou Bash.

```sh
git clone https://github.com/spacyxxx/HelpDesk.git
cd HelpDesk
```

Se baixou o ZIP pelo GitHub, extraia o arquivo e abra o terminal na pasta que contém o README.

### 2. Prepare a configuração local

Na raiz do projeto, execute o comando correspondente ao seu terminal. O Python roda em um contêiner temporário.

**PowerShell no Windows**

```sh
docker run --rm -v "${PWD}:/project" -w /project python:3.15.2-slim python scripts/prepare_local.py
```

**Bash no Linux ou macOS**

```sh
docker run --rm --user "$(id -u):$(id -g)" -v "${PWD}:/project" -w /project python:3.15.2-slim python scripts/prepare_local.py
```

Se já tem Python instalado, pode executar `python scripts/prepare_local.py` diretamente.

O script copia [o modelo](../compose.example.yaml) para `compose.yaml` e cria um `.env` com uma senha de banco e uma chave JWT aleatórias. Ele preserva arquivos existentes. Guarde os dois arquivos localmente, fora do Git. O modelo publica a API apenas em `127.0.0.1` e mantém o banco na rede interna do Docker.

Cada configuração nova recebe um `COMPOSE_PROJECT_NAME` próprio. O Docker usa esse nome para separar os volumes dos bancos. Para testar uma segunda instalação, use uma pasta nova, gere os arquivos de novo e defina outra porta no novo `.env`, por exemplo `BACKEND_PORT=8001`. Evite substituir o nome do projeto pelo terminal ou copiar o `.env` de outra instalação.

### 3. Inicie o banco e a aplicação

Execute uma linha de cada vez. Se algum comando falhar, corrija o erro antes de prosseguir. O Alembic prepara as tabelas antes que a API comece a consultar os prazos.

```sh
docker compose config --quiet
docker compose build backend
docker compose up -d --wait db
docker compose run --rm --no-deps backend python -m alembic -c alembic.ini upgrade head
docker compose up -d --wait backend
docker compose ps
```

### 4. Crie o administrador

Com os dois serviços saudáveis, substitua o e-mail pelo seu. Digite e confirme uma senha de 6 a 30 caracteres. A senha fica oculta enquanto você digita.

```sh
docker compose exec backend python -m app.manage_users create --name "Administrador" --email admin@example.com --role admin
```

Siga para o [primeiro acesso](#primeiro-acesso). Para parar, execute `docker compose stop`. Para voltar a usar a mesma versão, execute `docker compose up -d --wait`. O volume `postgres_data` mantém os dados. Preserve o `.env`, pois gerar outra senha não altera a senha de um banco já inicializado.

## Python e PostgreSQL

Use o PowerShell na raiz do projeto. Este caminho foi testado com Python 3.15.2 e PostgreSQL 17.

### 1. Prepare o banco

Use um banco vazio. Se precisar criá-lo, abra o `psql` com uma conta que possa criar usuários e bancos e execute os comandos abaixo. O `\password` pede a senha de forma interativa.

```sql
CREATE ROLE helpdesk LOGIN;
\password helpdesk
CREATE DATABASE helpdesk OWNER helpdesk;
```

### 2. Configure a conexão

Crie `.env` ao lado de `README.md`. Preencha a senha do banco e use uma chave aleatória independente de pelo menos 32 bytes para `JWT_SECRET`. Para gerar a chave localmente, execute `python -c "import secrets; print(secrets.token_urlsafe(48))"` e copie o resultado para o arquivo.

```dotenv
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
POSTGRES_DB=helpdesk
POSTGRES_USER=helpdesk
POSTGRES_PASSWORD=
JWT_SECRET=
```

Mantenha o arquivo local. Variáveis já definidas no terminal têm prioridade sobre o `.env`.

### 3. Instale as dependências e prepare as tabelas

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
.\venv\Scripts\python.exe -m alembic -c backend/alembic.ini current --check-heads
.\venv\Scripts\python.exe -m alembic -c backend/alembic.ini check
```

Procure `(head)` e `No new upgrade operations detected.` na saída. A rotina de alertas começa a consultar as tabelas assim que a API inicia.

### 4. Crie o primeiro administrador e inicie a API

Troque o e-mail pelo seu. No primeiro cadastro, o terminal pede uma senha de 6 a 30 caracteres e sua confirmação. Nas próximas inicializações, execute apenas a linha do Uvicorn.

```powershell
Push-Location backend
..\venv\Scripts\python.exe -m app.manage_users create --name "Administrador" --email admin@example.com --role admin
Pop-Location
.\venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

Mantenha esse terminal aberto e vá para [Primeiro acesso](#primeiro-acesso). Use **Ctrl+C** para encerrar.

## Primeiro acesso

1. Confira se a API responde com `{"status":"ok"}` em [GET /health](http://127.0.0.1:8000/health).
2. Entre com o administrador no [HelpDesk](http://127.0.0.1:8000/). O login confirma que a API consulta o banco e emite o token.
3. Crie as contas de atendimento e abra seu primeiro chamado pelo [roteiro de demonstração](demonstracao.md).

O sistema usa as mesmas permissões em todas as instalações. Não há senha padrão. Use dados fictícios ao demonstrar o projeto e compartilhe apenas os arquivos do repositório. Mantenha volumes, backups, tokens e capturas com dados reais fora do Git.

## Gerenciar contas pelo terminal

Para listar contas no Compose, execute `docker compose exec backend python -m app.manage_users list`. Para atualizar uma conta, confira o ID, o nome e o e-mail na listagem. Este exemplo troca o perfil de Ana para técnico.

```powershell
$idAna = Read-Host "ID da conta de Ana"
docker compose exec backend python -m app.manage_users update $idAna --name "Ana Ribeiro" --email ana@example.com --role technician
```

Com o ambiente virtual, abra a pasta `backend` e use `..\venv\Scripts\python.exe -m app.manage_users` seguido de `list`, `create` ou `update` e seus argumentos.

## Testes automatizados

A suíte cria e remove bancos temporários no PostgreSQL configurado. Use uma conta local de testes com permissão `CREATEDB`. Se criou o usuário `helpdesk` na etapa 1, um administrador do PostgreSQL pode conceder essa permissão no ambiente de testes com `ALTER ROLE helpdesk CREATEDB;` e retirá-la depois com `ALTER ROLE helpdesk NOCREATEDB;`.

Com o ambiente virtual da etapa 3 e o banco acessível pelo host, execute na raiz do projeto.

```powershell
.\venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.\venv\Scripts\python.exe -m pytest -q -W error --tb=short
```

## Problemas comuns

| Sintoma | O que conferir |
| --- | --- |
| Porta ocupada | No Compose, acrescente `BACKEND_PORT=8001` ao `.env` e recrie o backend com `docker compose up -d --wait backend`. Com Uvicorn, acrescente `--port 8001`. Atualize a URL no navegador. |
| Falha ao conectar ao banco | Confira host, porta, usuário e senha. No Compose, use `docker compose ps` para verificar o serviço `db`. |
| Login retorna 503 | Confira o tamanho de `JWT_SECRET` e reinicie o servidor. No Compose, execute `docker compose up -d --force-recreate --wait backend`. |
| Tabela ausente | Aplique `upgrade head` no mesmo banco que a API usa e confira `current --check-heads`. |
