export async function api(path: string, method = "GET", data?: unknown) {
  const r = await fetch("/api" + path, {
    method,
    headers: data ? { "Content-Type": "application/json" } : undefined,
    body: data ? JSON.stringify(data) : undefined,
  });
  if (!r.ok) {
    let message = await r.text();
    try {
      const j = JSON.parse(message);
      message =
        typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {}
    throw new Error(message);
  }
  return r.json();
}
export type Frame = { event: string; data: any };
export class SSEParser {
  private buffer = "";
  feed(text: string): Frame[] {
    this.buffer += text;
    const output: Frame[] = [];
    // Backend emits LF; accept CRLF too, including CR/LF split across chunks.
    let match: RegExpExecArray | null;
    while ((match = /\r?\n\r?\n/.exec(this.buffer))) {
      const block = this.buffer.slice(0, match.index);
      this.buffer = this.buffer.slice(match.index + match[0].length);
      let event = "message";
      const data: string[] = [];
      for (const line of block.split(/\r?\n/)) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
      }
      if (data.length)
        output.push({ event, data: JSON.parse(data.join("\n")) });
    }
    return output;
  }
}
export async function chatStream(
  body: unknown,
  signal: AbortSignal,
  onFrame: (frame: Frame) => void,
) {
  const r = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!r.ok) {
    const j = await r.json();
    throw new Error(j.detail || "Chat failed");
  }
  const reader = r.body!.getReader(),
    decoder = new TextDecoder(),
    parser = new SSEParser();
  let terminal = false;
  try {
    while (true) {
      const { value, done } = await reader.read();
      const frames = parser.feed(decoder.decode(value, { stream: !done }));
      for (const f of frames) {
        onFrame(f);
        if (f.event === "done" || f.event === "error") terminal = true;
      }
      if (done) break;
    }
    if (!terminal)
      throw new Error(
        "Connection ended before completion. Reopen this chat to recover the saved reply.",
      );
  } finally {
    reader.releaseLock();
  }
}
export function cite(text: string, sources: { number: number; url: string }[]) {
  return text.replace(/\[(\d+)\](?!\()/g, (whole, n) => {
    const s = sources.find((s) => s.number === +n);
    return s ? `[${n}](${s.url.replace(/\)/g, "%29")})` : whole;
  });
}
