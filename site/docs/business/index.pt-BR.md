# O problema de negócio

**Escrito para:** donos de produto, líderes de operações, encarregados de privacidade e conformidade, e executivos que precisam decidir se um assistente de IA pode tocar em dados operacionais. As páginas técnicas explicam como o sistema funciona; estas explicam por que ele existe e o que permite a uma empresa fazer.

## A situação

Uma empresa de distribuição ou de manufatura faz as mesmas perguntas o dia inteiro:

- *Quais pedidos em aberto este cliente tem?*
- *Quais produtos precisam ser repostos primeiro?*
- *Qual é o procedimento para inspecionar uma entrega atrasada?*

Hoje as respostas ficam atrás de planilhas, de uma fila de BI ou de um colega que sabe onde procurar. Um assistente de IA responde em segundos, em linguagem comum. Esse é o valor.

## Por que as empresas hesitam

Os dados que tornam o assistente útil são os mesmos que a LGPD protege. Pedidos, motoristas e clientes carregam CPF, CNH, placas, telefones e endereços. Colocar um modelo de linguagem na frente desses dados abre cinco caminhos novos para errar:

| Risco | Como aparece na prática | Ângulo da LGPD |
|---|---|---|
| **Dados enviados a um provedor de modelo** | O CPF de um cliente é digitado numa pergunta e viaja para uma API externa, talvez no exterior. | Compartilhamento e transferência internacional (Art. 33); necessidade (Art. 6º, III). |
| **Cópias que ninguém controla** | O mesmo CPF vai parar em logs, na memória do assistente e em traces, muito depois de a finalidade acabar. | Finalidade e término do tratamento (Art. 6º, I; Art. 15). |
| **O assistente faz mais do que deveria** | Um analista só de leitura leva o assistente a pedir uma reposição ou a mostrar um valor que não deveria ver. | Segurança e prevenção (Art. 6º, VII e VIII; Art. 46). |
| **Ser enganado** | Um usuário, ou um documento envenenado na base de conhecimento, manda o assistente ignorar as regras e vazar dados. | Segurança (Art. 46). |
| **Um pedido de exclusão sem resposta** | Um cliente pede para ser apagado e ninguém sabe dizer para onde os dados dele foram. | Direitos do titular (Art. 18, VI). |

As reações de sempre são **proibir** o assistente (o valor se perde) ou **confiar no prompt** ("dissemos a ele para não vazar"), o que não é um controle. Nenhuma das duas responde à pergunta que um encarregado vai fazer: *você consegue me mostrar?*

## A abordagem

O projeto trata a privacidade como arquitetura, de modo que o assistente seja útil sem receber dados pessoais.

{{diagram:context}}

| Em vez de | O sistema faz | Por que importa para o negócio |
|---|---|---|
| Enviar dados reais ao modelo | Troca cada dado pessoal por um pseudônimo estável, como `<CPF_1>`, antes de o modelo ver qualquer coisa | O modelo ainda raciocina sobre "o mesmo cliente" sem saber quem ele é. |
| Confiar ações ao modelo | Confere a permissão de quem pergunta em cada ferramenta, com o token dessa pessoa | O assistente nunca consegue fazer mais do que a pessoa que o usa. |
| Deixar qualquer um ver valores reais | Faz da revelação um botão do supervisor, auditado e com limite de taxa | Uma pessoa decide, nunca o modelo, e toda revelação deixa registro. |
| Esperar que logs e memória estejam limpos | Pseudonimiza na origem, então logs e memória só guardam tokens | Menos lugares para procurar quando um cliente pede a exclusão. |
| Esperar os dados expirarem | Apaga um cliente sob pedido, em uma chamada auditada | Existe uma resposta ao Art. 18, VI que não é "espere 30 dias". |
| Supor que a rede é segura | Não dá aos agentes nenhuma rota para a internet além de um proxy com lista de destinos | Um agente manipulado não consegue mandar dados para fora. |

## O que o negócio ganha

- **Velocidade sem exposição:** perguntas de operações respondidas em segundos, com os dados pessoais mantidos na zona confiável.
- **Uma resposta defensável para o encarregado:** cada controle corresponde a uma exigência e tem um teste que o ataca ([LGPD na prática](lgpd.md)).
- **Um processo de exclusão:** um caminho documentado do pedido do cliente até um resultado auditado ([cenários](scenarios.md)).
- **Um jeito de explicar:** os mesmos fatos, em linguagem de negócio, para cada público ([como falar disso](talking.md)).

## O que isto não é

!!! warning "Um projeto de estudo com dados sintéticos"
    Todos os dados pessoais aqui são fictícios, gerados com dígitos verificadores válidos. O sistema **apoia** a conformidade com a LGPD; ele não torna uma organização conforme por si só, e nada nestas páginas é aconselhamento jurídico. A base legal de cada tratamento, o encarregado, o relatório de impacto e a política de retenção são decisões da empresa e dos seus advogados ([o que fica com você](lgpd.md#o-que-fica-com-a-sua-organizacao)).
