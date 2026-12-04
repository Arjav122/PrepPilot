import { expect, test, vi } from "vitest";
import { readEvents, streamQuestion } from "./sse";

/** A response body that arrives in the given pieces. */
function body(...pieces: string[]): ReadableStream<Uint8Array> {
  const bytes = pieces.map((piece) => new TextEncoder().encode(piece));
  return new ReadableStream({
    pull(controller) {
      const next = bytes.shift();
      if (next) controller.enqueue(next);
      else controller.close();
    },
  });
}

test("events may be cut anywhere and pings are ignored", async () => {
  const found = [];
  const pieces = ["event: token\nda", 'ta: "Hi "\n', "\n: ping\n\nevent: done\r\ndata: {}\r\n\r\n"];
  for await (const event of readEvents(body(...pieces))) found.push(event);
  expect(found).toEqual([
    { event: "token", data: "Hi " },
    { event: "done", data: {} },
  ]);
});

function respond(...pieces: string[]) {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(body(...pieces))));
  const tokens: string[] = [];
  const result = streamQuestion("1", (piece) => tokens.push(piece), new AbortController().signal);
  return { tokens, result };
}

test("a question arrives in pieces, then complete", async () => {
  const { tokens, result } = respond(
    'event: token\ndata: "What "\n\n',
    'event: token\ndata: "now?"\n\nevent: question\ndata: {"id": "t1"}\n\n',
  );
  await expect(result).resolves.toEqual({ kind: "question", turn: { id: "t1" } });
  expect(tokens).toEqual(["What ", "now?"]);
});

test("errors and lost connections are thrown", async () => {
  await expect(respond('event: error\ndata: {"detail": "Busy"}\n\n').result).rejects.toThrow(
    "Busy",
  );
  await expect(respond('event: token\ndata: "Wh"\n\n').result).rejects.toThrow(
    "connection was lost",
  );
});
