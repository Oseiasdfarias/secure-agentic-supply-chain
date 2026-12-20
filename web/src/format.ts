// Small pure helpers for the panel (tested in format.test.ts).
export type Tone = "bad" | "warn" | "info" | "ok";

const TONES: Record<string, Tone> = {
  blocked: "bad",
  quarantined: "bad",
  withheld: "bad",
  stopped: "bad",
  flagged: "warn",
  masked: "warn",
  retried: "warn", // P06: the answer came, but not the usual way
  fallback: "warn",
  degraded: "warn",
  circuit_open: "warn",
  empty: "warn", // the model ended its turn without an answer
  pseudonymized: "info",
  recalled: "info",
  rerouted: "info", // P11: confidential data kept on a local model
  stored: "info",
};

export const tone = (action: string): Tone => TONES[action] ?? "ok";

export function remaining(expiresAt: string, now: number = Date.now()): string {
  const minutes = Math.floor((Date.parse(expiresAt) - now) / 60_000);
  if (minutes <= 0) return "expired";
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return h > 0 ? `${h}h ${m}m` : `${m}m`;
}

/** Which message the trace panel shows: the answer the user picked, else the latest answer. */
export function shownAnswer(roles: readonly ("user" | "assistant")[], selected: number | null): number | null {
  if (selected !== null && roles[selected] === "assistant") return selected;
  const last = roles.lastIndexOf("assistant");
  return last === -1 ? null : last;
}
