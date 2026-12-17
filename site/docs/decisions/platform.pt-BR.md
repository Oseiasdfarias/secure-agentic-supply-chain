# Plataforma: local primeiro e pronta para o AgentCore, sem rota de saída, um BFF, o lado AWS como código

<small>ADRs [0001](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0001-local-first-agentcore-ready.md), [0002](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0002-clean-architecture-workspace.md), [0003](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0003-quality-gates-definition-of-done.md), [0010](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0010-network-isolation.md), [0011](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0011-web-panel-and-bff.md), [0025](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0025-bedrock-provider-guardrails-and-iac.md)</small>

## 1. O problema de negócio
Um agente que sofreu injeção de prompt vai tentar mandar dados para algum lugar. Se a única coisa que o impede é o prompt, nada o impede.

Há mais dois custos:

- construir direto numa conta de nuvem faz todo experimento custar dinheiro e exigir credenciais;
- um projeto que só funciona no console de um fornecedor não pode ser testado, atacado nem revisado por quem não tem a conta.

## 2. Contexto técnico
A referência é o lab da AWS: AgentCore Runtime, Gateway, Memory, Cognito, uma Bedrock Knowledge Base e sub-redes privadas com VPC endpoints. Cada peça precisava de um substituto local que se comportasse igual.

## 3. Opções consideradas
| Opção | A favor | Contra |
|---|---|---|
| Construir direto na AWS | Serviços reais | Custo por experimento; credenciais no meio; nada roda offline |
| Mocks das APIs da AWS | Testes rápidos | Testam o mock, não o comportamento |
| **Substitutos de código aberto com os mesmos contratos, atrás de portas** (escolhida) | Tokens reais, mapeamento de índice real, formato de memória real; ir para a AWS é trocar adaptadores | Mais serviços para rodar localmente |
| Confiar que o código não chama para fora | Nada a construir | A uma injeção da exfiltração |
| **Sem rota de saída, mais um proxy com lista de permissão** (escolhida) | A rede garante, faça o agente o que fizer | Todo destino novo é uma mudança revisada |

## 4. Decisão e porquê
- **Substitutos.**
    - O Keycloak faz o papel do Cognito, com tokens OAuth2 reais.
    - O OpenSearch faz o da Knowledge Base, com o mesmo mapeamento.
    - O SQLite faz o do AgentCore Memory, com o mesmo formato de API.
    - O gateway MCP faz o do AgentCore Gateway, com os mesmos nomes de ferramenta.
    - O orquestrador fala o contrato HTTP do AgentCore Runtime.
- **Clean Architecture em todo serviço,** garantida no CI pelo import-linter: os casos de uso dependem só de portas, e os frameworks moram nos adaptadores. Por isso o Bedrock, o Bedrock Guardrails e o Terraform chegaram na P10 sem tocar na camada de aplicação.
- **Rede.**
    - Uma rede Docker com o mascaramento de IP **desligado** e sem DNS externo.
    - Um proxy de saída com uma lista ancorada de dois destinos: o endpoint do modelo e a API da OpenAI por HTTPS.
    - Política como código: `test_network_policy.py` confere o `compose.yaml` em toda execução do CI.
- **BFF.**
    - O navegador não guarda token, só um cookie de sessão HttpOnly.
    - O BFF guarda os segredos dos clientes, e revelar e apagar são ações humanas auditadas ali.
- **AWS como código (P10).**
    - `infra/terraform/` constrói a VPC (sub-redes privadas, sem rota padrão), os endpoints a partir de `policy/network-aws.yaml`, o Cognito, o Bedrock Guardrail a partir de `policy/guardrail.yaml`, o ECR e o papel dos runtimes.
    - É validado com `terraform validate`. O `test_iac_policy.py` procura nele qualquer rota de saída.

## 5. Números medidos
| O quê | Valor |
|---|---|
| Sondas reais de dentro dos contêineres | as requisições diretas falham; nomes externos não resolvem; o proxy responde 403 a toda tentativa de desvio do ADR 0010 (outros hosts, outras portas, HTTP simples, truques com userinfo) |
| Portão de qualidade | 978 testes no `make check`, ruff, mypy strict, contratos de import (16 mantidos) |
| Teste de mutação da IaC | acrescentar um NAT gateway e uma regra `0.0.0.0/0` faz 4 testes de política falharem |
| Custo fixo na AWS enquanto existir | cerca de US$ 100/mês, de 7 interface endpoints em 2 AZs |

## 6. Modos de falha
- **Um serviço do host escutando em 0.0.0.0** ficava alcançável pela rede privada. `make host-firewall` fecha isso, com uma regra de root que não sobrevive a um reboot. Na AWS, os security groups cumprem esse papel.
- **O filtro só por host** na primeira versão do proxy deixava passar qualquer porta do host. Foi achado na revisão, e a lista agora fixa host *e* porta.
- **O AgentCore Runtime, o Gateway e o Memory** ainda não estão no Terraform: precisam do provider AWS 6.x.

## 7. Como fica na AWS
| Local | AWS |
|---|---|
| Rede Docker sem mascaramento | sub-redes privadas sem rota de saída |
| Lista de permissão do proxy de saída | VPC interface endpoints |
| Keycloak | Cognito |
| Serviços do compose | AgentCore Runtimes |
| Teste de política de rede | `test_iac_policy.py` |

## 8. Como contar
- **30 segundos:** "Tudo roda e pode ser atacado num notebook, com substitutos de código aberto que mantêm os contratos da AWS atrás de portas. Quem impede a exfiltração é a rede, não o prompt: não há rota de saída, só um proxy com lista de permissão, conferido como código. O lado da AWS é Terraform construído a partir dos mesmos arquivos de política."
- **2 minutos:**
    - substitutos e mocks;
    - a Clean Architecture como o que barateou a P10;
    - o desenho da rede e o achado da revisão;
    - o BFF;
    - a tabela local ↔ AWS.
- **Aprofundada:**
    - o DNS como canal de exfiltração;
    - o relay socat como VPC endpoint local;
    - a ACL do Valkey do usuário de apagamento;
    - por que os recursos do AgentCore não estão no Terraform.

## 9. Perguntas prováveis
- **"Por que não implantar direto na AWS?"** Dá para implantar, e os adaptadores e a IaC estão lá. Local primeiro quer dizer que as propriedades de segurança são testadas em todo commit sem conta, e que o projeto não depende de um console.
- **"Como impedir um agente comprometido de exfiltrar dados?"** Não há rota de saída. Só os destinos permitidos são alcançáveis, o DNS está fechado, o agente não guarda segredos, e o token dele é o de quem pergunta.
- **"O que você mudaria para ir à produção?"** Escrever os adaptadores de Memory e de Knowledge Base, pôr o AgentCore na IaC, acrescentar um armazenamento de sessão compartilhado, um coletor OTLP e deploys de CI por ambiente.

## 10. O que eu faria diferente em escala
- Uma conta AWS por ambiente.
- SCPs que proíbem internet gateways nas contas de agentes.
- VPC Lattice ou PrivateLink para os serviços internos.
- Um firewall de saída com inspeção de TLS onde a política permitir.
- IaC no CI, com revisão do plan.
