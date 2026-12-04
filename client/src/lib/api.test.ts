import { beforeEach, expect, test, vi } from "vitest";
import { api, ApiError, errorMessage, unwrap } from "./api";
import { clearTokens, getRefreshToken, saveTokens } from "./auth";

const json = (body: unknown, status = 200) => Response.json(body, { status });
const fetchMock = vi.fn<(input: Request | string, init?: RequestInit) => Promise<Response>>();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

/** A server on which only the access token `valid` works, and refreshing returns a new pair. */
function server(valid: string, refresh: () => Response) {
  const used: string[] = [];
  fetchMock.mockImplementation((input, init) => {
    if (typeof input === "string") {
      used.push((JSON.parse(init?.body as string) as { refresh_token: string }).refresh_token);
      return Promise.resolve(refresh());
    }
    const ok = input.headers.get("Authorization") === `Bearer ${valid}`;
    return Promise.resolve(ok ? json({ full_name: "Asha" }) : json({ detail: "Expired" }, 401));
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
  fetchMock.mockImplementation(async (input) => {
    if (typeof input === "string") return json({ access_token: "new", refresh_token: "r2" });
    bodies.push(await input.text());
    const ok = input.headers.get("Authorization") === "Bearer new";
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
  await expect(me()).rejects.toThrow("Expired");
  expect(getRefreshToken()).toBe("r1");
});

test("without a session nothing is refreshed", async () => {
  clearTokens();
  const used = server("new", () => json({}));
  await expect(me()).rejects.toMatchObject({ status: 401 });
  expect(used).toEqual([]);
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
