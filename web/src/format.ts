// Small pure helpers for the panel (tested in format.test.ts).
export type Tone = "bad" | "warn" | "info" | "ok";

const TONES: Record<string, Tone> = {
  blocked: "bad",
  quarantined: "bad",
  withheld: "bad",
  stopped: "bad",
  flagged: "warn",
  masked: "warn",
  pseudonymized: "info",
  recalled: "info",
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
