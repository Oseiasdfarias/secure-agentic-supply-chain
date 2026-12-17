import { describe, expect, it } from "vitest";
import { groupByDay, hashFor, idFromHash } from "./conversations";

const NOW = new Date(2026, 11, 17, 9, 0);
const at = (day: number, hour = 12) => ({
  id: `c${day}-${hour}`,
  title: "t",
  updated_at: new Date(2026, 11, day, hour).toISOString(),
});

describe("groupByDay", () => {
  it("splits by local day, keeping the order", () => {
    const groups = groupByDay([at(17, 8), at(17, 1), at(16, 23), at(12), at(10), at(1)], NOW);
    expect(groups.map((g) => [g.label, g.items.length])).toEqual([
      ["Today", 2],
      ["Yesterday", 1],
      ["Last 7 days", 1],
      ["Older", 2],
    ]);
  });
  it("is empty for no conversations", () => expect(groupByDay([], NOW)).toEqual([]));
});

describe("the open conversation in the address", () => {
  it("round-trips", () => {
    const id = "3f2b8c1e-0000-4000-8000-000000000001";
    expect(idFromHash(hashFor(id))).toBe(id);
  });
  it("ignores anything else", () => {
    for (const h of ["", "#c=", "#c=short", "#c=../../etc/passwd-long-enough", "#x=3f2b8c1e-0000-4000-8000"]) {
      expect(idFromHash(h)).toBeNull();
    }
  });
});
