---
hide:

  - navigation
---

# Tecnologias

Cada peça foi escolhida por um de dois motivos: ela se comporta como o serviço da AWS que substitui, e assim o código vai para a AWS sem ser reescrito, ou ela é a ferramenta padrão para aquele trabalho.

## Agentes e IA

<div class="mn-rows">
<div>{{icon:material/robot-outline}}<b>Strands Agents</b><span>O loop de agente do orquestrador e do especialista. Independente do modelo: Ollama, OpenAI ou Bedrock.</span></div>
<div>{{icon:fontawesome/brands/aws}}<b>SDK bedrock-agentcore</b><span>O orquestrador segue o contrato do AgentCore Runtime: <code>/invocations</code> e <code>/ping</code> na porta 8080.</span></div>
<div>{{icon:simple/modelcontextprotocol}}<b>Model Context Protocol</b><span>As ferramentas de negócio são um servidor MCP; o agente as descobre e chama via HTTP.</span></div>
<div>{{icon:material/swap-horizontal}}<b>Protocolo A2A</b><span>Delegação de agente para agente: o especialista publica um agent card e aceita tarefas JSON-RPC.</span></div>
<div>{{icon:material/router-network}}<b>Proxy LiteLLM</b><span>Um gateway para todos os aliases de modelo, com relatório de custo por persona; recusa mandar conversas pseudonimizadas para o alias externo.</span></div>
<div>{{icon:material/gavel}}<b>Juiz de guardrail</b><span>Quando ligado, o qwen2.5:3b no Ollama lê o que as heurísticas baratas deixam passar; na AWS, o <code>ApplyGuardrail</code> do Bedrock assume esse papel.</span></div>
<div>{{icon:simple/ollama}}<b>Ollama</b><span>Os modelos locais padrão: qwen2.5:3b para o chat, bge-m3 para os embeddings. Nenhum dado sai da máquina.</span></div>
<div>{{icon:material/creation-outline}}<b>OpenAI (opcional)</b><span>Para demonstrações, pelo proxy de saída, só com dados sintéticos.</span></div>
</div>

## Segurança e privacidade

<div class="mn-rows">
<div>{{icon:simple/spacy}}<b>Presidio · spaCy</b><span>Detecção de dados pessoais com um modelo em português, mais reconhecedores que validam os dígitos verificadores de CPF, CNPJ e CNH.</span></div>
<div>{{icon:material/database-lock-outline}}<b>Valkey</b><span>O cofre de pseudônimos: valores cifrados com AES-GCM e buscados por HMAC, com um usuário de controle de acesso por serviço.</span></div>
<div>{{icon:simple/keycloak}}<b>Keycloak</b><span>OAuth2 client credentials, os escopos <code>read</code> e <code>write</code>, as chaves que assinam os JWT.</span></div>
<div>{{icon:material/shield-check-outline}}<b>Pipeline de guardrails</b><span>Etapas configuradas com os campos do <code>CreateGuardrail</code> do Bedrock, cada uma registrando o que fez no trace de segurança.</span></div>
<div>{{icon:material/transit-connection-variant}}<b>tinyproxy</b><span>O proxy de saída: nega tudo por padrão, dois destinos fixados por host e porta.</span></div>
<div>{{icon:material/key-chain-variant}}<b>PyJWT · cryptography</b><span>Verificação dos tokens contra as chaves publicadas; AES-GCM e HMAC para o cofre.</span></div>
</div>

## Dados e recuperação

<div class="mn-rows">
<div>{{icon:simple/opensearch}}<b>OpenSearch k-NN</b><span>O banco vetorial, com o mesmo mapeamento de índice da base de conhecimento do Bedrock usada no lab.</span></div>
<div>{{icon:material/magnify}}<b>BM25 · RRF</b><span>Busca híbrida: resultados léxicos e vetoriais fundidos por rank recíproco, para que códigos como SKU-0013 sejam achados exatamente.</span></div>
<div>{{icon:simple/sqlite}}<b>SQLite</b><span>Eventos e registros de memória, por trás da interface do AgentCore Memory, com vetores bge-m3 para recall semântico e consolidação.</span></div>
<div>{{icon:material/file-document-outline}}<b>Dados sintéticos</b><span>Uma cadeia de suprimentos brasileira fictícia, com dígitos verificadores válidos, e dois documentos envenenados.</span></div>
</div>

## Serviços e interface

<div class="mn-rows">
<div>{{icon:simple/python}}<b>Python 3.12 · uv</b><span>Um único workspace para todos os serviços e o pacote de segurança compartilhado.</span></div>
<div>{{icon:simple/fastapi}}<b>FastAPI · Starlette</b><span>O BFF, e o middleware que verifica tokens em todos os serviços.</span></div>
<div>{{icon:simple/react}}<b>React · Vite · TypeScript</b><span>O painel, compilado em arquivos estáticos e servido pelo BFF na mesma origem.</span></div>
<div>{{icon:simple/docker}}<b>Docker Compose</b><span>Cada serviço num contêiner: sem root, somente leitura, sem nenhuma capability.</span></div>
</div>

## Qualidade

<div class="mn-rows">
<div>{{icon:simple/pytest}}<b>pytest</b><span>Cerca de 1.040 testes unitários, de contrato e de ataque, mais testes de integração contra o ambiente rodando.</span></div>
<div>{{icon:material/check-decagram-outline}}<b>ruff · mypy --strict</b><span>Lint, formatação e tipagem estática em todo commit.</span></div>
<div>{{icon:material/layers-triple-outline}}<b>import-linter</b><span>Arquitetura como teste: os casos de uso nunca importam um framework; os serviços nunca importam uns aos outros.</span></div>
<div>{{icon:material/chart-timeline-variant}}<b>OpenTelemetry · Langfuse</b><span>Traces entre os serviços; as notas dos evals presas aos traces no Langfuse, auto-hospedado.</span></div>
<div>{{icon:material/clipboard-check-outline}}<b>Evals com portões</b><span>Suítes de agente, recuperação, memória, guardrails e PII; os limites em <code>evals/thresholds.yaml</code> quebram o build.</span></div>
<div>{{icon:simple/terraform}}<b>Terraform</b><span>O lado AWS como código, validado e testado contra a política localmente, nunca aplicado daqui.</span></div>
<div>{{icon:simple/githubactions}}<b>GitHub Actions</b><span>CI em todo push; este site é publicado com o GitHub Pages.</span></div>
</div>
