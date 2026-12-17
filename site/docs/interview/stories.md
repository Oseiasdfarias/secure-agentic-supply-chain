# Stories in STAR format

Behavioural rounds ask for a time you found a problem, changed your mind or made a trade-off. These come from the project journal (`docs/journal/`), and each one is true and checkable in the commit history. Tell each in about 90 seconds: **S**ituation, **T**ask, **A**ction, **R**esult, plus the lesson.

## 1. The threshold that would have merged two suppliers

- **S:** Long-term memory duplicated facts. The plan said to consolidate a new fact into a stored one at cosine ≥ 0.9.
- **T:** Make memory consolidate paraphrases without losing facts.
- **A:**
    - Before coding, I measured bge-m3 on real pairs: "supplier S001 is late on Fridays" vs "supplier S002 is late on Fridays" scored **0.93**, and so did SKU-0013 vs SKU-0014.
    - I added an identifier guard (codes, pseudonym tokens and names must match).
    - I built a 16-pair consolidation eval, found one more wrong merge at 0.901, and set the threshold at 0.92.
- **R:** Duplicates fell from 1.0 to 0.125 with zero wrong merges, and recall hit@1 rose from 0.26 to 0.83.
- **Lesson:** price the two errors differently. A lost fact is worse than a duplicate line.

## 2. Hybrid search that was worse than vectors alone

- **S:** I added BM25 to k-NN with RRF, the textbook fix for exact terms.
- **T:** Show it helps.
- **A:**
    - The first run lost to k-NN. I compared what each retriever saw: BM25 indexed only the body, while the embedding had seen title, heading and body, so a heading-only word was invisible to it.
    - I indexed the same text for both.
- **R:** Hybrid tied k-NN on this corpus. It ships on by default because it costs 2 ms and protects the exact-term cases that grow with the corpus.
- **Lesson:** parity of inputs matters more than the fusion formula. Report "no gain here" honestly.

## 3. The bigger model that was worse

- **S:** The obvious way to improve answers was a bigger local model (aya-expanse 8B instead of qwen2.5 3B).
- **T:** Decide with data.
- **A:** I ran the agent eval on both, with the same 20 cases, tools and guardrails.
- **R:** The 8B model scored task success 0.65 against 0.85, failed authorization cases, and was 4× slower at p50. The 3B model stayed the default.
- **Lesson:** choose models on your own eval, not on a leaderboard. Tool calling is its own skill.

## 4. A proxy allowlist with a hole

- **S:** The private network had one way out, an egress proxy with an allowlist.
- **T:** Make sure it actually only allows the model endpoint and OpenAI.
- **A:**
    - A review found that host-only filtering let `http://host.docker.internal:<any port>/` through, which reached other projects' services on the host.
    - I switched to anchored regexes over the whole request (host and port).
    - I added live probes for every bypass shape I could think of (other ports, plain HTTP, `@` userinfo tricks, look-alike hosts) and a policy test on `compose.yaml`.
- **R:** Every probe gets 403 now, and the policy runs in CI.
- **Lesson:** test the control the way an attacker would, not the way you configured it.

## 5. The budget that stopped a legitimate question

- **S:** I added a per-question budget (OWASP LLM10), with a 180 s wall clock.
- **T:** Stop runaway loops without hurting real use.
- **A:**
    - The eval showed a legitimate case cut at 180 s on CPU.
    - Traces showed why: a list tool fed 3,872 tokens into the next model call.
    - I raised the default to 300 s for CPU and recorded that 30–60 s fits a GPU or Bedrock.
    - I logged tool-output size as the real fix (data minimisation).
- **R:** No legitimate case is stopped, and a loop is still bounded.
- **Lesson:** limits are product decisions disguised as numbers. Measure the legitimate distribution first.

## 6. A session slot that leaked on disconnect

- **S:** I added streaming (SSE) from the BFF, with a concurrency limit per session.
- **T:** Make sure a client that disconnects frees its slot.
- **A:**
    - The code review found that a client that disconnected *before the stream started* never released it.
    - I wrote a raw-ASGI test that reproduced it (429 on the next request), then wrapped the response so it releases in a `finally` around the whole call.
- **R:** The test went red, then green, and no slot leaks.
- **Lesson:** resource cleanup belongs to the lifecycle, not to the happy path. Reproduce before fixing.

## 7. Masking that hid a forbidden word

- **S:** Knowledge-base ingestion masked personal data, then ran the guardrail.
- **T:** Keep secret project names ("Project Meridian") out of the index.
- **A:**
    - A review found that spaCy tagged "Project Meridian" as a person, so masking turned it into `<PERSON>` *before* the word filter could see it.
    - I reversed the order (guardrail on raw text first, then masking) and added a name-shape rule for the KB detector.
- **R:** Blocked sections are never indexed, and an integration test checks it.
- **Lesson:** in a pipeline of security transforms, the order is part of the security.
