import { describe, expect, it } from "vitest";
import { remaining, tone } from "./format";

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
});
