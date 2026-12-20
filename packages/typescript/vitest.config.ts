// Vitest config: unit tests plus contract tests that need the Prism mock started by global setup.
import { defineConfig } from "vitest/config";

export default defineConfig({
  test: { globalSetup: ["./test/prism-setup.ts"], testTimeout: 20000, hookTimeout: 60000 },
});
