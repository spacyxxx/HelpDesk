[HelpDesk](../README.md) / Demonstração

# Experimentar o HelpDesk

## Demo com Docker

Com Python 3.10 ou mais recente e Docker Compose v2, abra o Docker e o terminal na pasta do projeto. Se já usa a central normal, execute o comando nessa mesma pasta. Cada modo tem seu próprio banco.

```sh
python scripts/demo.py
```

Se ainda não tem os arquivos, [baixe o ZIP](https://github.com/spacyxxx/HelpDesk/archive/refs/heads/main.zip) e extraia uma vez. Também pode usar `git clone https://github.com/spacyxxx/HelpDesk.git` e entrar na pasta `HelpDesk`.

Na primeira execução o script prepara um banco PostgreSQL exclusivo, aplica as migrações e inicia a aplicação. Abra o endereço exibido no terminal. A porta inicial é [8001](http://127.0.0.1:8001/). Se estiver ocupada, o script escolhe outra livre. Clique em um perfil para entrar sem senha e use **Sair** para trocar de conta.

| Perfil | O que testar primeiro |
| --- | --- |
| Administrador · Marina | Abra Relatórios e compare os últimos 7 e 30 dias. |
| Técnico · Diego | Em Atribuídos a mim, abra a impressora do financeiro e confira a nota interna. |
| Funcionário · Ana | Confira a resposta pública na impressora e experimente reabrir o chamado da planilha. |

São 50 chamados distribuídos pelos últimos 30 dias, oito categorias, um administrador, cinco técnicos e quinze funcionários. Os prazos continuam correndo. Os gráficos refletem os registros do banco e mudam conforme você testa.

### Parar e restaurar

| Comando | Resultado |
| --- | --- |
| `python scripts/demo.py stop` | Para os serviços da demo e preserva os dados. |
| `python scripts/demo.py` | Inicia ou retoma a demo. |
| `python scripts/demo.py reset` | Após a confirmação com `RESET`, apaga o volume da demo e recria os exemplos. |

Guarde o arquivo local `.helpdesk-demo.env` na pasta do projeto. Ele identifica o ambiente e contém as credenciais internas. O script usa `docker-compose.demo.yml` e pode rodar ao lado da instalação normal. Qualquer pessoa com acesso à página de demonstração pode entrar como administrador. Use apenas dados fictícios e mantenha a demo em localhost.

## Roteiro manual

Para acompanhar um caso desde o início na sua própria central, execute `python scripts/start.py` e siga o [guia de instalação](instalacao.md). Na demo, pule a etapa 1, entre como Funcionário e use um título diferente na etapa 2.

As capturas mostram a aplicação com dados fictícios em um banco isolado. Use o código que aparecer na sua tela. Para trocar de perfil, abra o menu da conta e clique em **Sair**.

## 1. Marina prepara o atendimento

Com a conta de administrador, abra **Categorias → Nova categoria** e cadastre **Equipamentos**. Em **Usuários → Novo usuário**, crie duas contas com senhas próprias.

| Nome | E-mail de exemplo | Perfil |
| --- | --- | --- |
| Ana Ribeiro | ana@example.com | Funcionário |
| Diego Martins | diego@example.com | Técnico |

## 2. Ana pede suporte

Entre como Ana e selecione **Abrir chamado**. Escolha **Equipamentos** e preencha os campos.

- **Título** — Impressora do financeiro parada
- **Descrição** — A fila de impressão travou. Os documentos enviados desde as 9h continuam pendentes.

Clique em **Abrir chamado** e anote o código. Em **Meus chamados**, confira o status **Aberto** e a prioridade **Média**.

## 3. Diego assume o chamado

Entre como Diego, abra **Fila de atendimento** e selecione o código anotado. Clique em **Assumir chamado** e confirme. O chamado passa para **Em andamento** e aparece em **Atribuídos a mim**. Essa ação registra a primeira resposta.

Em **Comentários**, escolha **Resposta pública** e escreva “Vou verificar a fila de impressão e aviso assim que puder testar”. Depois selecione **Nota interna** e registre “Fila bloqueada no servidor de impressão”. Abra **Prazos de atendimento** para consultar os dois vencimentos.

![Tela do técnico com o histórico do chamado, a conversa, as ações de atendimento e os prazos](imagens/atendimento.png)

## 4. Ana acompanha a conversa

Entre como Ana. Clique no sino e localize o título em **Não lidas**. A linha reúne os avisos do chamado. O contador soma os avisos individuais. Expanda o grupo para ler os eventos e use o ✓ da linha para marcá-los como lidos.

Abra o chamado pelo título em **Lidas**. Ana vê a resposta pública. A nota sobre o servidor fica restrita ao técnico responsável e à administração.

No celular, Diego vê os avisos da fila técnica agrupados da mesma forma.

<img src="imagens/avisos.png" width="290" alt="Notificações no celular de Diego, com uma linha por chamado e controle de leitura">

## 5. Diego resolve e Ana confirma

1. Como Diego, abra **Atribuídos a mim** e escolha **Registrar solução**. Informe “Reiniciei a fila e imprimi uma página de teste”.
2. Como Ana, abra o chamado **Resolvido**. Se a impressão funcionar, clique em **Confirmar solução**. O status passa para **Fechado**, que é definitivo.
3. Para ensaiar a reabertura, escolha **Reabrir chamado** antes de confirmar. Diego continua responsável e precisa registrar uma nova solução.

## 6. Marina confere os resultados

Como administrador, abra **Relatórios**, filtre por **Equipamentos** e clique em **Filtrar**. Confira o total de resolvidos e abra **Consultar dados** para ler os valores do gráfico. Um chamado fechado continua contando como resolvido.

Na captura, dois chamados levaram duas e três horas para serem resolvidos. A média é de **2,5 horas**. Na [visão geral](imagens/painel.png), o indicador de SLA considera os cinco chamados ativos. Três estão dentro do prazo, o que resulta em **60%**.

![Relatório com sete chamados, dois resolvidos e gráficos por categoria, prioridade, técnico e dia](imagens/relatorios.png)

## 7. Explore as outras ações

| Perfil | O que experimentar |
| --- | --- |
| Administrador | Cadastre um segundo técnico, ajuste a prioridade de um chamado aberto e redistribua o atendimento. Compare os relatórios por período, categoria e técnico. |
| Técnico responsável | Registre um diagnóstico, coloque o chamado em espera e retome o atendimento. Confira os eventos no histórico e os prazos de primeira resposta e resolução. |
| Funcionário | Pesquise pelo código, confira a conversa e acompanhe as notificações. Abra outro chamado para testar a reabertura antes de confirmar a solução. |

Para conferir a privacidade, crie um segundo funcionário. Entre nessa conta e verifique que os chamados de Ana não aparecem. Volte à conta de Ana e confira que a nota interna do técnico continua oculta.

[Repetir o fluxo pela API](api.md) · [Entender as regras de atendimento](arquitetura.md)
