import { describe, expect, it } from "vitest";
import { initialTheme, nextTheme, THEME_KEY } from "./theme";

const store = (value: string | null) => ({ getItem: (k: string) => (k === THEME_KEY ? value : null) });

describe("theme", () => {
  it("follows the operating system when nothing was chosen", () => {
    expect(initialTheme(store(null), true)).toBe("dark");
    expect(initialTheme(store(null), false)).toBe("light");
  });
  it("a remembered choice wins over the operating system", () => {
    expect(initialTheme(store("light"), true)).toBe("light");
    expect(initialTheme(store("dark"), false)).toBe("dark");
  });
  it("ignores junk in storage", () => {
    expect(initialTheme(store("purple"), false)).toBe("light");
  });
  it("toggles", () => {
    expect(nextTheme("light")).toBe("dark");
    expect(nextTheme("dark")).toBe("light");
  });
});
