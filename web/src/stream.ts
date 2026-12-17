// P07: the answer as Server-Sent Events over a POST (EventSource only does GET, and the question must not
// travel in a URL). Progress events arrive while the agent works; the answer text only in `final`.
import type { Reply, TraceEvent } from "./api";

export type StreamEvent =
  | { type: "status"; data: { stage: string } }
  | { type: "tool_call"; data: { name: string } }
  | { type: "trace"; data: TraceEvent }
  | { type: "final"; data: Reply & { stopped?: string } };

/** Complete events in the buffer, and the unfinished tail to prepend to the next chunk. */
export function parseSse(buffer: string): { events: StreamEvent[]; rest: string } {
  const blocks = buffer.split("\n\n");
  const rest = blocks.pop() ?? "";
  const events: StreamEvent[] = [];
  for (const block of blocks) {
    let type = "message";
    const data: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event: ")) type = line.slice(7);
      else if (line.startsWith("data: ")) data.push(line.slice(6));
    }
    try {
      events.push({ type, data: JSON.parse(data.join("\n")) } as StreamEvent);
    } catch {
      // a malformed block is skipped, never shown
    }
  }
  return { events, rest };
}

type Final = { status: number; body: Reply & { stopped?: string; detail?: string } };

/** Never throws: resolves with the `final` event, or with a status and a message when there is none. */
export async function chatStream(
  prompt: string,
  conversation: string | undefined, // undefined: the session's own (a dev persona has no saved conversations)
  onEvent: (e: StreamEvent) => void,
  fetchImpl: typeof fetch = fetch,
): Promise<Final> {
  let response: Response;
  try {
    response = await fetchImpl("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      credentials: "same-origin",
      body: JSON.stringify({ prompt, conversation_id: conversation }),
    });
  } catch {
    return { status: 0, body: { detail: "the panel's backend is unreachable" } };
  }
  if (!response.ok || !response.body || !(response.headers.get("content-type") ?? "").startsWith("text/event-stream")) {
    const text = await response.text().catch(() => "");
    try {
      return { status: response.status, body: JSON.parse(text) };
    } catch {
      return { status: response.status, body: { detail: `unexpected response (${response.status})` } };
    }
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      const parsed = parseSse(buffer + decoder.decode(value, { stream: true }));
      buffer = parsed.rest;
      for (const event of parsed.events) {
        onEvent(event);
        if (event.type === "final") return { status: response.status, body: event.data };
      }
    }
  } catch {
    // the connection dropped: fall through to the error below
  }
  return { status: response.status, body: { error: "the answer was interrupted; please ask again" } };
}

const STAGES: Record<string, string> = {
  checking_input: "Checking the question…",
  thinking: "Asking the model and the tools…",
  checking_answer: "Checking the answer before showing it…",
};

export const stageLabel = (stage: string): string => STAGES[stage] ?? "Working…";

/** What the agent is doing right now, folded from the progress events. */
export type Live = { stage: string; tools: string[]; trace: TraceEvent[] };
export const IDLE: Live = { stage: "", tools: [], trace: [] };

export function progress(live: Live, e: StreamEvent): Live {
  switch (e.type) {
    case "status": return { ...live, stage: e.data.stage };
    case "tool_call": return { ...live, tools: [...live.tools, e.data.name] };
    case "trace": return { ...live, trace: [...live.trace, e.data] };
    default: return live;
  }
}
