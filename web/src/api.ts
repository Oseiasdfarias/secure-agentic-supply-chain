export type TraceEvent = { layer: string; action: string; detail: string };
export type Reply = { result?: string; trace?: TraceEvent[]; error?: string; detail?: string };
export type Persona = "analyst" | "supervisor";

// Never throws: a network failure or a non-JSON body (a proxy error page) becomes a status and a message.
async function post<T>(path: string, body: unknown): Promise<{ status: number; body: T & { detail?: string } }> {
  try {
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify(body),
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
  config: async () => (await fetch("/api/config")).json() as Promise<{ provider: string; synthetic_only: boolean }>,
  start: (persona: Persona) => post<{ persona: Persona }>("/api/sessions", { persona }),
  chat: (prompt: string) => post<Reply>("/api/chat", { prompt }),
  reveal: (token: string) => post<{ value?: string }>("/api/reveal", { token }),
};
