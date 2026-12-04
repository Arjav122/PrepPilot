/**
 * Tokens. The access token lives only in memory. The refresh token is in localStorage, so a reload
 * keeps the user signed in (docs/decisions.md, decision 10, explains the trade-off).
 */
import { useSyncExternalStore } from "react";

const KEY = "preppilot.refresh";
const listeners = new Set<() => void>();
let accessToken: string | null = null;

export interface Tokens {
  access_token: string;
  refresh_token: string;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(KEY);
}

export function saveTokens(tokens: Tokens): void {
  accessToken = tokens.access_token;
  localStorage.setItem(KEY, tokens.refresh_token);
  notify();
}

export function clearTokens(): void {
  accessToken = null;
  localStorage.removeItem(KEY);
  notify();
}

function notify(): void {
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  // Fires when another tab signs in or out.
  window.addEventListener("storage", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

export function useSignedIn(): boolean {
  return useSyncExternalStore(subscribe, () => getRefreshToken() !== null);
}

/**
 * Get a new access token. Returns null if the session is over.
 *
 * Every refresh token works once, and using it twice ends all sessions. So only one request in one
 * tab may refresh at a time: the lock is shared by all tabs, and the token is read inside it.
 */
export async function refreshTokens(
  apiUrl: string,
  rejected: string | null,
): Promise<string | null> {
  return navigator.locks.request("preppilot-refresh", async () => {
    if (accessToken !== null && accessToken !== rejected) return accessToken; // someone was faster
    const token = getRefreshToken();
    if (token === null) return null;
    const response = await fetch(`${apiUrl}/api/v1/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: token }),
    });
    if (response.ok) {
      saveTokens((await response.json()) as Tokens);
      return accessToken;
    }
    if (response.status === 401) clearTokens();
    return null; // the server has a problem, so stay signed in and let the request fail
  });
}
