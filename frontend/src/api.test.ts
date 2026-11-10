import { describe, it, expect } from "vitest";
import { SSEParser, cite } from "./api";
describe("SSE framing", () => {
  it("buffers every possible chunk boundary", () => {
    const text =
      ': keepalive\n\nevent: text_delta\ndata: {"text":"Seattle 🌲"}\n\nevent: done\ndata: {"status":"complete"}\n\n';
    for (let n = 0; n < text.length; n++) {
      const parser = new SSEParser();
      const frames = [
        ...parser.feed(text.slice(0, n)),
        ...parser.feed(text.slice(n)),
      ];
      expect(frames).toHaveLength(2);
      expect(frames[0].data.text).toBe("Seattle 🌲");
      expect(frames[1].event).toBe("done");
    }
  });
  it("accepts CRLF split across network chunks", () => {
    const parser = new SSEParser();
    expect(parser.feed("event: done\r\ndata: {}\r")).toHaveLength(0);
    expect(parser.feed("\n\r\n")[0].event).toBe("done");
  });
});
describe("citations", () => {
  it("only links retrieved citation numbers", () => {
    expect(
      cite("fact [1] guess [99]", [{ number: 1, url: "https://example.com" }]),
    ).toBe("fact [1](https://example.com) guess [99]");
  });
  it("does not double-link markdown links", () => {
    expect(
      cite("[1](https://example.com)", [
        { number: 1, url: "https://example.com" },
      ]),
    ).toBe("[1](https://example.com)");
  });
});
