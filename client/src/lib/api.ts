/** The API client. Its types are generated from the server's OpenAPI description. */
import createClient from "openapi-fetch";
import { useSyncExternalStore } from "react";
import { getAccessToken, getRefreshToken, refreshTokens, type Tokens } from "./auth";
import type { components, paths } from "./schema";

export type Schemas = components["schemas"];

export const API_URL =
  (import.meta.env.VITE_API_URL as string | undefined) ?? "http://127.0.0.1:8000";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

// --- "Waking up the server" ---

const SLOW_MS = 3000;
let answered = false; // has the server answered since the page was loaded?
let waking = false;
const listeners = new Set<() => void>();

function setWaking(value: boolean): void {
  waking = value;
  listeners.forEach((listener) => listener());
}

/** True while the first request takes long, because the free host has put the server to sleep. */
export function useServerWaking(): boolean {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => waking,
  );
}

async function watchedFetch(request: Request): Promise<Response> {
  const timer = answered ? undefined : setTimeout(() => setWaking(true), SLOW_MS);
  try {
    const response = await fetch(request);
    answered = true;
    return response;
  } catch (error) {
    if (request.signal.aborted) throw error;
    throw new ApiError("We can't reach the server. Check your connection and try again.", 0);
  } finally {
    clearTimeout(timer);
    if (waking) setWaking(false);
  }
}

// --- Requests ---

async function exchange(refresh_token: string): Promise<Tokens | null> {
  const response = await watchedFetch(
    new Request(`${API_URL}/api/v1/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token }),
    }),
  );
  if (response.status === 401) return null;
  if (!response.ok) throw new ApiError(errorMessage(undefined, response.status), response.status);
  return (await response.json()) as Tokens;
}

/** Adds the access token. If it has expired, gets a new one and sends the request once more. */
export async function authFetch(request: Request): Promise<Response> {
  const again = request.clone(); // a body can be read only once
  let token = getAccessToken();
  if (token === null && getRefreshToken() !== null) token = await refreshTokens(exchange, null);
  if (token !== null) request.headers.set("Authorization", `Bearer ${token}`);

  const response = await watchedFetch(request);
  if (response.status !== 401 || token === null) return response;
  const fresh = await refreshTokens(exchange, token);
  if (fresh === null) return response;
  again.headers.set("Authorization", `Bearer ${fresh}`);
  return watchedFetch(again);
}

export const api = createClient<paths>({ baseUrl: API_URL, fetch: authFetch });

/** The data of a response, or an ApiError with a message for the user. */
export async function unwrap<T>(
  promise: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await promise;
  if (!response.ok) throw new ApiError(errorMessage(error, response.status), response.status);
  return data as T;
}

/** The API sends `{detail: "text"}`, or a list of problems if the input was not valid. */
export function errorMessage(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const problems = detail as { loc: (string | number)[]; msg: string }[];
    return problems
      .map(({ loc, msg }) => {
        const field = String(loc.at(-1) ?? "").replaceAll("_", " ");
        const text = msg.replace(/^Value error, /, "");
        return loc.length > 1 ? `${field}: ${text}` : text;
      })
      .join(". ");
  }
  return status >= 500 ? "Something went wrong on our side. Please try again." : "Request failed.";
}
