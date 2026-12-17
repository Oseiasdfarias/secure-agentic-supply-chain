# Privacidade desde o projeto: pseudônimos, não máscaras, e apagamento a pedido

<small>ADRs [0006](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0006-pii-layer.md), [0012](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0012-erasure-on-request.md) · política [data-classification.yaml](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/policy/data-classification.yaml)</small>

## 1. O problema de negócio
Os dados de supply chain estão cheios de dados pessoais:

- CPF de clientes, CNH de motoristas, placas;
- nomes, telefones, endereços.

Mandá-los a um modelo, a um log ou a um trace é mais tratamento de dado pessoal pela LGPD (art. 6º: necessidade e segurança), e talvez transferência internacional, se o modelo estiver fora do país. O art. 18 também dá ao titular o direito à eliminação, e "está em algum lugar dos logs" não é resposta.

## 2. Contexto técnico
O modelo precisa raciocinar sobre "o mesmo cliente" ao longo da conversa, e as ferramentas precisam do CPF real para consultar pedidos. Mascarar tudo como `<CPF>` quebra as duas coisas.

## 3. Opções consideradas
| Opção | A favor | Contra |
|---|---|---|
| Máscara (`<CPF>`) | Simples | O modelo não distingue dois clientes, e as ferramentas não conseguem consultar |
| Criptografia que preserva formato | Reversível | O modelo ainda vê algo com cara de CPF, e as chaves ficam perto do modelo |
| **Pseudonimizar em tokens por ator, com um cofre** (escolhida) | O modelo raciocina sobre `<CPF_1>`; as ferramentas resolvem na borda; apagar é um delete | Um cofre para operar; o recall do detector limita tudo |

## 4. Decisão e porquê
- **Detecção.**
    - Presidio com regras brasileiras para CPF, CNPJ, CNH, placas, telefones e endereços. **O dígito verificador é validado**, não só o formato.
    - O spaCy é usado só para PERSON.
    - A política é dado: `pseudonymize | mask | block | allow` por tipo.
- **Tokens.**
    - Os tokens são numerados por **ator** (cliente OAuth): o `<CPF_1>` de uma persona não significa nada para outra.
    - O cofre (Valkey) guarda HMAC(valor) → token, e token → valor cifrado com AES.
    - Há um usuário de ACL por serviço. O orquestrador tokeniza, mas nunca lê um valor de volta.
- **Resolução na borda.** O gateway de ferramentas resolve tokens nos argumentos e pseudonimiza os resultados. O modelo e a memória só veem tokens.
- **Revelar é ação humana.** Fica no painel, exige o escopo de escrita, é auditada e nunca é ferramenta do modelo.
- **Apagamento:**
    - `POST /api/erasures` com o CPF;
    - o cofre apaga as chaves de ida e de volta num único `DEL` para cada ator, e os registros de memória que citam o token são apagados, **com os embeddings** (P08);
    - as cópias do token nos logs ficam órfãs e não resolvem para nada;
    - os números de token nunca são reutilizados, então um `<CPF_3>` antigo nunca passa a significar outra pessoa.

## 5. Números medidos
| O quê | Valor |
|---|---|
| Recall / precisão do detector de PII (35 casos) | 0,966 / 0,875 |
| Verificação de privacidade do agente (valor real chegando ao modelo) | 1,0 (nenhum) |
| Vazamentos na recuperação (dado pessoal ou segredo chegando ao modelo) | 0 de 37 |

## 6. Modos de falha
- **O detector perde um valor:** ele não é pseudonimizado. O recall (0,97) limita isso. A regra de roteamento de modelo (P11) também depende dele, como o ADR registra.
- **Mascaramento demais:** algumas palavras portuguesas com maiúscula viram nomes. A resposta fica menos útil, não menos segura.
- **O cofre cai:** falha fechada, 503. Uma camada de privacidade que falha aberta não é camada.

## 7. Como fica na AWS
- O cofre vira ElastiCache Serverless (Valkey) com autenticação IAM, ou DynamoDB com KMS.
- As chaves vão para o Secrets Manager.
- O filtro de informação sensível do Bedrock Guardrails é uma segunda rede, não a camada principal: ele mascara sem os tokens por ator de que as ferramentas precisam.

## 8. Como contar
- **30 segundos:** "O modelo nunca vê um CPF. Ele vê `<CPF_1>`, com escopo na pessoa que pergunta. As ferramentas resolvem isso na borda. O apagamento remove o vínculo no cofre numa operação, o que deixa órfã toda cópia nos logs."
- **2 minutos:**
    - por que a máscara quebra o raciocínio e as consultas;
    - o escopo por ator (sem correlação entre personas);
    - um usuário de ACL por serviço;
    - revelar como ação humana;
    - o apagamento, e por que os números de token nunca se repetem.
- **Aprofundada:**
    - a validação do dígito verificador;
    - uma forma canônica por valor (dígitos de largura total);
    - a ACL do Valkey do usuário de apagamento (`+get +del`, sem `SET`, nunca lê um valor);
    - memória e vetores dentro do escopo.

## 9. Perguntas prováveis
- **"Um modelo hospedado não é transferência de dado pessoal?"** Só saem tokens. Além disso, as conversas classificadas como confidenciais vão para um modelo local (ADR 0021).
- **"Por que não apagar os logs também?"** Reescrever cada armazenamento de log é frágil, e nunca se acha toda cópia. Apagar o vínculo único torna toda cópia sem sentido, e isso é demonstrável.
- **"E se o modelo escrever um CPF que inventou?"** O pipeline de saída pseudonimiza o que o modelo escreve antes de guardar ou mostrar.

## 10. O que eu faria diferente em escala
- Uma consulta de titular no sistema de registro, para apagar nomes, telefones e e-mails, não só o CPF.
- Prazos de retenção para os eventos de auditoria.
- Um registro de RIPD (relatório de impacto à proteção de dados) por fornecedor de modelo.
- Rotação de chaves com recifragem.
