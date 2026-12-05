/** Renders the real routes against a fake API. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { createMemoryRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { vi } from "vitest";
import { routes } from "@/app/routes";
import type { Interview, Turn } from "@/features/interview/queries";
import type { Schemas } from "@/lib/api";
import { saveTokens } from "@/lib/auth";

type Handler = (body: unknown) => unknown;

/** `handlers` maps "POST /interviews" to what the API returns. A Response is passed on as it is. */
export function fakeApi(handlers: Record<string, Handler>) {
  const calls: { route: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    if (input.url.endsWith("/users/me") && input.method === "GET" && !handlers["GET /users/me"]) {
      return Response.json(user()); // the header asks for it on every page
    }
    const route = `${input.method} ${new URL(input.url).pathname.replace("/api/v1", "")}`;
    // jsdom cannot read a form with a file back, so only its type is recorded.
    const type = input.headers.get("Content-Type") ?? "";
    const body: unknown = type.includes("json") ? await input.json() : type;
    calls.push({ route, body });
    const handler = handlers[route];
    if (!handler) throw new Error(`no handler for ${route}`);
    const result = handler(body);
    return result instanceof Response ? result : Response.json(result);
  });
  return calls;
}

export function page<T>(items: T[]) {
  return { items, total: items.length, limit: 20, offset: 0 };
}

export function events(...list: [event: string, data: unknown][]): Response {
  const text = list.map(([name, data]) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`);
  return new Response(text.join(""), { headers: { "Content-Type": "text/event-stream" } });
}

export function renderApp(path: string, { signedIn = true } = {}) {
  if (signedIn) saveTokens({ access_token: "access", refresh_token: "refresh" });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}

export function user(changes: Partial<Schemas["UserOut"]> = {}): Schemas["UserOut"] {
  return {
    id: "u1",
    email: "asha@example.com",
    full_name: "Asha Rao",
    role: "user",
    is_demo: false,
    can_use_ai: true,
    created_at: "2026-12-01T10:00:00Z",
    ...changes,
  };
}

export function interview(changes: Partial<Interview> = {}): Interview {
  return {
    id: "i1",
    type: "technical",
    role: "backend",
    difficulty: "medium",
    num_questions: 3,
    status: "active",
    overall_score: null,
    created_at: "2026-12-04T10:00:00Z",
    finished_at: null,
    resume_id: null,
    jd_id: null,
    current_turn_id: null,
    turns: [],
    ...changes,
  };
}

export function turn(changes: Partial<Turn> = {}): Turn {
  return {
    id: "t1",
    index: 0,
    number: 1,
    topic: "dbms",
    question: "What is an index?",
    is_followup: false,
    hint: null,
    used_hint: false,
    skipped: false,
    answer_text: null,
    answer_mode: null,
    delivery: null,
    scores: null,
    feedback: null,
    ideal_answer: null,
    sources: [],
    ...changes,
  };
}

export const ANSWERED: Partial<Turn> = {
  answer_text: "It is sorted.",
  answer_mode: "text",
  scores: { overall: 6.4, ratings: { correctness: 8, depth: 4, clarity: 7, structure: 6 } },
  feedback: "Good start.\nName a trade-off.",
  ideal_answer: "- It is sorted. [1]\n- Writes get slower.",
  sources: [{ number: 1, source: "dbms.md#Indexes", content: "A **b-tree** finds rows." }],
};

export function delivery(changes: Partial<Schemas["Delivery"]> = {}): Schemas["Delivery"] {
  return {
    duration_s: 12,
    longest_pause_s: 1.5,
    words_per_minute: 180,
    fillers_per_minute: 15,
    fillers: { um: 2, basically: 1 },
    tips: ["You spoke fast. Slow down at the important words, and breathe between ideas."],
    ...changes,
  };
}

export function quizSummary(changes: Partial<Schemas["QuizSummary"]> = {}): Schemas["QuizSummary"] {
  return {
    id: "z1",
    topic: "dbms",
    difficulty: "mixed",
    mode: "practice",
    score: null,
    time_taken_s: null,
    created_at: "2026-12-04T10:00:00Z",
    finished_at: "2026-12-04T10:05:00Z",
    questions: 5,
    ...changes,
  };
}
