import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  test: { include: ["tests/**/*.test.ts"], testTimeout: 120_000, hookTimeout: 120_000 },
  resolve: {
    // Without a browser there is nothing to draw on. T10 uses the real map library.
    alias: [{
      find: /^\.\/vendor\/maplibre-gl\.mjs$/,
      replacement: fileURLToPath(new URL("./tests/fake-maplibre.ts", import.meta.url)),
    }],
  },
});
