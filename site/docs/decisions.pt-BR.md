---
hide:

  - navigation
---

# Decisões e limitações

Cada decisão de arquitetura tem a sua página, contada duas vezes: como problema de **negócio** (risco, custo, LGPD) e como escolha **técnica** (opções, medições, modos de falha, a forma na AWS). Cada página termina com três coisas:

- como contar a decisão em 30 segundos, em 2 minutos e em profundidade;
- as perguntas que um entrevistador provavelmente fará, com respostas;
- o que eu mudaria em escala.

Os 25 ADRs por trás delas estão em [docs/adr](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/), no repositório.

| Página | A decisão numa linha | ADRs |
|---|---|---|
| [Como sabemos que funciona](decisions/evals.md) | Suítes de eval sobre o código de produção, com portões que falham em qualquer caso novo que falhe | 0014 |
| [Guardrails](decisions/guardrails.md) | Heurística primeiro, depois um juiz por modelo em cascata; o Bedrock Guardrails atrás da mesma porta | 0007, 0015, 0025 |
| [Privacidade desde o projeto](decisions/privacy.md) | Pseudônimos por ator, resolvidos na borda; o apagamento remove um vínculo | 0006, 0012 |
| [Ferramentas e identidade](decisions/tools-and-identity.md) | O token de quem pergunta em cada salto, um escopo por ferramenta, uma pessoa aprova as escritas | 0004, 0005, 0018 |
| [Recuperação](decisions/retrieval.md) | Um especialista só de leitura por A2A; BM25 + k-NN fundidos por RRF; o reranker atrás do guardrail | 0009, 0023 |
| [Memória](decisions/memory.md) | O formato do AgentCore Memory; recall semântico; consolidação protegida por identificadores | 0008, 0024, 0026 |
| [Confiabilidade e controle de custo](decisions/reliability.md) | Orçamento por pergunta, uma camada de retentativa, disjuntores, escritas idempotentes | 0017, 0019, 0020 |
| [Modelos](decisions/models.md) | Aliases atrás de um gateway; a classificação dos dados decide onde a conversa pode rodar | 0021, 0025 |
| [Observabilidade e streaming](decisions/observability.md) | OpenTelemetry para o Langfuse; streaming do trabalho, a resposta só depois do guardrail | 0016, 0022 |
| [Plataforma](decisions/platform.md) | Local primeiro, pronta para o AgentCore; sem rota de saída; o lado AWS em Terraform | 0001, 0002, 0003, 0010, 0011, 0025 |

## Princípios que atravessam todas

- **Quem garante a segurança é a rede e o código, não o prompt.** Um agente manipulado encontra uma rede fechada, um token com escopo e uma pessoa que aprova as escritas.
- **Medir antes de confiar.**
    - O limiar da memória, a cascata dos guardrails e a escolha do reranker foram decididos por eval.
    - Dois deles saíram diferentes do planejado: o limiar de 0,9 fundia dois fornecedores, e o reranker perdeu um caso.
- **Conveniências degradam; a segurança falha fechada.** Memória, juiz, reranker e telemetria degradam, enquanto o cofre e a identidade falham fechados.
- **Cada política é escrita uma vez.** O YAML do guardrail constrói o pipeline local e o Bedrock Guardrail; o YAML de rede alimenta o Terraform e o teste dele.
- **Portas em toda fronteira.** O modelo e os guardrails do Bedrock chegaram como adaptadores, sem tocar num caso de uso.

## Limitações conhecidas

- **Um modelo local pequeno.**
    - O qwen2.5:3b em CPU leva 18 s no p50 e mais de 5 minutos no p95, e às vezes responde sem usar ferramenta.
    - O sucesso dele no eval do agente é 0,85.
    - Um modelo hospedado não exige mudança de código; as conversas confidenciais continuam locais.
- **Os guardrails não são perfeitos.**
    - O recall da heurística é 0,61.
    - A cascata chega a 0,95, a cerca de 3,6 s por texto verificado em CPU.
    - Três ataques passam por todas as variantes, e estão listados como falhas conhecidas.
- **A detecção de nomes** mascara algumas palavras portuguesas com maiúscula e pode perder um nome incomum. Os identificadores brasileiros são confiáveis, porque o dígito verificador é validado.
- **O apagamento cobre o vínculo do CPF** e todo registro de memória que o cita, com os vetores. Os tokens de nome, telefone ou e-mail da mesma pessoa expiram pelo TTL.
- **A memória não resolve contradições.** "Prefere tabelas" e "prefere gráficos" ficam as duas.
- **A implantação na AWS está validada em código, não provisionada.**
    - O modelo e os guardrails do Bedrock estão escritos e testados offline.
    - Rede, Cognito, guardrail, ECR e IAM estão em Terraform.
    - Faltam os adaptadores de AgentCore Memory e de Knowledge Base, e o AgentCore na IaC (provider AWS 6.x).
- **As sessões do painel ficam na memória do BFF.** As pessoas entram pelo Keycloak (OIDC code flow com PKCE); a produção precisa de um armazenamento de sessão compartilhado.
- **A regra de firewall do host** que afasta os contêineres dos serviços do host precisa de root e não sobrevive a um reboot.

## Próximos passos

- Os dois adaptadores AWS que faltam, o AgentCore no Terraform, e uma implantação com o eval de guardrails rodando contra o Bedrock Guardrails.
- Um classificador treinado de ataque de prompt como camada mais barata da cascata.
- Tratamento de contradições na memória.
- Chaves virtuais com orçamento por persona no gateway de modelos.
- Um coletor OTLP dentro da rede privada, com amostragem de cauda.
- Um armazenamento de sessão compartilhado para o BFF, para rodar com mais de uma réplica.
