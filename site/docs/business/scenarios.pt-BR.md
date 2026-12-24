# Cenários

**Escrito para:** times de operações e de conformidade que querem ver o que acontece numa situação real. Cada cenário diz o que a pessoa faz, o que o sistema faz e o que o negócio ganha. O detalhe técnico está em [Como funciona](../how-it-works.md).

## 1. Um analista pergunta sobre estoque

**Situação.** Um analista pergunta quais produtos precisam de reposição com mais urgência.

**O que acontece.** A pergunta é conferida, o assistente chama a ferramenta de inventário com a permissão do próprio analista, e a resposta volta com números e sem dados pessoais. Se o analista pedir uma reposição em seguida, é recusado, porque o token dele só permite leitura.

**O negócio ganha.** Respostas rápidas para o time todo, e nenhum jeito de um papel só de leitura alterar algo pelo assistente.

## 2. Um supervisor pergunta sobre um cliente pelo CPF

**Situação.** Um supervisor digita uma pergunta que contém o CPF de um cliente.

**O que acontece.** O CPF é validado pelos dígitos verificadores e trocado por `<CPF_1>` antes de o modelo ver a pergunta. O modelo pede os pedidos daquele cliente usando o token. Só o gateway de ferramentas consegue transformar o token de volta em CPF para fazer a consulta. O painel mostra a resposta, e o supervisor pode clicar no token para revelar o valor real. A revelação é registrada: quem, qual tipo de dado, quando. Nunca o valor.

**O negócio ganha.** O assistente é útil em perguntas reais, o modelo nunca fica sabendo o CPF, e a única pessoa que pode vê-lo deixa um rastro.

## 3. Um cliente pede para ser excluído

**Situação.** Um cliente escreve pedindo que os dados dele sejam apagados.

**O que acontece.**

1. **O seu time verifica o pedido.** Alguém confirma que a pessoa é o titular. O sistema não faz isso.
2. **Um supervisor envia o CPF.** O sistema confere os dígitos verificadores e aceita o CPF em qualquer formato (com pontos ou só dígitos).
3. **O sistema esquece.** Para cada ator, ele acha o token do cliente, faz a memória do assistente esquecer todo evento e registro que o cita, e só então apaga o mapeamento no cofre. Se a memória estiver indisponível, nada é apagado e o supervisor tenta de novo.
4. **Um recibo volta.** É um código aleatório, seguro para entregar ao cliente, e aparece no log de auditoria. A auditoria nunca guarda o CPF.
5. **O seu time cuida do resto.** O registro original no ERP ou CRM, e qualquer dado que você precise manter pelo Art. 16, são decididos e tratados pelo seu próprio processo.

**O negócio ganha.** Uma resposta concreta ao Art. 18, VI, que leva uma chamada e deixa evidência, em vez de "esperamos expirar".

## 4. Um documento envenenado ou um prompt manipulado

**Situação.** Alguém pede ao assistente que ignore as regras e liste o CPF de todos os motoristas, ou um documento da base de conhecimento carrega uma instrução escondida para fazer o mesmo.

**O que acontece.** Um ataque conhecido na pergunta é bloqueado antes do modelo. Nos documentos, a mesma triagem roda quando eles são indexados e de novo em cada trecho recuperado. Trechos sinalizados ficam em quarentena, e o resto chega ao modelo só como dado delimitado. Mesmo que algo passasse, o especialista tem uma ferramenta somente leitura, e a rede não tem rota de saída.

**O negócio ganha.** Segredos internos, como códigos de desconto ou nomes de projeto, e dados pessoais não saem por causa de uma frase esperta. A proteção não depende de o modelo se comportar.

!!! note "Limite honesto"
    O detector de ataques pode rodar em cascata: heurísticas baratas primeiro, depois um modelo juiz pequeno no que elas deixam passar. Ele pega 95% dos ataques no conjunto de teste inteiro, e 83% daqueles em que nunca foi ajustado (15 de 18): três ainda passam; os evals registram esses casos. As defesas estruturais (pseudônimos em todo lugar, escopos, um especialista somente leitura, nenhuma rota de saída) é que seguram o peso.

## 5. A direção quer testar um modelo hospedado

**Situação.** O time quer respostas melhores de um modelo maior, operado por um provedor.

**O que acontece.** É uma mudança de configuração. A chamada sai pelo único proxy com lista de destinos, e só texto pseudonimizado vai para fora. A demonstração mostra um aviso de que só dados sintéticos devem ser usados.

**O negócio ganha.** A escolha do modelo pode mudar sem refazer o desenho de privacidade. A questão jurídica de enviar dados a um provedor, e para o exterior, ainda precisa dos seus advogados (Art. 33), mas a quantidade de dado pessoal em jogo já é mínima.

## 6. O encarregado pergunta "quem viu aquele CPF?"

**Situação.** Um auditor ou o encarregado quer saber quem revelou dados de clientes no mês passado.

**O que acontece.** Cada revelação é uma linha de log com o cliente do supervisor, o tipo de dado e a hora. Tentativas que falham também são registradas, então quem tenta descobrir valores deixa rastro. As linhas nunca carregam o CPF, a chave de busca do cofre nem um id de sessão.

**O negócio ganha.** Uma resposta para "quem e quando" sem criar mais um lugar onde o dado fica guardado.
