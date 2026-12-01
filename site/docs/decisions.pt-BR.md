---
hide:
  - navigation
---

# Decisões e limitações

## Principais decisões

| Decisão | Em vez de | Por quê |
|---|---|---|
| **Local primeiro, pronto para o AgentCore** | Construir direto na AWS | Tudo pode ser rodado, testado e atacado num notebook sem custo, enquanto o código mantém os contratos da AWS. |
| **Substitutos open source que se comportam como os serviços da AWS** | Mocks | O Keycloak emite tokens OAuth2 de verdade; o OpenSearch usa o mapeamento de índice real da base de conhecimento; o armazenamento de memória tem o formato do AgentCore Memory. Ir para a AWS é configuração mais alguns adaptadores. |
| **Pseudonimizar, não só mascarar** | Trocar dados pessoais por `<CPF>` | O modelo ainda consegue raciocinar sobre "o mesmo cliente", e as ferramentas ainda conseguem consultar pelo CPF, sem que o modelo o veja. |
| **Tokens com escopo de ator** | Tokens por requisição ou globais | A memória atravessa sessões, então a mesma pessoa precisa do mesmo token para aquele ator, e atores diferentes não podem compartilhar tokens. |
| **Repassar o token de quem perguntou** | Uma conta de serviço para os agentes | O modelo nunca consegue fazer mais do que a pessoa que perguntou. Os escopos são exigidos onde cada ferramenta roda. |
| **Revelar como ação humana** | Uma ferramenta de despseudonimização para o modelo | Um modelo nunca pode decidir expor dados pessoais. |
| **Apagar o mapeamento e a memória, não os logs** | Reescrever também logs e traces | A memória é onde um token ainda agrupa o que foi dito sobre uma pessoa, então ela é limpa primeiro e depois o mapeamento é apagado. Os logs só têm tokens, e uma exclusão atômica deixa órfãs todas as cópias, inclusive as que ninguém conhece. |
| **Política de guardrails com os nomes de campo do Bedrock** | Um formato próprio | A mesma política vira uma requisição `CreateGuardrail` na AWS. |
| **O especialista tem uma única ferramenta, somente leitura** | Dar a ele as ferramentas de negócio | Um documento que escape do guardrail pode mudar palavras, nunca ações. |
| **Mascarar dados pessoais na ingestão** | Pseudonimizar na hora da resposta | A base de conhecimento responde sobre procedimentos e não tem motivo para guardar identificadores de ninguém. |
| **A memória se degrada, a segurança falha fechada** | Falhar fechado também em erros de memória | A memória guarda só pseudônimos e é uma conveniência. Um erro no guardrail ou no cofre interrompe a requisição. |
| **Nenhuma rota de saída, mais um proxy** | Confiar que o código não vai chamar para fora | A saída de um agente manipulado tem que ser fechada pela rede, não pelo prompt. |
| **Clean Architecture garantida no CI** | Só convenções | A lógica de segurança continua testável sem frameworks, e os adaptadores da AWS se encaixam em interfaces que já existem. |

## Limitações conhecidas

!!! warning "Detecção heurística de ataques ao prompt"
    O detector pega famílias de sinais conhecidas (em português e inglês, variantes codificadas e escondidas), mas uma **paráfrase** criativa passa. Os testes registram esses casos como falhas esperadas. O detector fica por trás de uma interface, então um modelo juiz ou o filtro de ataques ao prompt do Bedrock Guardrails pode ocupar o lugar dele. Enquanto isso, as defesas estruturais seguram o peso: pseudônimos em todo lugar, dados delimitados, um especialista somente leitura, escopos por ferramenta e nenhuma rota de saída.

- **A detecção estatística de nomes mascara demais e de menos.** Algumas palavras em português com inicial maiúscula são marcadas como pessoas (uma resposta mostra `<PERSON_2>` onde estava escrito "Pedido"), e um nome incomum pode passar. Os identificadores brasileiros são confiáveis porque os seus dígitos verificadores são validados.
- **Modelo local pequeno.** Um modelo de 3 bilhões de parâmetros numa CPU é lento e às vezes responde sem chamar nenhuma ferramenta. Os testes de integração permitem uma nova tentativa. Um modelo hospedado maior funciona melhor e não exige mudar o código.
- **A recuperação é só busca vetorial.** Não há ranking por palavra-chave ou híbrido, nem reranker. Isso basta para poucos documentos, menos para um acervo grande.
- **As sessões do painel ficam em memória,** e as personas são escolhidas, não há login. Uma implantação de produção usaria um armazenamento de sessões e login de usuário de verdade (user pools do Cognito) por cima dos clientes das personas.
- **A regra de firewall da máquina,** que impede os contêineres de alcançar serviços nos endereços da máquina, precisa de root e não sobrevive a uma reinicialização.
- **A exclusão cobre só o mapeamento do CPF.** Os tokens de nome, telefone ou e-mail da mesma pessoa expiram com o TTL. Apagar o titular inteiro exige uma busca no sistema de origem.
- **Os logs mantêm tokens órfãos, e os eventos de auditoria ainda não têm período de retenção.** Um token apagado num log não aponta para nada, então é deixado de propósito. As linhas de auditoria não carregam nenhuma referência ao cliente hoje, então a questão da retenção continua em aberto.
- **A implantação na AWS está desenhada, mas não provisionada.** Ainda faltam escrever quatro adaptadores (modelos do Bedrock, AgentCore Memory, `Retrieve` do Bedrock, `ApplyGuardrail`).

## Próximos passos

- Um modelo juiz por trás da interface de ataques ao prompt, e um conjunto separado de ataques parafraseados para medi-lo.
- Um período de retenção para os eventos de auditoria, com qualquer referência ao cliente pseudonimizada desde o início.
- Os quatro adaptadores da AWS, e CDK ou Terraform para a implantação descrita aqui.
- Recuperação híbrida (palavra-chave e vetor) com um reranker.
- Login de usuário de verdade no painel, mapeado para personas por grupo.
