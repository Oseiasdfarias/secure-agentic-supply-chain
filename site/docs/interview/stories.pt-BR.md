# Histórias no formato STAR

Rodadas comportamentais pedem uma vez em que você achou um problema, mudou de ideia ou fez uma troca. Estas vêm do diário do projeto (`docs/journal/`), e cada uma é verdadeira e conferível no histórico de commits. Conte cada uma em cerca de 90 segundos: **S**ituação, **T**arefa, **A**ção, **R**esultado, mais a lição.

## 1. O limiar que teria fundido dois fornecedores

- **S:** A memória de longo prazo duplicava fatos. O plano dizia para consolidar um fato novo num guardado com cosseno ≥ 0,9.
- **T:** Fazer a memória consolidar paráfrases sem perder fatos.
- **A:**
    - Antes de programar, medi o bge-m3 em pares reais: "o fornecedor S001 atrasa às sextas" contra "o fornecedor S002 atrasa às sextas" deu **0,93**, e SKU-0013 contra SKU-0014 também.
    - Acrescentei uma proteção por identificadores (códigos, tokens de pseudônimo e nomes precisam coincidir).
    - Construí um eval de 16 pares de consolidação, achei mais uma fusão errada em 0,901, e fixei o limiar em 0,92.
- **R:** As duplicatas caíram de 1,0 para 0,125 com zero fusões erradas, e o hit@1 do recall subiu de 0,26 para 0,83.
- **Lição:** dê preços diferentes aos dois erros. Um fato perdido é pior que uma linha duplicada.

## 2. A busca híbrida que era pior que só vetores

- **S:** Acrescentei BM25 ao k-NN com RRF, a correção de manual para termos exatos.
- **T:** Mostrar que ajuda.
- **A:**
    - A primeira rodada perdeu para o k-NN. Comparei o que cada recuperador via: o BM25 indexava só o corpo, enquanto o embedding tinha visto título, cabeçalho e corpo, então uma palavra que só estava no cabeçalho era invisível para ele.
    - Indexei o mesmo texto para os dois.
- **R:** O híbrido empatou com o k-NN neste corpus. Ele vai ligado por padrão porque custa 2 ms e protege os casos de termo exato, que crescem com o corpus.
- **Lição:** a paridade das entradas importa mais que a fórmula de fusão. Relate "aqui não houve ganho" com honestidade.

## 3. O modelo maior que era pior

- **S:** O jeito óbvio de melhorar as respostas era um modelo local maior (aya-expanse 8B no lugar do qwen2.5 3B).
- **T:** Decidir com dados.
- **A:** Rodei o eval do agente nos dois, com os mesmos 20 casos, as mesmas ferramentas e os mesmos guardrails.
- **R:** O 8B teve sucesso de 0,65 contra 0,85, falhou casos de autorização e foi 4× mais lento no p50. O 3B continuou como padrão.
- **Lição:** escolha modelos pelo seu eval, não por um ranking. Chamar ferramentas é uma habilidade à parte.

## 4. Uma lista de permissão com um furo

- **S:** A rede privada tinha uma saída, um proxy de saída com lista de permissão.
- **T:** Garantir que ele só permite o endpoint do modelo e a OpenAI.
- **A:**
    - Uma revisão achou que o filtro só por host deixava passar `http://host.docker.internal:<qualquer porta>/`, o que alcançava serviços de outros projetos no host.
    - Troquei por regex ancoradas sobre a requisição inteira (host e porta).
    - Acrescentei sondas reais para todo formato de desvio que consegui imaginar (outras portas, HTTP simples, truques com `@` no userinfo, hosts parecidos) e um teste de política sobre o `compose.yaml`.
- **R:** Toda sonda recebe 403 agora, e a política roda no CI.
- **Lição:** teste o controle do jeito que um atacante testaria, não do jeito que você o configurou.

## 5. O orçamento que parou uma pergunta legítima

- **S:** Acrescentei um orçamento por pergunta (OWASP LLM10), com um relógio de 180 s.
- **T:** Parar laços descontrolados sem atrapalhar o uso real.
- **A:**
    - O eval mostrou um caso legítimo cortado em 180 s em CPU.
    - Os traces mostraram o porquê: uma ferramenta de listagem mandou 3.872 tokens para a chamada de modelo seguinte.
    - Subi o padrão para 300 s em CPU e registrei que 30 a 60 s servem numa GPU ou no Bedrock.
    - Registrei o tamanho da saída das ferramentas como a correção de verdade (minimização de dados).
- **R:** Nenhum caso legítimo é parado, e um laço continua limitado.
- **Lição:** limites são decisões de produto disfarçadas de números. Meça primeiro a distribuição legítima.

## 6. Uma vaga de sessão que vazava na desconexão

- **S:** Acrescentei streaming (SSE) no BFF, com um limite de concorrência por sessão.
- **T:** Garantir que um cliente que desconecta libera a sua vaga.
- **A:**
    - A revisão de código achou que um cliente que desconectava *antes de o stream começar* nunca a liberava.
    - Escrevi um teste ASGI cru que reproduzia o problema (429 na requisição seguinte), e então envolvi a resposta para liberar num `finally` em volta da chamada inteira.
- **R:** O teste foi do vermelho ao verde, e nenhuma vaga vaza.
- **Lição:** a liberação de recursos pertence ao ciclo de vida, não ao caminho feliz. Reproduza antes de corrigir.

## 7. O mascaramento que escondeu uma palavra proibida

- **S:** A ingestão da base de conhecimento mascarava os dados pessoais e depois rodava o guardrail.
- **T:** Manter nomes de projetos secretos ("Project Meridian") fora do índice.
- **A:**
    - Uma revisão achou que o spaCy classificava "Project Meridian" como pessoa, então o mascaramento o transformava em `<PERSON>` *antes* de o filtro de palavras vê-lo.
    - Inverti a ordem (guardrail no texto bruto primeiro, depois o mascaramento) e acrescentei uma regra de formato de nome ao detector da base.
- **R:** As seções bloqueadas nunca são indexadas, e um teste de integração confere isso.
- **Lição:** num pipeline de transformações de segurança, a ordem faz parte da segurança.
