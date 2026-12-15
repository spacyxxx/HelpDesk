[HelpDesk](../README.md) / Instalação

# Rodar o HelpDesk localmente

Quer testar com contas e chamados prontos? Use o [modo de demonstração](demonstracao.md#demo-com-docker) na mesma pasta. O guia abaixo prepara uma instalação vazia.

## Docker Compose

### 1. Baixe o projeto uma vez

Use Python 3.10 ou mais recente e Docker Compose v2. No Windows, abra o Docker Desktop com contêineres Linux. Os scripts usam a biblioteca padrão do Python. O Docker instala o PostgreSQL e as dependências da aplicação.

[Baixe o ZIP](https://github.com/spacyxxx/HelpDesk/archive/refs/heads/main.zip), extraia e abra o terminal na pasta que contém `README.md`. Se preferir Git, execute os comandos abaixo.

```sh
git clone https://github.com/spacyxxx/HelpDesk.git
cd HelpDesk
```

Se já usa a demo, continue na mesma pasta. No Linux e macOS, substitua `python` por `python3` quando necessário.

### 2. Inicie sua central

```sh
python scripts/start.py
```

O script prepara o banco, aplica as migrações e inicia a aplicação. Na primeira vez, informe seu nome, e-mail e uma senha de 6 a 30 caracteres. Digite a senha novamente para confirmar. A senha fica oculta durante a digitação.

Ao terminar, abra o endereço exibido no terminal. A primeira opção é [http://127.0.0.1:8000](http://127.0.0.1:8000/). Se essa porta estiver ocupada em uma instalação nova, o script escolhe outra livre e salva a escolha.

Se interromper o cadastro, execute o mesmo comando para continuar. Quando já existe um administrador, o script mantém as contas e pula o cadastro.

### 3. Pare e retome quando quiser

| Ação | Comando |
| --- | --- |
| Parar a central e manter os dados | `python scripts/start.py stop` |
| Iniciar novamente | `python scripts/start.py` |
| Conferir os serviços | `docker compose ps` |

Guarde `.env` e `compose.yaml` na pasta do projeto. O primeiro contém a configuração privada e o segundo define os serviços locais. O volume do PostgreSQL guarda os dados. Evite copiar esses arquivos para outra instalação ou alterar o nome do projeto. A demo tem sua própria configuração.

[Ir para o primeiro acesso](#primeiro-acesso) · [Instalar sem Docker](#python-e-postgresql)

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

1. Abra o endereço indicado pelo terminal e entre com a conta de administrador.
2. Em **Categorias → Nova categoria**, cadastre uma área de atendimento, como Equipamentos.
3. Em **Usuários → Novo usuário**, cadastre um técnico e um funcionário com e-mails diferentes.
4. Saia e entre como funcionário para abrir o primeiro chamado. Entre como técnico para assumi-lo na fila. [Ver o atendimento completo](demonstracao.md#2-ana-pede-suporte)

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
| Porta ocupada | No Compose, ajuste `BACKEND_PORT` no `.env` para uma porta livre e rode `python scripts/start.py` novamente. Com Uvicorn, acrescente `--port 8001`. Atualize a URL no navegador. |
| Falha ao conectar ao banco | Confira host, porta, usuário e senha. No Compose, use `docker compose ps` para verificar o serviço `db`. |
| Login retorna 503 | Confira o tamanho de `JWT_SECRET` e reinicie o servidor. No Compose, execute `docker compose up -d --force-recreate --wait backend`. |
| Tabela ausente | Com Docker, execute `python scripts/start.py` para aplicar as migrações. Sem Docker, repita a etapa 3 do guia manual. |
