import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { fakeApi, renderApp, user as person } from "@/test-utils";

test("shows cost, calls and the share of the cache", async () => {
  fakeApi({
    "GET /users/me": () => person({ role: "admin" }),
    "GET /admin/usage": () => ({
      days: [
        { day: "2026-12-03", calls: 0, cost_usd: 0, cache_hits: 0, cache_lookups: 0 },
        { day: "2026-12-04", calls: 1200, cost_usd: 0.0148, cache_hits: 3, cache_lookups: 4 },
      ],
      features: [
        {
          feature: "evaluate",
          model: "m",
          calls: 7,
          prompt_tokens: 2100,
          completion_tokens: 900,
          cost_usd: 0.0042,
          avg_latency_ms: 2300,
        },
      ],
      users: 3,
      interviews: 2,
    }),
  });
  renderApp("/admin");
  const cache = (await screen.findByText("Cache hits")).parentElement as HTMLElement;
  expect(within(cache).getByText("75%")).toBeInTheDocument();
  const cost = screen.getByText("Cost", { selector: "dt" }).parentElement as HTMLElement;
  expect(within(cost).getByText("$0.015")).toBeInTheDocument();
  const row = screen.getByRole("cell", { name: "evaluate" }).closest("tr") as HTMLElement;
  expect(row).toHaveTextContent("evaluatem72,1009002,300 ms$0.00420");
});

test("does not exist for everyone else", async () => {
  const calls = fakeApi({});
  renderApp("/admin");
  expect(await screen.findByText("This page does not exist")).toBeInTheDocument();
  expect(calls).toEqual([]);
});
