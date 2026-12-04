import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import { clearTokens } from "@/lib/auth";

// Pages are loaded on demand, which can take longer than the default second. The charts are the largest.
configure({ asyncUtilTimeout: 10_000 });

// jsdom lacks these browser features.
Object.defineProperty(navigator, "locks", {
  value: { request: serialLock() },
});
window.scrollTo = vi.fn();
Element.prototype.scrollIntoView = vi.fn();
vi.stubGlobal(
  "ResizeObserver",
  class {
    observe = vi.fn();
    unobserve = vi.fn();
    disconnect = vi.fn();
  },
);

/** Runs one callback after the other, like the Web Locks API. */
function serialLock() {
  let last: Promise<unknown> = Promise.resolve();
  return <T>(_name: string, callback: () => Promise<T>): Promise<T> => {
    const result = last.then(callback);
    last = result.catch(() => undefined);
    return result;
  };
}

afterEach(() => {
  cleanup();
  clearTokens();
});
