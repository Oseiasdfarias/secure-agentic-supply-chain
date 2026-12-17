export type TraceEvent = { layer: string; action: string; detail: string };
export type Reply = { result?: string; trace?: TraceEvent[]; error?: string; detail?: string };
export type Persona = "analyst" | "supervisor";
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
};
export type Decision = "approve" | "reject";
type Result<T> = { status: number; body: T & { detail?: string } };

// Never throws: a network failure or a non-JSON body (a proxy error page) becomes a status and a message.
async function call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<Result<T>> {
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
  chat: (prompt: string) => call<Reply>("POST", "/api/chat", { prompt }),
  reveal: (token: string) => call<{ value?: string }>("POST", "/api/reveal", { token }),
  approvals: () => call<{ approvals?: Approval[] }>("GET", "/api/approvals"),
  decide: (id: string, decision: Decision) =>
    call<{ decision?: string; decided_by?: string }>("POST", `/api/approvals/${encodeURIComponent(id)}`, { decision }),
};
