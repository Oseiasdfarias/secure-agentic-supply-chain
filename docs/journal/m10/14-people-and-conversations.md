# M10 · 14 — Memory belongs to a person: saved conversations and operators

- **Date:** 2026-12-17
- **Commits:** one, `feat(panel): saved conversations per person and an operators' administrator`
- **Lab challenge:** E (memory) and B (identity)

## Context
The panel lost the chat on every reload, and the only accounts were the two in the realm file. Both requests looked like front-end work. Reading the code first showed that memory was keyed by the role's machine client, so a second analyst would have shared the first one's notes.

## What was built
- A signed statement of who is asking, from the BFF to the orchestrator, and memory keyed by `client@person`.
- Saved conversations: list, read back with the security trace, rename, delete.
- An `admin` role and a screen to create operators, change roles, disable accounts and reset passwords.
- A vault epoch, so old pseudonyms never name another customer.
- A volume for Keycloak, so accounts survive the container.

## Decisions
[ADR 0026](../../adr/0026-people-conversations-and-operators.md) has the options and the reasons.

## Problems and fixes
- **The service account got 401 from Keycloak's admin API**, with the right roles. Keycloak 26.8 also wants the `kc-admin-api` scope, whose mapper sets the audience. The realm import creates that scope *after* the clients, so a client cannot refer to it ("doesn't exist. Ignoring"). Declaring the scope in the realm file fixed it. Debug logs (`KC_LOG_LEVEL=org.keycloak.services:debug`) gave the reason that the HTTP answer hides.
- **The local vault restarts its numbering.** It has no persistence, so after a restart an old `<CPF_1>` would be revealed as someone else. Found while asking what a supervisor would see in a month-old conversation.
- **Only POST was checked for a foreign origin.** Deleting a conversation added the first DELETE, so the check now covers every method that writes.
- **The model sometimes answers nothing.** While recording a video, `qwen2.5:3b` called its tool and then ended the turn with an empty text. The panel showed a blank bubble and, now that conversations are kept, saved it. An empty answer is now said as such, marked `model · empty` in the trace, and never stored.

## Verification
- `services/orchestrator/tests/adapters/test_conversations.py`: isolation between people, erasure across a role, expiry, an emptied vault.
- `services/bff/tests/adapters/test_people_and_conversations_http.py`: what each role cannot do, sessions ended at once.
- `tests/integration/test_people_keycloak.py`: the temporary password, the single role and the limits of the service account, against the real Keycloak.
- In a browser: an administrator created an operator, who changed the password, asked, reloaded, signed out and in again, and was signed out when disabled.

## For the docs site
The page "Using the panel". The "aha": a feature that looks like a list on the left was an identity problem.

## Next
Search in the history, and token exchange once the tools authorize per person instead of per role.
