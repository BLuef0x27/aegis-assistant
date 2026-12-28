// Minimal SSE-over-fetch client for the aegis-assistant /stream endpoint.
// Uses fetch + ReadableStream (not EventSource) so it can send the X-User / X-Roles
// principal headers and a JSON body, and parse the structured security events.

export interface ToolResult {
  tool: string;
  ok: boolean;
  output?: unknown;
  error?: string | null;
}

export type StreamEvent =
  | { event: "meta"; data: { user: string; roles: string[] } }
  | { event: "token"; data: { text: string } }
  | { event: "sources"; data: { documents: string[] } }
  | { event: "guardrail"; data: { hits: string[] } }
  | { event: "tools"; data: { results: ToolResult[] } }
  | { event: "done"; data: { ok: boolean } };

export interface StreamAskOptions {
  apiBase: string;
  user: string;
  roles: string;
  query: string;
  onEvent: (event: StreamEvent) => void;
  signal?: AbortSignal;
}

export async function streamAsk(opts: StreamAskOptions): Promise<void> {
  const res = await fetch(`${opts.apiBase}/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-User": opts.user,
      "X-Roles": opts.roles,
    },
    body: JSON.stringify({ query: opts.query }),
    signal: opts.signal,
  });
  if (!res.ok || !res.body) {
    throw new Error(`stream request failed: ${res.status}`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let sep: number;
    while ((sep = buffer.indexOf("\n\n")) !== -1) {
      const frame = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      const parsed = parseFrame(frame);
      if (parsed) opts.onEvent(parsed);
    }
  }
}

function parseFrame(frame: string): StreamEvent | null {
  let event = "";
  let data = "";
  for (const line of frame.split("\n")) {
    if (line.startsWith("event: ")) event = line.slice(7);
    else if (line.startsWith("data: ")) data = line.slice(6);
  }
  if (!event) return null;
  return { event, data: data ? JSON.parse(data) : {} } as StreamEvent;
}
