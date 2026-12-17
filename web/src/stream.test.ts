import { describe, expect, it } from "vitest";
import { chatStream, parseSse, stageLabel } from "./stream";

const body = (chunks: string[]) =>
  new ReadableStream<Uint8Array>({
    start(c) {
      const enc = new TextEncoder();
      chunks.forEach((s) => c.enqueue(enc.encode(s)));
      c.close();
    },
  });

const fakeFetch = (status: number, chunks: string[], type = "text/event-stream") =>
  (async () => new Response(body(chunks), { status, headers: { "content-type": type } })) as typeof fetch;

describe("parseSse", () => {
  it("returns complete events and keeps a partial one for the next chunk", () => {
    const { events, rest } = parseSse('event: status\ndata: {"stage":"thinking"}\n\nevent: trace\ndata: {"la');
    expect(events).toEqual([{ type: "status", data: { stage: "thinking" } }]);
    expect(rest).toBe('event: trace\ndata: {"la');
  });
});

describe("chatStream (P07 8.4)", () => {
  it("reports each event as it arrives and resolves with the final", async () => {
    const seen: string[] = [];
    const final = await chatStream(
      "stock?",
      undefined,
      (e) => seen.push(e.type),
      fakeFetch(200, [
        'event: status\ndata: {"stage":"thinking"}\n\nevent: tool_',
        'call\ndata: {"name":"get_stock"}\n\n',
        'event: final\ndata: {"result":"42 units","trace":[]}\n\n',
      ]),
    );
    expect(seen).toEqual(["status", "tool_call", "final"]);
    expect(final).toEqual({ status: 200, body: { result: "42 units", trace: [] } });
  });

  it("turns a refusal before the stream into a final with the detail", async () => {
    const final = await chatStream("x", undefined, () => {}, fakeFetch(429, ['{"detail":"one question at a time"}'], "application/json"));
    expect(final).toEqual({ status: 429, body: { detail: "one question at a time" } });
  });

  it("a stream cut before its final still resolves, with an error", async () => {
    const final = await chatStream("x", undefined, () => {}, fakeFetch(200, ['event: status\ndata: {"stage":"thinking"}\n\n']));
    expect(final.body.error).toMatch(/interrupted/);
  });

  it("a network failure resolves with status 0", async () => {
    const failing = (async () => { throw new TypeError("network"); }) as typeof fetch;
    expect((await chatStream("x", undefined, () => {}, failing)).status).toBe(0);
  });
});

describe("stageLabel", () => {
  it("names each stage for a person", () => {
    expect(stageLabel("checking_input")).toMatch(/question/);
    expect(stageLabel("thinking")).toMatch(/model/);
    expect(stageLabel("checking_answer")).toMatch(/answer/);
    expect(stageLabel("other")).toBe("Working…");
  });
});

describe("progress", () => {
  it("folds status, tool calls and trace events; final changes nothing", async () => {
    const { IDLE, progress } = await import("./stream");
    let live = progress(IDLE, { type: "status", data: { stage: "thinking" } });
    live = progress(live, { type: "tool_call", data: { name: "get_stock" } });
    live = progress(live, { type: "trace", data: { layer: "pii", action: "pseudonymized", detail: "CPF x1" } });
    expect(progress(live, { type: "final", data: { result: "ok" } })).toEqual({
      stage: "thinking",
      tools: ["get_stock"],
      trace: [{ layer: "pii", action: "pseudonymized", detail: "CPF x1" }],
    });
  });
});
