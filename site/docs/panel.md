# Using the panel: roles, conversations and operators

Who can do what in the panel, where conversations live, and how an administrator adds people. The reasons are in [ADR 0026](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0026-people-conversations-and-operators.md).

## Three roles, three duties

| | Analyst | Supervisor | Administrator |
|---|---|---|---|
| Ask the agent | yes | yes | no |
| Keep their own conversations | yes | yes | no |
| Reveal a pseudonym (audited) | no | yes | no |
| Approve a write the agent asked for | no | yes | no |
| Create and manage operators | no | no | yes |

The administrator manages people and never touches data. An account that holds both `admin` and an operator's role gets only the administration, so the two duties never meet in one session.

## Saved conversations

![The operations panel after a reload. On the left, the list of conversations with one open. In the middle, a question whose CPF shows as a pseudonym, and the agent's answer. On the right, the pending approvals and the security trace of that answer](assets/img/panel-conversations.png)

- **They survive a reload and a sign-out**, for 30 days. Each can be continued, renamed or deleted.
- **They hold pseudonyms, never the value.** The CPF you typed comes back as `<CPF_1>`, and a title with a CPF in it is pseudonymized too. A supervisor can still click to reveal.
- **They belong to one person.** Two analysts do not see each other's conversations, and the agent does not mix their memories.
- **A blocked question is not stored**, so it does not come back.
- **Deleting a conversation** removes its messages, title and summary. Facts the agent had already learned stay in its long-term memory until an erasure reaches them.

### Where they live
A conversation is the agent's short-term memory, read back as a chat, so there is no second copy to protect. It expires with the pseudonyms, and [erasing a CPF](decisions/privacy.md) reaches every conversation that mentions it.

## Managing operators

![The administrator's screen: a form to create an operator, and the table of operators with their role, status and the buttons to reset the password or disable the account](assets/img/panel-operators.png)

1. Sign in as an administrator. Locally that is `alice.admin`, with `DEMO_ADMIN_PASSWORD` from `.env`.
2. Fill in the name, the username and the role, and create the account.
3. Copy the temporary password. It is shown once; hand it over by a private channel.
4. At the first sign-in, Keycloak makes the person choose their own password.

**Changing a role, disabling an account or resetting a password signs the person out at once**, in the panel and in Keycloak. Two limits are on purpose:

- **Accounts are disabled, never deleted.** A new account reusing the name would inherit the old one's conversations.
- **Administrators cannot change their own account**, so the last one cannot lock everybody out.

## How the agent knows who is asking

The agent runs on a machine token that everyone in a role shares, and it never receives a person's token. The BFF therefore signs a short statement naming the person and sends it in its own header. The orchestrator accepts it only with a valid signature, within two minutes, and next to a token of the same client. Without it, the request has no conversations at all.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `PERSON_ASSERTION_KEY must have at least 32 bytes` at start | `.env` predates this feature: run `scripts/init-env.sh` |
| Every question answers `forbidden` | The BFF and the orchestrator have different keys: restart both with the same `.env` |
| The operators screen says the identity provider is unavailable | Keycloak is down, or its volume predates the `panel-admin` client: the realm file is imported only into an empty volume |
| `[CPF]` instead of `<CPF_1>` in an old conversation | The local vault was restarted and its numbering began again, so old pseudonyms were unlinked on purpose |
