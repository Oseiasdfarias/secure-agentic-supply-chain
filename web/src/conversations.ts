// Pure helpers of the conversation list (tested in conversations.test.ts).
import type { Conversation } from "./api";

export type Group = { label: string; items: Conversation[] };

const DAY = 86_400_000;
const midnight = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();

/** The list, already latest first, under "Today", "Yesterday", "Last 7 days" and "Older" (local days). */
export function groupByDay(items: readonly Conversation[], now: Date = new Date()): Group[] {
  const today = midnight(now);
  const label = (c: Conversation) => {
    const days = Math.round((today - midnight(new Date(c.updated_at))) / DAY);
    return days <= 0 ? "Today" : days === 1 ? "Yesterday" : days < 7 ? "Last 7 days" : "Older";
  };
  const groups: Group[] = [];
  for (const item of items) {
    const last = groups[groups.length - 1];
    if (last?.label === label(item)) last.items.push(item);
    else groups.push({ label: label(item), items: [item] });
  }
  return groups;
}

// The open conversation survives a reload through the address (#c=<id>), never through stored text.
const HASH = /^#c=([A-Za-z0-9_-]{16,64})$/;
export const idFromHash = (hash: string): string | null => HASH.exec(hash)?.[1] ?? null;
export const hashFor = (id: string): string => `#c=${id}`;
