export type TraceEvent = { layer: string; action: string; detail: string };
export type Reply = { result?: string; trace?: TraceEvent[]; error?: string; detail?: string };
export type Persona = "analyst" | "supervisor" | "admin";
export type Config = { provider: string; synthetic_only: boolean; login: boolean; persona_picker: boolean };
export type Me = { username: string; persona: Persona };
export type Approval = {
  approval_id: string;
  status: string;
  sku: string;
  qty: number;
  requested_by: string;
  created_at: string;
  expires_at: string;
  // what the gateway read from its own data when the request came in, never what the model wrote
  evidence?: { stock?: number; reorder_point?: number; supplier_id?: string };
};
export type Conversation = { id: string; title: string; updated_at: string };
export type StoredMessage = { role: "user" | "assistant"; text: string; at: string; trace: TraceEvent[] };
export type Person = {
  id: string;
  username: string;
  first_name: string;
  last_name: string;
  role: Persona | "";
  enabled: boolean;
  created_at: string;
};
export type NewPerson = { username: string; first_name: string; last_name: string; role: Persona };
export type Decision = "approve" | "reject";
export type Result<T> = { status: number; body: T & { detail?: string } };

// Never throws: a network failure or a non-JSON body (a proxy error page) becomes a status and a message.
async function call<T>(method: "GET" | "POST" | "DELETE", path: string, body?: unknown): Promise<Result<T>> {
  try {
    const response = await fetch(path, {
      method,
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const text = await response.text();
    try {
      return { status: response.status, body: JSON.parse(text) };
    } catch {
      return { status: response.status, body: { detail: `unexpected response (${response.status})` } as T & { detail?: string } };
    }
  } catch {
    return { status: 0, body: { detail: "the panel's backend is unreachable" } as T & { detail?: string } };
  }
}

export const api = {
  config: () => call<Config>("GET", "/api/config"),
  me: () => call<Me>("GET", "/api/me"),
  signIn: () => window.location.assign("/api/login"), // the BFF runs the whole OIDC dance
  signOut: () => call<{ logout_url?: string }>("POST", "/api/logout"),
  start: (persona: Persona) => call<{ persona: Persona }>("POST", "/api/sessions", { persona }), // dev picker only
  reveal: (token: string) => call<{ value?: string }>("POST", "/api/reveal", { token }),
  conversations: () => call<{ conversations?: Conversation[] }>("GET", "/api/conversations"),
  conversation: (id: string) => call<{ messages?: StoredMessage[] }>("GET", `/api/conversations/${encodeURIComponent(id)}`),
  rename: (id: string, title: string) =>
    call<{ title?: string }>("POST", `/api/conversations/${encodeURIComponent(id)}`, { title }),
  forget: (id: string) => call<{ deleted?: boolean }>("DELETE", `/api/conversations/${encodeURIComponent(id)}`),
  people: () => call<{ people?: Person[] }>("GET", "/api/people"),
  addPerson: (p: NewPerson) => call<{ person?: Person; temporary_password?: string }>("POST", "/api/people", p),
  changePerson: (id: string, change: { role?: Persona; enabled?: boolean }) =>
    call<{ person?: Person }>("POST", `/api/people/${encodeURIComponent(id)}`, change),
  resetPassword: (id: string) =>
    call<{ temporary_password?: string }>("POST", `/api/people/${encodeURIComponent(id)}/password`),
  approvals: () => call<{ approvals?: Approval[] }>("GET", "/api/approvals"),
  decide: (id: string, decision: Decision) =>
    call<{ decision?: string; decided_by?: string }>("POST", `/api/approvals/${encodeURIComponent(id)}`, { decision }),
};
