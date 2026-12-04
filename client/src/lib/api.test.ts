import { beforeEach, expect, test, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { api, ApiError, errorMessage, unwrap } from "./api";
import { clearTokens, getRefreshToken, saveTokens } from "./auth";

const json = (body: unknown, status = 200) => Response.json(body, { status });
const fetchMock = vi.fn<(request: Request) => Promise<Response>>();
const isRefresh = (request: Request) => request.url.endsWith("/auth/refresh");

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

/** A server on which only the access token `valid` works, and refreshing returns a new pair. */
function server(valid: string, refresh: () => Response) {
  const used: string[] = [];
  fetchMock.mockImplementation(async (request) => {
    if (isRefresh(request)) {
      used.push(((await request.json()) as { refresh_token: string }).refresh_token);
      return refresh();
    }
    const ok = request.headers.get("Authorization") === `Bearer ${valid}`;
    return ok ? json({ full_name: "Asha" }) : json({ detail: "Expired" }, 401);
  });
  return used;
}

const me = () => unwrap(api.GET("/api/v1/users/me"));

test("an expired token is refreshed once for all waiting requests", async () => {
  saveTokens({ access_token: "old", refresh_token: "r1" });
  const used = server("new", () => json({ access_token: "new", refresh_token: "r2" }));
  const people = await Promise.all([me(), me(), me()]);
  expect(people.map((person) => person.full_name)).toEqual(["Asha", "Asha", "Asha"]);
  expect(used).toEqual(["r1"]);
  expect(getRefreshToken()).toBe("r2");
});

test("the request body is sent again after a refresh", async () => {
  saveTokens({ access_token: "old", refresh_token: "r1" });
  const bodies: string[] = [];
  fetchMock.mockImplementation(async (request) => {
    if (isRefresh(request)) return json({ access_token: "new", refresh_token: "r2" });
    bodies.push(await request.text());
    const ok = request.headers.get("Authorization") === "Bearer new";
    return ok ? json({}) : json({ detail: "Expired" }, 401);
  });
  await unwrap(api.PATCH("/api/v1/users/me", { body: { full_name: "New" } }));
  expect(bodies).toEqual(['{"full_name":"New"}', '{"full_name":"New"}']);
});

test("a rejected refresh token signs out", async () => {
  saveTokens({ access_token: "old", refresh_token: "r1" });
  server("new", () => json({ detail: "Invalid" }, 401));
  await expect(me()).rejects.toThrow(ApiError);
  expect(getRefreshToken()).toBeNull();
});

test("a server problem during the refresh does not sign out", async () => {
  saveTokens({ access_token: "old", refresh_token: "r1" });
  server("new", () => json({ detail: "Down" }, 503));
  await expect(me()).rejects.toMatchObject({ status: 503 });
  expect(getRefreshToken()).toBe("r1");
});

test("without a session nothing is refreshed", async () => {
  clearTokens();
  const used = server("new", () => json({}));
  await expect(me()).rejects.toMatchObject({ status: 401 });
  expect(used).toEqual([]);
});

test("a sleeping server is noticed, even by the refresh after a reload", async () => {
  vi.useFakeTimers();
  vi.resetModules(); // "has the server answered yet?" starts anew, like after a reload
  const fresh = await import("./api");
  saveTokens({ access_token: "old", refresh_token: "r1" });
  let wake: (response: Response) => void = () => undefined;
  fetchMock.mockReturnValueOnce(new Promise((resolve) => (wake = resolve)));
  fetchMock.mockImplementation(() => Promise.resolve(json({ full_name: "Asha" })));
  const { result } = renderHook(() => fresh.useServerWaking());

  const request = fresh.unwrap(fresh.api.GET("/api/v1/users/me"));
  await act(() => vi.advanceTimersByTimeAsync(2900));
  expect(result.current).toBe(false);
  await act(() => vi.advanceTimersByTimeAsync(200));
  expect(result.current).toBe(true);
  expect(fetchMock.mock.calls.map(([sent]) => isRefresh(sent))).toEqual([true]);

  await act(async () => {
    wake(json({ access_token: "new", refresh_token: "r2" }));
    await request;
  });
  expect(result.current).toBe(false);
  vi.useRealTimers();
});

test("a lost connection has a friendly message", async () => {
  fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
  await expect(me()).rejects.toThrow("We can't reach the server");
});

test("validation problems name the field", () => {
  const detail = [
    { loc: ["body", "full_name"], msg: "String should have at least 1 character" },
    { loc: ["body"], msg: "Value error, Give either a preset or a type" },
  ];
  expect(errorMessage({ detail }, 422)).toBe(
    "full name: String should have at least 1 character. Give either a preset or a type",
  );
  expect(errorMessage(undefined, 502)).toContain("on our side");
});
