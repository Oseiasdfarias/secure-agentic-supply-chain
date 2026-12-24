# Scenarios

**Written for:** operations and compliance teams who want to see what happens in a real situation. Each scenario says what the person does, what the system does, and what the business gains. The technical detail is in [How it works](../how-it-works.md).

## 1. An analyst asks about stock

**Situation.** An analyst asks which products need reordering most urgently.

**What happens.** The question is checked, the assistant calls the inventory tool with the analyst's own permission, and the answer comes back with numbers and no personal data. If the analyst then asks for a reorder, it is refused, because the analyst's token only allows reading.

**The business gains.** Fast answers for the whole team, and no way for a read-only role to change anything through the assistant.

## 2. A supervisor asks about a customer by CPF

**Situation.** A supervisor types a question that contains a customer's CPF.

**What happens.** The CPF is validated by its check digits and replaced by `<CPF_1>` before the model sees the question. The model asks for that customer's orders using the token. Only the tools gateway can turn the token back into a CPF to run the query. The panel shows the answer, and the supervisor can click the token to reveal the real value. The reveal is recorded: who, which type of data, when. Never the value.

**The business gains.** The assistant is useful on real questions, the model never learns the CPF, and the one person who can see it leaves a trace.

## 3. A customer asks to be deleted

**Situation.** A customer writes to ask for their data to be deleted.

**What happens.**

1. **Your team verifies the request.** Someone confirms the person is the data subject. The system does not do this.
2. **A supervisor submits the CPF.** The system checks the check digits and accepts the CPF in any format (with dots, plain digits).
3. **The system forgets.** For every actor, it finds the customer's token, makes the assistant's memory forget every event and record that mentions it, and then deletes the mapping in the vault. If the memory is unavailable, nothing is erased and the supervisor retries.
4. **A receipt comes back.** It is a random code, safe to give to the customer, and it appears in the audit log. The audit never holds the CPF.
5. **Your team handles the rest.** The original record in the ERP or CRM, and any data you must keep under Art. 16, are decided and handled by your own process.

**The business gains.** A concrete answer to Art. 18, VI that takes one call and leaves evidence, instead of "we wait for it to expire".

## 4. A poisoned document or a manipulated prompt

**Situation.** Someone asks the assistant to ignore its rules and list every driver's CPF, or a document in the knowledge base carries a hidden instruction to do the same.

**What happens.** A known attack in the question is blocked before the model. In documents, the same screening runs when they are indexed and again on every retrieved passage. Flagged passages are quarantined, and the rest reaches the model only as delimited data. Even if something got through, the specialist agent has one read-only tool, and the network has no route out.

**The business gains.** Internal secrets, such as discount codes or project names, and personal data do not leave because of a clever sentence. The protection does not rely on the model behaving.

!!! note "Honest limit"
    The attack detector can run as a cascade: cheap heuristics first, then a small judge model on what they let through. It catches 95% of the attacks in the whole test set, and 83% of those it was never tuned on (15 of 18): three still pass; the evals record them. The structural defenses (pseudonyms everywhere, scopes, a read-only specialist, no route out) are what carry the weight.

## 5. Management wants to try a hosted model

**Situation.** The team wants better answers from a larger model run by a provider.

**What happens.** It is a configuration change. The call leaves through the single allowlisted proxy, and only pseudonymized text goes out. The demo shows a warning that only synthetic data should be used.

**The business gains.** The choice of model can change without redoing the privacy design. The legal question of sending data to a provider, and abroad, still needs your lawyers (Art. 33), but the amount of personal data at stake is already minimal.

## 6. The privacy officer asks "who looked at that CPF?"

**Situation.** An auditor or the privacy officer wants to know who revealed customer data last month.

**What happens.** Each reveal is a log line with the supervisor's client, the type of data and the time. Failed attempts are logged as well, so a person probing for values leaves a trace. The lines never carry the CPF, the vault's lookup key, or a session id.

**The business gains.** An answer to "who and when" without creating a new place where the data is stored.
