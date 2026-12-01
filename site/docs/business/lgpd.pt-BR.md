# LGPD na prática

**Escrito para:** encarregados de dados (DPO), times jurídico e de conformidade, e qualquer pessoa que precise responder "isto é permitido?". Mostra o que a lei pede, o que o sistema faz e onde conferir.

!!! warning "Não é aconselhamento jurídico"
    A LGPD (Lei 13.709/2018) define resultados, não tecnologias. Esta página mostra quais controles **apoiam** cada exigência. Se um uso é lícito depende da base legal, da finalidade e do contexto, o que só o controlador e os seus advogados podem avaliar.

## Por que isso importa comercialmente

Além do dever de proteger as pessoas, a lei prevê sanções, inclusive multa de até 2% do faturamento da empresa no Brasil, limitada a R$ 50 milhões por infração (Art. 52). Um único pedido de exclusão sem resposta, ou um vazamento por um provedor de modelo, é um custo concreto, não teórico.

## O que a lei pede e o que o sistema faz

| Exigência | O que o negócio precisa | O que o sistema faz | Onde conferir |
|---|---|---|---|
| **Necessidade** (Art. 6º, III) | Tratar só o que a finalidade exige. | O modelo nunca recebe dados pessoais. As ferramentas devolvem só os campos que a pergunta precisa. Os documentos são mascarados antes de serem indexados. | [Segurança](../security.md), ADR 0004 |
| **Segurança** (Art. 6º, VII; Art. 46) | Medidas técnicas contra acesso não autorizado e vazamentos. | Guardrails em toda entrada e saída, um escopo por ferramenta, um cofre cifrado com conta de acesso separada por serviço, contêineres sem rota de saída. | [Segurança](../security.md) |
| **Prevenção e privacidade desde a concepção** (Art. 6º, VIII; Art. 46, §2º) | Proteger desde o projeto, não depois de um incidente. | A pseudonimização acontece antes do modelo. Cada ameaça da tabela tem um teste de ataque automatizado. | [Modelo de ameaças](../security.md#modelo-de-ameacas) |
| **Responsabilização** (Art. 6º, X; Art. 37) | Mostrar o que foi feito e manter registro do tratamento. | Toda revelação e toda exclusão é auditada: quem, que tipo de dado, quando. Nunca o valor. Cada resposta tem um trace de segurança. | [Trilha de auditoria](../security.md#a-trilha-de-auditoria-depois-de-uma-exclusao) |
| **Finalidade e término do tratamento** (Art. 6º, I; Art. 15) | Não guardar dados depois que a finalidade acaba. | Cada pseudônimo expira junto com a memória que pode se referir a ele (30 dias). Depois disso, nada consegue revertê-lo. | [Pseudonimização](../security.md#pseudonimizacao-nao-so-mascaramento) |
| **Exclusão sob pedido** (Art. 18, VI) | Apagar os dados de um cliente quando ele pede, dentro dos limites do Art. 16. | Uma chamada auditada remove o mapeamento do cliente para todos os atores e faz a memória do assistente esquecê-lo. Um recibo volta para o cliente. | [Cenário 3](scenarios.md#3-um-cliente-pede-para-ser-excluido) |
| **Transferência internacional** (Art. 33) | Saber quando os dados saem do Brasil e com qual fundamento. | O modelo padrão roda na sua própria máquina. Com um modelo hospedado, só pseudônimos saem, e a demonstração se limita a dados sintéticos. | [Rodar localmente](../run-locally.md) |
| **Anonimização e pseudonimização** (Art. 12; Art. 13, §4º) | Não chamar de anônimo um dado que pode ser revertido. | A documentação diz com clareza que dado pseudonimizado ainda é dado pessoal. A expiração *favorece* a anonimização, mas não a prova. | [Pseudonimização](../security.md#pseudonimizacao-nao-so-mascaramento) |

## O que o sistema não cobre

Ser claro sobre os limites faz parte de ser confiável.

- **Outros direitos do titular.** Confirmação e acesso (Art. 18, I e II), correção (III) e portabilidade (V) não foram construídos. O supervisor consegue ver um valor, mas não há exportação para o cliente.
- **Só o mapeamento do CPF é apagado.** Os tokens de nome, telefone ou e-mail da mesma pessoa expiram com o TTL. Uma exclusão completa exige uma busca no sistema de origem ([decisões](../decisions.md)).
- **O sistema de origem está fora do escopo.** O ERP ou CRM que guarda o dado original precisa ser tratado pelo seu próprio processo.
- **A comunicação de incidentes** (Art. 48) é um processo organizacional. A trilha de auditoria e a rede fechada ajudam uma investigação e limitam o dano, mas não a substituem.
- **Os logs mantêm tokens órfãos.** Depois de uma exclusão eles não apontam para ninguém, então são deixados de propósito.

## O que fica com a sua organização

| Item | Por que o sistema não pode decidir |
|---|---|
| **Base legal de cada tratamento** (Art. 7º) | Depende da finalidade do negócio e da relação com o cliente. |
| **Encarregado** (Art. 41) | Uma pessoa com nome e canal de contato, divulgada pelo controlador. |
| **Relatório de impacto, RIPD** (Art. 38) | Uma avaliação de risco do seu próprio uso, que pode usar esta documentação como insumo. |
| **Registro das operações** (Art. 37) | O registro cobre a empresa toda, não uma ferramenta. |
| **Política de retenção e exceções do Art. 16** | Alguns dados precisam ser guardados por obrigação legal ou fiscal, e só você sabe quais. |
| **Como um pedido é recebido e verificado** | Alguém precisa conferir que quem pede é o titular antes de um supervisor apagar qualquer coisa. |
| **Contratos com provedores de modelo** (Art. 33, Art. 39) | Operadores e transferências exigem cláusulas e, às vezes, garantias. |

## Onde o sistema escolhe privacidade em vez de conveniência

Estas trocas são deliberadas, e vale explicá-las ao negócio antes que surpreendam alguém.

- O assistente enxerga `<CPF_1>`, não "o Sr. Silva", então não consegue cumprimentar um cliente pelo nome.
- Mostrar um valor real é um passo manual de um supervisor, não automático.
- Um turno marcado como ataque não é guardado na memória.
- Um modelo local pequeno é mais lento e menos capaz que um modelo hospedado grande. A opção hospedada existe, com a pseudonimização mantida.
