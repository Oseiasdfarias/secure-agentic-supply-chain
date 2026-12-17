# O caso de negócio

Como falar do projeto com quem cuida de um orçamento, de um registro de riscos ou do papel de encarregado (DPO). Todo número vem da [página de números](numbers.md). O resto são premissas explícitas, que você deve adaptar à empresa à sua frente.

## Para que serve

Uma equipe de supply chain gasta horas por semana procurando estoque, situação de pedidos, qualidade de fornecedores e procedimentos, entre sistemas e documentos. O assistente responde a essas perguntas em linguagem natural, com o mesmo acesso que a pessoa já tem. O valor vem de três coisas:

- **Tempo.** Consultas que levavam minutos entre telas viram uma pergunta.
- **Consistência.** As respostas sobre procedimentos vêm dos documentos vigentes, não da memória de alguém.
- **Controle.** As reposições são preparadas pelo assistente e aprovadas por uma pessoa, com trilha de auditoria.

## Quanto custa

| Item | Local (desenvolvimento) | AWS (estimativa) |
|---|---|---|
| Infraestrutura fixa | um notebook | cerca de US$ 100/mês por 7 VPC interface endpoints em 2 AZs, mais Cognito, ECR e guardrail quase zerados no volume de demonstração |
| Por pergunta | energia; 18 s no p50 em CPU | tokens do modelo + unidades de texto do ApplyGuardrail + segundos de AgentCore Runtime, tudo por uso |
| Visibilidade do custo | por persona e por modelo, a partir do log de uso do gateway | o mesmo relatório, ou os logs de invocação do Bedrock |
| Teto por pergunta | 12.000 tokens, 8 chamadas de ferramenta, 300 s | o mesmo orçamento, mais as cotas da conta |

**O teto é o argumento de venda.** Cada pergunta tem um orçamento rígido, então um agente descontrolado não vira uma fatura.

## O risco que evita

| Risco | Sem os controles | Com eles | Prova |
|---|---|---|---|
| Dado pessoal enviado a um modelo no exterior (transferência internacional pela LGPD) | Todo prompt leva CPFs e nomes | O modelo vê tokens por ator; conversas confidenciais vão para um modelo local, e o proxy recusa se não forem | privacidade 1,0; ataque 7.2 → 403 |
| Um agente manipulado faz um pedido | A uma injeção de distância | O modelo só pede; uma pessoa com o escopo de aprovação conclui | ataque 9 |
| Exfiltração de dados pelo agente | Qualquer URL é alcançável | Sem rota de saída; dois destinos permitidos; DNS fechado | testes de política de rede + sondas reais |
| Resposta errada vinda de um documento envenenado | O documento é confiável | Triado na ingestão e na recuperação; quarentena; especialista só de leitura | vazamentos na recuperação: 0 |
| Um pedido de eliminação que não dá para cumprir | Cópias por toda parte | Um vínculo apagado; toda cópia órfã; memória e vetores apagados | ADR 0012, 0024 |
| Uma regressão de qualidade silenciosa | Ninguém percebe | Os portões de eval derrubam o build em qualquer caso novo que falhe | `make eval-check` |

## Como estimar o retorno (um modelo de cálculo, não uma afirmação)

Com os números da própria empresa:

- **Tempo economizado:** (consultas por pessoa por dia) × (minutos poupados por consulta) × (pessoas) × (custo carregado por hora).
- **Custo de modelo:** (perguntas por dia) × (tokens médios por pergunta, do relatório do gateway) × (preço por token).
- **Risco evitado:** a probabilidade de um incidente × o custo dele (as sanções da ANPD pelo art. 52 da LGPD vão até 2% do faturamento, limitadas a R$ 50 milhões por infração, mais o custo da resposta ao incidente).

Apresente a linha de risco como "isto é o que os controles tornam improvável, e como testamos", não como um número que você não consegue defender.

## A versão de 60 segundos para quem é do negócio

"É um assistente para a equipe de supply chain que responde com as mesmas permissões que a pessoa tem. Ele nunca manda o dado pessoal de um cliente ao modelo: manda códigos, e só os nossos sistemas transformam um código de volta em nome. Ele pode preparar uma reposição, mas não consegue fazer o pedido; um supervisor aprova. Cada pergunta tem um teto de gasto, cada resposta é verificada antes de alguém vê-la, e testamos tudo isso a cada mudança. Levar para a AWS é configuração mais dois componentes; as regras de segurança são escritas uma vez e valem nos dois lugares."
