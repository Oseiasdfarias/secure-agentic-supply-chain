// Pseudonym tokens (<CPF_1>, <PERSON_2>): the panel turns them into reveal buttons for the supervisor.
export const TOKEN = /<([A-Z]+)_(\d+)>/g;

export type Part = { kind: "text"; text: string } | { kind: "token"; token: string; type: string };

export function split(text: string): Part[] {
  const parts: Part[] = [];
  let last = 0;
  for (const match of text.matchAll(TOKEN)) {
    const at = match.index ?? 0;
    if (at > last) parts.push({ kind: "text", text: text.slice(last, at) });
    parts.push({ kind: "token", token: match[0], type: match[1] });
    last = at + match[0].length;
  }
  if (last < text.length) parts.push({ kind: "text", text: text.slice(last) });
  return parts;
}
