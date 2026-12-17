# Como usar o painel: papéis, conversas e operadores

Quem pode fazer o quê no painel, onde ficam as conversas e como um administrador adiciona pessoas. Os motivos estão no [ADR 0026](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0026-people-conversations-and-operators.md).

## Três papéis, três deveres

| | Analista | Supervisor | Administrador |
|---|---|---|---|
| Perguntar ao agente | sim | sim | não |
| Guardar as próprias conversas | sim | sim | não |
| Revelar um pseudônimo (com auditoria) | não | sim | não |
| Aprovar uma escrita pedida pelo agente | não | sim | não |
| Criar e gerenciar operadores | não | não | sim |

O administrador cuida das pessoas e nunca mexe nos dados. Uma conta com `admin` e também um papel de operador recebe só a administração, então os dois deveres nunca se encontram na mesma sessão.

## Conversas salvas

![O painel depois de recarregar. À esquerda, a lista de conversas com uma aberta. No meio, uma pergunta em que o CPF aparece como pseudônimo, e a resposta do agente. À direita, as aprovações pendentes e o trace de segurança da resposta](assets/img/panel-conversations.png)

- **Elas continuam lá depois de recarregar ou de sair**, por 30 dias. Cada uma pode ser continuada, renomeada ou excluída.
- **Elas guardam pseudônimos, nunca o valor.** O CPF digitado volta como `<CPF_1>`, e um título com CPF também é pseudonimizado. O supervisor ainda pode clicar para revelar.
- **Elas são de uma pessoa só.** Dois analistas não veem as conversas um do outro, e o agente não mistura as memórias deles.
- **Uma pergunta bloqueada não é guardada**, então não reaparece.
- **Excluir uma conversa** remove as mensagens, o título e o resumo. Os fatos que o agente já tinha aprendido continuam na memória de longo prazo até que um apagamento os alcance.

### Onde elas ficam
Uma conversa é a memória de curto prazo do agente lida de volta como chat, então não existe uma segunda cópia para proteger. Ela expira junto com os pseudônimos, e [apagar um CPF](decisions/privacy.md) alcança todas as conversas que o citam.

## Gerenciar operadores

![A tela do administrador: um formulário para criar um operador, e a tabela de operadores com papel, situação e os botões para redefinir a senha ou desativar a conta](assets/img/panel-operators.png)

1. Entre como administrador. Localmente é a `alice.admin`, com a `DEMO_ADMIN_PASSWORD` do `.env`.
2. Preencha o nome, o usuário e o papel, e crie a conta.
3. Copie a senha provisória. Ela aparece uma única vez; entregue por um canal privado.
4. No primeiro acesso, o Keycloak faz a pessoa escolher a própria senha.

**Trocar o papel, desativar a conta ou redefinir a senha encerra as sessões da pessoa na hora**, no painel e no Keycloak. Dois limites são de propósito:

- **Contas são desativadas, nunca excluídas.** Uma conta nova com o mesmo nome herdaria as conversas da antiga.
- **Administradores não alteram a própria conta**, então o último deles não consegue trancar todo mundo para fora.

## Como o agente sabe quem está perguntando

O agente roda com um token de máquina que todos do mesmo papel compartilham, e nunca recebe o token de uma pessoa. Por isso o BFF assina uma declaração curta com o nome da pessoa e a envia em um cabeçalho próprio. O orquestrador só a aceita com assinatura válida, dentro de dois minutos e junto de um token do mesmo cliente. Sem ela, a requisição não tem nenhuma conversa.

## Solução de problemas

| Sintoma | Causa e correção |
|---|---|
| `PERSON_ASSERTION_KEY must have at least 32 bytes` ao iniciar | O `.env` é anterior a este recurso: rode `scripts/init-env.sh` |
| Toda pergunta responde `forbidden` | O BFF e o orquestrador têm chaves diferentes: reinicie os dois com o mesmo `.env` |
| A tela de operadores diz que o provedor de identidade está indisponível | O Keycloak está fora do ar, ou o volume dele é anterior ao cliente `panel-admin`: o arquivo do realm só é importado em um volume vazio |
| `[CPF]` no lugar de `<CPF_1>` em uma conversa antiga | O cofre local foi reiniciado e a numeração recomeçou, então os pseudônimos antigos foram desligados de propósito |
