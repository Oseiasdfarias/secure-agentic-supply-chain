export type TraceEvent = { layer: string; action: string; detail: string };
export type Reply = { result?: string; trace?: TraceEvent[]; error?: string };
export type Persona = "analyst" | "supervisor";

async function post<T>(path: string, body: unknown): Promise<{ status: number; body: T }> {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
    body: JSON.stringify(body),
  });
  return { status: response.status, body: (await response.json()) as T };
}

export const api = {
  config: async () => (await fetch("/api/config")).json() as Promise<{ provider: string; synthetic_only: boolean }>,
  start: (persona: Persona) => post<{ persona: Persona }>("/api/sessions", { persona }),
  chat: (prompt: string) => post<Reply>("/api/chat", { prompt }),
  reveal: (token: string) => post<{ value?: string; detail?: string }>("/api/reveal", { token }),
};
