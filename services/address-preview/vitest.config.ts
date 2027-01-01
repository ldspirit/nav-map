import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url));

export default defineConfig({
  test: { include: ["tests/**/*.test.ts"], testTimeout: 30_000, hookTimeout: 30_000 },
  resolve: {
    // The page asks its server for these two. Without a browser there is nothing to draw on.
    alias: [
      { find: /^\.\/vendor\/maplibre-gl\.mjs$/, replacement: here("./tests/fake-maplibre.ts") },
      { find: /^\.\/style\.js$/, replacement: here("../map-page/public/style.js") },
    ],
  },
});
