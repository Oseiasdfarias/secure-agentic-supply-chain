# ADR 0026 — Memory belongs to a person: saved conversations, and an administrator for the operators

- **Status:** accepted · 2026-12-17 · amends ADR 0006, 0012, 0018

## Context
The panel forgot the chat on every reload, although the orchestrator kept the turns for 30 days. Showing them again looked like a front-end feature, and was not:

- **Memory was keyed by the machine client** (`analyst-client`), which every analyst shares. With one demo person per role nobody noticed. With two analysts, one would be answered with the other's notes, and a list of saved conversations would show both people's.
- **Nobody could add a second analyst.** The two accounts came from the realm file, and the container kept its database in its own layer, so an account made in Keycloak's console was lost when the container was recreated.
- **The local vault has no persistence.** After a Valkey restart its counters start again, so the `<CPF_1>` of an old conversation would be handed to another customer, and revealed as them.

## Decision
- **The BFF vouches for the person.** Each call carries a second header with a short statement (HS256, two minutes): who is asking, and which client's token it travels with. The orchestrator checks the signature, the expiry and that the client matches. A missing statement means nobody (evals, scripts, the dev persona picker) and keeps the old per-client memory; a bad one is refused, never ignored. The person's own token still goes only to the approval routes (ADR 0018).
- **The memory actor is `client@person`.** The client stays in the key because pseudonyms are numbered per client: the gateway resolves them with the machine token. Someone who changes role therefore starts a new memory, where `<CPF_1>` means the right customer.
- **A conversation is the memory's own events, read as a chat.** Nothing is stored twice: the text is already pseudonymized, expires with the pseudonyms, and is reached by erasure, which now covers every person under the client. The store adds a time, the security trace of each answer (types and counts) and an optional title, itself pseudonymized. A blocked question is still never stored, so it does not come back.
- **The vault has an epoch**, a random id created with its data. When the orchestrator sees a new one, it unlinks the pseudonyms stored before: they become `[CPF]`, and the facts that mention them are dropped.
- **A third role, `admin`, manages operators and nothing else.** It has no machine client, so it cannot chat, reveal, read conversations or approve. An account holding both `admin` and an operator's role gets only the administration.
- **Accounts and passwords stay in Keycloak.** The BFF uses a service account, `panel-admin`, limited to the realm's user-management roles. A password set from the panel is temporary, shown once, and replaced by the person at sign-in. Changing a role, disabling an account or resetting a password ends that person's sessions in the BFF and in Keycloak. Administrators cannot change their own account, so the last one cannot lock everybody out.
- **No delete.** A new account reusing a name would inherit the old one's conversations, so accounts are only disabled.

## Options not taken
- **Conversations in the browser's `localStorage`:** no server work, but the typed CPF would sit in clear on the machine, and the chat would not follow the person to another one.
- **A conversation table in the BFF:** a second copy of the same personal context, with its own expiry and its own erasure to get wrong.
- **The person's token all the way to the agent**, or token exchange (RFC 8693): the better answer once the tools authorize per person. Today they authorize per role, and it would put a person's token in the agent's hands.
- **Keycloak's own console for the operators:** it works, but its administrator can change clients, scopes and roles, that is, the security design itself.

## Consequences
- The signing key is one more secret shared by two services. Whoever holds it *and* a persona's client secret can read the conversations of that role.
- Pseudonyms are still shared by the people of one role: two analysts see the same `<CPF_1>` for the same customer. Their conversations are separate; the numbering is not.
- Notes extracted before this change stay under the client and are no longer recalled for anyone signed in. Long-term records have no expiry, so they stay in the file until an erasure reaches them.
- Deleting a conversation removes its turns, title and summary. Facts already learned from it stay in long-term memory, until an erasure or a newer fact replaces them.
- The realm file is imported only into an empty volume. After changing it, recreate the `keycloak` volume, which also removes the accounts made in the panel.
- **On AWS:** Cognito user pools and groups play Keycloak's part (`AdminCreateUser` with a temporary password, `AdminUserGlobalSignOut`), AgentCore Runtime forwards the `X-Amzn-Bedrock-AgentCore-Runtime-Custom-Person` header, and AgentCore Memory takes the same actor id.
