import { defineConfig } from "vitest/config";

export default defineConfig({
  test: { include: ["tests/**/*.browser.ts"], testTimeout: 180_000, hookTimeout: 120_000 },
});
