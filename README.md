# TechDesk

Sistema web de gerenciamento de chamados de suporte técnico. A primeira entrega da API permite verificar que o servidor está em execução.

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
