/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig, loadEnv, type Plugin } from "vite";

/**
 * Content-Security-Policy of the built app. It is a meta tag, because it contains the API address,
 * which is known only at build time. The dev server needs inline scripts, so it has none.
 */
function csp(apiUrl: string): Plugin {
  const policy = [
    "default-src 'self'",
    `connect-src 'self' ${apiUrl}`,
    "style-src 'self' 'unsafe-inline'", // dialogs and toasts position themselves with inline styles
    "img-src 'self' data:",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
  ].join("; ");
  return {
    name: "csp",
    apply: "build",
    transformIndexHtml: () => [
      {
        tag: "meta",
        attrs: { "http-equiv": "Content-Security-Policy", content: policy },
        injectTo: "head-prepend",
      },
    ],
  };
}

export default defineConfig(({ mode }) => {
  const apiUrl = loadEnv(mode, ".", "VITE_").VITE_API_URL ?? "http://127.0.0.1:8000";
  return {
    plugins: [react(), tailwindcss(), csp(apiUrl)],
    resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
    server: { host: "127.0.0.1", port: 5173, strictPort: true },
    test: {
      environment: "jsdom",
      include: ["src/**/*.test.{ts,tsx}"], // e2e/ belongs to Playwright
      setupFiles: "./src/test-setup.ts",
      testTimeout: 30_000,
      restoreMocks: true,
      unstubGlobals: true,
    },
  };
});
