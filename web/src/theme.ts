// Light and dark themes: the OS preference by default, a remembered choice when the person picks one.
export type Theme = "light" | "dark";
export const THEME_KEY = "sc-theme";

export function initialTheme(storage: Pick<Storage, "getItem">, prefersDark: boolean): Theme {
  const saved = storage.getItem(THEME_KEY);
  if (saved === "light" || saved === "dark") return saved;
  return prefersDark ? "dark" : "light";
}

export const nextTheme = (t: Theme): Theme => (t === "light" ? "dark" : "light");

export function applyTheme(t: Theme, remember = false): void {
  document.documentElement.dataset.theme = t;
  if (remember) localStorage.setItem(THEME_KEY, t);
}
