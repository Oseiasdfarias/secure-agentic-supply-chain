# Como falar disso

**Escrito para:** quem precisa explicar este projeto para um público não técnico: um gestor, um cliente, um recrutador, um encarregado de privacidade. Traz o pitch em três tamanhos, um glossário do técnico para o negócio, as perguntas a esperar e as afirmações a evitar.

## O pitch

**Em dez segundos.** "Um assistente de IA para operações de cadeia de suprimentos que responde perguntas sobre pedidos e fornecedores sem que a IA jamais veja dados pessoais de ninguém."

**Em trinta segundos.** "Times de operações querem perguntar à IA sobre pedidos, motoristas e clientes, mas esses dados são protegidos pela LGPD. Construí um assistente em que o dado pessoal é trocado por códigos estáveis antes de a IA ver, cada ação é conferida contra a permissão da pessoa, e um cliente pode ser excluído sob pedido, com recibo. É um projeto de estudo com dados sintéticos, e cada controle tem um teste que o ataca."

**Em dois minutos.** Use quatro momentos:

1. **O problema.** O valor da IA está nos dados operacionais, e dado operacional é dado pessoal.
2. **A abordagem.** A privacidade faz parte da arquitetura, não é uma promessa num prompt. O modelo trabalha com pseudônimos, os valores reais ficam num cofre e mostrar um deles é decisão de um supervisor.
3. **A prova.** Cada risco tem um teste de ataque automatizado, a exclusão funciona de ponta a ponta e a trilha de auditoria nunca registra o valor.
4. **Os limites.** Dados sintéticos, um direito do titular totalmente construído e deveres organizacionais que continuam com a empresa.

## Do técnico para a linguagem de negócio

| Termo técnico | Em termos de negócio | Uma frase que você pode usar |
|---|---|---|
| **Pseudonimização** | Trocar o dado de uma pessoa por um código que só um sistema controlado consegue reverter. | "A IA vê cliente-um, não o cliente." |
| **Cofre (vault)** | O único lugar protegido onde os valores reais ficam. | "O dado real fica num lugar só, com um responsável, não copiado por toda parte." |
| **Busca por HMAC** | Uma impressão digital usada para achar um registro sem guardar o valor de forma legível. | "Conseguimos achar um cliente para apagá-lo sem manter o CPF dele à vista." |
| **Guardrail** | Uma verificação de regras sobre o que entra e sai da IA. | "Um ponto de controle que barra ataques e vazamentos nos dois sentidos." |
| **Injeção de prompt** | Enganar a IA com um texto que manda ela quebrar as próprias regras. | "Um usuário, ou um documento, dizendo 'ignore as suas instruções'." |
| **Menor privilégio / escopos** | Cada pessoa e cada ferramenta recebe só as permissões de que precisa. | "A IA nunca consegue fazer mais do que a pessoa que perguntou." |
| **Token (OAuth)** | Um crachá digital que diz quem você é e o que pode fazer. | "O assistente carrega o crachá de quem perguntou, não o dele." |
| **Ferramenta MCP** | Uma função de negócio que a IA pode chamar, como consultar o estoque. | "As únicas ações que o assistente pode tomar, cada uma com a sua permissão." |
| **RAG / base de conhecimento** | A IA respondendo a partir dos seus próprios documentos. | "Respostas dos seus procedimentos, não da imaginação dela." |
| **Memória com TTL** | O que o assistente lembra entre sessões, com data de validade. | "Ele lembra preferências por 30 dias, sem dado pessoal dentro." |
| **Proxy de saída / sem rota de saída** | Os agentes não alcançam a internet a não ser por uma porta controlada. | "Mesmo um agente invadido não tem para onde enviar os dados." |
| **Trilha de auditoria** | Um registro de quem fez o quê e quando, sem o valor sensível. | "Mostramos quem revelou um CPF, e o log não contém o CPF." |
| **Humano no circuito** | Uma pessoa toma a decisão sensível. | "Revelar um valor é um botão do supervisor, nunca uma escolha da IA." |
| **Falhar fechado** | Se uma verificação de segurança quebra, a requisição para. | "Se o ponto de controle cai, nada passa." |
| **Token órfão** | Um código que sobrou e não aponta mais para ninguém. | "Depois da exclusão, códigos antigos nos logs não significam nada." |

## Perguntas a esperar

**Um executivo ou o financeiro**

- *O que isto economiza ou evita?* Permite usar IA em dados operacionais sem a exposição que fez o jurídico barrar. Não cite números que o projeto não mede.
- *Podemos usar um modelo maior?* Sim, por configuração, com a pseudonimização mantida. A questão da transferência precisa de revisão jurídica.

**O encarregado ou o jurídico**

- *Isto está em conformidade com a LGPD?* Diga: "apoia a conformidade, e aqui está o que cada controle atende." Nunca diga "conforme" para a empresa toda. Veja [LGPD na prática](lgpd.md).
- *Dado pseudonimizado é anônimo?* Não. Continua sendo dado pessoal enquanto puder ser revertido. A expiração favorece a anonimização, mas não a prova.
- *E a exclusão?* Uma chamada auditada, para o CPF, em qualquer formato. Remove o mapeamento e a memória do assistente. O sistema de origem e outros identificadores são tratados à parte.
- *Quem pode ver um CPF?* Só um supervisor, por uma ação explícita registrada sem o valor.

**Segurança**

- *A IA pode ser enganada para vazar?* Os ataques conhecidos são bloqueados pela heurística, e as paráfrases por um modelo juiz pequeno em cascata (recall 0,95 no conjunto de teste inteiro e 0,83 no hold-out, com três ataques ainda passando). As defesas estruturais limitam o dano do que passa: pseudônimos, escopos, um especialista somente leitura, nenhuma rota de saída. Diga o limite antes que o encontrem.
- *E se o provedor do modelo for invadido?* O provedor só guarda pseudônimos.

**Operações**

- *Isso atrasa o trabalho?* Um modelo local pequeno pode levar de segundos a uns dois minutos por resposta. Um modelo hospedado maior é mais rápido.
- *Ele pode fazer pedidos?* Só com a permissão de um supervisor, porque uma reposição exige o escopo de escrita.

## Afirmações a evitar

| Evite | Diga em vez disso |
|---|---|
| "É compatível com a LGPD." | "Apoia a conformidade com a LGPD. Estes são os controles, e estes são os deveres que continuam com a empresa." |
| "Os dados são anônimos." | "Os dados são pseudonimizados. Continuam sendo dados pessoais enquanto puderem ser revertidos." |
| "A IA não vaza dados." | "A IA nunca recebe dado pessoal, e os ataques são testados. Aqui está o que os testes não cobrem." |
| "Está pronto para produção." | "É um projeto de estudo com dados sintéticos. O lado AWS é código: os adaptadores de modelo e de guardrail do Bedrock estão testados offline, e a rede está em Terraform; faltam dois adaptadores." |
| "A exclusão é completa." | "A exclusão cobre o mapeamento do CPF e a memória do assistente. O sistema de origem é tratado à parte." |

## Para onde ir depois

- [O problema de negócio](index.md) para a história e os cinco riscos.
- [LGPD na prática](lgpd.md) para a ligação com a lei.
- [Cenários](scenarios.md) para situações concretas.
- [Decisões e limitações](../decisions.md) para a lista honesta do que falta.
