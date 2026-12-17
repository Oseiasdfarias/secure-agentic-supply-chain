import { describe, expect, it } from "vitest";
import { remaining, shownAnswer, tone } from "./format";

const NOW = Date.parse("2026-12-17T12:00:00Z");

describe("remaining", () => {
  it("hours and minutes left before a pending approval expires", () => {
    expect(remaining("2026-12-18T11:30:00+00:00", NOW)).toBe("23h 30m");
    expect(remaining("2026-12-17T12:45:00+00:00", NOW)).toBe("45m");
  });
  it("says expired once the time is up", () => {
    expect(remaining("2026-12-17T11:59:00+00:00", NOW)).toBe("expired");
  });
});

describe("tone", () => {
  it("maps trace actions to status colours, defaulting to neutral", () => {
    expect(tone("blocked")).toBe("bad");
    expect(tone("flagged")).toBe("warn");
    expect(tone("pseudonymized")).toBe("info");
    expect(tone("passed")).toBe("ok");
  });
  it("shows a model reroute as information: data kept local on purpose", () => {
    expect(tone("rerouted")).toBe("info");
  });
  it("shows resilience steps as warnings: the answer came, but not the usual way", () => {
    for (const action of ["retried", "fallback", "degraded", "circuit_open"]) expect(tone(action)).toBe("warn");
  });
});

describe("shownAnswer", () => {
  const roles = ["user", "assistant", "user", "assistant"] as const;
  it("follows the latest answer when none is selected", () => {
    expect(shownAnswer([...roles], null)).toBe(3);
  });
  it("shows the answer the user picked", () => {
    expect(shownAnswer([...roles], 1)).toBe(1);
  });
  it("ignores a pick that is not an answer, or no longer exists", () => {
    expect(shownAnswer([...roles], 2)).toBe(3);
    expect(shownAnswer([...roles], 9)).toBe(3);
  });
  it("has nothing to show before the first answer", () => {
    expect(shownAnswer(["user"], null)).toBeNull();
  });
});
