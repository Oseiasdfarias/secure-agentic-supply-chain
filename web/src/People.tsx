import { useCallback, useEffect, useState } from "react";
import { api, type NewPerson, type Person, type Persona } from "./api";

const ROLES: { value: Persona; label: string; does: string }[] = [
  { value: "analyst", label: "Analyst", does: "asks the agent; cannot reveal or approve" },
  { value: "supervisor", label: "Supervisor", does: "also reveals pseudonyms and approves writes" },
  { value: "admin", label: "Administrator", does: "manages operators only; no agent, no data" },
];
const EMPTY: NewPerson = { username: "", first_name: "", last_name: "", role: "analyst" };

/** The administrator's only screen: who may use the panel, and as what. */
export function People({ me }: { me: string }) {
  const [people, setPeople] = useState<Person[] | null>(null);
  const [error, setError] = useState("");
  const [form, setForm] = useState<NewPerson>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [secret, setSecret] = useState<{ username: string; password: string } | null>(null);
  const [copied, setCopied] = useState(false);

  const load = useCallback(async () => {
    const { status, body } = await api.people();
    if (status === 200) setPeople(body.people ?? []);
    else setError(status === 401 ? "Your session ended. Sign in again." : body.detail ?? `Failed (${status})`);
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  /** Runs one change, reports why it failed, and reads the list again either way. */
  const run = async (change: () => Promise<{ status: number; body: { detail?: unknown } }>) => {
    setBusy(true);
    setError("");
    const { status, body } = await change();
    const ok = status === 200 || status === 201;
    if (!ok) setError(typeof body.detail === "string" ? body.detail : "Check the details and try again.");
    await load();
    setBusy(false);
    return ok;
  };

  const show = (username: string, password?: string) => {
    setCopied(false);
    if (password) setSecret({ username, password });
  };

  const add = () =>
    run(async () => {
      const reply = await api.addPerson(form);
      if (reply.status === 201) {
        show(reply.body.person?.username ?? form.username, reply.body.temporary_password);
        setForm(EMPTY);
      }
      return reply;
    });

  const reset = (p: Person) =>
    run(async () => {
      const reply = await api.resetPassword(p.id);
      show(p.username, reply.body.temporary_password);
      return reply;
    });

  const field = (name: "first_name" | "last_name" | "username", label: string, hint = "") => (
    <label>
      <span>{label}</span>
      <input value={form[name]} onChange={(e) => setForm({ ...form, [name]: e.target.value })} required
             maxLength={name === "username" ? 32 : 60} autoComplete="off" placeholder={hint} />
    </label>
  );

  return (
    <main className="people">
      <section className="panel" aria-labelledby="new-title">
        <div className="panel-head"><h2 id="new-title">New operator</h2></div>
        <form className="person-form" onSubmit={(e) => { e.preventDefault(); add(); }}>
          {field("first_name", "First name")}
          {field("last_name", "Last name")}
          {field("username", "Username", "name.surname")}
          <label>
            <span>Role</span>
            <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Persona })}>
              {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
            </select>
          </label>
          <button className="btn primary" disabled={busy}>Create</button>
        </form>
        <p className="hint">{ROLES.find((r) => r.value === form.role)?.label}: {ROLES.find((r) => r.value === form.role)?.does}.</p>
      </section>

      {secret && (
        <section className="panel secret" role="status" aria-labelledby="secret-title">
          <div className="panel-head">
            <h2 id="secret-title">Temporary password for {secret.username}</h2>
            <button className="btn small" onClick={() => setSecret(null)}>Done</button>
          </div>
          <p className="secret-row">
            <code className="mono">{secret.password}</code>
            <button className="btn small" onClick={async () => {
              await navigator.clipboard.writeText(secret.password);
              setCopied(true);
            }}>{copied ? "Copied" : "Copy"}</button>
          </p>
          <p className="hint">Shown only now. Hand it over in person or by a private channel: the operator must change
            it at the first sign-in.</p>
        </section>
      )}

      <section className="panel" aria-labelledby="people-title">
        <div className="panel-head">
          <h2 id="people-title">Operators</h2>
          {people && <span className="count">{people.length}</span>}
        </div>
        {error && <p className="alert bad" role="alert">{error}</p>}
        {!people && !error && <p className="empty">Loading…</p>}
        {people && (
          <div className="table-scroll">
            <table className="people-table">
              <thead>
                <tr>
                  <th scope="col">Operator</th><th scope="col">Role</th><th scope="col">Status</th>
                  <th scope="col">Created</th><th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {people.map((p) => {
                  const own = p.username === me;
                  return (
                    <tr key={p.id}>
                      <td><span className="mono">{p.username}</span><span className="muted name">{p.first_name} {p.last_name}</span></td>
                      <td>
                        <select value={p.role} disabled={busy || own} aria-label={`Role of ${p.username}`}
                                onChange={(e) => run(() => api.changePerson(p.id, { role: e.target.value as Persona }))}>
                          {p.role === "" && <option value="">No role</option>}
                          {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                        </select>
                      </td>
                      <td><span className={`status ${p.enabled ? "approved" : "rejected"}`}>{p.enabled ? "Active" : "Disabled"}</span></td>
                      <td className="num">{new Date(p.created_at).toLocaleDateString()}</td>
                      <td>
                        {own ? <span className="muted">Your account</span> : (
                          <span className="row-actions">
                            <button className="btn small" disabled={busy} onClick={() => reset(p)}
                                    aria-label={`Reset password of ${p.username}`}>Reset password</button>
                            <button className="btn small" disabled={busy}
                                    onClick={() => run(() => api.changePerson(p.id, { enabled: !p.enabled }))}
                                    aria-label={`${p.enabled ? "Disable" : "Enable"} ${p.username}`}>
                              {p.enabled ? "Disable" : "Enable"}
                            </button>
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <p className="hint">Changing a role, disabling an account or resetting a password signs the person out at once.
          Accounts are disabled, never deleted, so a reused name cannot inherit someone's conversations.</p>
      </section>
    </main>
  );
}
