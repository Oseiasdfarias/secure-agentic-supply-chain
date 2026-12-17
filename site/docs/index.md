---
title: Overview
hide:

  - navigation
  - toc
---

<div class="hm-hero">
<span class="hm-pill">Security-first agentic AI</span>
<h1 class="hm-title">Secure Agentic Supply Chain</h1>
<p class="hm-sub">A multi-agent assistant for supply-chain operations <span>that never shows the model anyone's personal data.</span></p>
<div class="hm-track">
<div><code>A</code><i></i>Guardrails</div>
<div><code>B</code><i></i>OAuth</div>
<div><code>C</code><i></i>MCP tools</div>
<div><code>D</code><i></i>RAG · A2A</div>
<div><code>E</code><i></i>Memory</div>
<div><code>F</code><i></i>Isolation</div>
</div>
<div class="hm-chips">
<span><b>6</b>lab challenges</span>
<span><b>2</b>agents</span>
<span><b>9</b>threats tested</span>
<span><b>~1,040</b>tests</span>
</div>
<div class="hm-cta">
<a class="solid" href="how-it-works/">{{icon:material/arrow-right}} How it works</a>
<a href="interview/system-design/">{{icon:material/school-outline}} Interview prep</a>
<a href="aws/deploy/">{{icon:fontawesome/brands/aws}} Deploy to AWS</a>
<a href="https://github.com/oseiasdfarias/secure-agentic-supply-chain">{{icon:fontawesome/brands/github}} GitHub</a>
</div>
</div>

<div class="hm-section">
<p class="kicker">The idea</p>
<h2>An agent you can attack, and that holds.</h2>
<p class="lead">The six challenges of the AWS <em>Agentic AI</em> lab, rebuilt to run on a laptop with an open-source stand-in for each AWS service, plus the security a real deployment needs, with Brazilian personal data and the LGPD in mind.</p>
<div class="hm-frame"><img src="assets/img/panel-demo.gif" alt="The panel: a prompt injection is blocked; a CPF reaches the model only as a pseudonym and the supervisor reveals it; the security trace lists what every layer did; after a reload the conversation is still there; an administrator manages the operators"></div>
<p class="kicker" style="margin-top:.6rem">An injection is blocked before the model · a CPF reaches the model only as &lt;CPF_1&gt; · only the supervisor can reveal it, audited · synthetic data</p>
</div>

<div class="hm-section">
<p class="kicker">How it fits together</p>
<h2>Security layers around one agent.</h2>

{{diagram:context}}

</div>

<div class="hm-section">
<p class="kicker">What it guarantees</p>
<h2>Six properties, each with tests.</h2>
<div class="hm-cards">
<div class="hm-card">{{icon:material/incognito}}<b>No personal data in the model</b><p>CPF, CNPJ and CNH (validated by check digits), names, e-mails and phones become stable pseudonyms before the LLM.</p></div>
<div class="hm-card">{{icon:material/shield-check-outline}}<b>Guardrails with a trace</b><p>The Bedrock Guardrail policy on every input and output, and a trace of what was blocked, masked or pseudonymized.</p></div>
<div class="hm-card">{{icon:material/key-outline}}<b>Least privilege</b><p>A scope per tool, and the caller's own token forwarded to the tools and the specialist agent.</p></div>
<div class="hm-card">{{icon:material/file-alert-outline}}<b>Untrusted documents</b><p>Poisoned documents are quarantined before any model reads them; memory stores only pseudonyms.</p></div>
<div class="hm-card">{{icon:material/lan-disconnect}}<b>No route out</b><p>No internet, no external DNS. One proxy, two destinations, pinned by host and port.</p></div>
<div class="hm-card">{{icon:material/account-check-outline}}<b>Human in the loop</b><p>Revealing a real value is a supervisor's button, never a model's tool. Rate-limited and audited.</p></div>
</div>
</div>

<div class="hm-band">
<p class="kicker">From the lab to this project</p>
<h2 style="margin-top:.2rem">What each challenge gained.</h2>
<div class="hm-list">
<div><code>A</code><p><b>Guardrails</b><span>The Bedrock policy locally, plus Brazilian PII pseudonymization and a security trace.</span></p></div>
<div><code>B</code><p><b>OAuth for agents</b><span>Client credentials, per-tool scopes, the caller's token forwarded everywhere.</span></p></div>
<div><code>C</code><p><b>Tools over MCP</b><span>A gateway that resolves pseudonyms for queries and re-pseudonymizes results.</span></p></div>
<div><code>D</code><p><b>Knowledge base over A2A</b><span>Masked ingestion, quarantined injections, a read-only specialist.</span></p></div>
<div><code>E</code><p><b>Memory</b><span>AgentCore-shaped memory holding only pseudonyms, keyed by the token.</span></p></div>
<div><code>F</code><p><b>Network isolation</b><span>No route out, no external DNS, one allowlisting proxy, checked in CI.</span></p></div>
</div>
</div>

<div class="hm-section">
<p class="kicker">Built with</p>
<h2>Open source locally, managed on AWS.</h2>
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
<p class="kicker" style="margin-top:1.4rem">Runs locally end to end. The AWS pages describe the target deployment, not yet provisioned.</p>
</div>
