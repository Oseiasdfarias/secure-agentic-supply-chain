---
title: Visão geral
hide:

  - navigation
  - toc
---

<div class="hm-hero">
<span class="hm-pill">IA agêntica com segurança em primeiro lugar</span>
<h1 class="hm-title">Secure Agentic Supply Chain</h1>
<p class="hm-sub">Um assistente multiagente para operações de cadeia de suprimentos <span>que nunca mostra ao modelo os dados pessoais de ninguém.</span></p>
<div class="hm-track">
<div><code>A</code><i></i>Guardrails</div>
<div><code>B</code><i></i>OAuth</div>
<div><code>C</code><i></i>Ferramentas MCP</div>
<div><code>D</code><i></i>RAG · A2A</div>
<div><code>E</code><i></i>Memória</div>
<div><code>F</code><i></i>Isolamento</div>
</div>
<div class="hm-chips">
<span><b>6</b>desafios do lab</span>
<span><b>2</b>agentes</span>
<span><b>9</b>ameaças testadas</span>
<span><b>~1.040</b>testes</span>
</div>
<div class="hm-cta">
<a class="solid" href="how-it-works/">{{icon:material/arrow-right}} Como funciona</a>
<a href="interview/system-design/">{{icon:material/school-outline}} Preparação para entrevista</a>
<a href="aws/deploy/">{{icon:fontawesome/brands/aws}} Implantar na AWS</a>
<a href="https://github.com/oseiasdfarias/secure-agentic-supply-chain">{{icon:fontawesome/brands/github}} GitHub</a>
</div>
</div>

<div class="hm-section">
<p class="kicker">A ideia</p>
<h2>Um agente que você pode atacar, e que resiste.</h2>
<p class="lead">Os seis desafios do lab de <em>Agentic AI</em> da AWS, reconstruídos para rodar num notebook, com um substituto open source para cada serviço da AWS. Por cima, a segurança que uma implantação real precisa, pensando em dados pessoais brasileiros e na LGPD.</p>
<div class="hm-frame"><img src="../assets/img/panel-demo.gif" alt="O painel: uma injeção de prompt é bloqueada; um CPF chega ao modelo só como pseudônimo e o supervisor o revela; o trace de segurança lista o que cada camada fez; depois de recarregar, a conversa continua lá; uma administradora gerencia os operadores"></div>
<p class="kicker" style="margin-top:.6rem">Uma injeção é bloqueada antes do modelo · um CPF chega ao modelo só como &lt;CPF_1&gt; · só o supervisor pode revelá-lo, com auditoria · dados sintéticos</p>
</div>

<div class="hm-section">
<p class="kicker">Como as partes se encaixam</p>
<h2>Camadas de segurança em volta de um agente.</h2>

{{diagram:context}}

</div>

<div class="hm-section">
<p class="kicker">O que ele garante</p>
<h2>Seis propriedades, cada uma com testes.</h2>
<div class="hm-cards">
<div class="hm-card">{{icon:material/incognito}}<b>Nenhum dado pessoal no modelo</b><p>CPF, CNPJ e CNH (validados pelos dígitos verificadores), nomes, e-mails e telefones viram pseudônimos estáveis antes do LLM.</p></div>
<div class="hm-card">{{icon:material/shield-check-outline}}<b>Guardrails com trace</b><p>A política do Bedrock Guardrails em toda entrada e saída, e um trace do que foi bloqueado, mascarado ou pseudonimizado.</p></div>
<div class="hm-card">{{icon:material/key-outline}}<b>Menor privilégio</b><p>Um escopo por ferramenta, e o token do próprio usuário repassado às ferramentas e ao agente especialista.</p></div>
<div class="hm-card">{{icon:material/file-alert-outline}}<b>Documentos não confiáveis</b><p>Documentos envenenados ficam em quarentena antes que qualquer modelo os leia; a memória guarda só pseudônimos.</p></div>
<div class="hm-card">{{icon:material/lan-disconnect}}<b>Nenhuma rota de saída</b><p>Sem internet, sem DNS externo. Um proxy, dois destinos, fixados por host e porta.</p></div>
<div class="hm-card">{{icon:material/account-check-outline}}<b>Humano no circuito</b><p>Revelar um valor real é um botão do supervisor, nunca uma ferramenta do modelo. Com limite de taxa e auditoria.</p></div>
</div>
</div>

<div class="hm-band">
<p class="kicker">Do lab para este projeto</p>
<h2 style="margin-top:.2rem">O que cada desafio ganhou.</h2>
<div class="hm-list">
<div><code>A</code><p><b>Guardrails</b><span>A política do Bedrock rodando localmente, mais pseudonimização de dados pessoais brasileiros e um trace de segurança.</span></p></div>
<div><code>B</code><p><b>OAuth para agentes</b><span>Client credentials, escopos por ferramenta e o token do usuário repassado em todo lugar.</span></p></div>
<div><code>C</code><p><b>Ferramentas via MCP</b><span>Um gateway que resolve pseudônimos para as consultas e pseudonimiza de novo os resultados.</span></p></div>
<div><code>D</code><p><b>Base de conhecimento via A2A</b><span>Ingestão mascarada, injeções em quarentena, um especialista somente leitura.</span></p></div>
<div><code>E</code><p><b>Memória</b><span>Memória no formato do AgentCore guardando só pseudônimos, identificada pelo token.</span></p></div>
<div><code>F</code><p><b>Isolamento de rede</b><span>Nenhuma rota de saída, nenhum DNS externo, um proxy com lista de permissões, verificado no CI.</span></p></div>
</div>
</div>

<div class="hm-section">
<p class="kicker">Feito com</p>
<h2>Open source localmente, serviços gerenciados na AWS.</h2>
<div class="hm-stack">
<span>{{icon:material/robot-outline}} Strands Agents</span>
<span>{{icon:simple/modelcontextprotocol}} MCP</span>
<span>{{icon:material/swap-horizontal}} A2A</span>
<span>{{icon:simple/ollama}} Ollama</span>
<span>{{icon:simple/spacy}} Presidio · spaCy</span>
<span>{{icon:simple/keycloak}} Keycloak</span>
<span>{{icon:material/database-lock-outline}} Valkey</span>
<span>{{icon:simple/opensearch}} OpenSearch</span>
<span>{{icon:simple/fastapi}} FastAPI</span>
<span>{{icon:simple/react}} React</span>
<span>{{icon:simple/docker}} Docker</span>
<span>{{icon:fontawesome/brands/aws}} Bedrock AgentCore</span>
</div>
<p class="kicker" style="margin-top:1.4rem">Roda localmente de ponta a ponta. As páginas da AWS descrevem a implantação planejada, ainda não provisionada.</p>
</div>
