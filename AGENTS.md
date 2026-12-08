# Instruções do TechDesk

## Fluxo de trabalho

- No início de cada sessão, leia AGENTS.md, ROADMAP.md e PROGRESS.md na raiz. Consulte o estado do Git antes de editar e preserve alterações do usuário.
- Trabalhe apenas na etapa autorizada. Peça autorização antes de avançar, alterar a arquitetura ou modificar a stack. Commits e pushes também exigem autorização explícita.
- Ao terminar uma etapa, verifique os critérios de conclusão e atualize PROGRESS.md com o que foi entregue, os comandos de verificação e seus resultados, as pendências e a próxima etapa.
- Atue como mentor de uma pessoa com conhecimento intermediário em Python. Explique as decisões, o fluxo do código e como verificar o comportamento.
- Use dados reais do PostgreSQL nas funcionalidades entregues. Reserve fixtures e dados sintéticos para testes isolados. Registre integrações pendentes no progresso.

## Stack e arquitetura

- Backend em Python com FastAPI, SQLAlchemy e Pydantic. Use PostgreSQL para persistência e Alembic para migrações.
- Interface em HTML, CSS, JavaScript e Bootstrap. Use Chart.js para representar métricas calculadas a partir do banco.
- Use Docker e Docker Compose para execução em contêineres, Git e GitHub para versionamento, e Pytest e HTTPX para testes. Use JWT para autenticação e aplique permissões para administrador, técnico e funcionário.
- Preserve a estrutura de `backend/app/`. Use `routers/` para HTTP, `schemas/` para validação e serialização, `services/` para regras de negócio, `models/` para persistência, `database/` para conexão e sessões, `dependencies/` para dependências do FastAPI e `core/` para configuração e utilitários transversais. Mantenha os testes em `backend/tests/`.
- Mantenha os roteadores focados em receber a requisição, acionar a regra de negócio e devolver a resposta. Garanta consistência transacional para operações que gravam o chamado e seu histórico.

## Código, segurança e testes

- Siga PEP 8, use nomes descritivos e anotações de tipo nas interfaces relevantes. Aproveite os padrões e as dependências existentes antes de introduzir abstrações.
- Valide entradas com Pydantic e delimite os campos expostos nas respostas. Registre alterações de esquema em migrações Alembic.
- Leia segredos da configuração de ambiente e mantenha arquivos locais com credenciais fora do Git. Use hash de senha adequado e valide assinatura e expiração dos JWTs. Exclua senhas, tokens e segredos de respostas, logs e auditoria.
- Autorize cada operação no backend, verificando perfil, vínculo com o chamado e visibilidade dos dados. Restrinja notas internas aos perfis autorizados. Aplique menor privilégio.
- Use Pytest para regras de negócio e HTTPX para fluxos HTTP. Cubra cenários de sucesso, entradas inválidas, acessos negados e isolamento entre usuários. Use um banco de testes isolado para verificar persistência, consultas e migrações.
