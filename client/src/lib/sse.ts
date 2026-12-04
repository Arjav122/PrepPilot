/**
 * Server-sent events with `fetch`. The browser's EventSource cannot send an Authorization header.
 */
import { API_URL, ApiError, authFetch, errorMessage, type Schemas } from "./api";

export interface ServerEvent {
  event: string;
  data: unknown;
}

export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<ServerEvent> {
  const reader = body.pipeThrough(new TextDecoderStream() as TransformStream<Uint8Array, string>);
  let buffer = "";
  for await (const text of iterate(reader)) {
    buffer += text.replaceAll("\r", "");
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? ""; // the last one may be incomplete
    for (const block of blocks) {
      const event = parse(block);
      if (event) yield event;
    }
  }
}

/** Safari cannot loop over a stream directly. */
async function* iterate(stream: ReadableStream<string>): AsyncGenerator<string> {
  const reader = stream.getReader();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return;
      yield value;
    }
  } finally {
    await reader.cancel().catch(() => undefined);
  }
}

function parse(block: string): ServerEvent | null {
  let event = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    if (line.startsWith("data:")) data.push(line.slice(5).trim());
  }
  return data.length > 0 ? { event, data: JSON.parse(data.join("\n")) as unknown } : null; // a ping
}

export type QuestionResult = { kind: "question"; turn: Schemas["TurnOut"] } | { kind: "done" };

/** Receive the next question. `onToken` gets the pieces while it is written. */
export async function streamQuestion(
  interviewId: string,
  onToken: (piece: string) => void,
  signal: AbortSignal,
): Promise<QuestionResult> {
  const url = `${API_URL}/api/v1/interviews/${interviewId}/stream`;
  const response = await authFetch(new Request(url, { signal }));
  if (!response.ok || response.body === null) {
    const body: unknown = await response.json().catch(() => undefined);
    throw new ApiError(errorMessage(body, response.status), response.status);
  }
  for await (const { event, data } of readEvents(response.body)) {
    if (event === "token") onToken(data as string);
    if (event === "question") return { kind: "question", turn: data as Schemas["TurnOut"] };
    if (event === "done") return { kind: "done" };
    if (event === "error") throw new ApiError((data as { detail: string }).detail, 503);
  }
  throw new ApiError("The connection was lost. Please try again.", 0);
}
