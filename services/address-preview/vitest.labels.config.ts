import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url));

export default defineConfig({
  // The map library declares fields in its classes that its parent classes have already filled.
  oxc: { assumptions: { setPublicClassFields: true }, typescript: { removeClassFieldsWithoutInitializer: true } },
  test: {
    include: ["tests/**/*.labels.ts"], environment: "jsdom", testTimeout: 180_000, hookTimeout: 120_000,
    // The map library's sources are TypeScript and have to be translated like our own.
    server: { deps: { inline: [/maplibre-gl/] } },
  },
  resolve: {
    alias: [
      { find: /^library\//, replacement: here("../../node_modules/maplibre-gl/src/") },
      { find: /^\.\/style\.js$/, replacement: here("../map-page/public/style.js") },
    ],
  },
});
